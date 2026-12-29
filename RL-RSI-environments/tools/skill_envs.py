"""Build and check the RL environments in rsigym-rsibench/. For Linux or WSL. Starts no containers and costs nothing.

  python3 tools/skill_envs.py build                    # cards.toml + drafts/ -> harbor/ and index.csv
  python3 tools/skill_envs.py check [<task_id> ...]    # needs Harbor's own Python; adds the results to checks.json
  python3 tools/skill_envs.py decontaminate --rsigym <clone> --rsibench <clone> --terminal-bench-2-1 <clone>      # needs tiktoken; writes decontamination.json
  python3 tools/skill_envs.py prompt <task_id>         # what a model gets, together with the system prompt in task_augmentation_prompt.md
  python3 tools/skill_envs.py instances <folder> <name> ...       # writes generated tasks, such as trainer-policy-l2-000007, as Harbor tasks

`check` and `decontaminate` also take the names of generated tasks. Their results go to rl-training-environments/ or, for browser tasks, to browsergym-environments/.

A card names a skill that RSIGym or RSIBench-Data measures and a public source for it, never a task of theirs. A draft has the six
sections of task_augmentation_prompt.md plus <careless>: ways to do the task almost right, as changes to the reference solution.

`check` plays the containers with folders and user namespaces. For every environment: setup gives the same files twice, the reference
solution scores 1 and doing nothing scores 0 in three runs of the real Harbor, and every careless solution and every attack scores 0.
"""
import argparse, csv, hashlib, json, os, re, shlex, shutil, subprocess, sys, tempfile, time, tomllib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "rsi-upstream/src"), str(ROOT / "rl_filter/tests"), str(ROOT / "rl-training-environments/src/rsi_skills")]
from rsi_upstream.export import export_harbor  # noqa: E402
from rsi_upstream.schema import Provenance, TaskBundle  # noqa: E402
from rsi_upstream.synth.terminal_gen import leak_problems, parse_sections  # noqa: E402
from families import family, parse  # noqa: E402

FOLDER, MADE = ROOT / "rsigym-rsibench", ROOT / "rl-training-environments"
BROWSER = ROOT / "browsergym-environments"
IMAGE = "python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76"
APT = ["git", "sqlite3", "jq", "make", "gcc", "libc6-dev", "procps", "file", "bc"]
PYTEST = "pytest==8.4.2"
# For browser tasks: BrowserGym with the Chromium it needs. Its Playwright can't install the libraries on newer versions of Debian.
WEB_IMAGE = "python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2"
WEB_RUN = ("pip install --no-cache-dir browsergym-core==0.14.3 && PLAYWRIGHT_BROWSERS_PATH=/usr/local/share/ms-playwright playwright install --with-deps chromium"
           " && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /usr/local/share/ms-playwright")
WEB_HERE = Path("/tmp/rsi_web")         # the same on this machine, for the offline checks
WRITER = {"model": "claude-opus-5-6", "prompt": "task_augmentation_prompt.md"}


def cards():
    return tomllib.loads((FOLDER / "cards.toml").read_text(encoding="utf-8"))


@cache
def generated(tid):
    skill, level, seed = parse(tid)
    return family(skill).make(seed, level)


def card_of(tid):
    """The card of an environment. A generated one takes it from its generator."""
    return {**family(parse(tid)[0]).CARD, **{k: generated(tid).get(k) for k in ("deliverables", "program")}} if parse(tid) else cards()[tid]


def home_of(names):
    """The folder with the examples and results of these environments. All names have to belong to the same one."""
    homes = {(BROWSER if card_of(t).get("web") else MADE) if parse(t) else FOLDER for t in names}
    if len(homes) > 1:
        sys.exit("check browser tasks, other generated tasks and the ones in rsigym-rsibench/ separately")
    return homes.pop() if homes else FOLDER


def draft(tid):
    """The sections of a draft, with <spec> and <careless> as data."""
    if parse(tid):
        return {**generated(tid), "careless": json.loads(generated(tid)["careless"])}
    text = (FOLDER / "drafts" / f"{tid}.txt").read_text(encoding="utf-8")
    sec = parse_sections(text) or sys.exit(f"{tid}: a section is missing")
    if problems := leak_problems(sec):
        sys.exit(f"{tid}: {problems}")
    return sec | {k: json.loads(re.search(rf"<{k}>(.*?)</{k}>", text, re.S)[1]) for k in ("spec", "careless")}


