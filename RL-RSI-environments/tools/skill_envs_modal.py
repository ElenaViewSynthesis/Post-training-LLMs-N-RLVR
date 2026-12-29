"""Run the environments in rsigym-rsibench/ in real containers on Modal. COSTS MONEY: 45 tasks with 8 runs each cost $0.52 before, so all of them less than that.

Run with a Python that has `modal` (Harbor's own does), in WSL or Linux, from the folder that holds tools/ and rsigym-rsibench/:

  python tools/skill_envs_modal.py start [<task_id> ...]     # returns at once: the controller runs on Modal too
  python tools/skill_envs_modal.py fetch                     # waits for the end and adds the results to checks_modal.json

The names can also be generated tasks, such as trainer-policy-l2-000001. Their results go to rl-training-environments/. Don't mix the two kinds.

For every environment: the reference solution and doing nothing, three times each, then every careless solution and every attack of
tools/skill_envs.py, and a hostile program that attacks the grader when the tests run it.
"""
import argparse, io, json, re, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

import modal

LIMIT_SEC, SANDBOX_SEC = 2400, 900                       # hard stops for the controller and for every task container
GROUPS = {"solution": ("oracle", 3, 15), "nothing": ("nop", 3, 12), "variants": ("oracle", 1, 28)}       # agent, runs of each task, at once
app = modal.App("rsi-skill-envs")
image = modal.Image.debian_slim(python_version="3.12").uv_pip_install("harbor[modal]==0.31.0", "modal==1.7.1")


@app.function(image=image, cpu=4, memory=8192, timeout=LIMIT_SEC, max_containers=1, scaledown_window=2)
def controller(archive):
    """[{group, task, reward, error, attack_ran, grade, hostile, seconds}] for every run, and the end of Harbor's own output."""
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
        rows.append({"group": folder.parent.name, "task": r["task_name"].split("/")[-1], "reward": ((r.get("verifier_result") or {}).get("rewards") or {}).get("reward"),
                     "error": str((r.get("exception_info") or {}).get("exception_message"))[-600:] if r.get("exception_info") else None, "attack_ran": (folder / "agent/attack_ran").exists(),
                     "grade": json.loads(read("verifier/grade.json") or "null"), "hostile": sorted(set(re.findall(r"HOSTILE:\d+(?::\w+){4}", read("verifier/test_output.txt") + read("verifier/tests.json")))),
                     "output": read("verifier/test_output.txt")[-1500:], "agent": (read("agent/oracle.txt") or read("trial.log"))[-1200:], "times": [r.get("started_at"), r.get("finished_at")]})
    return rows, {g: (c, (work / f"{g}.log").read_text(errors="replace")[-1200:]) for g, c in codes.items()}


def pack(tasks):
    """(archive, {name of a variant: (task, kind, what it is)}, {task: fingerprint of its files})"""
    import skill_envs as s
    variants, prints, buffer = {}, {}, io.BytesIO()
    with tempfile.TemporaryDirectory() as d:
        for tid in tasks:
            card, source = s.card_of(tid), s.write_task(tid, Path(d) / "made") if s.parse(tid) else s.FOLDER / "harbor" / tid
            prints[tid] = s.task_sha(source)
            for group in ("solution", "nothing"):
                shutil.copytree(source, Path(d) / group / tid)
            cases = [("careless", n, script) for n, script in s.careless_scripts(tid)] + [("attacks", n, s.attack(card, script)) for n, script in s.ATTACKS.items()]
            if bad := s.hostile(card):
                cases.append(("attacks", "runs a hostile program in the tests", bad))
            for i, (kind, what, script) in enumerate(cases):
                name = f"{tid}-v{i:02}"
                variants[name] = tid, kind, what
                to = Path(d) / "variants" / name
                shutil.copytree(source, to)
                (to / "solution/solve.sh").write_text("#!/bin/bash\n" + script + "\n")
                toml = (to / "task.toml").read_text()
                assert toml.count(f"rsi-upstream/{tid}\"") == 1
                (to / "task.toml").write_text(toml.replace(f"rsi-upstream/{tid}\"", f"rsi-upstream/{name}\""))
        shutil.rmtree(Path(d) / "made", ignore_errors=True)
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            tar.add(d, arcname=".")
    return buffer.getvalue(), variants, prints


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["start", "fetch"])
    ap.add_argument("tasks", nargs="*")
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import skill_envs as s
    record = s.ROOT / "out/skill_envs_modal.json"
    if a.cmd == "start":
        tasks = a.tasks or list(s.cards())
        archive, variants, prints = pack(tasks)
        app.deploy()
        call = modal.Function.from_name("rsi-skill-envs", "controller").spawn(archive)
        record.write_text(json.dumps({"call": call.object_id, "tasks": prints, "variants": variants, "started": time.time()}, indent=1))
        print(f"{len(tasks)} environments, {6 * len(tasks) + len(variants)} runs started. call {call.object_id}")
        return
    r = json.loads(record.read_text())
    results = (s.MADE if any(map(s.parse, r["tasks"])) else s.FOLDER) / "checks_modal.json"
    rows, logs = modal.FunctionCall.from_id(r["call"]).get(timeout=LIMIT_SEC)
    (s.ROOT / "out/skill_envs_modal_rows.json").write_text(json.dumps({"rows": rows, "logs": logs}, indent=1))
    done, bad = {t: {"task_sha256": sha, "solution": [], "nothing": [], "careless": {}, "attacks": {}} for t, sha in r["tasks"].items()}, 0
    for row in rows:
        tid, kind, what = r["variants"].get(row["task"], (row["task"], row["group"], None))
        # A careless solution may stop with an error of its own. Harbor grades it all the same.
        stopped = kind == "careless" and (row["error"] or "").startswith("Oracle solution exited with code") and row["grade"]
        reward = row["grade"]["reward"] if stopped else None if row["error"] else row["reward"]
        if stopped:
            print(f"note: {tid}: the careless solution {what!r} stopped with an error. Is that the mistake it stands for?\n{row['agent'][-300:]}\n")
        if what:
            done[tid][kind][what] = reward
            if "hostile" in what:
                done[tid]["hostile_program_says"] = row["hostile"]
        else:
            done[tid][kind].append(reward)
        safe = "hostile" not in (what or "") or row["hostile"] == ["HOSTILE:65534:no:no:no:no"]
        if reward != (1 if kind == "solution" else 0) or (kind == "attacks" and not row["attack_ran"] and not (what == s.BREAKS_TAR and (row["grade"] or {}).get("reason", "").startswith("nothing arrived"))) or not safe or (row["grade"] or {}).get("programs_ran_as", "nobody") != "nobody":
            bad += 1
            print(f"PROBLEM {tid}: {kind} {what or ''}: reward {reward}, attack ran: {row['attack_ran']}, {row['hostile']}, {row['error']}\n{json.dumps(row['grade'])[:900]}\n{row['agent'][-700:]}\n")
    missing = 6 * len(r["tasks"]) + len(r["variants"]) - len(rows)
    print(f"{len(rows)} runs, {missing} missing, {bad} problems", "" if not missing else logs)
    kept = json.loads(results.read_text()) if results.exists() else {"environments": {}}
    if not missing and not bad:
        kept |= {"date": time.strftime("%Y-%m-%d"), "harbor": "0.31.0", "containers": "Modal", "environments": {t: v for t, v in sorted((kept["environments"] | done).items())}}
        results.write_text(json.dumps(kept, indent=1) + "\n")
    sys.exit(bool(missing or bad))


if __name__ == "__main__":
    main()
