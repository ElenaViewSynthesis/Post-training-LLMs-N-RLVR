"""The rollouts of test_browser_only.py with real containers and the browser next to the evaluator. tools/training_envs_modal.py --browser starts
it on a Modal machine that runs its own Docker; it needs the image `rsi-web-base`. Prints one line of JSON after MARK."""
import json, sys, tempfile, time
from pathlib import Path

from in_docker import MARK  # puts tools/ on the path, too
from rollouts import DOCKER, outcome, rollouts
from test_browser_only import ONLY_BROWSER, prepare, problems


def main():
    parallel, names, t0 = int(sys.argv[1]), sys.argv[2:], time.time()
    d = Path(tempfile.mkdtemp())
    scripts, want, steps = prepare(d, names)
    found = {}
    for kind, harness in (("tasks", "null"), ("shell", "rsi_skills")):
        found |= rollouts("rsi_skills", d / kind, "rsi-web-base", scripts, d / f"out_{kind}", *ONLY_BROWSER, harness, "--env.agent.timeout.rollout", "900", parallel=parallel, timeout=1200, boxes=DOCKER)
    wrong = problems(found, want, steps)
    print(MARK + json.dumps({"seconds": round(time.time() - t0), "rollouts": {n: {"want": want[n], "got": outcome(found[n]) if n in found else "no trace", "browser_actions": len(steps[n]), "grade": found.get(n, {}).get("info", {}).get("grade"), "problem": wrong.get(n)} for n in want}}), flush=True)


if __name__ == "__main__":
    main()
