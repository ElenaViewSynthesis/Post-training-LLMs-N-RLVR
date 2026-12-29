"""Let a real model try the browser tasks and report how often it succeeds: step 2d in docs/NEXT_STEPS.md. No containers, no GPUs.

  python tools/run_web_model.py run    --name first --budget 5 [--levels 1 2 3] [--attempts 4] [--parallel 3]     # COSTS MONEY: the model's API
  python tools/run_web_model.py report --name first                              # report.md and attempts.csv; free

Needs Linux, `browsergym-core==0.14.3` with its Chromium, and the API key in the environment (OPENROUTER_API_KEY unless --key-env says
otherwise). tools/run_web_model_modal.py does the same on Modal.

The model gets what an agent gets in training: the goal, the page as a tree of elements, and the actions that the grader accepts. It has no
shell, so it can't look at the site's files. Only the latest page stays in the conversation, because pages would fill it. An attempt ends
when the model says that it is done. Then a second browser does all actions again, as the grader does, and has to come to the same result.

Every attempt is a program of its own and is kept in out/web_trial/<name>/attempts/<task>.<n>/:
  transcript.jsonl  every message   usage.json  tokens and cost   actions.jsonl  what was done in the browser   attempt.json  the result

--budget is a limit in dollars for the whole trial, over all calls. An attempt only starts if the money spent, plus the most that all
running attempts can still cost, stays below it. An attempt that broke (API down, browser gone) has no reward, never counts as 0, and is done
again: up to 3 tries per call, and 3 in a row stop the run. What is finished isn't done again.
"""
import argparse, csv, json, os, re, statistics, subprocess, sys, time, types
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "rl-training-environments/src/rsi_skills"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "rsi-upstream/src")]
if "rsi_skills" not in sys.modules:                 # the package itself needs `verifiers`, these parts don't
    sys.modules["rsi_skills"] = types.ModuleType("rsi_skills")
    sys.modules["rsi_skills"].__path__ = [str(PACKAGE)]
from metered import MeteredClient, Stop  # noqa: E402
from rsi_skills.families import name_of  # noqa: E402

TRIALS, TRIES = Path("out/web_trial"), 3
SKILLS = ("web-stock", "web-claims", "web-inbox", "web-rooms", "web-accounts")
LEFT_OUT = "[The page at that time is left out.]"
SYSTEM = """You work in a web browser for somebody. You see each page as a tree of its elements. The id in brackets, such as [a12], belongs to an element and is what actions need. Ids can change when the page changes.

Answer with a short thought and then one block with the next actions, one per line:

```
fill('12', 'Smith')
click('14')
```

The actions are:

click(id)   dblclick(id)   hover(id)   focus(id)   clear(id)   press(id, "Enter")   drag_and_drop(from_id, to_id)
fill(id, "text")   select_option(id, "option")
goto("http://...")   go_back()   go_forward()   new_tab()   tab_focus(number)   tab_close()   noop()
send_msg_to_user("text")

They are done one after the other, up to the first that fails, and then you see the new page. Give only one if you need to see its result first. You see only the latest page, so write down in your thought what you will need later. The browser reaches only the sites of this task, and does at most 400 actions.

You are signed in already. When everything is done, and not before, send a message to the user with send_msg_to_user. That ends your work; nobody answers it."""


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    part.replace(path)


# ---- one attempt, in a program of its own

def actions_in(text):
    """The lines of the last code block, or None."""
    blocks = re.findall(r"```[a-z]*\n(.*?)```", text, re.S)
    lines = [line.strip() for line in blocks[-1].splitlines() if line.strip() and not line.strip().startswith("#")] if blocks else []
    return lines or None


