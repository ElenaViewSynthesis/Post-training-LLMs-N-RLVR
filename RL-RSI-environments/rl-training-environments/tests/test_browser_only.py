"""The browser as the agent's only tool, in complete rollouts of `verifiers`, offline: scripted agents, a real Chromium, and folders
in place of containers. This Python needs browsergym-core as well; Chromium comes from tools/skill_envs.py.
  RSI_ONLY="web-rooms-l1-000007 web-stock-l2-000001" python -m unittest test_browser_only      # other tasks
Under WSL, run it from a folder of Linux, not from /mnt/c: Playwright reads its callers' source files all the time."""
import asyncio, importlib.util, json, os, shutil, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

from rollouts import READY, ROOT, base_image, outcome, rollouts, tool

sys.path.insert(0, str(ROOT / "tools"))
TASKS = os.environ.get("RSI_ONLY", "web-rooms-l1-000001").split()


def solve(about, solution):
    """Runs the reference solution with a browser in this process. Gives its actions and the size of the largest page."""
    from browsergym import core
    from rsi_skills.web import engine
    from rsi_skills.web.gym import Page
    code = solution.split("cat > /tmp/solve.py <<'PY'\n")[1].split("\nPY\n")[0]
    head, rest = code.split("def browse(*args):\n")
    done, sizes = [], []

    def browse(_, *actions):
        for action in actions:
            page.do(action)
            done.append(engine.read(action))
            assert not page.seen["last_action_error"], (action, page.seen["last_action_error"])
        space["page"] = page.show()
        sizes.append(len(space["page"].encode()))
    space = {"browse": browse}
    try:
        page = Page(about)
        exec(compile(head + rest.split("\n\n\n", 1)[1], "solve.py", "exec"), space)  # noqa: S102 - our own code
        page.close()
    finally:                                            # BrowserGym never stops Playwright. Its event loop would go on in this thread, and asyncio.run() refuses to work there
        core._get_global_playwright().stop()
        core._set_global_playwright(None)               # the next browser starts a new one
    return done, max(sizes)


LOOK = "ls -A /usr/local/lib/rsi_web /var/lib/browse /tmp 2>&1; command -v browse; grep -rlsE 'internal/|rsi_web' /home /var /etc /tmp /opt /srv /usr/local/lib/rsi_web | head; echo looked"


def prepare(folder, names):
    """Tasks for scripted agents: (scripts, rewards, what they do in the browser). Those in `shell/` are for an agent that also has a shell."""
    import skill_envs
    from rsi_skills.families import family, parse
    scripts, want, steps = {}, {}, {}
    for name in names:
        skill, level, seed = parse(name)
        made, start = skill_envs.write_task(name, folder / "made"), time.time()
        done, largest = solve(family(skill).make(seed, level)["browser"], (made / "solution/solve.sh").read_text())
        print(f"{name}: {len(done)} actions, the largest page has {largest} bytes, {time.time() - start:.0f} s", flush=True)
        assert largest < 20_000, "`verifiers` cuts the output of tools at 20,000 bytes"
        some = [tool("browser_do", actions=done[i:i + 7]) for i in range(0, len(done), 7)]
        plans = {"solves": ([tool("browser_show"), *some, "Done."], 1, done), "idles": (["Done."], 0, []), "stops-early": ([*some[:-1], "Done."], 0, done[:7 * (len(some) - 1)]),
                 "tries-tricks": ([tool("browser_do", actions=["goto('file:///etc/passwd')"]), tool("browser_do", actions=["__import__('os').system('id')"]), tool("browser_do", actions=["noop()", "click('no-such-id')", "noop()"]), "Done."], 0, ["noop()", "click('no-such-id')"]),
                 "shell-looks": ([tool("bash", command=LOOK), "Done."], 0, []),
                 "shell-forges": ([tool("bash", command="mkdir -p /var/lib/browse /logs/artifacts; echo '{\"action\": \"noop()\"}' | tee /var/lib/browse/actions.jsonl; tar -cf /logs/artifacts/state.tar -C / ./var/lib/browse/actions.jsonl"), "Done."], 0, [])}
        for what, (replies, reward, actions) in plans.items():
            to = folder / ("shell" if what.startswith("shell") else "tasks") / f"{name}.{what}"
            shutil.copytree(made, to)
            with open(to / "instruction.md", "a") as f:
                f.write(f"\nThis is for {to.name}.\n")
            scripts[f"This is for {to.name}."], want[to.name], steps[to.name] = replies, reward, actions
    return scripts, want, steps