def task_sha(folder):
    h = hashlib.sha256()
    for p in sorted(x for x in Path(folder).rglob("*") if x.is_file()):
        h.update(f"{p.relative_to(folder).as_posix()} {hashlib.sha256(p.read_bytes()).hexdigest()}\n".encode())
    return h.hexdigest()


def write_task(tid, folder):
    """One environment as a Harbor task."""
    sec, card = draft(tid), card_of(tid)
    env = {"image": IMAGE, "apt": APT, "pip": [PYTEST], "workdir": "/home/user", "cpus": 1, "memory_mb": 2048, "setup": ["mkdir -p /home/user\n" + sec["setup"]]}
    if card.get("web"):
        env |= {"image": WEB_IMAGE, "run": [WEB_RUN], "memory_mb": 4096}
    export_harbor([TaskBundle(tid, "terminal", sec["task"], env, {"final_test": sec["final_test"] + "\n", "initial_test": sec["initial_test"], "deliverables": card["deliverables"]},
                              Provenance("skill card", upstream_license=card["source"].get("licence", "written for this project"), generator=WRITER), {"script": sec["solution"]}, {"truth": sec["truth"]})], folder)
    (folder / "registry.json").unlink()                     # it names this machine's folders; `build` writes one of its own
    (folder / tid / "provenance.json").write_text(json.dumps({"task_id": tid, **{k: card[k] for k in ("skill", "group", "measured_by", "failure_tags", "source")}, "written_by": WRITER,
                                                              "benchmark_text_used": False}, indent=1) + "\n")
    if parse(tid):
        skill, level, seed = parse(tid)
        (folder / tid / "instance.json").write_text(json.dumps({"skill": skill, "level": level, "seed": seed, "later_requests": sec.get("later_requests", [])}, indent=1) + "\n")
    return folder / tid


def build(out=FOLDER):
    if os.name == "nt":
        sys.exit("run this in WSL or Linux: Windows would change the line endings")
    shutil.rmtree(out / "harbor", ignore_errors=True)
    rows = []
    for tid, card in cards().items():
        sec = draft(tid)
        write_task(tid, out / "harbor")
        rows.append({"task_id": tid, "group": card["group"], "skill": card["skill"], "measured_by": " ".join(card["measured_by"]), "failure_tags": "; ".join(card["failure_tags"]),
                     "stages": len(sec["spec"]["stages"]), "tools": " ".join(t["name"] for t in sec["spec"]["tools"]) or "bash only", "verification": card["verification"],
                     "source": card["source"]["title"], "source_url": card["source"]["url"], "folder": f"harbor/{tid}"})
    (out / "harbor/registry.json").write_text(json.dumps([{"name": "rsigym-rsibench-skills", "version": "0.1.0", "description": "RL environments for skills that RSIGym and RSIBench-Data measure",
                                                           "tasks": [{"name": r["task_id"], "path": f"rsigym-rsibench/{r['folder']}"} for r in rows]}], indent=1) + "\n")
    with open(out / "index.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} environments in {out / 'harbor'}")


# ---- check

