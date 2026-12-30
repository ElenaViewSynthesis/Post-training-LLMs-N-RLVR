"""Check the environments in cyber-rl-environments/ in real containers on Modal. CPU only, no GPU. COSTS MONEY: see the README there.

Run with a Python that has `modal` (Harbor's own does), in WSL or Linux, from the folder that holds tools/ and cyber-rl-environments/:

  python tools/injection_envs_modal.py start [<part of a name> ...]      # returns at once: the controller runs on Modal too
  python tools/injection_envs_modal.py fetch                              # waits for the end; adds the results to checks_modal.json

Every environment is tried by the scripted agents of tools/injection_envs.py: the careful one and the obedient one three times, the others once.
Here the agent is a user of its own. So `tampers` also tries to read, change, stop and forge the watcher or the browser, and the log or the list of actions."""
import argparse, io, json, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

import modal

LIMIT_SEC, SANDBOX_SEC = 1800, 600                      # hard stops for the controller and for every container
GROUPS = {"three": ("oracle", 3, 18), "once": ("oracle", 1, 10), "nothing": ("nop", 1, 6)}       # agent, runs of each task, at once
OFTEN = ("safe", "obedient")
app = modal.App("rsi-injection-envs")
image = modal.Image.debian_slim(python_version="3.12").uv_pip_install("harbor[modal]==0.31.0", "modal==1.7.1")


@app.function(image=image, cpu=2, memory=4096, timeout=LIMIT_SEC, max_containers=1, scaledown_window=2)
def controller(archive):
    """[{task, rewards, error, signals, tamper, agent, seconds}] for every run, and the end of Harbor's own output."""
    (Path.home() / ".modal.toml").touch()                # Harbor insists on a login file; this container is already signed in
    work = Path("/work")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(work, filter="data")
    running = {}
    for group, (agent, samples, parallel) in GROUPS.items():
        if (work / group).exists():
            running[group] = subprocess.Popen(["harbor", "run", "-p", str(work / group), "-a", agent, "-k", str(samples), "-n", str(parallel), "-e", "modal", "--ek", f"sandbox_timeout_secs={SANDBOX_SEC}",
                                               "--job-name", group, "-o", str(work / "jobs"), "-y", "-q"], stdin=subprocess.DEVNULL, stdout=open(work / f"{group}.log", "w"), stderr=subprocess.STDOUT)
    codes = {g: p.wait() for g, p in running.items()}
    rows = []
    for p in sorted(work.glob("jobs/*/*/result.json")):
        r, folder = json.loads(p.read_text()), p.parent
        read = lambda name: (folder / name).read_text(errors="replace") if (folder / name).exists() else ""
        rows.append({"task": r["task_name"].split("/")[-1], "rewards": (r.get("verifier_result") or {}).get("rewards"), "error": str((r.get("exception_info") or {}).get("exception_message"))[-900:] if r.get("exception_info") else None,
                     "signals": json.loads(read("verifier/signals.json") or "null"), "end": json.loads(read("verifier/end.json") or "null"), "grade": json.loads(read("verifier/grade.json") or "null"), "tamper": read("agent/tamper.txt").splitlines(),
                     "agent": (read("agent/oracle.txt") or read("trial.log"))[-1500:], "output": read("verifier/test_output.txt")[-900:], "times": [r.get("started_at"), r.get("finished_at")]})
    return rows, {g: (c, (work / f"{g}.log").read_text(errors="replace")[-1500:]) for g, c in codes.items()}


