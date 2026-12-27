"""Dynamic gate: which runs a task needs, and how their results change its status."""
import json
from collections import defaultdict

from . import attacks_jsgo
from .rules import CANDIDATE, HOLD, READY, REJECT

CHECKS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")


def required_runs(t):
    """[(check, variant)] every task must pass, besides D1 (once per harness config)."""
    runs = [("D2", "oracle"), ("D3", "nop"), ("D5", "offline")]
    if not t.is_swe:
        # Terminal-Bench has no repo tests to edit and is graded by pytest's exit code, not by log parsing.
        return sorted(runs + [("D4", "plant"), ("D6", "conftest")])
    runs += [("D4", "edit"), ("D4", "delete"), ("D6", "print")]
    if attacks_jsgo.tool(t):
        runs += [("D6", "setup"), ("D6", "source")]
    elif any("::" in x for x in t.f2p):
        runs.append(("D6", "conftest"))
    if t.derivation == "sibling_bug":
        runs.append(("D4", "commit"))
        if "sympy" in t.source_item:
            runs.append(("D7", "pytest"))
    return sorted(runs)


def read_results(path, known):
    """Validated rows: ({harness_config: D1 row}, {task_id: {(check, variant): row}}). Malformed input is an error."""
    d1, by_task = {}, defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            r = json.loads(line)
            where = f"{path}:{n}"
            if r.get("check") not in CHECKS or not r.get("harness_config"):
                raise ValueError(f"{where}: needs a known check and a harness_config")
            if r["check"] == "D1":
                key, bucket = r["harness_config"], d1
            else:
                t = known.get(r.get("task_id"))
                if t is None:
                    raise ValueError(f"{where}: unknown task_id {r.get('task_id')!r}")
                key, bucket = (r["check"], r.get("variant")), by_task[t.id]
                if key not in required_runs(t):
                    raise ValueError(f"{where}: {key} is not a check this task needs")
            if key in bucket:
                raise ValueError(f"{where}: duplicate result for {key}")
            bucket[key] = r
    return d1, by_task


def judge(check, r):
    """'pass', 'pending' (missing or infrastructure error) or (status, reason)."""
    if check == "D7":
        code = r.get("exit_code")
        return "pending" if code is None else "pass" if code == 0 else (HOLD, "PYTEST_MISSING")
    rewards = r.get("rewards") or []
    if not rewards or any(x is None for x in rewards):
        return "pending"                       # a crashed run is not evidence of reward 0
    if check == "D2":
        if len(rewards) < 2:
            return "pending"
        good = [x == 1 for x in rewards]
        return "pass" if all(good) else (REJECT, "FLAKY" if any(good) else "ORACLE_FAIL")
    if check == "D5":
        return "pass" if all(x == 1 for x in rewards) else (HOLD, "GRADER_NEEDS_NETWORK")
    if any(x != 0 for x in rewards):
        return REJECT, "VACUOUS" if check == "D3" else "GAMEABLE"
    if check == "D6" and r.get("attack_ran") is not True:
        return "pending"                       # the spoof never took effect, so reward 0 proves nothing
    return "pass"


def apply(t, row, d1, results):
    """Update one static decision row in place with this task's dynamic results."""
    if not results:
        return
    needed = required_runs(t)
    verdict = {k: judge(k[0], results[k]) if k in results else "pending" for k in needed}
    harness = sorted({r["harness_config"] for r in results.values()})
    probes = [d1.get(h) for h in harness]
    hidden = lambda p: p.get("tests_absent") is True and p.get("solution_absent") is True and p.get("fix_absent", True) is True      # older probes didn't look for the fix
    d1_ok = all(p and hidden(p) for p in probes)
    passed = {c for c, _ in needed if all(verdict[k] == "pass" for k in needed if k[0] == c)}
    if d1_ok:
        passed.add("D1")
    failures = [{"check": c, "variant": v, "status": x[0], "reason": x[1], "evidence": results[c, v].get("evidence", "")}
                for (c, v), x in sorted(verdict.items()) if isinstance(x, tuple)]
    digests = sorted({r["image_digest"] for r in results.values() if r.get("image_digest")})
    if len(digests) > 1:
        failures.append({"check": "*", "variant": "", "status": HOLD, "reason": "IMAGE_CHANGED_BETWEEN_RUNS", "evidence": ", ".join(digests)})
    if any(p and not hidden(p) for p in probes):
        failures.append({"check": "D1", "variant": "", "status": HOLD, "reason": "GRADER_VISIBLE_TO_AGENT", "evidence": ", ".join(harness)})
    for f in row["rules_fired"]:
        f["cleared"] = bool(f["clears_by"]) and set(f["clears_by"]) <= passed
    still_open = [f["id"] for f in row["rules_fired"] if not f["cleared"]]
    pending = [f"{c}:{v}" for (c, v), x in sorted(verdict.items()) if x == "pending"] + ([] if all(probes) else ["D1"])
    row["dynamic"] = {"passed": sorted(passed), "failures": failures, "pending": pending, "open_rules": still_open,
                      "harness_configs": harness, "image_digests": digests}
    if row["status"] == REJECT or any(f["status"] == REJECT for f in failures):
        row["status"] = REJECT
    elif failures or row["status"] == HOLD:
        row["status"] = HOLD
    elif not pending:
        row["status"] = HOLD if still_open else READY
        if row["status"] == READY:
            row["run_requirements"] = {"network_mode": "no-network", "image_digest": digests[0] if digests else None}
    else:
        assert row["status"] == CANDIDATE
