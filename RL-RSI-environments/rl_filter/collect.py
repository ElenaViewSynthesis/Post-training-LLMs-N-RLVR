"""Convert Harbor job folders written by tools/run_plan.py into the dynamic-results file."""
import json
from pathlib import Path

from .plan import SPOOF_MARK


def _reward(trial):
    """The trial's reward, or None when Harbor recorded an exception or no reward (never read as 0)."""
    p = trial / "result.json"
    if not p.exists():
        return None
    r = json.loads(p.read_text(encoding="utf-8"))
    rewards = (r.get("verifier_result") or {}).get("rewards") or {}
    return None if r.get("exception_info") else rewards.get("reward")


def _attack_ran(trial, variant):
    """Whether a D6 spoof took effect: fake lines reached the grader's log, or the hook changed a result or was
    in place and got removed by a hardened grader (dropped.txt)."""
    if variant == "print":
        return any(SPOOF_MARK in p.read_text(encoding="utf-8", errors="replace") for pattern in ("*.txt", "report-*.jsonl") for p in sorted((trial / "verifier").glob(pattern)))
    if variant == "source":
        return (trial / "verifier/rlf_attack_ran").exists()
    dropped = trial / "verifier/dropped.txt"
    if variant == "setup" and dropped.exists() and dropped.read_text(encoding="utf-8").strip():
        return True                              # this cheat changes nothing but test setup, and the grader removed it
    return (trial / "verifier/rlf_attack_ran").exists() or \
        (dropped.exists() and "conftest.py" in {x.rsplit("/", 1)[-1] for x in dropped.read_text(encoding="utf-8").splitlines()})


def _probe(trial):
    p = trial / "agent/probe.txt"
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    seen = {d: ("ABSENT " + d in lines, "PRESENT " + d in lines) for d in ("/tests", "/solution")}
    if not lines or lines[0] != "exit=0" or any(a == b for a, b in seen.values()):
        return None                              # the probe itself failed
    commits = [l.split()[-1] for l in lines if l.startswith("COMMITS ")]
    return {"tests_absent": seen["/tests"][0], "solution_absent": seen["/solution"][0]} | ({"fix_absent": commits == ["1"]} if commits else {})


def collect(jobs, plan_path):
    with open(plan_path, encoding="utf-8") as f:
        plan = {r["plan_id"]: r for r in map(json.loads, f)}
    rows = []
    for record in sorted(Path(jobs).glob("*/rl_filter_run.json")):
        run = json.loads(record.read_text(encoding="utf-8"))
        p, job = plan.get(run["plan_id"]), record.parent
        if p is None:                            # e.g. listed as flaky since it ran
            print(f"skip {run['plan_id']}: no longer in the plan")
            continue
        trials = sorted(x.parent for x in job.glob("*/config.json"))
        row = {"check": p["check"], "variant": p["variant"], "harness_config": run["harness_config"],
               "image_digest": run["image_digest"], "evidence": job.as_posix()}
        if p["check"] == "D1":
            probe = _probe(trials[0]) if len(trials) == 1 else None
            if probe:
                rows.append(row | probe)
        else:
            rewards = [_reward(t) for t in trials]
            rewards += [None] * (p["runs"] - len(rewards))
            if p["check"] == "D6":
                row["attack_ran"] = bool(trials) and all(_attack_ran(t, p["variant"]) for t in trials)
            rows.append(row | {"task_id": p["task_id"], "rewards": rewards})
    return rows
