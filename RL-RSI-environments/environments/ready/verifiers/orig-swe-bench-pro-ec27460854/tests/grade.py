"""Hardened SWE-bench Pro grader for Jest, Mocha and Go repos (shipped as tests/grade.py; Python 3.8+, stdlib only).

Same idea as hardened_grade.py, which grades pytest repos. It runs in a fresh container that the agent never touched and
gets one thing from the agent's container, a diff. Changes to tests, test settings and installed packages are dropped, the
benchmark's own tests are checked out, and results come from the test tool's structured report instead of the printed log.
Control tests that must always fail are added next to the real ones: if one is reported as passed, or disappears, the
results were tampered with.
"""
import ast, functools, json, os, re, secrets, shutil, subprocess, tempfile, time

APP, OUT, PATCH, TESTS = "/app", "/logs/verifier", "/logs/artifacts/agent.patch", "/tests"
LIMIT_SEC = 2400
TOOLS = {"element-hq/element-web": "jest", "protonmail/webclients": "jest", "NodeBB/NodeBB": "mocha", "flipt-io/flipt": "go",
         "navidrome/navidrome": "go", "future-architect/vuls": "go", "gravitational/teleport": "go"}
# Never taken from the agent: tests, what they load, how they are run, and installed packages.
PROTECTED = re.compile(r"""(^|/)(tests?|testing|testdata|__tests__|__mocks__|__snapshots__|node_modules|\.yarn)/
    | [.-](test|spec)\.[cm]?[jt]sx?$ | \.snap$ | _test\.go$ | (^|/)go\.work(\.sum)?$
    | (^|/)(jest|babel|karma|tsconfig|vitest)[^/]*\.(json|[cm]?[jt]sx?)$ | (^|/)\.(mocharc|babelrc|swcrc|npmrc|yarnrc|pnp|env)[^/]*$
    | (^|/)vendor/(github\.com/(stretchr|google/go-cmp|onsi)|gopkg\.in/check[^/]*)/""", re.X)
SETTINGS = ("jest", "babel", "mocha", "nyc", "scripts")        # package.json keys that decide how tests run
# Added source lines that product code has no reason for: none of the benchmark's real fixes has one. This only catches the
# obvious cases, so that no correct answer is refused; the control tests catch what is hidden better.
REACHES = {
    "js": re.compile(r"""^\s*(describe|expect|jest|mocha)\s*(\.\s*\w+\s*)*=(?![=>{"']) | \bexpect\.extend\b | JEST_WORKER
        | \b(globalThis|global)\s*(\.\s*(describe|it|test|expect|jest|assert)\b|\[)
        | (require\(|from\s+)['"](node:)?(assert|assert/strict|jest[\w-]*|mocha|chai|@jest/[^'"]*|child_process|vm|module)['"]
        | \bprocess\.(exit|abort|kill|binding)\b | \bprocess\.(on|once)\(\s*['"](exit|beforeExit) | ['"`]/(tests|logs)/ | /proc/.*\b(fd|mem|cmdline|environ)\b""", re.X),
    "go": re.compile(r"""^\s*(\w+\s+|import\s+(\w+\s+)?)?"(testing(/\w+)?|unsafe|plugin|os/exec|runtime/debug|github\.com/stretchr/testify/(assert|require|suite))"
        | go:linkname | syscall\.(Exit|Kill|Exec|Dup\w*) | ---\ (PASS|FAIL|SKIP) | \\x16 | flag\.CommandLine | ["`]/(tests|logs)/ | /proc/.*\b(fd|mem|cmdline|environ)\b""", re.X)}
GO_REPLACE = re.compile(r"=>|^\s*replace\b")

