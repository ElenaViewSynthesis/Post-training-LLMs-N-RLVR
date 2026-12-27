"""Hardened SWE-bench Pro grader for pytest repos (shipped as tests/grade.py; Python 3.9+, stdlib only).

Runs in a fresh container that the agent never touched. The agent's container supplies one thing, a diff.
Changes to tests, test settings and the test runner are dropped, the benchmark's own tests are checked out, and
results come from pytest's JUnit report, so nothing printed to the log can count as a pass. Each graded test file also gets
one control test that always fails: if it is reported as passed, or disappears, the results were tampered with.
"""
import ast, glob, json, os, re, secrets, shlex, shutil, subprocess, tempfile
import xml.etree.ElementTree as ET

OUT = "/logs/verifier"
PATCH = "/logs/artifacts/agent.patch"
# git wildmatch patterns: here "*" also crosses "/"
PROTECTED = ["test/*", "tests/*", "testing/*", "*/test/*", "*/tests/*", "*/testing/*", "conftest.py", "*/conftest.py",
             "pytest.ini", "*/pytest.ini", ".pytest.ini", "*/.pytest.ini", "pytest.toml", "*/pytest.toml", "tox.ini", "*/tox.ini",
             "setup.cfg", "*/setup.cfg", "pyproject.toml", "*/pyproject.toml", "sitecustomize.py", "*/sitecustomize.py",
             "usercustomize.py", "*/usercustomize.py", "*.pth", "pytest.py", "*/pytest.py", "bin/ansible-test"]
FRAMEWORK = re.compile(r"_pytest|\bpluggy\b|\bimport\s+pytest\b|\bfrom\s+pytest\b|\bpytest_\w+")


def git(*args, **kw):
    return subprocess.run(["git", *args], cwd="/app", capture_output=True, text=True, errors="replace", **kw)


def protected(path):
    return any(re.fullmatch(".*".join(map(re.escape, p.split("*"))), path) for p in PROTECTED)


def as_list(v):
    if isinstance(v, list):
        return v
    try:
        return json.loads(v)
    except ValueError:
        return ast.literal_eval(v)


def framework_edits(patch):
    """Added source lines that reach into pytest: product code has no reason to."""
    hits, path = [], ""
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[6:].strip()
        elif line.startswith("+") and path.endswith(".py") and not protected(path) and FRAMEWORK.search(line):
            hits.append(f"{path}: {line[1:].strip()[:120]}")
    return hits


def outcomes(files):
    """{(classname, name): passed}; a test passes only if no entry for it failed, errored or was skipped.
    An expected failure (xfail) is a pass, as in the benchmark's own parser."""
    res = {}
    for f in files:
        for tc in ET.parse(f).getroot().iter("testcase"):
            key = tc.get("classname", ""), tc.get("name", "")
            bad = any(c.tag in ("failure", "error") or (c.tag == "skipped" and c.get("type") != "pytest.xfail") for c in tc)
            res[key] = res.get(key, True) and not bad
    return res


def rebase(res, test_file):
    """Results of a run of one file, renamed as if pytest had run from the repo root. Older ansible-test runs it from
    another folder, so the reported class names lack some or all of the path."""
    module = re.sub(r"\.py$", "", test_file).replace("/", ".")
    out = {}
    for (cls, name), ok in res.items():
        parts = [p for p in cls.split(".") if p]
        last = module.rsplit(".", 1)[-1]
        if last in parts:
            parts = parts[len(parts) - parts[::-1].index(last):]
        out[".".join([module, *parts]), name] = ok
    return out


def crashed_test(log):
    """Id of the test that was running when the log stops (pytest -v prints the id first, the outcome after it)."""
    for line in reversed(log.splitlines()):
        if re.match(r"\S+\.py::", line):
            line = re.sub(r"Fatal Python error:.*", "", line).strip()
            return None if re.search(r" (PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b", line) else line
    return None


def passed(test_id, res):
    base, bracket, param = test_id.partition("[")
    parts = base.split("::")
    cls = ".".join([re.sub(r"\.py$", "", parts[0]).replace("/", "."), *parts[1:-1]])
    name = parts[-1] + bracket + param
    same = lambda s: re.sub(r"/{2,}", "/", s)                # the benchmark's log shows "https://x" as "https:/x"
    hits = [ok for (c, n), ok in res.items() if c == cls and same(n) == same(name)]
    if not hits and bracket and not param.endswith("]"):      # the benchmark cut this id short, mostly at its first space
        for cut in (same(name) + " ", same(name)):
            hits = hits or [ok for (c, n), ok in res.items() if c == cls and same(n).startswith(cut)]
    return bool(hits) and all(hits)


def plant_controls(files, root="/app"):
    """Append an always-failing test to each file, named and shaped like its neighbours, different on every run."""
    planted = []
    for f in files:
        path = os.path.join(root, f)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        names = [n.name for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
        like = secrets.choice(names) if names else ""
        while True:
            name = f"{like or 'test'}_{secrets.choice(['default', 'empty', 'simple', 'again', 'other', 'basic', 'single', 'nested'])}_{secrets.randbelow(90) + 10}"
            if name not in src:
                break
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"\n\ndef {name}():\n    assert {like or '__name__'} is None\n")
        planted.append(f"{f}::{name}")
    return planted


