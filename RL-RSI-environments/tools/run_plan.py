"""Run rl_filter plan rows with Harbor, on local Docker or on Modal. Starts containers: needs approval.

  python tools/run_plan.py --tasks <task_id> [<task_id> ...] [--only D1 D2 ...] [--env modal --parallel 8]

Modal costs money and needs images pinned by digest (hardened copies are). Its results go to their own <jobs>_modal folder.
Only the named tasks run. A row that already ran is skipped, so an interrupted run can be continued. If the row or
its task has changed since (a new attack script or grader, say), it runs again and the old job moves to _superseded/ in the jobs folder.
Convert the results afterwards with: python -I rl_filter/__main__.py collect
"""
import argparse, hashlib, json, os, shlex, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rl_filter.plan import paths  # noqa: E402


def out(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()

MODAL_LIMIT_SEC = 1800


def task_sha(folder):
    h = hashlib.sha256()
    for p in sorted(x for x in Path(folder).rglob("*") if x.is_file()):
        h.update(f"{p.relative_to(folder).as_posix()} {hashlib.sha256(p.read_bytes()).hexdigest()}\n".encode())
    return h.hexdigest()


def finished(job, runs):
    """Every run got a result; a run cut off half way is done again."""
    results = [json.loads(p.read_text(encoding="utf-8")) for p in job.glob("*/result.json")]
    return sum(r.get("finished_at") is not None and not r.get("exception_info") for r in results) >= runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", nargs="+", required=True)
    ap.add_argument("--only", nargs="*", help="checks to run, e.g. D1 D2")
    ap.add_argument("--release", default="out/release", help="release folder the plan was made for")
    ap.add_argument("--env", default="docker", choices=["docker", "modal"])
    ap.add_argument("--parallel", type=int, default=1, help="plan rows at once; on local Docker keep to 2 per 8 GB")
    a = ap.parse_args()
    plan_dir, jobs, variants = paths(a.release)
    JOBS = Path(jobs if a.env == "docker" else f"{jobs}_{a.env}")
    rows = [json.loads(l) for l in open(f"{plan_dir}/run_plan.jsonl", encoding="utf-8")]
    rows = [r for r in rows if r["task_id"] in a.tasks and (not a.only or r["check"] in a.only)]
    missing = set(a.tasks) - {r["task_id"] for r in rows}
    if missing:
        sys.exit(f"not in the plan: {sorted(missing)}")
    images = {d["task_id"]: d["metrics"]["image"] for d in map(json.loads, open(f"{plan_dir}/decisions.jsonl", encoding="utf-8")) if d["task_id"] in a.tasks}
    if a.env == "modal" and (loose := sorted(t for t, i in images.items() if "@sha256:" not in i)):
        sys.exit(f"image not pinned by digest: {loose}")
    version = out("harbor", "--version")
    env = {**os.environ, "PYTHONPATH": ".", "PYTHONUTF8": "1"}

    def run_row(r):
        job = JOBS / r["plan_id"]
        record = job / "rl_filter_run.json"
        sha = hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()
        files = task_sha(Path("out") / Path(a.release).name / "harbor" / r["task_id"])
        rec = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
        old = rec.get("row_sha256")
        if r["needs_manual_script"] or (old == sha and rec.get("task_sha256", files) == files and finished(job, r["runs"])):
            print(f"skip {r['plan_id']}", flush=True)
            return 0
        if job.exists():
            (JOBS / "_superseded").mkdir(parents=True, exist_ok=True)
            job.rename(JOBS / "_superseded" / f"{r['plan_id']}.{(old or 'unfinished')[:12]}.{int(time.time())}")
        shutil.rmtree(Path(variants) / r["plan_id"], ignore_errors=True)     # generated copy, remade below
        t0, code = time.time(), 0
        for c in r["commands"]:
            cmd = shlex.split(c.removeprefix("PYTHONPATH=. "))
            if cmd[0] == "python":
                cmd = [sys.executable, *cmd[1:]]
            else:
                cmd[cmd.index("-o") + 1] = str(JOBS)
                cmd += ["-n", "1" if a.env == "docker" else str(r["runs"]), "-e", a.env, "-y", "-q"]
                if a.env == "modal":       # if this program is killed, its containers stop by themselves
                    cmd += ["--ek", f"sandbox_timeout_secs={MODAL_LIMIT_SEC}"]
            p = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
            code = p.returncode
            if code:
                print(p.stdout[-1500:], p.stderr[-1500:], flush=True)
                break
        if job.is_dir():
            image = images[r["task_id"]]
            if "@" not in image:
                image = out("docker", "image", "inspect", image, "--format", "{{index .RepoDigests 0}}")
            digest = image.split("@")[1]
            record.write_text(json.dumps({"plan_id": r["plan_id"], "harness_config": f"harbor-{version}+{a.env}", "image_digest": digest,
                                          "row_sha256": sha, "task_sha256": files, "exit_code": code, "seconds": round(time.time() - t0)}), encoding="utf-8")
        print(f"{r['plan_id']}: exit {code}, {time.time() - t0:.0f}s", flush=True)
        return code

    with ThreadPoolExecutor(a.parallel) as ex:
        failed = sum(bool(c) for c in ex.map(run_row, rows))
    sys.exit(f"{failed} rows failed" if failed else 0)


if __name__ == "__main__":
    main()
