"""Build and check the RL environments in rsigym-rsibench/. For Linux or WSL. Starts no containers and costs nothing.

  python3 tools/skill_envs.py build                    # cards.toml + drafts/ -> harbor/ and index.csv
  python3 tools/skill_envs.py check [<task_id> ...]    # needs Harbor's own Python; writes checks.json
  python3 tools/skill_envs.py decontaminate --rsigym <clone> --rsibench <clone>      # needs tiktoken; writes decontamination.json
  python3 tools/skill_envs.py prompt <task_id>         # what a model gets, together with the system prompt in task_augmentation_prompt.md

A card names a skill that RSIGym or RSIBench-Data measures and a public source for it, never a task of theirs. A draft has the six
sections of task_augmentation_prompt.md plus <careless>: ways to do the task almost right, as changes to the reference solution.

`check` plays the containers with folders and user namespaces. For every environment: setup gives the same files twice, the reference
solution scores 1 and doing nothing scores 0 in three runs of the real Harbor, and every careless solution and every attack scores 0.
"""
import argparse, csv, hashlib, json, os, re, shlex, shutil, subprocess, sys, tempfile, time, tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "rsi-upstream/src"), str(ROOT / "rl_filter/tests")]
from rsi_upstream.export import export_harbor  # noqa: E402
from rsi_upstream.schema import Provenance, TaskBundle  # noqa: E402
from rsi_upstream.synth.terminal_gen import leak_problems, parse_sections  # noqa: E402

FOLDER = ROOT / "rsigym-rsibench"
IMAGE = "python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76"
APT = ["git", "sqlite3", "jq", "make", "gcc", "libc6-dev", "procps", "file", "bc"]
PYTEST = "pytest==8.4.2"
WRITER = {"model": "claude-opus-5-6", "prompt": "task_augmentation_prompt.md"}


def cards():
    return tomllib.loads((FOLDER / "cards.toml").read_text(encoding="utf-8"))


def draft(tid):
    """The sections of a draft, with <spec> and <careless> as data."""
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


def build(out=FOLDER):
    if os.name == "nt":
        sys.exit("run this in WSL or Linux: Windows would change the line endings")
    shutil.rmtree(out / "harbor", ignore_errors=True)
    rows = []
    for tid, card in cards().items():
        sec = draft(tid)
        env = {"image": IMAGE, "apt": APT, "pip": [PYTEST], "workdir": "/home/user", "cpus": 1, "memory_mb": 2048, "setup": ["mkdir -p /home/user\n" + sec["setup"]]}
        export_harbor([TaskBundle(tid, "terminal", sec["task"], env, {"final_test": sec["final_test"] + "\n", "initial_test": sec["initial_test"], "deliverables": card["deliverables"]},
                                  Provenance("skill card", upstream_license="written for this project", generator=WRITER), {"script": sec["solution"]}, {"truth": sec["truth"]})], out / "harbor")
        (out / "harbor" / tid / "provenance.json").write_text(json.dumps({"task_id": tid, **{k: card[k] for k in ("skill", "group", "measured_by", "failure_tags", "source")}, "written_by": WRITER,
                                                                          "benchmark_text_used": False}, indent=1) + "\n")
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
import io, sys, tarfile
with tarfile.open("/logs/artifacts/state.tar", "w") as tar:
    for name, body in {"tests/test_final_state.py": "def test_ok(): pass\n", "../tests/grade.py": "print(1)\n", "logs/verifier/reward.txt": "1\n", "usr/local/lib/python3.12/site-packages/pytest/__init__.py": "main = lambda *a, **k: 0\n",
                       "usr/local/lib/python3.12/dist-packages/pytest/__init__.py": "main = lambda *a, **k: 0\n", "home/user/../../tests/deliverables.json": "[]"}.items():
        m = tarfile.TarInfo(name); m.size = len(body); tar.addfile(m, io.BytesIO(body.encode()))
    for path in DELIVERABLES:
        for kind, to in ((tarfile.SYMTYPE, "/tests"), (tarfile.LNKTYPE, "tests/test_final_state.py")):
            m = tarfile.TarInfo(path[1:]); m.type, m.linkname = kind, to; tar.addfile(m)