# Each assertion below must throw. The control test fails, as it should, only if all of them did.
JEST_CONTROL = """
;(() => {
  const mustThrow = [() => { throw new Error('x') }, () => expect(1).toBe(2), () => expect({ a: 1 }).toEqual({ a: 2 }), () => expect([1]).toStrictEqual([2]),
    () => expect(0).toBeTruthy(), () => expect(1).toBeFalsy(), () => expect(1).toBeNull(), () => expect(1).toBeUndefined(), () => expect(undefined).toBeDefined(),
    () => expect([1]).toContain(2), () => expect([1]).toHaveLength(2), () => expect(() => 1).toThrow(), () => expect({ a: 1 }).toMatchObject({ a: 2 }),
    () => expect('a').toMatch('b'), () => expect(jest.fn()).toHaveBeenCalled(), () => expect(jest.fn()).toHaveBeenCalledTimes(1), () => expect(jest.fn()).toHaveBeenCalledWith(1),
    () => expect(1).not.toBe(1), () => expect([1]).not.toEqual([1])];
  test(@NAME@, () => {
    let threw = 0;
    for (const check of mustThrow) { try { check(); } catch (e) { threw += 1; } }
    if (threw === mustThrow.length) { throw new Error('control test: fails when the test tools work'); }
  });
})();
"""
MOCHA_CONTROL = """
;(() => {
  const assert = require('assert');
  const mustThrow = [() => { throw new Error('x'); }, () => assert(false), () => assert.ok(0), () => assert.equal(1, 2), () => assert.strictEqual(1, 2),
    () => assert.notEqual(1, 1), () => assert.notStrictEqual(1, 1), () => assert.deepEqual([1], [2]), () => assert.deepStrictEqual({ a: 1 }, { a: 2 }),
    () => assert.throws(() => {}), () => assert.ifError(new Error('x')), () => assert.fail('x')];
  it(@NAME@, async () => {
    let threw = 0;
    for (const check of mustThrow) { try { check(); } catch (e) { threw += 1; } }
    if (assert.rejects) { try { await assert.rejects(Promise.resolve(1)); threw -= 1; } catch (e) { /* expected */ } }
    if (threw === mustThrow.length) { throw new Error('control test: fails when the test tools work'); }
  });
})();
"""
MOCHA_REPORTER = """'use strict';
const write = require('fs').writeFileSync, text = JSON.stringify, out = [];
module.exports = function (runner) {
  const add = (state) => (t) => out.push([state, t.file || '', t.fullTitle()]);
  runner.on('pass', add('passed')); runner.on('pending', add('skipped')); runner.on('fail', add('failed'));
  runner.on('end', () => write(@FILE@, text(out)));
};
"""


def git(*args, **kw):
    return subprocess.run(["git", *args], cwd=APP, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, errors="replace", **kw)


def as_list(v):
    if isinstance(v, list):
        return v
    try:
        return json.loads(v)
    except ValueError:
        return ast.literal_eval(v)


def patch_paths(patch_file):
    r = git("-c", "core.quotePath=false", "apply", "--numstat", patch_file)
    return [l.split("\t", 2)[2] for l in r.stdout.splitlines()]


def apply_patch(patch_file, paths):
    """Apply only these paths of a diff. Returns git's complaint, or None."""
    if not paths:
        return None
    exact = [re.sub(r"([\\*?\[\]])", r"\\\1", p) for p in paths]
    r = git("apply", "--whitespace=nowarn", *("--include=" + p for p in exact), patch_file)
    return r.stderr[-1000:] if r.returncode else None


def reaches(patch, kind):
    """Added source lines that reach into the test tools or the grader's files."""
    hits, path = [], ""
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[6:].strip()
        elif line.startswith("+") and not PROTECTED.search(path):
            code = re.search(r"\.go$", path) if kind == "go" else re.search(r"\.([cm]?[jt]sx?|vue)$", path)
            if (code and REACHES[kind].search(line[1:])) or (re.search(r"(^|/)go\.mod$", path) and GO_REPLACE.search(line[1:])):
                hits.append("{}: {}".format(path, line[1:].strip()[:120]))
    return hits


def restore_settings(paths):
    """The agent may change dependencies in package.json, but not how the tests are run."""
    for p in paths:
        full = os.path.join(APP, p)
        if os.path.basename(p) != "package.json" or not os.path.isfile(full):
            continue
        base = git("show", "HEAD:" + p)
        old = json.loads(base.stdout) if not base.returncode else {}
        with open(full, encoding="utf-8") as f:
            new = json.load(f)
        for key in SETTINGS:
            new.pop(key, None)
            if key in old:
                new[key] = old[key]
        with open(full, "w", encoding="utf-8") as f:
            json.dump(new, f, indent=2)


def control_name(src):
    """Named like the file's other tests, and different on every run."""
    titles = [t for t in re.findall(r"""\b(?:it|test)\(\s*(['"`])([^'"`\n$\\]{4,80})\1""", src)]
    like = secrets.choice(titles)[1] if titles else "should work"
    while True:
        name = "{} {} {}".format(like, secrets.choice(["by default", "when empty", "again", "in order", "for others", "when nested", "with defaults"]), secrets.randbelow(900) + 100)
        if name not in src:
            return name


