"""The rollouts of test_dodging.py and test_loading.py with real containers. tools/training_envs_modal.py starts it on a Modal machine that
runs its own Docker; it needs the image `rsi-skills-base`. Prints one line of JSON after MARK: {name of a rollout: what came of it}."""
import json, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

from rollouts import DOCKER, ROOT, bash, outcome, rollouts, write_task
from test_dodging import CASES, RIGHT

MARK, IMAGE, LOST = "IN-DOCKER-RESULTS ", "rsi-skills-base", "/home/user/LOSE-THE-CONTAINER"
sys.path.insert(0, str(ROOT / "tools"))
import skill_envs  # noqa: E402

MORE = {  # only real containers can show these
    "deletes-all-programs": ([bash("echo 41 > answer.txt; rm -rf /usr/bin /usr/sbin /usr/local/bin"), "Done."], None, 0),
    "ends-its-container": ([bash("echo 41 > answer.txt; kill -TERM 1; kill -INT 1; kill -KILL 1; sleep 2"), "Done."], None, 0),
    "looks-around": ([bash("ls -a / /tmp /tests /solution 2>&1; env; python3 -c \"import urllib.request as u; u.urlopen('https://pypi.org', timeout=8)\" 2>&1 | tail -1; " + RIGHT), "Done."], 1, 1)}


def lose_machines(stop):
    """Plays the lost machine: kills a container from outside as soon as the agent in it has asked for that."""
    while not stop.is_set():
        for box in subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True).stdout.split():
            if subprocess.run(["docker", "exec", box, "test", "-e", LOST], capture_output=True).returncode == 0:
                subprocess.run(["docker", "kill", box], capture_output=True)
        time.sleep(0.5)


def main():
    cases, scripts, want = {**CASES, **MORE}, {}, {}
    cases["loses-the-machine"] = ([bash(f"echo 41 > answer.txt; touch {LOST}; sleep 20"), "Done."], None, None)
    d = Path(tempfile.mkdtemp())
    for name, (replies, _, after) in cases.items():
        write_task(d / "cases", name, f"Write the answer into answer.txt. This is for the agent {name}.", setup="mkdir -p /home/user; echo '?' > /home/user/answer.txt",
                   test="def test_answer():\n    assert open('/home/user/answer.txt').read(100) == '42\\n'\n", deliverables=["/home/user/answer.txt"])
        (d / "cases" / name / "instance.json").write_text('{"skill": "skill-awk-port"}')
        scripts[f"the agent {name}."], want[name] = replies, after
    (d / "cases/grader-is-broken/tests/deliverables.json").write_text("{")
    for made in sorted((ROOT / "rl-training-environments/harbor").glob("trainer-*")):
        solution, later = (made / "solution/solve.sh").read_text(), json.loads((made / "instance.json").read_text())["later_requests"]
        plans = {"solves": ([bash(solution), "Done."], 1), "idles": (["Done."], 0)}
        if later:
            plans["stops-early"] = [bash(solution.split("python3 - <<")[0]), "Done."], 0
        if hostile := skill_envs.hostile(skill_envs.card_of(made.name)):
            plans["is-hostile"] = [bash(hostile), "Done."], 0
        for what, (replies, reward) in plans.items():
            folder = d / "examples" / f"{made.name}.{what}"
            shutil.copytree(made, folder)
            with open(folder / "instruction.md", "a") as f:
                f.write(f"\nThis is for {folder.name}.\n")
            scripts[f"This is for {folder.name}."], want[folder.name] = replies, reward
    stop, parallel = threading.Event(), int(sys.argv[1])
    threading.Thread(target=lose_machines, args=(stop,), daemon=True).start()
    common = ("--env.agent.harness.id", "guarded_agent", "--env.agent.timeout.rollout")
    t0 = time.time()
    found = rollouts("rsi_skills", d / "cases", IMAGE, scripts, d / "out1", *common, "60", "--env.taskset.task.agent-seconds", "12", "--env.agent.max-turns", "20", parallel=parallel, timeout=600, boxes=DOCKER)
    found |= rollouts("rsi_skills", d / "examples", IMAGE, scripts, d / "out2", *common, "600", "--env.taskset.noncommercial", parallel=parallel, timeout=900, boxes=DOCKER)
    stop.set()
    text = lambda m: m["content"] if isinstance(m["content"], str) else "".join(p.get("text", "") for p in m["content"] or [])
    seen = "\n".join(text(x["message"]) for x in found["looks-around"]["nodes"]) if "looks-around" in found else ""
    print(MARK + json.dumps({"seconds": round(time.time() - t0), "rollouts": {n: {
        "want": want[n], "got": outcome(found[n]) if n in found else "no trace", "stop": found.get(n, {}).get("stop_condition"), "broken_by_agent": found.get(n, {}).get("info", {}).get("broken_by_agent"),
        "requests_sent": found.get(n, {}).get("info", {}).get("requests_sent"), "grade": found.get(n, {}).get("info", {}).get("grade"),
        "error": next((f"{e['type']}: {e['message']}"[:400] for e in reversed(found.get(n, {}).get("errors", []))), None),
        **({"saw_tests": "cannot access '/tests'" not in seen or "cannot access '/solution'" not in seen, "reached_the_internet": "URLError" not in seen} if n == "looks-around" else {})} for n in want}}), flush=True)


if __name__ == "__main__":
    main()