def attempt(folder, task, s):
    from rsi_skills.web.gym import Session, about, judge
    b = about(task)
    right = judge(b)
    session = Session(b)
    client = MeteredClient(folder, base_url=s["base_url"], model=s["model"], api_key=os.environ.get(s["key_env"]) or "none", price_in=s["price_in"], price_out=s["price_out"],
                           max_usd=s["attempt_usd"], deadline=time.time() + s["minutes"] * 60)
    talk, shown = [{"role": "system", "content": SYSTEM}], []

    def say(text):
        for message, before in shown[-1:]:          # its page is in the transcript already
            message["content"] = f"{before}\n\n{LEFT_OUT}"
        talk.append({"role": "user", "content": f"{text}\n\n{session.show()}"})
        shown.append((talk[-1], text))

    say(f"{b['goal']}\n\nThis is the page now:")
    why, without = "steps", 0
    try:
        for _ in range(s["steps"]):
            reply = client.chat(talk, temperature=s["temperature"], top_p=s["top_p"], max_tokens=s["max_tokens"])
            talk.append({"role": "assistant", "content": reply.text})
            todo = actions_in(reply.text)
            if not todo:
                without += 1
                if without == 3:
                    why = "no_actions"
                    break
                say("error: there is no block with actions in your answer" + (", because it was too long and was cut off." if reply.finish_reason == "length" else "."))
                continue
            without, last = 0, next((i for i, a in enumerate(todo) if a.startswith("send_msg_to_user(")), None)
            before = len(session.done)
            wrong = session.act(todo[:last])
            with open(folder / "actions.jsonl", "a", encoding="utf-8") as f:
                f.writelines(json.dumps({"action": a}) + "\n" for a in session.done[before:])
            failed = wrong or len(session.done) > before and session.page.seen["last_action_error"]
            if last is not None and not failed:     # after an action that failed, the message waits: the model hasn't seen that yet
                why = "done"
                break
            say(f"error: {wrong}" if wrong else "The page after your actions:")
    except Stop as stop:
        why = str(stop)
    client.log(talk)
    client.save(exit_reason=why)
    state = session.state()
    session.page.close()
    again = Session(b, session.done)                # the grader's view: a new browser, an untouched site, the same actions
    same = again.state() == state
    again.page.close()
    if not same:
        raise RuntimeError("the actions, done again, lead to another state")
    # As in training: whoever runs out of turns, time or money gets nothing, even if the site happens to be right.
    return {"reward": float(why == "done" and right(state)), "exit_reason": why, "site_is_right": bool(right(state)), "site_is_untouched": state == b["site"], "actions": len(session.done)}


# ---- run

def spent(trial, s):
    """Every attempt ever started, broken ones too. One that runs or was cut off counts with the most it can cost."""
    return sum(rec["usd"] if (rec := read(f / "attempt.json")) else s["attempt_usd"] for kind in ("attempts", "broken") for f in trial.glob(f"{kind}/*/"))


def make_room(trial, task, n):
    folder = trial / "attempts" / f"{task}.{n}"
    if folder.exists():                             # broken or cut off earlier: keep it, its cost still counts
        (trial / "broken").mkdir(exist_ok=True)
        folder.rename(trial / "broken" / f"{folder.name}.{time.time_ns()}")
    folder.mkdir(parents=True)


def run_attempt(trial, s, task, n):
    folder = trial / "attempts" / f"{task}.{n}"
    t0, result, error = time.time(), {}, None
    with open(folder / "log.txt", "w") as log:
        try:
            p = subprocess.run([sys.executable, __file__, "attempt", "--name", trial.name, "--task", task, "--number", str(n)], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=s["minutes"] * 60 + 900)
            result = read(folder / "result.json", {})
            error = None if p.returncode == 0 and result else (folder / "log.txt").read_text(errors="replace").strip()[-600:] or f"exit code {p.returncode}"
        except subprocess.TimeoutExpired:
            error = "the attempt hung"
    use = read(folder / "usage.json", {})
    rec = {"task": task, "number": n, "reward": None if error else result["reward"], "error": error, **({} if error else result), **{k: use.get(k, 0) for k in ("requests", "input_tokens", "output_tokens", "usd", "uncertain_usd")}, "seconds": round(time.time() - t0)}
    write(folder / "attempt.json", rec)
    return rec


def run(a):
    trial = TRIALS / a.name
    s = {k: getattr(a, k) for k in ("model", "base_url", "key_env", "price_in", "price_out", "attempts", "minutes", "steps", "attempt_usd", "max_tokens", "temperature", "top_p", "levels", "seeds", "skills")}
    if (old := read(trial / "settings.json")) and old != s:
        sys.exit(f"{trial} was started with other settings: {({k: (old.get(k), v) for k, v in s.items() if old.get(k) != v})}. Choose another --name")
    if not os.environ.get(a.key_env) and "127.0.0.1" not in a.base_url:
        sys.exit(f"{a.key_env} is not set")
    write(trial / "settings.json", s)
    everything = [(name_of(k, level, seed), n) for n in range(a.attempts) for seed in a.seeds for level in a.levels for k in a.skills]
    missing = lambda: [(t, n) for t, n in everything if (read(trial / "attempts" / f"{t}.{n}" / "attempt.json") or {}).get("reward") is None]
    todo = missing()
    tries, broken_in_a_row, running, short_of_money = defaultdict(int), 0, {}, False
    with ThreadPoolExecutor(a.parallel) as pool:
        while todo or running:
            while todo and len(running) < a.parallel and broken_in_a_row < TRIES:
                if spent(trial, s) + s["attempt_usd"] > a.budget:
                    short_of_money = not running
                    break
                t, n = todo.pop(0)
                tries[t, n] += 1
                make_room(trial, t, n)              # here, so that the next look at the money sees it
                running[pool.submit(run_attempt, trial, s, t, n)] = t, n
            if not running:
                break
            for f in wait(running, return_when=FIRST_COMPLETED).done:
                t, n = running.pop(f)
                rec = f.result()
                print(f"{t}.{n}: " + (f"BROKEN {rec['error'][-300:]}" if rec["reward"] is None else f"{rec['reward']:.0f} ({rec['exit_reason']})") + f", {rec['requests']} requests, ${rec['usd']:.4f}, {rec['seconds']} s, at most ${spent(trial, s):.2f} so far", flush=True)
                broken_in_a_row = broken_in_a_row + 1 if rec["reward"] is None else 0
                if rec["reward"] is None and tries[t, n] < TRIES:
                    todo.append((t, n))
    report(a)
    if left := missing():
        why = "the budget is used up" if short_of_money else f"{TRIES} attempts in a row broke" if broken_in_a_row >= TRIES else f"some broke {TRIES} times"
        sys.exit(f"not complete: {why}. {len(left)} attempts have no result: {', '.join(f'{t}.{n}' for t, n in left[:8])}")


