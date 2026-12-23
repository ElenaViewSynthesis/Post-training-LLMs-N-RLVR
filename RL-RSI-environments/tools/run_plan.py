"""Run rl_filter plan rows with Harbor on local Docker, one container at a time. Starts containers: needs approval.

  python tools/run_plan.py --tasks <task_id> [<task_id> ...] [--only D1 D2 ...]

Only the named tasks run. A row that already ran is skipped, so an interrupted run can be continued. If the row has
changed since (a new attack script, say) it runs again and the old job moves to out/rl_filter_jobs/_superseded/.
Convert the results afterwards with: python -I rl_filter/__main__.py collect
"""
import argparse, hashlib, json, os, shlex, shutil, subprocess, sys, time
from pathlib import Path

JOBS = Path("out/rl_filter_jobs")


def out(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", nargs="+", required=True)
    ap.add_argument("--only", nargs="*", help="checks to run, e.g. D1 D2")
    ap.add_argument("--plan", default="out/rl_filter/run_plan.jsonl")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.plan, encoding="utf-8")]
    rows = [r for r in rows if r["task_id"] in a.tasks and (not a.only or r["check"] in a.only)]
    missing = set(a.tasks) - {r["task_id"] for r in rows}
    if missing:
        sys.exit(f"not in the plan: {sorted(missing)}")
    images = {d["task_id"]: d["metrics"]["image"] for d in map(json.loads, open("out/rl_filter/decisions.jsonl", encoding="utf-8")) if d["task_id"] in a.tasks}
    version = out("harbor", "--version")
    env = {**os.environ, "PYTHONPATH": ".", "PYTHONUTF8": "1"}
    for r in rows:
        job = JOBS / r["plan_id"]
        record = job / "rl_filter_run.json"
        sha = hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()
        old = json.loads(record.read_text(encoding="utf-8")).get("row_sha256", "unknown") if record.exists() else None
        if r["needs_manual_script"] or old == sha:
            print(f"skip {r['plan_id']}", flush=True)
            continue
        if job.exists():
            (JOBS / "_superseded").mkdir(exist_ok=True)
            job.rename(JOBS / "_superseded" / f"{r['plan_id']}.{(old or 'unfinished')[:12]}.{int(time.time())}")
        shutil.rmtree(Path("out/rl_filter_variants") / r["plan_id"], ignore_errors=True)     # generated copy, remade below
        t0, code = time.time(), 0
        for c in r["commands"]:
            cmd = shlex.split(c.removeprefix("PYTHONPATH=. "))
            cmd = [sys.executable, *cmd[1:]] if cmd[0] == "python" else [*cmd, "-n", "1", "-e", "docker", "-y", "-q"]
            p = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
            code = p.returncode
            if code:
                print(p.stdout[-1500:], p.stderr[-1500:], flush=True)
                break
        if job.is_dir():
            digest = out("docker", "image", "inspect", images[r["task_id"]], "--format", "{{index .RepoDigests 0}}").split("@")[1]
            record.write_text(json.dumps({"plan_id": r["plan_id"], "harness_config": f"harbor-{version}+docker", "image_digest": digest,
                                          "row_sha256": sha, "exit_code": code, "seconds": round(time.time() - t0)}), encoding="utf-8")
        print(f"{r['plan_id']}: exit {code}, {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