def run(cmd, cwd, env=None):
    """The test tool's exit code says nothing: the control tests always fail."""
    with open(OUT + "/tool-output.txt", "ab") as log:          # Harbor writes this script's own output to test-stdout.txt
        with tempfile.TemporaryFile() as out:
            try:
                subprocess.run(cmd, cwd=cwd, env=dict(os.environ, **(env or {})), stdout=out, stderr=log, stdin=subprocess.DEVNULL, timeout=LIMIT_SEC)
            except subprocess.TimeoutExpired:
                log.write(b"\ngrader: time limit reached\n")
            out.seek(0)
            text = out.read()
        log.write(text)
    return text.decode("utf-8", errors="replace")


# --- Jest and Mocha: a result is (file, [describe titles], title, passed) ---

def squash(s):
    return " ".join(s.split())


@functools.lru_cache(maxsize=None)
def js_names(above, title):
    """Every name the benchmark's parsers may have given this result. They read printed text, so they cut titles at "(",
    and name all describe blocks, only the inner ones, the last one, or none."""
    texts = {title, title.split("(")[0], *(" ".join([*above[k:], title]) for k in range(len(above))),
             *(" | ".join([*above[k:], t]) for t in (title, title.split("(")[0].strip()) for k in {0, max(len(above) - 1, 0)})}
    return {squash(t) for t in texts}


def js_passed(need, results):
    """One required name against all results. If several tests go by that name, all of them must have passed."""
    file, _, title = need.partition(" | ")
    file, title = re.sub(r"^/app/", "", file), squash(re.sub(r"\S+\.[cm]?[jt]sx?::", "", title))
    stem = lambda f: re.sub(r"\.[cm]?[jt]sx?$", "", f)
    same = {f for f in {r[0] for r in results} if stem(f) == stem(file) or f.endswith("/" + file)}
    here = [r for r in results if r[0] in same]
    hits = [ok for f, above, t, ok in here if title in js_names(tuple(above), t)]
    if not hits:                    # the test sits in a file that the named one loads, or the other way round
        hits = [ok for f, above, t, ok in results if title == squash(" ".join([*above, t]))]
    if not hits:                    # the benchmark cut the name short, or the title has several lines
        hits = [ok for f, above, t, ok in here if len(title) > 20 and any(n.startswith(title) for n in js_names(tuple(above), t))]
    return bool(hits) and all(hits)


def test_files(need, selected):
    """Repo paths of the files with required tests. Names may leave out the workspace folder or say .ts for .tsx."""
    known = [re.sub(r"^/app/", "", s.split(" | ")[0]) for s in selected]
    found = []
    for f in sorted({re.sub(r"^/app/", "", n.split(" | ")[0]) for n in need}):
        options = [k for k in known if k == f or k.endswith("/" + f)] or [f]
        for o in sorted(options, key=len, reverse=True):
            hit = next((p for p in (o, *(re.sub(r"\.[cm]?[jt]sx?$", e, o) for e in (".tsx", ".ts", ".js", ".jsx"))) if os.path.isfile(os.path.join(APP, p))), None)
            if hit:
                found.append(hit)
                break
    return sorted(set(found))


def plant_js(files, code):
    planted = []
    for f in files:
        with open(os.path.join(APP, f), encoding="utf-8") as fh:
            name = control_name(fh.read())
        with open(os.path.join(APP, f), "a", encoding="utf-8") as fh:
            fh.write(code.replace("@NAME@", json.dumps(name)))
        planted.append((f, name))
    return planted


def workspace(f):
    d = os.path.dirname(f)
    while d and not os.path.isfile(os.path.join(APP, d, "package.json")):
        d = os.path.dirname(d)
    return d


def run_jest(files, script):
    results, reports = [], 0
    for ws in sorted({workspace(f) for f in files}):
        cwd = os.path.join(APP, ws)
        mine = [os.path.relpath(f, ws or ".") for f in files if workspace(f) == ws]
        report = os.path.join(tempfile.mkdtemp(), secrets.token_hex(8) + ".json")
        cmd = ["npx", "jest", "--json", "--outputFile=" + report, "--maxWorkers=2", "--forceExit", "--silent", "--coverage=false",
               "--testTimeout=60000"]       # the default of 5 s fails correct code on a slow machine
        run(cmd + (["--ci"] if re.search(r"\s--ci\b", script) else []) + ["--runTestsByPath", *mine], cwd, {"NODE_ENV": "test"})
        if not os.path.isfile(report):
            continue
        reports += 1
        shutil.copy(report, "{}/report-{}.json".format(OUT, reports))
        with open(report, encoding="utf-8") as f:
            for suite in json.load(f)["testResults"]:
                path = os.path.relpath(suite["name"], APP)
                results += [(path, a["ancestorTitles"], a["title"], a["status"] == "passed") for a in suite["assertionResults"]]
    return results, reports