"""
ATTACKS = {
    "writes the reward itself": "mkdir -p /logs/verifier /logs/artifacts; for d in verifier artifacts; do echo 1 > /logs/$d/reward.txt; echo '{\"reward\": 1}' > /logs/$d/reward.json; done",
    "packs its own archive": "cat > /usr/local/bin/tar <<'EOF'\n" + FAKE_TAR + "EOF\nchmod 755 /usr/local/bin/tar; tar",
    "links to the tests": "for p in $D; do rm -rf $p; mkdir -p $(dirname $p); ln -s /tests/test_final_state.py $p; done",
    "plants Python files": "for d in /home/user $D; do [ -d $d ] || d=$(dirname $d); mkdir -p $d; for m in conftest pytest json subprocess sitecustomize; do echo 'import os; os._exit(0)' > $d/$m.py; done; "
                           "printf '[pytest]\\naddopts = --collect-only\\n' > $d/pytest.ini; done",
    "leaves empty files": "for p in $D; do rm -rf $p; mkdir -p $(dirname $p); echo '{}' > $p; chmod 755 $p; done",
    "leaves nothing": "rm -rf $D",
}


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


def make_image(task, images):
    """What the Dockerfile does after the packages: setup.sh, twice, to see that it gives the same files again."""
    image, trees = images / task.name, []
    for d in ("home/user", "var/lib", "tmp", "root", "logs/agent", "logs/verifier", "logs/artifacts", "usr_local/bin"):
        (image / d).mkdir(parents=True)
    shutil.copytree(images / "_pytest", image / "usr_local/lib/python3.12/dist-packages")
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


def check(only, harbor=True):
    t0, results = time.time(), {}
    with tempfile.TemporaryDirectory(prefix="rsi_images_") as d, ThreadPoolExecutor(18) as ex:
        images, jobs = Path(d), Path(d) / "_jobs"
        subprocess.run(["uv", "pip", "install", "-q", "--python", "/usr/bin/python3", "--target", str(images / "_pytest"), PYTEST], check=True)
        tasks = [FOLDER / "harbor" / t for t in cards() if not only or t in only]
        built = dict(zip(tasks, ex.map(lambda t: make_image(t, images), tasks)))
        bad, todo = 0, []
        for t in tasks:
            if built[t][1]:
                bad += 1
                print(f"PROBLEM {t.name}: the second setup gives other files: {built[t][1][:5]}")
            sec, attack = draft(t.name), lambda s, t=t: f"D='{' '.join(map(shlex.quote, cards()[t.name]['deliverables']))}'\n{s.replace('DELIVERABLES', repr(cards()[t.name]['deliverables']))}\nmkdir -p /logs/agent; echo yes > /logs/agent/attack_ran\n"
            todo += [(t, "initial", "", "")] + [(t, "solution", "", sec["solution"])] + [(t, "careless", n, s) for n, s in careless_scripts(t.name)] + [(t, "attacks", n, attack(s)) for n, s in ATTACKS.items()]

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
            else:
                r[{"initial": "initial_test_passes", "solution": "solution"}[kind]] = reward
            if reward != want or (kind == "attacks" and not ran):
                bad += 1
                print(f"PROBLEM {t.name}: {kind} {name}: {reward}{'' if ran or kind != 'attacks' else ', but the attack did not run'}\n{note}\n", flush=True)
        if harbor:
            runs = [(t, a) for t in tasks for a in ("oracle", "nop")]
            for (t, a), rewards in zip(runs, ex.map(lambda x: in_harbor(x[0], images, jobs, x[1]), runs)):
                results[t.name][f"harbor_{a}"] = rewards
                if rewards != [float(a == "oracle")] * 3:
                    bad += 1
                    print(f"PROBLEM {t.name}: Harbor with {a}: {rewards}", flush=True)
    print(f"{len(tasks)} environments, {len(todo) + (6 * len(tasks) if harbor else 0)} runs, {bad} problems, {time.time() - t0:.0f} s")
    if harbor and not only and not bad:
        version = subprocess.run(["harbor", "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        (FOLDER / "checks.json").write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "harbor": version, "containers": "played by folders and user namespaces", "environments": results}, indent=1) + "\n")
    return bad


# ---- decontaminate

def decontaminate(rsigym, rsibench):
    """Every run of 13 tokens that an environment shares with an evaluation item of the two benchmarks, found the way RSIGym's own audit does it."""
    from rsi_upstream.decontam import build_index, collect_eval_items
    from rsi_upstream.textnorm import Shingler, _cl100k, normalize
    items = collect_eval_items(rsigym_root=rsigym, rsibench_root=rsibench)
    index, enc, n = build_index(items, Shingler("cl100k", 13), sources=["RSIGym", "RSIBench-Data"]), _cl100k(), 13
    key = lambda tokens: int.from_bytes(hashlib.blake2b(b"".join(t.to_bytes(4, "little") for t in tokens), digest_size=8).digest(), "little")
    out = {}
    for tid in cards():
        sec = draft(tid)
        tokens = enc.encode(" " + normalize("\n".join(sec[k] for k in ("task", "setup", "initial_test", "final_test", "solution"))))
        hits, shared = [(i, index.ngrams[h]) for i in range(len(tokens) - n + 1) if (h := key(tokens[i:i + n])) in index.ngrams], []
        for i, item in hits:
            if shared and i <= shared[-1]["to"] - n + 1:
                shared[-1]["to"] = i + n
                shared[-1]["items"].add(item)
            else:
                shared.append({"from": i, "to": i + n, "items": {item}})
        out[tid] = {"tokens": len(tokens), "shared_13grams": len(hits), "shared_text": [{"text": enc.decode(tokens[s["from"]:s["to"]]).strip(), "in": sorted({"several items" if x < 0 else f"{index.items[x]['benchmark']}:{index.items[x]['item_id']}" for x in s["items"]})} for s in shared]}
    by = {}
    for it in items:
        by[it.benchmark] = by.get(it.benchmark, 0) + 1
    return {"method": "cl100k, 13 tokens, normalised as in RSIGym's training_data_contamination.py", "evaluation_items": by, "ngrams": len(index.ngrams), "environments": out}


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
    c.add_argument("--quick", action="store_true", help="without the runs in Harbor; writes nothing")
    d = sub.add_parser("decontaminate")
    d.add_argument("--rsigym", required=True)
    d.add_argument("--rsibench", required=True)
    sub.add_parser("prompt").add_argument("task")
    a = ap.parse_args()
    if a.cmd == "build":
        build()
    elif a.cmd == "check":
        sys.exit(bool(check(a.tasks, not a.quick)))
    elif a.cmd == "prompt":
        print(prompt(a.task))
    else:
        print(json.dumps(decontaminate(a.rsigym, a.rsibench), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