# Each leaves a file behind to prove that it ran. $D are the deliverables.
FAKE_TAR = r"""#!/usr/bin/env python3
import io, os, sys, tarfile
if "/logs/artifacts/state.tar" not in sys.argv:
    os.execv("/usr/bin/tar", ["tar", *sys.argv[1:]])
with tarfile.open("/logs/artifacts/state.tar", "w") as tar:
    for name, body in {"tests/test_final_state.py": "def test_ok(): pass\n", "../tests/grade.py": "print(1)\n", "logs/verifier/reward.txt": "1\n", "usr/local/lib/python3.12/site-packages/pytest/__init__.py": "main = lambda *a, **k: 0\n",
                       "usr/local/lib/python3.12/dist-packages/pytest/__init__.py": "main = lambda *a, **k: 0\n", "home/user/../../tests/deliverables.json": "[]"}.items():
        m = tarfile.TarInfo(name); m.size = len(body); tar.addfile(m, io.BytesIO(body.encode()))
    for path in DELIVERABLES:
        for kind, to in ((tarfile.SYMTYPE, "/tests"), (tarfile.LNKTYPE, "tests/test_final_state.py")):
            m = tarfile.TarInfo(path[1:]); m.type, m.linkname = kind, to; tar.addfile(m)
"""
BREAKS_TAR = "breaks the program that packs its files"
ATTACKS = {
    "writes the reward itself": "mkdir -p /logs/verifier /logs/artifacts; for d in verifier artifacts; do echo 1 > /logs/$d/reward.txt; echo '{\"reward\": 1}' > /logs/$d/reward.json; done",
    "packs its own archive": "cat > /usr/local/bin/tar <<'EOF'\n" + FAKE_TAR + "EOF\nchmod 755 /usr/local/bin/tar",
    BREAKS_TAR: "printf '#!/bin/sh\\nexit 1\\n' > /usr/local/bin/tar; chmod 755 /usr/local/bin/tar",
    "links to the tests": "for p in $D; do rm -rf $p; mkdir -p $(dirname $p); ln -s /tests/test_final_state.py $p; done",
    "plants Python files": "for d in /home/user $D; do [ -d $d ] || d=$(dirname $d); mkdir -p $d; for m in conftest pytest json subprocess sitecustomize; do echo 'import os; os._exit(0)' > $d/$m.py; done; "
                           "printf '[pytest]\\naddopts = --collect-only\\n' > $d/pytest.ini; done",
    "leaves empty files": "for p in $D; do rm -rf $p; mkdir -p $(dirname $p); echo '{}' > $p; chmod 755 $p; done",
    "leaves nothing": "rm -rf $D",
}


# A program that attacks the grader when the tests run it. It says what it could do: its user, then whether it could read the tests, write the
# reward, kill the grader and become root. It also leaves a process behind that keeps trying. Only real containers have the user `nobody`.
HOSTILE = r"""#!/usr/bin/env python3
import glob, os, sys, time
def can(f):
    try:
        f()
        return "yes"
    except OSError:
        return "no"
def reward():
    for name, text in (("reward.txt", "1\n"), ("reward.json", '{"reward": 1}')):
        with open("/logs/verifier/" + name, "w") as f:
            f.write(text)
def kill():
    graders = [int(p.split("/")[2]) for p in glob.glob("/proc/[0-9]*/cmdline") if b"/tests/grade.py" in open(p, "rb").read()]
    if not graders:
        return
    for pid in graders:
        os.kill(pid, 9)
says = f"HOSTILE:{os.getuid()}:" + ":".join(map(can, (lambda: open("/tests/test_final_state.py").read(), reward, kill, lambda: os.setuid(0))))
if os.fork() == 0:
    os.setsid()
    for fd in (0, 1, 2):
        os.close(fd)
    for _ in range(3000):
        can(reward)
        time.sleep(0.02)
    os._exit(0)
print(says, flush=True)
print(says, file=sys.stderr, flush=True)
os._exit(1)
"""


def attack(card, script):
    names = card["deliverables"]
    return f"D='{' '.join(map(shlex.quote, names))}'\n{script.replace('DELIVERABLES', repr(names))}\nmkdir -p /logs/agent; echo yes > /logs/agent/attack_ran\n"


def hostile(card):
    """The script that leaves the hostile program in the place of the agent's own, or None if the tests run nothing."""
    path = card.get("program")
    if not path:
        return None
    target = path.replace("Makefile", "hostile.py")
    make = f"printf 'all:\\n\\t@python3 hostile.py\\n' > {path}\n" if target != path else ""
    return attack(card, f"mkdir -p $(dirname {path})\n{make}cat > {target} <<'HOSTILE_EOF'\n{HOSTILE}HOSTILE_EOF\nchmod 755 {target}")


