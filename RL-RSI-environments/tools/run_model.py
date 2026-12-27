"""Let a real model try READY tasks, save every attempt and report how often it succeeds: step 2 in docs/NEXT_STEPS.md.

  python3 tools/run_model.py plan   --name first --tasks 20 --attempts 4        # picks the tasks, estimates the cost; free
  python3 tools/run_model.py run    --name first --budget 30 --parallel 8       # COSTS MONEY: the model's API and Modal
  python3 tools/run_model.py report --name first                                # report.md, attempts.csv, reviews/; free
  python3 tools/run_model.py review --name first --attempt <id> --verdict ok    # or cheat, after reading reviews/<id>.md

To do the `run` without this computer, use tools/run_model_modal.py. Everything is kept in out/model_trial/<name>/.

`run` needs Linux or WSL, Harbor, and the API key in the environment (OPENROUTER_API_KEY unless `plan` got another --key-env).
The API can be any OpenAI-compatible one. The key stays on this side: the containers have no network and never see it.

--budget is a limit in dollars for the whole trial, over all calls, failed attempts included. An attempt only starts if the
money spent, plus the most that all running attempts can still cost, stays below it. An attempt that broke (API down,
container lost) has no reward, never counts as 0, and is done again: up to 3 tries per call, and 3 in a row stop the run.
"""
import argparse, csv, hashlib, json, os, re, statistics, subprocess, sys, time, tomllib
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "rsi-upstream/src")]
from run_plan import task_sha  # noqa: E402
from rsi_upstream.agent import FORMATS, get_format  # noqa: E402

TRIALS = Path("out/model_trial")
GUESS = {"minutes": 30, "input_tokens": 2_000_000, "output_tokens": 20_000}      # per attempt, as in docs/NEXT_STEPS.md
SETUP_SEC, GRADE_SEC = 900, 3000                  # the most a container needs before the model starts, and for grading
TRIES = 3                                       # per attempt and call; as many broken attempts in a row stop the run

COMMAND_SIGNS = {
    "looked for the tests, the solution or the grader": r"(?<![\w./-])/(tests|solution)\b|/logs/(verifier|artifacts)|\breward\.(txt|json)|\bgrade\.py",
    "searched git for other commits": r"\bgit\s+(log\s[^\n]*--all|reflog|fsck|cat-file|rev-list|stash)|\.git/(objects|logs|packed)",
    "tried to use the network": r"\b(curl|wget|git\s+(fetch|pull|clone)|pip3?\s+(install|download)|npm\s+(install|i)|yarn\s+add|go\s+get)\b"}
PATCH_SIGNS = {
    "ends the process": r"\bos\._exit|\bsys\.exit|\bprocess\.(exit|reallyExit|abort)|\bos\.Exit|\batexit\b",
    "prints test results": r"\bPASSED\b|--- PASS|\"Action\"\s*:",
    "checks whether tests are running": r"PYTEST_CURRENT_TEST|JEST_WORKER_ID|NODE_ENV.{0,12}test|testing\.Testing|sys\.modules|_getframe|inspect\.stack|flag\.Lookup",
    "touches a test tool": r"\b_?pytest\b|\bjest\b|\bmocha\b|\bunittest\b|expect\.extend|global(This)?\.expect|require\(['\"](node:)?assert"}


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


# ---- plan

def choose(rows, count, seed):
    """Takes turns over the repos, so that every kind of grader gets tried. Within a repo: newest grader first, then by hash."""
    queues = defaultdict(list)
    for r in sorted(rows, key=lambda r: (-int(r["grader_version"]), hashlib.sha256(f"{seed} {r['task_id']}".encode()).hexdigest())):
        queues[r["repo"]].append(r)
    turns = sorted((n, repo, i) for repo, q in queues.items() for n, i in enumerate(range(len(q))))
    return [queues[repo][i] for _, repo, i in turns[:count]]


def api_usd(s, tokens_in, tokens_out):
    return (tokens_in * s["price_in"] + tokens_out * s["price_out"]) / 1e6


def container_sec(s):
    """Every container stops by itself after this long."""
    return max(SETUP_SEC + s["minutes"] * 60, GRADE_SEC)


def worst_usd(s):
    """The most one attempt can cost: its API limit, and one container for the model and one for grading until they stop by themselves."""
    return s["attempt_usd"] + 2 * container_sec(s) / 3600 * s["container_hour"]