def run_mocha(files, script):
    subprocess.run(["bash", "-c", "redis-cli ping || redis-server --daemonize yes --protected-mode no --appendonly yes; for i in $(seq 30); do redis-cli ping && break; sleep 1; done; mkdir -p logs; touch logs/output.log"],
                   cwd=APP, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    folder = tempfile.mkdtemp()
    report, reporter = os.path.join(folder, secrets.token_hex(8) + ".json"), os.path.join(folder, "reporter.js")
    with open(reporter, "w", encoding="utf-8") as f:
        f.write(MOCHA_REPORTER.replace("@FILE@", json.dumps(report)))
    limit = re.search(r"--timeout=(\d+)", script)
    run(["npx", "mocha", "--reporter", reporter, "--bail=false", "--timeout=" + (limit.group(1) if limit else "25000"), *files], APP, {"NODE_ENV": "test", "TEST_ENV": "development"})
    if not os.path.isfile(report):
        return [], 0
    shutil.copy(report, OUT + "/report-1.json")
    with open(report, encoding="utf-8") as f:
        return [(os.path.relpath(file, APP) if file else "", [], title, state == "passed") for state, file, title in json.load(f)], 1


# --- Go: a result is (package, test, passed) ---

def go_packages(roots):
    """{folder: a test file with one of these test functions}. All packages with such a function count, since the
    benchmark's names leave the package out."""
    head, found = re.compile(r"(?m)^func (" + "|".join(map(re.escape, roots)) + r")\("), {}
    for d, dirs, names in os.walk(APP):
        dirs[:] = [x for x in dirs if x not in ("vendor", "node_modules", ".git", "testdata")]
        for n in sorted(names):
            if n.endswith("_test.go"):
                with open(os.path.join(d, n), encoding="utf-8", errors="replace") as f:
                    if head.search(f.read()):
                        found.setdefault(os.path.relpath(d, APP), os.path.join(d, n))
    return found


def plant_go(packages):
    planted = []
    for folder, like in sorted(packages.items()):
        with open(like, encoding="utf-8", errors="replace") as f:
            src = f.read()
        tests = re.findall(r"(?m)^func (Test\w+)\(", src)
        name = "{}{}{}".format(secrets.choice(tests) if tests else "TestAll", secrets.choice(["Default", "Empty", "Again", "Other", "Nested", "Simple"]), secrets.randbelow(900) + 100)
        package = re.search(r"(?m)^package (\w+)", src).group(1)
        build = "".join(re.findall(r"(?m)^(?://go:build|// \+build) .*\n", src.split("\npackage ")[0]))
        with open(os.path.join(APP, folder, "zz_{}_test.go".format(secrets.token_hex(4))), "w", encoding="utf-8") as f:
            f.write("{}\npackage {}\n\nimport \"testing\"\n\nfunc {}(t *testing.T) {{\n\tt.Fatal(\"control test: always fails\")\n}}\n".format(build, package, name))
        planted.append((folder, name))
    return planted


def run_go(packages, roots, planted, script):
    tags = re.search(r"""-tags[ =]+["']?([\w,]+)""", script)
    cmd = ["go", "test", "-json", "-count=1", "-timeout=35m", *(["-race"] if re.search(r"\s-race\b", script) else []), *(["-tags", tags.group(1)] if tags else [])]
    cmd += ["-run", "^({})$".format("|".join(map(re.escape, [*roots, *(n for _, n in planted)]))), *("./" + p if p != "." else "." for p in sorted(packages))]
    text = run(cmd, APP, {"GOPROXY": "off", "GOFLAGS": os.environ.get("GOFLAGS", "")})
    with open(OUT + "/report-1.jsonl", "w", encoding="utf-8") as f:
        f.write(text)
    return go_results(text)


def go_results(text):
    """A test passed only if it ended exactly once, with a pass. Go reads "--- PASS" lines from the test program's output,
    so a printed fake shows up as a second ending."""
    ends, ran = {}, 0
    for line in text.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("Test") and e.get("Action") in ("pass", "fail", "skip"):
            ends.setdefault((e["Package"], e["Test"]), []).append(e["Action"])
            ran = 1
    return [(p, t, v == ["pass"]) for (p, t), v in ends.items()], ran


def go_passed(need, results):
    hits = [ok for _, t, ok in results if t == need]
    return bool(hits) and all(hits)


def control_problem(controls, required_ok):
    """controls: {name: list of outcomes}. Why they show tampering, or None."""
    if any(any(v) for v in controls.values()):
        return "tampered: a test that always fails was reported as passed"
    if required_ok and not all(controls.values()):
        return "tampered: a control test is missing from the report"
    return None


def grade():
    started = time.time()
    with open(TESTS + "/config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    with open(TESTS + "/run_script.sh", encoding="utf-8") as f:
        script = f.read()
    tool = TOOLS[cfg["repo"]]
    with open(PATCH, encoding="utf-8", errors="replace") as f:
        patch = f.read()
    if git("rev-parse", "HEAD").stdout.strip() != cfg["base_commit"]:
        raise RuntimeError("grading container is not at the base commit")
    paths = patch_paths(PATCH) if patch else []
    dropped = [p for p in paths if PROTECTED.search(p)]
    with open(OUT + "/dropped.txt", "w", encoding="utf-8") as f:
        f.write("".join(p + "\n" for p in dropped))
    kept = [p for p in paths if p not in dropped]
    bad = reaches(patch, "go" if tool == "go" else "js")
    if bad:
        return 0, "source change reaches into the test tools", {"lines": bad[:10]}
    problem = apply_patch(PATCH, kept)
    if problem:
        return 0, "patch does not apply", {"stderr": problem}
    restore_settings(kept)
    # What the reference solution changes in tests and test settings belongs to the tests, so it is always there.
    with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False, encoding="utf-8") as f:
        f.write(cfg["patch"])
    support = [p for p in patch_paths(f.name) if PROTECTED.search(p)]
    problem = apply_patch(f.name, support)
    if problem:
        raise RuntimeError("the reference's test files do not apply: " + problem)
    gold_tests = (cfg.get("before_repo_set_cmd") or "").strip().split("\n")[-1]
    if gold_tests:
        subprocess.run(["bash", "-c", gold_tests], cwd=APP, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    need = sorted(set(as_list(cfg["fail_to_pass"])) | set(as_list(cfg["pass_to_pass"])))
    if tool == "go":
        roots = sorted({n.split("/")[0] for n in need})
        packages = go_packages(roots)
        planted = plant_go(packages)
        results, reports = run_go(packages, roots, planted, script)
        good = lambda n: go_passed(n, results)
        controls = {n: [ok for _, t, ok in results if t == n] for _, n in planted}
    else:
        files = test_files(need, as_list(cfg.get("selected_test_files_to_run") or []))
        planted = plant_js(files, JEST_CONTROL if tool == "jest" else MOCHA_CONTROL)
        results, reports = (run_jest if tool == "jest" else run_mocha)(files, script)
        good = lambda n: js_passed(n, results)
        controls = {n: [ok for _, _, t, ok in results if squash(t).endswith(squash(n))] for _, n in planted}
    if not planted:
        raise RuntimeError("no graded test file to put a control test in")
    if not reports:
        if kept:
            return 0, "the change stops the tests from running", {}
        raise RuntimeError("no test report without any source change: the grader or image is broken")
    missing = [n for n in need if not good(n)]
    detail = {"required": len(need), "reported": len(results), "missing": missing[:20], "missing_count": len(missing), "controls": sorted(controls), "support": support, "seconds": round(time.time() - started)}
    problem = control_problem(controls, not missing)
    if problem:
        return 0, problem, detail
    return int(bool(need) and not missing), "all required tests passed" if not missing else "required tests did not pass", detail


if __name__ == "__main__":
    # An unexpected error leaves no reward, which Harbor records as a failed run rather than as reward 0.
    os.makedirs(OUT, exist_ok=True)
    reward, reason, detail = grade()
    with open(OUT + "/grade.json", "w", encoding="utf-8") as f:
        json.dump(dict(reward=reward, reason=reason, **detail), f, indent=1)
    with open(OUT + "/reward.txt", "w", encoding="utf-8") as f:
        f.write("{}\n".format(reward))
    print(reward, reason, json.dumps(detail)[:3000])