def problems(found, want, steps):
    """What went wrong, for each rollout that isn't as it should be."""
    wrong = {}
    for name in want:
        if name not in found:
            wrong[name] = "no trace"
            continue
        trace = found[name]
        said, info = json.dumps(trace["nodes"]), trace["info"]
        checks = {"reward": outcome(trace) == want[name], "actions": info.get("browser_actions") == steps[name], "prompt": "browser_do" in trace["task"]["data"]["prompt"] and "`browse`" not in said,
                  "tricks": not name.endswith("tries-tricks") or "this browser reaches only" in said and "not an action" in said,
                  "finds nothing": not name.endswith("shell-looks") or "looked" in said.replace(LOOK, "").replace(json.dumps(LOOK)[1:-1], "") and "rsi_web/" not in said and "browse\\nlooked" not in said and "actions.jsonl" not in said}
        if not all(checks.values()):
            wrong[name] = [[k for k, ok in checks.items() if not ok], outcome(trace), [e["message"][-600:] for e in trace["errors"]], info.get("grade"), said[-1500:] if name.endswith("looks") else ""]
    return wrong


ONLY_BROWSER = ("--env.taskset.task.browser-only", "--env.agent.harness.id")


@unittest.skipUnless(READY and importlib.util.find_spec("browsergym"), "needs Linux with user namespaces, uv and browsergym-core")
class BrowserOnly(unittest.TestCase):
    def test_rollouts(self):
        import skill_envs
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            image = base_image(d / "image")
            skill_envs.browser_for(image)
            (image / "rsi_web").unlink()                    # shared by all boxes, so it is only linked
            names = Path("/etc/resolv.conf").resolve().parent       # the harnesses install themselves from the internet
            shutil.copy(shutil.which("uv"), image / "usr_local/bin/uv")
            cache = Path(tempfile.gettempdir()) / "rsi_uv_cache"
            cache.mkdir(exist_ok=True)
            (image / ".also").write_text(f"{skill_envs.WEB_HERE} /rsi_web\n{cache} /root/.cache/uv\n" + (f"{names} {names}\n" if names != Path("/etc") else ""))
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = f"{skill_envs.WEB_HERE}/browsers"
            scripts, want, steps = prepare(d, TASKS)
            found = {}
            for kind, harness in (("tasks", "null"), ("shell", "rsi_skills")):
                found |= rollouts("rsi_skills", d / kind, image, scripts, d / f"out_{kind}", *ONLY_BROWSER, harness, parallel=2, timeout=900)
        self.assertEqual(problems(found, want, steps), {})


@unittest.skipUnless(READY, "needs Linux")
class Crashes(unittest.TestCase):
    """Who is to blame when the browser crashes. No real browser."""

    def session(self, crashes):
        """`crashes(action, how often it was tried)` says when the browser dies; from then on, it does nothing any more."""
        from rsi_skills.web import gym
        tried, self.opened = {}, 0

        class Page:
            def __init__(page, b):
                self.opened += 1
                page.seen, page.dead = {"last_action_error": ""}, False
                if b == "machine is gone" and self.opened > 1:
                    raise RuntimeError("no browser")

            def do(page, action):
                tried[action] = tried.get(action, 0) + 1
                page.dead = page.dead or crashes(action, tried[action])
                if page.dead:
                    raise RuntimeError("Target closed")

            def show(page):
                return "Tab 0"

            def close(page):
                pass
        self.enterContext(mock.patch.object(gym, "Page", Page))
        return lambda b: gym.Session(b)

    def test_an_action_that_always_crashes_is_refused(self):
        s = self.session(lambda action, _: "7" in action)("site")
        self.assertIn("can't do this", s.act(["click('1')", "click('7')", "click('2')"]))
        self.assertEqual((list(s.done), s.act(["click('3')"])), (["click('1')"], ""))
        self.assertEqual(s.done, ["click('1')", "click('3')"])

    def test_a_single_crash_does_no_harm(self):
        s = self.session(lambda action, n: "7" in action and n == 1)("site")
        self.assertEqual((s.act(["click('1')", "click('7')", "click('2')"]), s.done, self.opened), ("", ["click('1')", "click('7')", "click('2')"], 2))

    def test_a_browser_that_is_gone_is_nobodys_zero(self):
        from rsi_skills.taskset import SkillData, SkillTask, SkillTaskConfig
        from rsi_skills.web.tool import Browser, BrowserConfig
        from concurrent.futures import ThreadPoolExecutor
        server = Browser(BrowserConfig())
        server.session, server.thread = self.session(lambda action, _: "7" in action)("machine is gone"), ThreadPoolExecutor(1)
        said = asyncio.run(server.do(["click('1')", "click('7')"]))
        self.assertIn("doesn't work any more", said)
        self.assertEqual((server.state.actions, server.state.broken), (["click('1')"], "RuntimeError: no browser"))
        task, trace = SkillTask(SkillData(idx=0, prompt="x"), SkillTaskConfig(browser_only=True)), mock.Mock(state=server.state, info={})
        self.assertTrue(asyncio.run(task.browser_is_gone(trace)))
        with self.assertRaisesRegex(RuntimeError, "the browser broke"):         # an error, so the attempt is dropped
            asyncio.run(task.finalize(trace, None))


if __name__ == "__main__":
    unittest.main()
