"""Run a plan with the controller on Modal too, so this computer can sleep or be switched off meanwhile.

Run with a Python that has `modal` (Harbor's own environment does), from the folder that holds rl_filter/ and out/:

  python tools/run_plan_modal.py start  --release out/<name> --tasks <task_id> ... [--only D3] [--parallel 10]
  python tools/run_plan_modal.py status --release out/<name>
  python tools/run_plan_modal.py fetch  --release out/<name>      # results -> out/<name>_jobs_modal, as if run from here
  python tools/run_plan_modal.py stop   --release out/<name>

`start` uploads the named tasks, the plan and the runner to the private volume "rsi-checks". It COSTS MONEY: approved
tasks only. Finished checks are kept in the volume, so a restarted run carries on where it stopped.
"""
import argparse, io, json, shutil, subprocess, sys, tarfile, time
from pathlib import Path

import modal

APP, VOLUME, DATA = "rsi-checks", "rsi-checks", Path("/data")
RECORD = "rl_filter_run.json"          # run_plan.py writes it when a check is over
LEFT_OUT = ("artifacts", "lock.json", "job.log", "trial.log")       # not needed to judge a check
LIMIT_SEC = 2 * 3600                                # hard stop for the controller
app = modal.App(APP)
volume = modal.Volume.from_name(VOLUME, create_if_missing=True)
image = modal.Image.debian_slim(python_version="3.12").uv_pip_install("harbor[modal]==0.31.0", "modal==1.7.1")


@app.function(image=image, volumes={str(DATA): volume}, cpu=2, memory=4096, timeout=LIMIT_SEC, max_containers=1, scaledown_window=2)
def controller(name, tasks, parallel, only):
    """tools/run_plan.py inside a Modal container. The checks still run in their own Modal sandboxes."""
    work, store = Path("/work"), DATA / name
    # Harbor insists on a login file. This container is already signed in to its own workspace, so an empty one will do.
    (Path.home() / ".modal.toml").touch()
    volume.reload()
    (store / "progress.json").unlink(missing_ok=True)       # from an earlier run
    shutil.copytree(store / "in", work, dirs_exist_ok=True)
    jobs, kept = work / f"out/{name}_jobs_modal", store / "jobs"
    if kept.exists():
        shutil.copytree(kept, jobs, dirs_exist_ok=True)

    def save(state, tail=""):
        done = [p.parent for p in jobs.glob(f"*/{RECORD}")]
        for d in done:
            if not (kept / d.name / RECORD).exists() or (kept / d.name / RECORD).read_text() != (d / RECORD).read_text():
                shutil.rmtree(kept / d.name, ignore_errors=True)
                shutil.copytree(d, kept / d.name)
        (store / "progress.json").write_text(json.dumps({"state": state, "finished_checks": len(done), "time": time.time(), "tail": tail}))
        volume.commit()

    log = work / "run.log"
    cmd = [sys.executable, "-u", "tools/run_plan.py", "--release", f"out/{name}", "--env", "modal", "--parallel", str(parallel), "--tasks", *tasks]
    with open(log, "w") as f:
        p = subprocess.Popen(cmd + (["--only", *only] if only else []), cwd=work, stdout=f, stderr=subprocess.STDOUT)
        while p.poll() is None:
            time.sleep(20)
            save("running", log.read_text(errors="replace")[-600:])
    save("finished" if p.returncode == 0 else "failed", log.read_text(errors="replace")[-3000:])
    return p.returncode


@app.function(image=image, volumes={str(DATA): volume}, timeout=600, scaledown_window=2)
def pack(name):
    """One archive of all finished checks: thousands of small files are slow to download."""
    volume.reload()
    with tarfile.open(DATA / name / "jobs.tar.gz", "w:gz") as tar:
        for d in sorted((DATA / name / "jobs").iterdir()):
            tar.add(d, arcname=d.name, filter=lambda m: None if m.name.split("/")[-1] in LEFT_OUT else m)
    volume.commit()


def _paths(release):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from rl_filter.plan import paths
    return Path(release).name, Path(paths(release)[0]), Path(f"{paths(release)[1]}_modal")


def _read(name, rel):
    return b"".join(volume.read_file(f"{name}/{rel}"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["start", "status", "fetch", "stop"])
    ap.add_argument("--release", required=True)
    ap.add_argument("--tasks", nargs="+", default=[])
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--parallel", type=int, default=10)
    a = ap.parse_args()
    name, plan_dir, jobs = _paths(a.release)
    record = Path(f"out/{name}_controller.json")
    if a.cmd == "start":
        if not a.tasks or any(not (Path(a.release) / "harbor" / t / "task.toml").exists() for t in a.tasks):
            sys.exit("name the tasks to run; each needs a folder in the release")
        if record.exists() and _state(json.loads(record.read_text())["call"]) == "running":
            sys.exit("a controller for this release is still running")
        with volume.batch_upload(force=True) as up:
            for d in ("rl_filter", "tools"):
                for p in Path(d).glob("*.*"):
                    up.put_file(p, f"{name}/in/{d}/{p.name}")
            for f in ("run_plan.jsonl", "decisions.jsonl"):
                up.put_file(plan_dir / f, f"{name}/in/{plan_dir.as_posix()}/{f}")
            for t in a.tasks:
                up.put_directory(Path(a.release) / "harbor" / t, f"{name}/in/out/{name}/harbor/{t}")
        app.deploy(name=APP)
        call = modal.Function.from_name(APP, "controller").spawn(name, a.tasks, a.parallel, a.only)
        record.write_text(json.dumps({"call": call.object_id, "tasks": a.tasks, "started": time.time()}))
        print("started; this computer is no longer needed. call", call.object_id)
        return
    call = json.loads(record.read_text())["call"]
    if a.cmd == "stop":
        modal.FunctionCall.from_id(call).cancel(terminate_containers=True)
        print("controller stopped; checks in progress end by themselves within 30 minutes")
    elif a.cmd == "status":
        print("controller:", _state(call))
        try:
            print(json.dumps(json.loads(_read(name, "progress.json")), indent=1))
        except Exception as e:  # nothing written yet
            print("no progress file yet:", type(e).__name__)
    else:
        app.deploy(name=APP)
        modal.Function.from_name(APP, "pack").remote(name)
        with tarfile.open(fileobj=io.BytesIO(_read(name, "jobs.tar.gz"))) as tar:
            members = tar.getmembers()
            records = {m.name.split("/")[0]: tar.extractfile(m).read() for m in members if m.name.endswith("/" + RECORD)}
            new = {d for d, raw in records.items() if not (jobs / d / RECORD).exists() or (jobs / d / RECORD).read_bytes() != raw}
            for d in new:
                shutil.rmtree(jobs / d, ignore_errors=True)
            # the record goes last: if this is cut off, the check counts as missing and is fetched again
            todo = sorted((m for m in members if m.name.split("/")[0] in new), key=lambda m: m.name.endswith("/" + RECORD))
            tar.extractall(jobs, members=todo, filter="data")
        print(f"{len(new)} new checks, {len(records) - len(new)} already here ->", jobs)


def _state(call):
    try:
        return f"done, exit code {modal.FunctionCall.from_id(call).get(timeout=0)}"
    except (TimeoutError, modal.exception.TimeoutError):
        return "running"
    except Exception as e:
        return f"ended with {type(e).__name__}: {str(e)[:200]}"


if __name__ == "__main__":
    main()
