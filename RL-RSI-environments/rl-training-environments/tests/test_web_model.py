"""The trial of the browser tasks with a model (tools/run_web_model.py), offline: a scripted model, a real Chromium, no cost.
Needs browsergym-core in this Python; Chromium comes from tools/skill_envs.py."""
import importlib.util, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

from rollouts import MODEL_IS_DOWN, READY, ROOT, FakeModel, base_image

KEY = "sk-secret-of-the-test"
FENCE = "I do the next steps.\n\n```\n%s\n```"


@unittest.skipUnless(READY and importlib.util.find_spec("browsergym"), "needs Linux with user namespaces, uv and browsergym-core")
class Trial(unittest.TestCase):
    def test_the_whole_trial(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import skill_envs
        from rsi_skills.families import family
        from test_browser_only import solve
        if not (skill_envs.WEB_HERE / "ready").exists():
            with tempfile.TemporaryDirectory() as image:
                skill_envs.browser_for(base_image(Path(image)))         # it adds the browser to an image, so there has to be one
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = f"{skill_envs.WEB_HERE}/browsers"
        made = {k: family(k).make(1, 1) for k in ("web-rooms", "web-stock", "web-claims", "web-inbox", "web-accounts")}
        done, _ = solve(made["web-rooms"]["browser"], made["web-rooms"]["solution"])
        steps = ["\n".join(done[i:i + 5]) for i in range(0, len(done), 5)]
        plans = {"web-rooms": [FENCE % "click('no-such-id')\nsend_msg_to_user('too early')", *[FENCE % s for s in steps[:-1]], FENCE % f"{steps[-1]}\nsend_msg_to_user('It is booked.')"],     # right, after a mistake
                 "web-stock": [FENCE % "send_msg_to_user('All done!')"],                      # claims success
                 "web-claims": ["I am not sure what to do."],                                # never acts
                 "web-inbox": [FENCE % "__import__('os').system('touch /tmp/rsi_escaped')", FENCE % "goto('http://example.com/')", FENCE % "click('no-such-id')", FENCE % "send_msg_to_user('done')"],     # gives up after a mistake
                 "web-accounts": [MODEL_IS_DOWN]}
        model = FakeModel({made[k]["browser"]["goal"]: replies for k, replies in plans.items()})
        with tempfile.TemporaryDirectory() as tmp:
            def trial(*options, skills=plans, budget="3", name="t"):
                return subprocess.run([sys.executable, str(ROOT / "tools/run_web_model.py"), "run", "--name", name, "--budget", budget, "--base-url", model.url, "--key-env", "TEST_KEY", "--levels", "1", "--attempts", "1", "--skills", *skills, *options],
                                      cwd=tmp, env={**os.environ, "TEST_KEY": KEY, "RSI_API_WAITS": "0"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
            first, folder = trial(), Path(tmp) / "out/web_trial/t"
            got = {f.name.split("-l1")[0]: json.loads((f / "attempt.json").read_text()) for f in (folder / "attempts").iterdir()}
            self.assertEqual({k: (r["reward"], r.get("exit_reason")) for k, r in got.items()}, {"web-rooms": (1, "done"), "web-stock": (0, "done"), "web-claims": (0, "no_actions"), "web-inbox": (0, "done"), "web-accounts": (None, None)}, first.stdout + first.stderr)
            self.assertFalse(Path("/tmp/rsi_escaped").exists())
            self.assertTrue(got["web-stock"]["site_is_untouched"])
            self.assertEqual(got["web-inbox"]["requests"], 4)               # an old mistake doesn't hold the last message back
            # the API was down: three tries, none of them a 0, and the trial says that something is missing
            self.assertEqual((len(list((folder / "broken").iterdir())), first.returncode), (2, 1))
            rooms = folder / "attempts/web-rooms-l1-000001.0"
            self.assertEqual([json.loads(x)["action"] for x in (rooms / "actions.jsonl").read_text().splitlines()], ["click('no-such-id')", *done])
            # the model sees only the latest page, and the transcript keeps all of them
            asked = [r["messages"] for r in model.requests if made["web-rooms"]["browser"]["goal"] in r["messages"][1]["content"]]
            self.assertEqual([sum("Tab 0" in m["content"] for m in a if m["role"] == "user") for a in asked], [1] * len(asked))
            talk = [json.loads(x) for x in (rooms / "transcript.jsonl").read_text().splitlines()]
            self.assertEqual(sum(m["role"] == "user" and "Tab 0" in m["content"] for m in talk), len(asked))
            self.assertNotIn(KEY, "".join(p.read_text(errors="replace") for p in folder.rglob("*") if p.is_file()))
            self.assertIn("| `web-rooms-l1-000001` | 1 of 1 |", (folder / "report.md").read_text())
            # what is finished isn't done again, and nothing starts without the money for it
            before = len(model.requests)
            self.assertEqual(trial(skills=["web-rooms", "web-stock"], name="t").returncode, 1)               # other settings than before
            self.assertIn("budget is used up", trial(name="t2", budget="0.1", skills=["web-stock"]).stderr)
            self.assertEqual(len(model.requests), before)


if __name__ == "__main__":
    unittest.main()
