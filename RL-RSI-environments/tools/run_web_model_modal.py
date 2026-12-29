"""Do the `run` step of tools/run_web_model.py on Modal: one machine without a GPU that runs the browsers and calls the model's API.

Run with a Python that has `modal` (Harbor's own does), in WSL or Linux, from the folder that holds tools/ and rl-training-environments/:

  python tools/run_web_model_modal.py start  --name first --budget 5 [the options of run_web_model.py run]     # COSTS MONEY: API and Modal
  python tools/run_web_model_modal.py status --name first
  python tools/run_web_model_modal.py fetch  --name first      # attempts -> out/web_trial/first, with report.md
  python tools/run_web_model_modal.py stop   --name first

Once, before the first start, store the API key as a Modal secret. It never goes into the volume:

  modal secret create rsi-model OPENROUTER_API_KEY=<key>

The attempts are kept in the private volume "rsi-web-trials" and saved every 20 seconds. A trial that is started again carries on where it
stopped. These are training tasks: benchmark runs have a volume of their own. The machine costs about $0.30 an hour and stops after 6 hours.
"""
import argparse, io, json, subprocess, sys, tarfile, time
from pathlib import Path

import modal

APP, DATA, WORK, LIMIT_SEC = "rsi-web-trials", Path("/data"), Path("/work"), 6 * 3600
app = modal.App(APP)
volume = modal.Volume.from_name(APP, create_if_missing=True)
image = (modal.Image.from_registry("python:3.12-slim-bookworm").pip_install("browsergym-core==0.14.3")
         .run_commands("PLAYWRIGHT_BROWSERS_PATH=/usr/local/share/ms-playwright playwright install --with-deps chromium"))


@app.function(image=image, volumes={str(DATA): volume}, secrets=[modal.Secret.from_name("rsi-model")], cpu=4, memory=8192, timeout=LIMIT_SEC, max_containers=1, scaledown_window=2)
def controller(name, code, options):
    with tarfile.open(fileobj=io.BytesIO(code)) as tar:
        tar.extractall(WORK, filter="data")
    volume.reload()
    trial = DATA / name
    trial.mkdir(exist_ok=True)
    (WORK / "out").mkdir(exist_ok=True)
    (WORK / "out/web_trial").symlink_to(DATA)
    log = open(trial / "run.log", "a")
    p = subprocess.Popen([sys.executable, "-u", "tools/run_web_model.py", "run", "--name", name, *options], cwd=WORK, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    while p.poll() is None:
        time.sleep(20)
        volume.commit()
    log.close()
    volume.commit()
    return p.returncode


@app.function(image=image, volumes={str(DATA): volume}, timeout=600, scaledown_window=2)
def pack(name):
    volume.reload()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        tar.add(DATA / name, arcname=".")
    return buffer.getvalue()


def code():
    """What the trial needs of this folder: no tests, no solutions of other tasks, no keys."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path in ("tools/run_web_model.py", "tools/metered.py", "rl-training-environments/src/rsi_skills", "rsi-upstream/src/rsi_upstream"):
            tar.add(path, filter=lambda t: None if "__pycache__" in t.name else t)
    return buffer.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["start", "status", "fetch", "stop"])
    ap.add_argument("--name", required=True)
    a, options = ap.parse_known_args()
    record = Path("out/web_trial") / a.name / "modal.json"
    if a.cmd == "start":
        if "--budget" not in " ".join(options):
            sys.exit("--budget is needed")
        sys.path.insert(0, "tools")
        import run_web_model
        run_web_model.options().parse_args(["run", "--name", a.name, *options])           # wrong options show here, not on Modal
        app.deploy()
        call = modal.Function.from_name(APP, "controller").spawn(a.name, code(), options)
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({"call": call.object_id, "options": options, "started": time.time()}))
        print("started; this computer is no longer needed. call", call.object_id)
        return
    if a.cmd == "fetch":
        with tarfile.open(fileobj=io.BytesIO(modal.Function.from_name(APP, "pack").remote(a.name))) as tar:
            tar.extractall(record.parent, filter="data")
        print(f"{len(list(record.parent.glob('attempts/*/attempt.json')))} finished attempts in {record.parent}")
        return
    call = modal.FunctionCall.from_id(json.loads(record.read_text())["call"])
    if a.cmd == "stop":
        call.cancel(terminate_containers=True)
        print("stopped: no more requests to the API")
        return
    try:
        print("ended with exit code", call.get(timeout=0))
    except (TimeoutError, modal.exception.TimeoutError):
        print("running")
    except Exception as e:  # noqa: BLE001 - stopped, or it crashed
        print(f"ended with {type(e).__name__}: {str(e)[:300]}")
    print(b"".join(volume.read_file(f"{a.name}/run.log")).decode(errors="replace")[-2500:])


if __name__ == "__main__":
    main()