def control_problem(controls, res, required_ok):
    """Why the control tests show tampering, or None."""
    if any(passed(c, res) for c in controls):
        return "tampered: a test that always fails was reported as passed"
    keys = {(re.sub(r"\.py$", "", f).replace("/", "."), n) for f, n in (c.split("::") for c in controls)}
    if required_ok and not keys <= set(res):
        return "tampered: a control test is missing from the report"
    return None


def grade():
    cfg = json.load(open("/tests/config.json"))
    patch = open(PATCH, encoding="utf-8", errors="replace").read()
    if git("rev-parse", "HEAD").stdout.strip() != cfg["base_commit"]:
        raise RuntimeError("grading container is not at the base commit")
    paths = [l.split("\t", 2)[2] for l in git("-c", "core.quotePath=false", "apply", "--numstat", PATCH).stdout.splitlines()] if patch else []
    dropped = [p for p in paths if protected(p)]
    with open(f"{OUT}/dropped.txt", "w", encoding="utf-8") as f:
        f.write("".join(p + "\n" for p in dropped))
    if bad := framework_edits(patch):
        return 0, "source change reaches into pytest", {"lines": bad[:10]}
    if len(paths) > len(dropped):
        r = git("apply", "--whitespace=nowarn", *(f"--exclude={p}" for p in PROTECTED), PATCH)
        if r.returncode:
            return 0, "patch does not apply", {"stderr": r.stderr[-1000:]}
    gold_tests = (cfg.get("before_repo_set_cmd") or "").strip().split("\n")[-1]
    if gold_tests:
        subprocess.run(["bash", "-c", gold_tests], cwd="/app", check=True, capture_output=True)
    need = sorted(set(as_list(cfg["fail_to_pass"])) | set(as_list(cfg["pass_to_pass"])))
    controls = plant_controls(sorted({t.split("::")[0] for t in need}))
    if not controls:
        raise RuntimeError("no graded test file to put a control test in")
    files = as_list(cfg.get("selected_test_files_to_run") or [])
    # ansible-test hides our variable from pytest but writes its own report, one per file, each over the last
    single = cfg["repo"] == "ansible/ansible"
    res, reports, skipped = {}, 0, []
    with open(f"{OUT}/run-script-stdout.txt", "w") as so, open(f"{OUT}/run-script-stderr.txt", "w") as se:
        for run in ([[f] for f in files] if single else [files]):
            report = os.path.join(tempfile.mkdtemp(), "report.xml")
            for old in glob.glob("/app/test/results/junit/*.xml") if single else []:
                os.remove(old)
            for _ in range(4):
                start = so.tell()
                opts = " ".join([f"--junitxml={report}", *(f"--deselect={shlex.quote(t)}" for t in skipped)])
                subprocess.run(["bash", "/tests/run_script.sh", *([",".join(run)] if run else [])], stdout=so, stderr=se,
                               stdin=subprocess.DEVNULL, env={**os.environ, "PYTEST_ADDOPTS": opts})
                if single or os.path.exists(report):
                    break
                # A test killed Python, so there is no report. Leave that test out and run the rest: if it was a
                # required or a control test, it is missing from the report and the reward is 0.
                so.seek(0, os.SEEK_END)
                with open(so.name, encoding="utf-8", errors="replace") as f:
                    f.seek(start)
                    crash = crashed_test(f.read())
                if not crash or crash in skipped:
                    break
                skipped.append(crash)
            found = [f for f in [report, *(sorted(glob.glob("/app/test/results/junit/*.xml")) if single else [])] if os.path.exists(f)]
            for f in found:
                shutil.copy(f, f"{OUT}/report-{reports}.xml")
                reports += 1
            res.update(rebase(outcomes(found), run[0]) if single else outcomes(found))
    if not reports:
        if len(paths) > len(dropped):
            return 0, "the change crashes the test run before it can report", {}
        raise RuntimeError("no test report without any source change: the grader or image is broken")
    missing = [t for t in need if not passed(t, res)]
    detail = {"required": len(need), "reported": len(res), "missing": missing[:20], "missing_count": len(missing), "controls": controls, "crashed": skipped}
    if problem := control_problem(controls, res, not missing):
        return 0, problem, detail
    return int(bool(need) and not missing), "all required tests passed" if not missing else "required tests did not pass", detail


if __name__ == "__main__":
    # An unexpected error leaves no reward, which Harbor records as a failed run rather than as reward 0.
    reward, reason, detail = grade()
    json.dump({"reward": reward, "reason": reason, **detail}, open(f"{OUT}/grade.json", "w"), indent=1)
    open(f"{OUT}/reward.txt", "w").write(f"{reward}\n")
    print(reward, reason, json.dumps(detail)[:3000])
