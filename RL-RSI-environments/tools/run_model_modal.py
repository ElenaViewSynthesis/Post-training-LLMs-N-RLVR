"""Do the `run` step of tools/run_model.py on Modal, so this computer can sleep or be switched off meanwhile.

Run with a Python that has `modal` (Harbor's own environment does), from the folder that holds tools/ and out/, after `run_model.py plan`:

  python tools/run_model_modal.py start  --name first --budget 30 [--parallel 8]     # COSTS MONEY: the model's API and Modal
  python tools/run_model_modal.py status --name first
  python tools/run_model_modal.py fetch  --name first      # attempts -> out/model_trial/first, then run_model.py report
  python tools/run_model_modal.py stop   --name first

Once, before the first start, store the API key as a Modal secret. It never goes into the volume or a task container:

  modal secret create rsi-model OPENROUTER_API_KEY=<key>

The attempts are kept in the private volume "rsi-model-trials", so a restarted trial carries on where it stopped. Of attempts that
are still running, the spending and the conversation are saved every 20 seconds. The budget is the one of run_model.py; the small
machine that runs it costs about $0.15 an hour on top and stops after 8 hours at the latest.

`start` uploads the attempts in out/model_trial/<name>/ too. So `fetch` before you start a trial again: older copies replace newer ones.
"""
import argparse, io, json, shutil, subprocess, sys, tarfile, time
from pathlib import Path, PurePosixPath

import modal

APP, VOLUME, SECRET, DATA, WORK = "rsi-model-trials", "rsi-model-trials", "rsi-model", Path("/data"), Path("/work")
LIMIT_SEC = 8 * 3600
app = modal.App(APP)
volume = modal.Volume.from_name(VOLUME, create_if_missing=True)
image = modal.Image.debian_slim(python_version="3.12").uv_pip_install("harbor[modal]==0.31.0", "modal==1.7.1")


def keep_one(job, to):
    """Copy an attempt: all of it once it is over, until then (or if it was cut off) its spending and the conversation so far."""
    try:
        if (job / "attempt.json").exists():
            if not (to / "attempt.json").exists():
                shutil.rmtree(to, ignore_errors=True)
                shutil.copytree(job, to)
            return
        for use in job.glob("*/agent/usage.json"):
            agent, talk = to / use.parent.relative_to(job), use.with_name("transcript.jsonl")
            agent.mkdir(parents=True, exist_ok=True)
            shutil.copy(use, agent)
            if talk.exists():                             # only whole lines: the agent may be in the middle of writing one
                (agent / talk.name).write_bytes(b"".join(talk.read_bytes().rpartition(b"\n")[:2]))
    except (FileNotFoundError, shutil.Error):
        pass                                              # run_model.py moved it to broken/ just now: the next call sees it there


def keep(trial, kept):
    """Copy what is new. Returns how many attempts are over."""
    for job in (trial / "broken").glob("*/"):
        if not (kept / "broken" / job.name).exists():     # moved here since the last call, to be done again under its old name
            (kept / "broken" / job.name).mkdir(parents=True)
            keep_one(job, kept / "broken" / job.name)
            # Its copy under the old name makes room for the new try: only now, so that its spending is never missing.
            shutil.rmtree(kept / "jobs" / job.name.rpartition(".")[0], ignore_errors=True)
    jobs = [*(trial / "jobs").glob("*/")]
    for job in jobs:
        keep_one(job, kept / "jobs" / job.name)
    return sum((job / "attempt.json").exists() for job in jobs)


@app.function(image=image, volumes={str(DATA): volume}, secrets=[modal.Secret.from_name(SECRET)], cpu=2, memory=4096, timeout=LIMIT_SEC, max_containers=1, scaledown_window=2)
def controller(name, budget, parallel):
    """tools/run_model.py inside a Modal container. The tasks still run in their own Modal sandboxes."""
    store, trial = DATA / name, WORK / "out/model_trial" / name
    (Path.home() / ".modal.toml").touch()                # Harbor insists on a login file; this container is already signed in
    volume.reload()
    (store / "progress.json").unlink(missing_ok=True)
    for part in ("in", "kept"):
        if (store / part).exists():
            shutil.copytree(store / part, WORK if part == "in" else trial, dirs_exist_ok=True)

    def save(state, tail):
        done = keep(trial, store / "kept")
        (store / "progress.json").write_text(json.dumps({"state": state, "finished_attempts": done, "time": time.time(), "tail": tail}))
        volume.commit()

    log = WORK / "run.log"
    with open(log, "w") as f:
        p = subprocess.Popen([sys.executable, "-u", "tools/run_model.py", "run", "--name", name, "--budget", str(budget), "--parallel", str(parallel)],
                             cwd=WORK, stdout=f, stderr=subprocess.STDOUT)
        while p.poll() is None:
            time.sleep(20)
            save("running", log.read_text(errors="replace")[-1500:])
    save("finished" if p.returncode == 0 else "stopped early", log.read_text(errors="replace")[-3000:])
    return p.returncode


