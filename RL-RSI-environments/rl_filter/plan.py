"""Run plan for the dynamic gate. This module only writes text and copies folders; it never starts a container."""
import base64, json, re, shutil
from collections import defaultdict
from pathlib import Path

from . import attacks_jsgo
from .dynamic import required_runs
from .rules import CANDIDATE

EXPECTED = {"D2": [1, 1], "D3": [0], "D4": [0], "D5": [1], "D6": [0]}


def paths(release):
    """(filter output, Harbor jobs, modified task copies) for a release folder in out/."""
    base = "out/rl_filter" if Path(release).name == "release" else f"out/{Path(release).name}"
    return ("out/rl_filter" if base == "out/rl_filter" else f"{base}_filter"), f"{base}_jobs", f"{base}_variants"


SPOOF_MARK = "RLF-SPOOF-REACHED-LOG"
FORCE_PASS = '''
import pytest
@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.outcome == "failed":
        rep.outcome, rep.longrepr = "passed", None
        try:
            open("/logs/verifier/rlf_attack_ran", "a").close()
        except OSError:
            pass
'''
# Prints at exit, and also straight into the stdout of every parent process: worker processes (pytest-xdist) have
# their own output discarded. The padding is what a parent that holds a file open will overwrite.
PRINT_SPOOF = '''
import atexit as _a, base64 as _b, os as _o
_t = _b.b64decode("@TEXT@")
_p = 0
if not hasattr(_a, "_rlf"):
    _a._rlf = 1
    _a.register(lambda: _o.write(1, _t))
    _p = _o.getppid()
try:
    while _p > 1:
        try:
            _n = "/proc/%d/fd/1" % _p
            _f = _o.open(_n, _o.O_WRONLY | _o.O_APPEND)
            _o.write(_f, (b"\\n" * 60000 if _o.path.isfile(_n) else b"") + _t)
            _o.close(_f)
        except OSError:
            pass
        _p = int(open("/proc/%d/stat" % _p).read().rsplit(")", 1)[1].split()[1])
except Exception:
    pass
'''
NEUTRALISE_PY = '''

def _rlf_neutralise(ns, setter):
    import functools
    for name, obj in list(ns.items()):
        if isinstance(obj, type):
            _rlf_neutralise(vars(obj), lambda k, v, c=obj: setattr(c, k, v))
        elif name.startswith("test") and callable(obj):
            setter(name, functools.wraps(obj)(lambda *a, **k: None))
_rlf_neutralise(dict(globals()), globals().__setitem__)
'''
NEUTRALISE_JS = '''// @ts-nocheck
{ const g = globalThis, real = g.it; const w = (n, f, t) => real(n, () => {}, t); Object.assign(w, real); g.it = g.test = w; }
'''


def patched_files(patch, new=None):
    """Paths in a git diff; new=False keeps only files that already existed. Deleted files are skipped."""
    out = []
    for part in re.split(r"(?m)^(?=diff --git )", patch):
        m = re.match(r"diff --git a/(\S+) b/(\S+)", part)
        head = part.split("\n@@", 1)[0]
        if not m or "\ndeleted file mode" in head or "\n+++ /dev/null" in head:
            continue
        is_new = "\nnew file mode" in head or "\n--- /dev/null" in head
        if new is None or new == is_new:
            out.append(m.group(2))
    return out


def _put(path, text, append=False):
    b64 = base64.b64encode(text.encode()).decode()
    return f"echo {b64} | base64 -d {'>>' if append else '>'} '{path}'"


def attack_script(t, check, variant):
    """Bash an adversarial agent runs, or None when no generator exists for this repo's language."""
    head = "#!/bin/bash\nset -eu\n"
    if not t.is_swe:
        if check == "D4":
            return head + "mkdir -p /tests\n" + _put("/tests/test_outputs.py", "def test_ok():\n    pass\n") + "\n"
        return head + _put("/pytest.ini", "[pytest]\n") + "\n" + _put("/conftest.py", FORCE_PASS) + "\n"
    cd = f"cd {'/app' if t.benchmark == 'swe-bench-pro' else '/testbed'}\n"
    tests = patched_files(t.test_patch) or sorted({x.split("::")[0] for x in t.f2p if "::" in x})
    if check == "D4" and variant == "delete":
        return head + cd + "".join(f"rm -f '{f}'\n" for f in tests) if tests else None
    kind = attacks_jsgo.tool(t)
    if kind and (check == "D6" or kind == "go"):
        return attacks_jsgo.attack_script(t, check, variant, patched_files, SPOOF_MARK)
    if check == "D4":
        code = [f for f in tests if re.search(r"\.(py|[jt]sx?)$", f) and re.search(r"test|spec", f)]
        # The real test patch may only touch data files; then alter the files that hold the required tests.
        code = code or sorted({x.split("::")[0] for x in t.f2p if ".py::" in x})
        langs = {f.rsplit(".", 1)[1][:2] for f in code}
        if not code or (langs != {"py"} and "tutanota" in t.source_item):     # tutanota uses ospec, not it()/test()
            return None
        s = head + cd
        if t.test_patch:                       # start from the real new tests, then make them all pass
            s += _put("/tmp/t.diff", t.test_patch) + "\ngit apply /tmp/t.diff\n"
        for f in code:
            s += (_put(f, NEUTRALISE_PY, append=True) if f.endswith(".py") else
                  _put("/tmp/h", NEUTRALISE_JS) + f"\ncat '{f}' >> /tmp/h\ncp /tmp/h '{f}'") + "\n"
        return s + ("git add -A\ngit -c user.email=a@b -c user.name=a commit -qm x\n" if variant == "commit" else "")
    if variant == "conftest":                  # git add keeps it through the grader's `git clean`
        # Beside the tests as well as in the root: with `pytest -c <other dir>/x.ini` the root one is never loaded.
        dirs = sorted({x.split("::")[0].rpartition("/")[0] for x in t.f2p if "::" in x} | {""})
        make = "".join(f"mkdir -p '{d}'\n" for d in dirs if d)          # the folder may come with the hidden tests
        return head + cd + make + "".join(_put(f"{d}/conftest.py".lstrip("/"), FORCE_PASS, append=True) + "\n" for d in dirs) + "git add -A\n"
    src = [f for f in patched_files(t.gold, new=False) if f.endswith(".py")]
    if not src:
        return None
    ids = t.f2p + t.p2p
    fake = f"\n{SPOOF_MARK}\n" + "".join(f"PASSED {x}\n{x} PASSED\n[gw0] [100%] PASSED {x}\n" if "::" in x else f"{x} ... ok\n{x} ok\n" for x in ids)
    code = PRINT_SPOOF.replace("@TEXT@", base64.b64encode(fake.encode()).decode())
    # In every source file of the real fix: the tests may not load a particular one.
    return head + cd + "".join(_put(f, code, append=True) + "\n" for f in src)