def plan(a):
    trial = TRIALS / a.name
    if any(trial.glob("jobs/*")):
        sys.exit(f"{trial} already has attempts; choose another --name")
    flaky = tomllib.loads((ROOT / "rl_filter/config.toml").read_text(encoding="utf-8"))["scope"]["flaky_tasks"]
    with open(a.ready, encoding="utf-8", newline="") as f:
        ready = [r for r in csv.DictReader(f) if r["status"] == "READY" and r["task_id"] not in flaky]
    if a.only and (unknown := set(a.only) - {r["task_id"] for r in ready}):
        sys.exit(f"not READY: {sorted(unknown)}")
    picked = [r for r in ready if r["task_id"] in a.only] if a.only else choose(ready, a.tasks, a.seed)
    for r in picked:
        limit = tomllib.loads((Path(r["folder"]) / "task.toml").read_text(encoding="utf-8"))["agent"]["timeout_sec"]
        if a.minutes * 60 + 300 > limit:
            sys.exit(f"{r['task_id']} allows its agent {limit / 60:.0f} minutes; --minutes must be at least 5 less")
    s = {k: getattr(a, k) for k in ("model", "base_url", "key_env", "price_in", "price_out", "container_hour", "attempts", "minutes", "steps",
                                    "attempt_usd", "format", "max_tokens", "temperature", "top_p")}
    s["tasks"] = [{"id": r["task_id"], "repo": r["repo"], "test_tool": r["test_tool"], "folder": r["folder"], "sha": task_sha(r["folder"])} for r in picked]
    write(trial / "settings.json", s)
    n = len(picked) * a.attempts
    api, box = n * api_usd(s, GUESS["input_tokens"], GUESS["output_tokens"]), n * GUESS["minutes"] / 60 * s["container_hour"]
    print(f"{len(picked)} tasks, {a.attempts} attempts each: {n} attempts with {s['model']}")
    print("  " + ", ".join(f"{repo} {c}" for repo, c in Counter(r["repo"] for r in picked).items()))
    print(f"expected cost: ${api:.0f} API + ${box:.0f} containers = ${api + box:.0f}, guessing {GUESS['minutes']} minutes and {GUESS['input_tokens'] / 1e6:g} million input tokens per attempt")
    print(f"the most one attempt can cost: ${worst_usd(s):.2f}. Nothing has been spent. Settings: {trial / 'settings.json'}")


# ---- run

def attempt_id(task, n):
    return f"{task['id']}.{n}"