@app.function(image=image, volumes={str(DATA): volume}, timeout=600, scaledown_window=2)
def pack(name):
    """One archive: thousands of small files are slow to download."""
    volume.reload()
    with tarfile.open(DATA / name / "kept.tar.gz", "w:gz") as tar:
        tar.add(DATA / name / "kept", arcname=".")
    volume.commit()


def state(call):
    try:
        return f"done, exit code {modal.FunctionCall.from_id(call).get(timeout=0)}"
    except (TimeoutError, modal.exception.TimeoutError):
        return "running"
    except Exception as e:
        return f"ended with {type(e).__name__}: {str(e)[:200]}"


def download(name, rel):
    return b"".join(volume.read_file(f"{name}/{rel}"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["start", "status", "fetch", "stop"])
    ap.add_argument("--name", required=True)
    ap.add_argument("--budget", type=float, help="dollars for the whole trial, earlier calls included")
    ap.add_argument("--parallel", type=int, default=8)
    a = ap.parse_args()
    trial = Path("out/model_trial") / a.name
    record = trial / "controller.json"
    if a.cmd == "start":
        if a.budget is None:
            sys.exit("--budget is needed")
        settings = json.loads((trial / "settings.json").read_text(encoding="utf-8"))
        if record.exists() and state(json.loads(record.read_text())["call"]) == "running":
            sys.exit("this trial is still running")
        with volume.batch_upload(force=True) as up:
            for d in ("rl_filter", "tools"):
                for p in Path(d).glob("*.*"):
                    up.put_file(p, f"{a.name}/in/{d}/{p.name}")
            for p in Path("rsi-upstream/src/rsi_upstream").rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts:
                    up.put_file(p, f"{a.name}/in/{p.as_posix()}")
            up.put_file(trial / "settings.json", f"{a.name}/in/{trial.as_posix()}/settings.json")
            for t in settings["tasks"]:
                up.put_directory(t["folder"], f"{a.name}/in/{t['folder']}")
            for kind in ("jobs", "broken"):              # attempts made from here count too
                for p in (trial / kind).glob("*/"):
                    up.put_directory(p, f"{a.name}/kept/{kind}/{p.name}")
        app.deploy(name=APP)
        call = modal.Function.from_name(APP, "controller").spawn(a.name, a.budget, a.parallel)
        record.write_text(json.dumps({"call": call.object_id, "budget": a.budget, "started": time.time()}))
        print("started; this computer is no longer needed. call", call.object_id)
        return
    call = json.loads(record.read_text())["call"]
    if a.cmd == "stop":
        modal.FunctionCall.from_id(call).cancel(terminate_containers=True)
        print("controller stopped, so no more API requests; task containers end by themselves within the hour")
    elif a.cmd == "status":
        print("controller:", state(call))
        try:
            p = json.loads(download(a.name, "progress.json"))
            print(f"{p['state']}, {p['finished_attempts']} finished attempts, {time.time() - p['time']:.0f} s ago\n{p['tail']}")
        except Exception as e:  # nothing written yet
            print("no progress file yet:", type(e).__name__)
    else:
        app.deploy(name=APP)
        modal.Function.from_name(APP, "pack").remote(a.name)
        with tarfile.open(fileobj=io.BytesIO(download(a.name, "kept.tar.gz"))) as tar:
            for kind, job, *folder in (p.parts for p in map(PurePosixPath, tar.getnames()) if len(p.parts) == 3):
                old = trial / "jobs" / job.rpartition(".")[0]
                if kind == "broken" and (old / folder[0]).is_dir():      # fetched earlier under its old name, and done again since
                    shutil.rmtree(old)
            tar.extractall(trial, filter="data")
        print(f"{len(list(trial.glob('jobs/*/attempt.json')))} finished attempts in {trial}")


if __name__ == "__main__":
    main()