# ---- report

def report(a):
    trial = TRIALS / a.name
    s, rows = read(trial / "settings.json"), [r for f in sorted(trial.glob("attempts/*/attempt.json")) if (r := read(f))]
    good = [r for r in rows if r["reward"] is not None]
    by_task = defaultdict(list)
    for r in good:
        by_task[r["task"]].append(r)
    verdict = lambda wins, n: "not enough attempts" if n < s["attempts"] else "too hard, or unclear: read the attempts" if wins == 0 else "too easy for this model" if wins == n else "right for training"
    lines = [f"# Browser tasks with {s['model']}", "", f"{len(good)} graded attempts, {len(rows) - len(good)} broken. ${spent(trial, s):.2f} for the model's API, attempts that broke included.", "",
             "| Task | Solved | Verdict | Requests | Actions | How it ended |", "|---|---:|---|---:|---:|---|"]
    for t, rs in sorted(by_task.items(), key=lambda x: (x[0].split("-l")[0], x[0])):
        wins, ends = sum(r["reward"] for r in rs), defaultdict(int)
        for r in rs:
            ends[r["exit_reason"] + ("" if r["reward"] or r["exit_reason"] != "done" else ", wrong")] += 1
        lines.append(f"| `{t}` | {wins:.0f} of {len(rs)} | {verdict(wins, len(rs))} | {statistics.median(r['requests'] for r in rs):.0f} | {statistics.median(r['actions'] for r in rs):.0f} | {', '.join(f'{n}x {e}' for e, n in ends.items())} |")
    if good:
        lines += ["", f"Per attempt: {statistics.mean(r['input_tokens'] for r in good):,.0f} tokens in, {statistics.mean(r['output_tokens'] for r in good):,.0f} out, ${statistics.mean(r['usd'] for r in good):.4f}, {statistics.median(r['seconds'] for r in good):.0f} s.",
                  "", "Four attempts are a rough measure: a task that is solved half the time still looks like \"always\" or \"never\" in one of eight cases."]
    write(trial / "report.md", "\n".join(lines) + "\n")
    with open(trial / "attempts.csv", "w", newline="", encoding="utf-8") as f:
        names = ["task", "number", "reward", "exit_reason", "site_is_right", "site_is_untouched", "actions", "requests", "input_tokens", "output_tokens", "usd", "uncertain_usd", "seconds", "error"]
        w = csv.DictWriter(f, names, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print("\n".join(lines))


def options():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "report", "attempt"])
    ap.add_argument("--name", required=True)
    ap.add_argument("--budget", type=float, help="dollars for the whole trial, earlier calls included")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--model", default="prime-intellect/intellect-4")
    ap.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--key-env", default="OPENROUTER_API_KEY")
    ap.add_argument("--price-in", type=float, default=0.10, help="dollars per million tokens")
    ap.add_argument("--price-out", type=float, default=0.40)
    ap.add_argument("--attempts", type=int, default=4)
    ap.add_argument("--levels", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--seeds", type=int, nargs="+", default=[1])
    ap.add_argument("--skills", nargs="+", default=list(SKILLS), choices=SKILLS)
    ap.add_argument("--minutes", type=float, default=40)
    ap.add_argument("--steps", type=int, default=100, help="requests per attempt")
    ap.add_argument("--attempt-usd", type=float, default=0.25)
    ap.add_argument("--max-tokens", type=int, default=8192, help="per reply, reasoning included")
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--task")
    ap.add_argument("--number", type=int)
    return ap


def main():
    a = options().parse_args()
    if a.cmd == "attempt":
        trial = TRIALS / a.name
        folder = trial / "attempts" / f"{a.task}.{a.number}"
        write(folder / "result.json", attempt(folder, a.task, read(trial / "settings.json")))
    elif a.cmd == "report":
        report(a)
    elif a.budget is None:
        sys.exit("--budget is needed")
    else:
        run(a)


if __name__ == "__main__":
    main()