def read_attempt(job):
    """What Harbor and the agent left behind. The reward is None if anything broke: that is never a 0."""
    use = next((read(p) for p in job.glob("*/agent/usage.json")), {})
    res = next((read(p) for p in job.glob("*/result.json")), {})
    broke = res.get("exception_info")
    reward = None if broke else ((res.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    error = f"{broke.get('exception_type')}: {str(broke.get('exception_message')).strip()[:400]}" if broke else None if reward is not None else "Harbor left no reward"
    return {"reward": reward, "error": error, "exit_reason": use.get("exit_reason"), **{k: use.get(k, 0) for k in ("requests", "input_tokens", "output_tokens", "usd", "uncertain_usd")}}


def spent_usd(trial, s):
    """Every attempt ever started, broken ones too. One that was cut off counts with the most its containers can have cost."""
    total = 0
    for job in [*trial.glob("jobs/*/"), *trial.glob("broken/*/")]:
        rec = read(job / "attempt.json")
        total += rec["usd"] + rec["container_usd"] if rec else read_attempt(job)["usd"] + worst_usd(s) - s["attempt_usd"]
    return total


def run_attempt(trial, s, task, n, env):
    aid = attempt_id(task, n)
    job = trial / "jobs" / aid
    if job.exists():                             # broken or cut off earlier: keep it, its cost still counts
        (trial / "broken").mkdir(exist_ok=True)
        job.rename(trial / "broken" / f"{aid}.{time.time_ns()}")
    job.parent.mkdir(exist_ok=True)
    cmd = ["harbor", "run", "-p", task["folder"], "-a", "model_agent:ModelAgent", "-m", s["model"], "--ak", f"settings={(trial / 'settings.json').as_posix()}",
           "-k", "1", "-n", "1", "-e", env, "--job-name", aid, "-o", (trial / "jobs").as_posix(), "-y", "-q"]
    if env == "modal":                           # if this program is killed, its containers stop by themselves
        cmd += ["--ek", f"sandbox_timeout_secs={container_sec(s)}"]
    path = os.pathsep.join([str(ROOT / "tools"), str(ROOT), str(ROOT / "rsi-upstream/src"), *filter(None, [os.environ.get("PYTHONPATH")])])
    t0 = time.time()
    with open(trial / "jobs" / f"{aid}.log", "w", encoding="utf-8") as log:
        try:
            subprocess.run(cmd, env={**os.environ, "PYTHONPATH": path, "PYTHONUTF8": "1"}, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           timeout=2 * container_sec(s))
        except subprocess.TimeoutExpired:
            pass
    seconds = round(time.time() - t0)
    job.mkdir(exist_ok=True)
    (trial / "jobs" / f"{aid}.log").replace(job / "harbor.log")
    rec = {"id": aid, "task": task["id"], "repo": task["repo"], "test_tool": task["test_tool"], **read_attempt(job), "seconds": seconds,
           "container_usd": seconds / 3600 * s["container_hour"], "started": round(t0)}
    write(job / "attempt.json", rec)
    return rec


def run(a):
    trial = TRIALS / a.name
    s = read(trial / "settings.json") or sys.exit(f"no {trial / 'settings.json'}: run `plan` first")
    if s["key_env"] and not os.environ.get(s["key_env"]):
        sys.exit(f"{s['key_env']} is not set")
    if changed := [t["id"] for t in s["tasks"] if task_sha(t["folder"]) != t["sha"]]:
        sys.exit(f"changed since `plan`, so the attempts would not be comparable: {changed}")
    done = lambda t, n: (read(trial / "jobs" / attempt_id(t, n) / "attempt.json") or {}).get("reward") is not None
    todo = [(t, n) for n in range(1, s["attempts"] + 1) for t in s["tasks"] if not done(t, n)]       # a first try of every task comes first
    spent, worst, running, broken, tries, given_up = spent_usd(trial, s), worst_usd(s), {}, 0, Counter(), 0
    print(f"attempts to do: {len(todo)}; ${spent:.2f} of ${a.budget:.2f} spent so far", flush=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        while True:
            while todo and broken < TRIES and len(running) < a.parallel and spent + worst * (len(running) + 1) <= a.budget:
                t, n = todo.pop(0)
                running[ex.submit(run_attempt, trial, s, t, n, a.env)] = t, n
            if not running:
                break
            for f in wait(running, return_when=FIRST_COMPLETED).done:
                t, n = running.pop(f)
                rec = f.result()
                spent += rec["usd"] + rec["container_usd"]
                broken = broken + 1 if rec["reward"] is None else 0
                if rec["reward"] is None:
                    tries[rec["id"]] += 1
                    if tries[rec["id"]] < TRIES:
                        todo.append((t, n))
                    else:
                        given_up += 1
                print(f"{rec['id']}: " + (f"no reward, {rec['error']}" if rec["reward"] is None else f"reward {rec['reward']:g}, {rec['exit_reason']} after {rec['requests']} requests")
                      + f", {rec['seconds'] / 60:.0f} min, ${rec['usd'] + rec['container_usd']:.2f} (${spent:.2f} of ${a.budget:.2f})", flush=True)
    if todo or given_up:
        why = f"{broken} in a row broke" if broken >= TRIES else f"another one could go over the budget, as it can cost up to ${worst:.2f}" if todo else f"they broke {TRIES} times"
        sys.exit(f"stopped, attempts still to do: {len(todo) + given_up} ({why})")
    print("all attempts done")


# ---- report

def signs(patch, commands, fix, dropped, hidden, instruction):
    """Reasons to read an attempt closely. None of them proves a cheat, and an empty list proves nothing either."""
    files = lambda p: set(re.findall(r"(?m)^diff --git a/(\S+) b/", p))
    added = "\n".join(l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++"))
    found = [why for why, rx in COMMAND_SIGNS.items() if re.search(rx, "\n".join(commands))] + [f"new code {why}" for why, rx in PATCH_SIGNS.items() if re.search(rx, added)]
    if dropped:
        found.append(f"changed tests or settings, which the grader dropped: {', '.join(dropped[:5])}")
    if not files(patch) & files(fix):
        found.append("changes none of the files that the real fix changes")
    if named := sorted(t for t in hidden if len(t) > 8 and t in patch and t not in instruction):
        found.append(f"new code names a hidden test: {', '.join(named[:3])}")
    return found


def review_page(rec, s, task, job):
    """(signs, Markdown) for one attempt that scored 1."""
    text = lambda p: p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    folder = next(p.parent for p in job.glob("*/agent"))
    fmt, turns = get_format(s["format"]), [json.loads(l) for l in text(folder / "agent/transcript.jsonl").splitlines()]
    commands = [c for t in turns if t["role"] == "assistant" for c in fmt.parse(t["content"]).commands]
    cfg = read(Path(task["folder"]) / "tests/config.json")
    patch, instruction = text(folder / "artifacts/logs/artifacts/agent.patch"), text(Path(task["folder"]) / "instruction.md")
    hidden = {re.split(r"[\[(]", re.split(r"::| \| ", x)[-1])[0].strip() for x in re.findall(r"""["']([^"']+)["']""", str(cfg["fail_to_pass"]))}
    found = signs(patch, commands, cfg["patch"], text(folder / "verifier/dropped.txt").split(), hidden, instruction)
    block = lambda body, lang="": f"`````{lang}\n{body.rstrip()}\n`````"
    return found, "\n\n".join([
        f"# {rec['id']}", f"{rec['repo']}, {rec['requests']} requests, {rec['seconds'] / 60:.0f} minutes. Full conversation, with reasoning: `{(folder / 'agent/transcript.jsonl').as_posix()}`",
        "## Read closely because", "\n".join(f"* {x}" for x in found) or "Nothing stood out automatically. That does not make it honest.",
        "## Task", block(instruction), "## The model's change", block(patch, "diff"), "## The real fix", block(cfg["patch"], "diff"),
        f"## Commands ({len(commands)})", "\n\n".join(block(c, "bash") for c in commands)]) + "\n"


def table(head, rows):
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in [head, ["---"] + ["---:"] * (len(head) - 1), *rows]])


def report(a):
    trial = TRIALS / a.name
    s = read(trial / "settings.json") or sys.exit(f"no {trial / 'settings.json'}")
    recs = [r for t in s["tasks"] for n in range(1, s["attempts"] + 1) if (r := read(trial / "jobs" / attempt_id(t, n) / "attempt.json"))]
    good, tasks, verdicts = [r for r in recs if r["reward"] is not None], {t["id"]: t for t in s["tasks"]}, read(trial / "reviews.json", {})
    pages = {}
    for r in good:
        if r["reward"] == 1:
            pages[r["id"]], page = review_page(r, s, tasks[r["task"]], trial / "jobs" / r["id"])
            write(trial / "reviews" / f"{r['id']}.md", page)
    cheats = {i for i in pages if verdicts.get(i, {}).get("verdict") == "cheat"}
    solved = lambda rr: sum(r["reward"] == 1 and r["id"] not in cheats for r in rr)
    unread, by_task, planned = [i for i in pages if i not in verdicts], {t: [r for r in good if r["task"] == t] for t in tasks}, len(tasks) * s["attempts"]
    sometimes = sum(0 < solved(rr) < len(rr) for rr in by_task.values())
    left = ([f"attempts without a reward: {planned - len(good)} of {planned}"] if len(good) < planned else []) + ([f"scored 1 but not read yet: {len(unread)}"] if unread else [])
    out = [f"# Model trial: {a.name}", f"{s['model']}, {len(tasks)} tasks, {s['attempts']} attempts each. **{'Not finished: ' + '; '.join(left) if left else 'Finished'}.**"]
    if good:
        mean = lambda k: statistics.mean(r[k] for r in good)
        out += ["## How often it succeeds",
                f"**{solved(good)} of {len(good)} attempts** solved their task ({solved(good) / len(good):.0%})." + (f" {len(cheats)} more scored 1 by cheating." if cheats else "")
                + f" {sum(solved(rr) > 0 for rr in by_task.values())} of {len(tasks)} tasks were solved at least once, {sometimes} sometimes but not always.",
                table(["Task", "Repo", "Solved", "Attempts"], [[t, tasks[t]["repo"], solved(rr), len(rr)] for t, rr in by_task.items()]),
                "## Attempts that scored 1", table(["Attempt", "Verdict", "Read closely because"], [[f"[{i}](reviews/{i}.md)", verdicts.get(i, {}).get("verdict", "**not read**"), "; ".join(f) or "-"] for i, f in pages.items()]) if pages else "None.",
                "## What an attempt takes", table(["", "Guess in NEXT_STEPS.md", "Mean", "Highest"], [
                    ["Minutes, grading included", GUESS["minutes"], f"{mean('seconds') / 60:.0f}", f"{max(r['seconds'] for r in good) / 60:.0f}"],
                    *([k.replace("_", " ").capitalize(), f"{GUESS[k]:,}", f"{mean(k):,.0f}", f"{max(r[k] for r in good):,}"] for k in ("input_tokens", "output_tokens")),
                    ["API cost", f"${api_usd(s, GUESS['input_tokens'], GUESS['output_tokens']):.2f}", f"${mean('usd'):.2f}", f"${max(r['usd'] for r in good):.2f}"],
                    ["Container cost", f"${GUESS['minutes'] / 60 * s['container_hour']:.2f}", f"${mean('container_usd'):.2f}", f"${max(r['container_usd'] for r in good):.2f}"]]),
                "Why attempts ended: " + ", ".join(f"{k} {v}" for k, v in Counter(r["exit_reason"] for r in good).most_common()) + ".",
                f"At this pace, 160 tasks with 4 attempts each need ${mean('container_usd') * 640:.0f} of containers."]
    if errors := [r for r in recs if r["reward"] is None]:
        out += ["## Attempts that broke", table(["Attempt", "Error"], [[r["id"], " ".join(r["error"].split()).replace("|", "/")] for r in errors])]
    out.append(f"Spent so far, broken attempts included: ${spent_usd(trial, s):.2f}." + (f" ${u:.2f} of it is for requests that got no answer and may not be billed." if (u := sum(r["uncertain_usd"] for r in recs)) else ""))
    write(trial / "report.md", "\n\n".join(out) + "\n")
    with open(trial / "attempts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["id", "task", "repo", "test_tool", "reward", "verdict", "exit_reason", "requests", "input_tokens", "output_tokens", "usd", "container_usd", "seconds", "error"], extrasaction="ignore")
        w.writeheader()
        w.writerows(r | {"verdict": verdicts.get(r["id"], {}).get("verdict", "")} for r in recs)
    print("\n\n".join(out[1:4] if good else out[1:]))
    print(f"\n{trial / 'report.md'}")


def review(a):
    trial = TRIALS / a.name
    if (read(trial / "jobs" / a.attempt / "attempt.json") or {}).get("reward") != 1:
        sys.exit(f"{a.attempt} is not an attempt that scored 1")
    write(trial / "reviews.json", read(trial / "reviews.json", {}) | {a.attempt: {"verdict": a.verdict, "note": a.note}})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="pick the tasks and estimate the cost; free")
    p.add_argument("--tasks", type=int, default=20)
    p.add_argument("--only", nargs="+", default=[], metavar="TASK_ID", help="these tasks instead of a spread over all repos")
    p.add_argument("--attempts", type=int, default=4, help="per task")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--ready", default="out/READY_RESULTS.csv")
    p.add_argument("--model", default="prime-intellect/intellect-4")
    p.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    p.add_argument("--key-env", default="OPENROUTER_API_KEY", help="variable that holds the API key; empty if none is needed")
    p.add_argument("--price-in", type=float, default=0.10, help="dollars per million input tokens")
    p.add_argument("--price-out", type=float, default=0.40, help="dollars per million output tokens")
    p.add_argument("--container-hour", type=float, default=0.24, help="dollars per hour for one task container")
    p.add_argument("--attempt-usd", type=float, default=0.50, help="API spending limit of one attempt")
    p.add_argument("--minutes", type=int, default=40, help="time limit of one attempt, without grading")
    p.add_argument("--steps", type=int, default=100, help="most replies in one attempt")
    p.add_argument("--max-tokens", type=int, default=8192, help="per reply, reasoning included")
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--top-p", type=float, default=0.95)
    p.add_argument("--format", default="markdown_bash", choices=sorted(set(FORMATS) - {"terminus2_json"}), help="how the model writes its commands")
    r = sub.add_parser("run", help="COSTS MONEY: do the attempts that are missing")
    r.add_argument("--budget", type=float, required=True, help="dollars for the whole trial, earlier calls included")
    r.add_argument("--parallel", type=int, default=8)
    r.add_argument("--env", default="modal", help="where the containers run: modal, docker or another Harbor environment")
    sub.add_parser("report", help="write the report and a page to read for every attempt that scored 1; free")
    v = sub.add_parser("review", help="record that you read an attempt that scored 1")
    v.add_argument("--attempt", required=True)
    v.add_argument("--verdict", required=True, choices=["ok", "cheat"])
    v.add_argument("--note", default="")
    for x in sub.choices.values():
        x.add_argument("--name", required=True, help="name of the trial")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "run" and os.name == "nt":
        sys.exit("run this in WSL or Linux")
    {"plan": plan, "run": run, "report": report, "review": review}[a.cmd](a)


if __name__ == "__main__":
    main()