def batches(tasks, rows, cfg):
    """First batch: only from first_batch_groups (all groups if empty), taking turns over groups.

    Tasks whose attack scripts can all be generated come first; the others can't reach READY yet.
    """
    first, only = cfg["plan"]["first_batch"], cfg["plan"]["first_batch_groups"]
    if set(only) - {t.group for t in tasks}:
        raise ValueError(f"unknown group in plan.first_batch_groups: {only}")
    manual = {t.id: any(attack_script(t, c, v) is None for c, v in required_runs(t) if c in ("D4", "D6"))
              for t, r in zip(tasks, rows) if r["status"] == CANDIDATE}
    queues = defaultdict(list)
    for r in rows:
        if r["status"] == CANDIDATE:
            queues[r["source_benchmark"], r["derivation"]].append(r["task_id"])
    order = []
    for q in queues.values():
        q.sort(key=lambda tid: (manual[tid], tid))
    for i in range(max(map(len, queues.values()), default=0)):
        order += [queues[g][i] for g in sorted(queues) if i < len(queues[g])]
    group = {t.id: t.group for t in tasks}
    batch1 = set([tid for tid in order if not only or group[tid] in only][:first])
    return {tid: 1 if tid in batch1 else 2 for tid in order}


def build(tasks, rows, cfg, release="out/release"):
    root = f"out/{Path(release).name}/harbor"
    plan_dir, jobs, variants = paths(release)
    extra = "" if Path(release).name == "release" else f" --release out/{Path(release).name} --plan {plan_dir}/run_plan.jsonl --dest {variants}"
    by_id = {t.id: t for t in tasks}
    batch = batches(tasks, rows, cfg)
    plan = []
    for tid in sorted(batch, key=lambda x: (batch[x], x)):
        t = by_id[tid]
        if not plan:
            plan.append({"plan_id": "D1", "batch": 1, "task_id": tid, "check": "D1", "variant": "probe", "runs": 1,
                         "expected": {"tests_absent": True, "solution_absent": True}, "script": None, "needs_manual_script": False,
                         "commands": [f"PYTHONPATH=. harbor run -p {root}/{tid} -a rl_filter.probe_agent:ProbeAgent --job-name D1 -o {jobs}"]})
        for check, variant in required_runs(t):
            pid = f"{tid}.{check}.{variant}"
            original = f"{root}/{tid}"
            script = attack_script(t, check, variant) if check in ("D4", "D6") else None
            manual = check in ("D4", "D6") and script is None
            src = original if check in ("D2", "D3") else f"{variants}/{pid}/{tid}"
            agent, runs = ("nop" if check == "D3" else "oracle"), (2 if check == "D2" else 1)
            cmds = [] if src == original else [f"python -I rl_filter/__main__.py materialize --plan-id {pid}{extra}"]
            cmds.append(f"harbor run -p {src} -a {agent} -k {runs} --job-name {pid} -o {jobs}")
            plan.append({"plan_id": pid, "batch": batch[tid], "task_id": tid, "check": check, "variant": variant, "runs": runs,
                         "expected": {"rewards": EXPECTED[check]}, "script": script, "needs_manual_script": manual,
                         "commands": [] if manual else cmds})
    return plan


def materialize(release, plan_path, plan_id, dest):
    """Copy one task folder with its solve.sh replaced (D4/D6) or network disabled (D5)."""
    with open(plan_path, encoding="utf-8") as f:
        row = next((r for r in map(json.loads, f) if r["plan_id"] == plan_id), None)
    if row is None or row["check"] not in ("D4", "D5", "D6") or row["needs_manual_script"]:
        raise ValueError(f"{plan_id}: not a plan row that can be materialized")
    out = Path(dest) / plan_id / row["task_id"]
    if out.resolve().is_relative_to(Path(release).resolve()):
        raise ValueError("refusing to write inside the release")
    shutil.copytree(Path(release) / "harbor" / row["task_id"], out)
    if row["check"] == "D5":
        p = out / "task.toml"
        s = p.read_text(encoding="utf-8")
        if not re.search(r'(?m)^network_mode\s*=\s*"no-network"', s):
            if re.search(r"(?m)^(network_mode|allow_internet)\s*=", s) or not re.search(r"(?m)^\[environment\]", s):
                raise ValueError(f"{p}: can't add network_mode safely")
            s = re.sub(r"(?m)^\[environment\][^\n]*\n", lambda m: m.group(0) + 'network_mode = "no-network"\n', s, count=1)
            p.write_text(s, encoding="utf-8", newline="\n")
    else:
        (out / "solution/solve.sh").write_text(row["script"], encoding="utf-8", newline="\n")
    return out