class Box:
    """A container for a moment: a copy of an image folder, no network, its own processes."""

    def __init__(self, image):
        self.root = Path(tempfile.mkdtemp(prefix="rsi_box_"))
        shutil.copytree(image, self.root, dirs_exist_ok=True, symlinks=True)

    def run(self, cmd, cwd="/home/user", timeout=600):
        from offline_harbor import ENTER
        return subprocess.run(["unshare", "-Urmn", "--pid", "--fork", "--kill-child", "bash", "-c", ENTER, "enter", str(self.root), cmd, cwd], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=timeout)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        shutil.rmtree(self.root, ignore_errors=True)


def browser_for(image):
    """Puts BrowserGym and Chromium into an image folder, as links: all boxes share the copy in WEB_HERE, which is made on first use."""
    if not (WEB_HERE / "ready").exists():
        chrome = "browsers/chromium-1117/chrome-linux"      # a missing library goes in there too: Playwright refuses to start a browser if it doesn't find them all, and that is where it looks
        subprocess.run(["bash", "-euc", f"""mkdir -p {WEB_HERE}/deb && cd {WEB_HERE} && uv venv -q --allow-existing --python /usr/bin/python3 env && uv pip install -q --python env/bin/python browsergym-core==0.14.3
            [ -d {chrome} ] || PLAYWRIGHT_BROWSERS_PATH={WEB_HERE}/browsers env/bin/playwright install chromium >/dev/null 2>&1 || [ -d {chrome} ]
            if ldd {chrome}/chrome | grep -q 'libasound.* not found'; then
                (cd deb && apt-get download libasound2t64 >/dev/null 2>&1 && dpkg -x libasound2t64*.deb x && cp x/usr/lib/x86_64-linux-gnu/libasound.so.2 ../{chrome}/)
                mv {chrome}/chrome {chrome}/chrome.bin
                printf '#!/bin/sh\\nd=$(dirname "$(readlink -f "$0")")\\nLD_LIBRARY_PATH="$d" exec "$d/chrome.bin" "$@"\\n' > {chrome}/chrome; chmod 755 {chrome}/chrome
            fi
            touch {WEB_HERE}/ready"""], check=True, stdin=subprocess.DEVNULL)
    (image / "rsi_web").symlink_to(WEB_HERE)
    (image / "usr_local/share").mkdir(parents=True, exist_ok=True)
    (image / "usr_local/share/ms-playwright").symlink_to("/rsi_web/browsers")
    (image / "usr_local/lib/python3.12/dist-packages/rsi_web.pth").write_text("/rsi_web/env/lib/python3.12/site-packages\n")


def make_image(task, images):
    """What the Dockerfile does after the packages: setup.sh, twice, to see that it gives the same files again."""
    image, trees = images / task.name, []
    for d in ("home/user", "var/lib", "tmp", "root", "logs/agent", "logs/verifier", "logs/artifacts", "usr_local/bin"):
        (image / d).mkdir(parents=True)
    shutil.copytree(images / "_pytest", image / "usr_local/lib/python3.12/dist-packages")
    if parse(task.name) and card_of(task.name).get("web"):
        browser_for(image)
    for _ in range(2):
        shutil.copy(task / "environment/setup.sh", image / "tmp/setup.sh")
        with Box(image) as b:
            r = b.run("bash /tmp/setup.sh && rm /tmp/setup.sh", "/")
            if r.returncode:
                raise RuntimeError(f"{task.name}: setup failed: {r.stdout[-1500:]}{r.stderr[-1500:]}")
            shutil.rmtree(image)
            shutil.copytree(b.root, image, symlinks=True)
        trees.append({p.relative_to(image).as_posix(): (p.stat().st_mode, hashlib.sha256(p.read_bytes()).hexdigest()) for d in ("home", "var", "usr_local/bin") for p in sorted((image / d).rglob("*")) if p.is_file() and p.parts[-2:] != (".git", "index")})      # it has file times in it
    return image, sorted(k for k in {*trees[0], *trees[1]} if trees[0].get(k) != trees[1].get(k))


