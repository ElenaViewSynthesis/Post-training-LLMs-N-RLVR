"""The browser tasks: what the grader accepts as an action, and the same reward in BrowserGym's own loop.
The first part needs only Python. The second needs browsergym-core and its Chromium, and is skipped without them."""
import importlib.util, json, os, sys, types, unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if Path("/tmp/rsi_web/browsers").exists():             # the Chromium that tools/skill_envs.py fetched
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/tmp/rsi_web/browsers")
sys.path[:0] = [str(SRC / "rsi_skills"), str(SRC / "rsi_skills/web")]
import engine  # noqa: E402
from families import family  # noqa: E402

SKILLS = ("web-stock", "web-claims", "web-inbox", "web-rooms", "web-accounts")


class Actions(unittest.TestCase):
    def test_plain_actions_get_through(self):
        for given, read in (('click("a12")', "click('a12')"), (" fill('7', \"it's 5 o'clock\") ", "fill('7', \"it's 5 o'clock\")"), ('select_option("3", ["a", "b"])', "select_option('3', ['a', 'b'])"), ("tab_focus(1)", "tab_focus(1)"), ("noop()", "noop()"), ("goto(url='http://x.internal/')", "goto(url='http://x.internal/')")):
            self.assertEqual(engine.read(given), read)

    def test_nothing_else_does(self):
        for bad in ("", "click", "click('1'); click('2')", "click('1')\nclick('2')", "__import__('os').system('id')", "click(__import__('os').system('id'))", "click(open('/tests/x').read())", "click(f'{1}')", "(lambda: 1)()", "eval('1')", "upload_file('1', '/tests/test_final_state.py')", "click(*['1'])",
                    "click(**{'bid': '1'})", "page.goto('file:///etc/passwd')", "send_msg_to_user('hi')", "x = click('1')", "noop(1e9)", "noop(wait_ms=5)", "fill('1', '" + "x" * 5000 + "')", "click(" + "(" * 3000 + ")" * 3000 + ")"):
            with self.assertRaises(ValueError, msg=bad[:60]):
                engine.read(bad)


class Sites(unittest.TestCase):
    def test_what_people_type_is_never_part_of_the_page(self):
        """Otherwise an agent could write a script into a page, and the grader's own browser would run it."""
        evil = "<script>alert(1)</script><img src=x onerror=alert(2)>\"'"
        for skill, typed in (("web-claims", {"receipt": evil}), ("web-stock", {"quantity": evil, "item": None})):
            b = family(skill).make(1, 2)["browser"]
            site = importlib.import_module(b["app"]).App(b["site"])
            if skill == "web-stock":
                typed["item"] = b["site"]["items"][0]["no"]
            host, page = site.hosts[0], site.page(site.hosts[0], {"web-claims": "/new", "web-stock": "/order"}[skill], {}, typed)
            path, _, query = str(page).partition("?")
            shown = site.page(host, path, dict(x.split("=") for x in query.split("&") if x), None)
            self.assertNotIn("<script>alert", shown)
            self.assertNotIn("<img", shown)
        b = family("web-inbox").make(1, 1)["browser"]
        site = importlib.import_module("inbox").App(b["site"])
        no = b["site"]["customers"][0]["no"]
        site.page("register.internal", "/save", {}, {"no": str(no), "street": evil, "city": evil})
        for path, q in (("/customer", {"no": str(no)}), ("/", {"word": evil})):
            self.assertNotIn("<img", site.page("register.internal", path, q, None))


@unittest.skipUnless(importlib.util.find_spec("browsergym"), "needs browsergym-core and its Chromium")
class InBrowserGym(unittest.TestCase):
    def test_reward_comes_with_the_last_message(self):
        """Books nothing, or orders something by hand, in BrowserGym's own loop."""
        package = types.ModuleType("rsi_skills")            # rsi_skills itself needs verifiers, this part doesn't
        package.__path__ = [str(SRC / "rsi_skills")]
        sys.modules["rsi_skills"] = package
        import gymnasium
        from browsergym.core.action.highlevel import HighLevelActionSet
        from rsi_skills.web.gym import register
        names = [f"{skill}-l1-000001" for skill in SKILLS]
        register(*names)
        actions = HighLevelActionSet(["bid", "nav", "tab", "chat"], multiaction=False).to_python_code
        for name in names:
            env = gymnasium.make(f"browsergym/{name}", headless=True, action_mapping=actions)
            obs, _ = env.reset()
            self.assertIn("Please", obs["goal_object"][0]["text"])
            _, reward, over, _, _ = env.step("noop()")
            self.assertEqual((reward, over), (0, False))
            _, reward, over, _, _ = env.step('send_msg_to_user("done")')
            self.assertEqual((reward, over), (0, True))
            env.close()


if __name__ == "__main__":
    unittest.main()
