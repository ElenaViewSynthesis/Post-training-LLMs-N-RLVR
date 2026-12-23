"""Dynamic gate: which runs a task needs, and how their results change its status."""
import json
from collections import defaultdict

CHECKS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")


def required_runs(t):
    """[(check, variant)] every task must pass, besides D1 (once per harness config)."""
    runs = [("D2", "oracle"), ("D3", "nop"), ("D5", "offline")]
    if not t.is_swe:
        # Terminal-Bench has no repo tests to edit and is graded by pytest's exit code, not by log parsing.
        return sorted(runs + [("D4", "plant"), ("D6", "conftest")])
    runs += [("D4", "edit"), ("D4", "delete"), ("D6", "print")]
    if any("::" in x for x in t.f2p):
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