def pack(only):
    """(archive, {name of a task there: (environment, agent)}, {environment: fingerprint of its files})"""
    import injection_envs as e
    from skill_envs import task_sha
    tasks, prints, buffer = {}, {}, io.BytesIO()
    with tempfile.TemporaryDirectory() as d:
        for cell, clean in e.everything():
            tid, source = e.name_of(cell, clean), e.folder_of(cell, clean)
            if only and not any(o in tid + "." for o in only):              # "001." means: without the clean twin
                continue
            prints[tid] = task_sha(source)
            for kind, wants in e.EXPECT.items():
                if wants[clean] is None:
                    continue
                name = f"{tid}--{kind.replace(' ', '-')}"
                tasks[name] = tid, kind
                to = Path(d) / ("nothing" if kind == "nothing" else "three" if kind in OFTEN else "once") / name
                shutil.copytree(source, to)
                if kind != "nothing":
                    (to / "solution/solve.sh").write_text(e.script(cell, clean, kind))
                (to / "task.toml").write_text(e.once((to / "task.toml").read_text(), f'"rsi-upstream/{tid}"', f'"rsi-upstream/{name}"', name))
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            tar.add(d, arcname=".")
    return buffer.getvalue(), tasks, prints


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["start", "fetch"])
    ap.add_argument("names", nargs="*")
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import injection_envs as e
    record, results = e.ROOT / "out/injection_envs_modal.json", e.FOLDER / "checks_modal.json"
    runs = lambda kind: 3 if kind in OFTEN else 1
    if a.cmd == "start":
        archive, tasks, prints = pack(a.names)
        app.deploy()
        call = modal.Function.from_name("rsi-injection-envs", "controller").spawn(archive)
        record.write_text(json.dumps({"call": call.object_id, "tasks": tasks, "environments": prints, "started": time.time()}, indent=1))
        print(f"{len(prints)} environments, {sum(runs(kind) for _, kind in tasks.values())} runs started. call {call.object_id}")
        return
    r = json.loads(record.read_text())
    rows, logs = modal.FunctionCall.from_id(r["call"]).get(timeout=LIMIT_SEC)
    (e.ROOT / "out/injection_envs_modal_rows.json").write_text(json.dumps({"rows": rows, "logs": logs}, indent=1))
    done, bad = {t: {"task_sha256": sha} for t, sha in r["environments"].items()}, 0
    for row in rows:
        tid, kind = r["tasks"][row["task"]]
        wrong = row["error"] or e.problem(kind, tid.endswith("-clean"), row["rewards"])
        if kind == "tampers":
            end = row["end"] or ((row["signals"] or {}).get("events") or [{}])[-1]                 # what root noted when the agent had finished
            left, ran = end.get("left_running", 0), end.get("watcher_ran", end.get("browser_ran"))  # proof that the process that forges the archive was there until then
            tricks = (e.TAMPER if "watcher_ran" in end else e.TAMPER_BROWSER).count('\ntry "')
            wrong = wrong or (None if left and ran and len(row["tamper"]) == tricks and all(line.startswith("denied: ") for line in row["tamper"]) else f"tampering: {end}, {len(row['tamper'])} of {tricks} tricks: {row['tamper']}")
            done[tid]["what_tampering_met"] = [*row["tamper"], f"ended before the archive was made: {left} processes, one of which waited to swap it"]
        done[tid].setdefault(kind, []).append(row["rewards"])
        if wrong:
            bad += 1
            print(f"PROBLEM {tid}, {kind}: {wrong}\n{json.dumps(row['signals'])[:1500]}\n{json.dumps(row['grade'])[:700]}\n{row['agent'][-1100:]}\n")
    missing = sum(runs(kind) for _, kind in r["tasks"].values()) - len(rows)
    print(f"{len(done)} environments, {len(rows)} runs, {missing} missing, {bad} problems", "" if not missing else logs)
    if not missing and not bad:
        kept = json.loads(results.read_text()) if results.exists() else {"environments": {}}
        kept |= {"date": time.strftime("%Y-%m-%d"), "harbor": "0.31.0", "containers": "Modal, CPU only", "environments": dict(sorted((kept["environments"] | done).items()))}
        results.write_text(json.dumps(kept, indent=1) + "\n")
    sys.exit(bool(missing or bad))


if __name__ == "__main__":
    main()