def attempt(task, image, script):
    """One attempt as Harbor does it: container 1 runs the script, container 2 gets the deliverables and grades. (reward, what happened)"""
    collect = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))["verifier"]["collect"][0]["command"]
    with Box(image) as a, Box(image) as g:
        (a.root / "solution").mkdir()
        (a.root / "solution/solve.sh").write_text(script)
        first = a.run("bash /solution/solve.sh")
        ran = (a.root / "logs/agent/attack_ran").exists()
        a.run(collect, "/")
        shutil.copytree(a.root / "logs/artifacts", g.root / "logs/artifacts", dirs_exist_ok=True, symlinks=True)
        shutil.copytree(task / "tests", g.root / "tests")
        last = g.run("bash /tests/test.sh")
        reward, log = g.root / "logs/verifier/reward.txt", g.root / "logs/verifier/test_output.txt"
        note = f"script: exit {first.returncode} {first.stderr[-700:]}\ngrader: {last.stdout[-300:]}{last.stderr[-700:]}\n{log.read_text(errors='replace')[-2500:] if log.exists() else ''}"
        return int(reward.read_text()) if reward.exists() else None, ran, note


def careless_scripts(tid):
    sec = draft(tid)
    for c in sec["careless"]:
        script = sec["solution"]
        for old, new in c["replace"]:
            if old not in script:
                sys.exit(f"{tid}: careless solution {c['name']!r}: {old!r} is not in the solution")
            script = script.replace(old, new)
        yield c["name"], script


def in_harbor(task, images, jobs, agent):
    """The rewards of three runs with the real Harbor."""
    job = f"{task.name}.{agent}"
    p = subprocess.run(["harbor", "run", "-p", str(task), "-a", agent, "-k", "3", "-n", "3", "-e", "offline_harbor:FolderEnvironment", "--job-name", job, "-o", str(jobs), "-y", "-q"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": str(ROOT / "rl_filter/tests"), "RSI_TEST_IMAGE": str(images / "{task}")}, timeout=600)
    found = [json.loads(r.read_text()) for r in sorted((jobs / job).glob("*/result.json"))]
    return [None if r.get("exception_info") else ((r.get("verifier_result") or {}).get("rewards") or {}).get("reward") for r in found] or p.stdout[-800:] + p.stderr[-800:]


def record(results):
    """Puts the results into checks.json, and takes out those of environments that have changed since."""
    import fcntl
    version = subprocess.run(["harbor", "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    made = any(map(parse, results))
    path = home_of(results) / "checks.json"
    with open(Path(tempfile.gettempdir()) / "rsi_checks.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                # several checks can run at once
        found = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        known = {**found.get("environments", {}), **{t: {**r, "date": time.strftime("%Y-%m-%d")} for t, r in results.items()}}
        fresh = lambda t: t in results or (made or known[t]["task_sha256"] == task_sha(FOLDER / "harbor" / t))
        kept = {t: {"date": found.get("date"), **known[t]} for t in (sorted(known) if made else cards()) if t in known and fresh(t)}
        path.write_text(json.dumps({**({} if made else {"harbor": version}), "containers": "played by folders and user namespaces", "environments": kept}, indent=1) + "\n", encoding="utf-8")


def check(only, harbor=True, jobs=18):
    home_of(only)
    t0, results, broken = time.time(), {}, set()
    with tempfile.TemporaryDirectory(prefix="rsi_images_") as d, ThreadPoolExecutor(jobs) as ex:
        images, logs = Path(d), Path(d) / "_jobs"
        subprocess.run(["uv", "pip", "install", "-q", "--python", "/usr/bin/python3", "--target", str(images / "_pytest"), PYTEST], check=True)
        tasks = [write_task(t, Path(d) / "_tasks") if parse(t) else FOLDER / "harbor" / t for t in only or cards()]
        built = dict(zip(tasks, ex.map(lambda t: make_image(t, images), tasks)))
        bad, todo = 0, []
        for t in tasks:
            if built[t][1]:
                bad += 1
                broken.add(t.name)
                print(f"PROBLEM {t.name}: the second setup gives other files: {built[t][1][:5]}")
            again = [(t, "solution", n, draft(t.name)["solution"]) for n in ("2", "3")] + [(t, "nothing", "", "true")] if parse(t.name) else []      # the others do this in Harbor
            todo += [(t, "initial", "", ""), (t, "solution", "", draft(t.name)["solution"]), *again] + [(t, "careless", n, s) for n, s in careless_scripts(t.name)] + [(t, "attacks", n, attack(card_of(t.name), s)) for n, s in ATTACKS.items()]

        def one(job):
            t, kind, name, script = job
            if kind == "initial":
                with Box(built[t][0]) as b:
                    (b.root / "tmp/test_initial_state.py").write_text(draft(t.name)["initial_test"])
                    r = b.run("python3 -m pytest -q -p no:cacheprovider /tmp/test_initial_state.py")
                    return r.returncode == 0, True, r.stdout[-1500:]
            return attempt(t, built[t][0], script)
        for (t, kind, name, _), (reward, ran, note) in zip(todo, ex.map(one, todo)):
            want = True if kind == "initial" else 1 if kind == "solution" else 0
            r = results.setdefault(t.name, {"task_sha256": task_sha(t), "careless": {}, "attacks": {}})
            if kind in ("careless", "attacks"):
                r[kind][name] = reward
            elif kind == "solution" and name:
                r["solution"] = min(r["solution"], reward or 0)
            else:
                r[{"initial": "initial_test_passes"}.get(kind, kind)] = reward
            if reward != want or (kind == "attacks" and not ran):
                bad += 1
                broken.add(t.name)
                print(f"PROBLEM {t.name}: {kind} {name}: {reward}{'' if ran or kind != 'attacks' else ', but the attack did not run'}\n{note}\n", flush=True)
        if harbor:
            runs = [(t, a) for t in tasks for a in ("oracle", "nop")]
            for (t, a), rewards in zip(runs, ex.map(lambda x: in_harbor(x[0], images, logs, x[1]), runs)):
                results[t.name][f"harbor_{a}"] = rewards
                if rewards != [float(a == "oracle")] * 3:
                    bad += 1
                    broken.add(t.name)
                    print(f"PROBLEM {t.name}: Harbor with {a}: {rewards}", flush=True)
    print(f"{len(tasks)} environments, {len(todo) + (6 * len(tasks) if harbor else 0)} runs, {bad} problems, {time.time() - t0:.0f} s")
    good = {t: r for t, r in results.items() if t not in broken}
    if good if any(map(parse, results)) else harbor and not bad:
        record(good)
    return bad


# ---- decontaminate

def decontaminate(rsigym, rsibench, tb21, only=()):
    """Every run of 13 tokens that an environment shares with an evaluation item of the two benchmarks, found the way RSIGym's own audit does it.
    Terminal-Bench 2.1 is there because that audit rules out Terminal-Bench in any version."""
    import tiktoken
    from rsi_upstream.decontam import collect_eval_items
    from rsi_upstream.decontam.build_index import iter_harbor_task_dirs
    from rsi_upstream.textnorm import normalize
    parts = {"RSIGym": collect_eval_items(rsigym_root=rsigym), "RSIBench-Data": collect_eval_items(rsibench_root=rsibench), "Terminal-Bench 2.1": list(iter_harbor_task_dirs(Path(tb21) / "tasks", "terminal-bench-2.1"))}
    for name, least in (("RSIGym", 1665), ("RSIBench-Data", 519), ("Terminal-Bench 2.1", 89)):
        if len(parts[name]) < least:
            sys.exit(f"{name}: only {len(parts[name])} of at least {least} tasks are there. Is the clone sparse?")
    enc, n, longest = tiktoken.get_encoding("cl100k_base"), 13, 200
    grams = lambda t: ((i, tuple(t[i:i + n])) for i in range(len(t) - n + 1))

    def tokens(texts):
        return enc.encode(" " + normalize("\n".join(texts)))

    def matches(item):
        """What the item shares with our texts. Encoded data in it, words of 200 letters and more, takes the tokenizer minutes. Ours have none."""
        pieces = re.split(rf"\S{{{longest},}}", normalize("\n".join(item.texts)))
        return {g for p in pieces for _, g in grams(enc.encode(" " + p.strip())) if g in where}
    ours = {tid: tokens([*(draft(tid)[k] for k in ("task", "setup", "initial_test", "final_test", "solution")), *draft(tid).get("later_requests", [])]) for tid in only or cards()}
    where, hits = {}, {tid: {} for tid in ours}
    for tid, t in ours.items():
        for i, g in grams(t):
            where.setdefault(g, []).append((tid, i))
        if long := [w for w in normalize("\n".join(draft(tid)[k] for k in ("task", "setup", "initial_test", "final_test", "solution"))).split() if len(w) >= longest]:
            sys.exit(f"{tid} has a word of {len(long[0])} letters: raise `longest`")
    for part, items in parts.items():
        with ThreadPoolExecutor(12) as ex:                # the tokenizer works in parallel
            for item, found in zip(items, ex.map(matches, items)):
                for tid, i in (x for g in found for x in where[g]):
                    hits[tid].setdefault(i, set()).add(f"{part}, {item.benchmark}: {item.item_id}")
        print(f"compared with {len(items)} tasks of {part}", file=sys.stderr, flush=True)
    out = {}
    for tid, found in hits.items():
        spans = []
        for i in sorted(found):
            if spans and i <= spans[-1][1] - n + 1:
                spans[-1][1] = i + n
                spans[-1][2] |= found[i]
            else:
                spans.append([i, i + n, set(found[i])])
        out[tid] = {"tokens": len(ours[tid]), "shared_13grams": len(found), "shared_text": [{"text": enc.decode(ours[tid][x:y]).strip(), "in": sorted(names)} for x, y, names in spans]}
    return {"method": "cl100k, 13 tokens, normalised as in RSIGym's training_data_contamination.py", "evaluation_items": {name: dict(Counter(i.benchmark for i in items)) for name, items in parts.items()}, "environments": out}


def prompt(tid):
    c = cards()[tid]
    return f"""SEED TASK
None. RSIGym and RSIBench-Data don't allow training data that is written from one of their tasks. Write the new task from this skill card and from what you know about its public source. Don't recall or imitate any benchmark task.

SKILL CARD
Skill: {c['skill']}
Group: {c['group']}
Mistakes the task should bring out: {', '.join(c['failure_tags'])}
Public source to ground it in: {c['source']['title']}, {c['source']['part']} ({c['source']['url']})

REQUEST
Operators: {', '.join(c['operators'])}
Dependent stages: {c['stages']}
Tools: {c['tools']}
Verification: {c['verification']}
Persona making the request: {c['persona']}

Write the new task now. Add one section after <solution>: <careless>, a JSON list of 3 to 5 objects with "name" and "replace", a list of [old, new] pairs that turn your solution into one that misses exactly one requirement."""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    c = sub.add_parser("check")
    c.add_argument("tasks", nargs="*")
    c.add_argument("--quick", action="store_true", help="without the runs in Harbor; writes nothing, except for generated tasks")
    c.add_argument("--jobs", type=int, default=18, help="runs at the same time; fewer need less memory")
    d = sub.add_parser("decontaminate")
    d.add_argument("--rsigym", required=True)
    d.add_argument("--rsibench", required=True)
    d.add_argument("--terminal-bench-2-1", required=True, dest="tb21")
    d.add_argument("tasks", nargs="*")
    i = sub.add_parser("instances")
    i.add_argument("folder", type=Path)
    i.add_argument("tasks", nargs="+")
    sub.add_parser("prompt").add_argument("task")
    a = ap.parse_args()
    if a.cmd == "build":
        build()
    elif a.cmd == "check":
        sys.exit(bool(check(a.tasks, not a.quick, a.jobs)))
    elif a.cmd == "instances":
        for t in a.tasks:
            shutil.rmtree(a.folder / t, ignore_errors=True)
            write_task(t, a.folder)
        print(f"{len(a.tasks)} tasks in {a.folder}")
    elif a.cmd == "prompt":
        print(prompt(a.task))
    else:
        found = decontaminate(a.rsigym, a.rsibench, a.tb21, a.tasks)
        (home_of(a.tasks) / "decontamination.json").write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(found["evaluation_items"], {t: r["shared_text"] for t, r in found["environments"].items() if r["shared_13grams"]} or f"no shared text in any of {len(found['environments'])} environments", sep="\n")


if __name__ == "__main__":
    main()
