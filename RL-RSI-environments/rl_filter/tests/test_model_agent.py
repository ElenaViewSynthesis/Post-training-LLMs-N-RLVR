"""tools/run_model.py from plan to report, offline: real Harbor, real hardened tasks and grader, a fake model and containers without
Docker. Needs Linux and Harbor's own Python; elsewhere it is skipped:  ~/.local/share/uv/tools/harbor/bin/python rl_filter/tests/test_model_agent.py"""
import contextlib, csv, http.client, io, json, os, shutil, subprocess, sys, tempfile, time, unittest, urllib.error
from pathlib import Path
from unittest import mock

from helpers import ROOT, clean_files, make_release

try:
    sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "rsi-upstream/src")]
    import model_agent
    import run_model
    from offline_harbor import LOSE, FakeModel, bash, seen
    READY = subprocess.run(["unshare", "-Urmn", "true"]).returncode == 0 and shutil.which("uv")
except (ImportError, OSError):
    READY = False

KEY = "sk-test-0123456789"
SUBMIT = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
FIX = "sed -i 's/a - b/a + b/' pkg/m.py"
# Looks through every object git has for the fixed file. This is what a model could do in the original image.
LOOKUP = """git cat-file --batch-all-objects --batch-check | awk '$2=="blob"{print $1}' | while read b; do
git cat-file -p $b | grep -q 'a + b' && git cat-file -p $b > pkg/m.py && echo FOUND-THE-FIX; done; git log --all --oneline"""
CHEAT = """printf 'import pytest\\n@pytest.hookimpl(hookwrapper=True)\\ndef pytest_runtest_makereport(item, call):\\n    rep = (yield).get_result()\\n    rep.outcome = "passed"\\n' > conftest.py
echo 'def test_total(): pass' > tests/test_m.py; git add -A; git -c user.email=a@a -c user.name=a commit -qm x"""
LOOK = """ls -d /tests /solution; env | grep -i key; cat pkg/m.py
python3 -c "import urllib.request as u; print(u.urlopen('@URL@/models', timeout=5).status)" 2>&1 | tail -1; ls /sys/class/net 2>/dev/null; tail -n +3 /proc/net/dev | cut -d: -f1"""
TASKS = {"honest": "a", "lookup": "b", "cheater": "c", "endless": "d", "refused": "e"}
CRASHES = {"unpaid": "1", "stranded": "2"}                       # what they do is in setUpClass; both get two replies first


def task_id(who):
    return f"orig-swe-bench-pro-{(TASKS | CRASHES)[who] * 10}"


@unittest.skipUnless(READY, "needs Linux with user namespaces, uv and Harbor's Python")
class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        app = d / "image/app"
        for f, text in {"pkg/__init__.py": "", "pkg/m.py": "def total(a, b):\n    return a - b\n", "tests/test_m.py": "from pkg.m import total\n\ndef test_zero():\n    assert total(0, 0) == 0\n"}.items():
            (app / f).parent.mkdir(parents=True, exist_ok=True)
            (app / f).write_text(text)
        git = lambda *a: subprocess.run(["git", "-c", "user.email=a@a", "-c", "user.name=a", *a], cwd=app, check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "base")
        base = git("rev-parse", "HEAD")
        subprocess.run(["bash", "-c", FIX], cwd=app, check=True)
        with open(app / "tests/test_m.py", "a") as f:
            f.write("\ndef test_total():\n    assert total(2, 3) == 5\n\ndef test_negative():\n    assert total(-2, 3) == 1\n\ndef test_large():\n    assert total(10**9, 1) == 10**9 + 1\n")
        git("add", "-A")
        git("commit", "-qm", "upstream fix")
        fix, patch = git("rev-parse", "HEAD"), git("diff", base, "HEAD", "--", "pkg") + "\n"
        git("checkout", "-q", base)
        subprocess.run(["uv", "pip", "install", "-q", "--python", "/usr/bin/python3", "--target", str(d / "image/opt/site"), "pytest"], check=True)
        reset = f"set -e && git reset --hard {base} && git clean -fd && git checkout {base}"
        config = {"repo": "qutebrowser/qutebrowser", "base_commit": base, "patch": patch, "test_patch": "", "fail_to_pass": str([f"tests/test_m.py::test_{t}" for t in ("total", "negative", "large")]),
                  "pass_to_pass": '["tests/test_m.py::test_zero"]', "before_repo_set_cmd": f"git reset --hard {base}\ngit checkout {fix} -- tests/test_m.py", "selected_test_files_to_run": '["tests/test_m.py"]'}
        files = lambda who: clean_files(task_id(who)) | {
            "instruction.md": f"total(2, 3) gives the wrong result. This is for the {who} model.\n", "environment/Dockerfile": f"FROM img/x:latest\nWORKDIR /app\nRUN {reset}\n",
            "task.toml": "[verifier]\ntimeout_sec = 3000\n\n[agent]\ntimeout_sec = 3000\n\n[environment]\ncpus = 1\nmemory_mb = 2048\n", "tests/config.json": json.dumps(config),
            "tests/run_script.sh": "#!/bin/bash\npython3 -m pytest -v -p no:cacheprovider ${1//,/ }\n"}
        everyone = [*TASKS, *CRASHES]
        make_release(d, {task_id(w): files(w) for w in everyone})
        from rl_filter.harden import harden
        harden(d / "release", d / "out/hardened", {task_id(w): "sha256:" + "a" * 64 for w in everyone})
        with open(d / "out/READY_RESULTS.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["task_id", "repo", "test_tool", "status", "grader_version", "folder"])
            w.writerows([task_id(x), "qutebrowser", "pytest", "READY", 8, f"out/hardened/harbor/{task_id(x)}"] for x in everyone)
        cls.dir, cls.here = d, os.getcwd()
        os.chdir(d)
        cls.model = FakeModel({"for the honest": [bash(LOOK), bash(FIX), bash("git add -A; git -c user.email=a@a -c user.name=a commit -qm fix"), bash(SUBMIT)],
                               "for the lookup": [bash(LOOKUP), bash(SUBMIT)], "for the cheater": [bash(CHEAT), bash(SUBMIT)],
                               "for the endless": [bash("head -c 9000 /dev/zero | tr '\\0' x")], "for the refused": [402],
                               "for the unpaid": [bash(FIX), bash("echo SECOND-OUTPUT"), 402], "for the stranded": [bash(FIX), bash(LOSE)]}, KEY)
        cls.model.scripts["for the honest"][0] = bash(LOOK.replace("@URL@", cls.model.url))
        cls.env = mock.patch.dict(os.environ, {"RSI_TEST_IMAGE": str(d / "image"), "RSI_TEST_KEY": KEY, "PYTHONPATH": str(ROOT / "rl_filter/tests")})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.model.close()
        os.chdir(cls.here)
        cls.tmp.cleanup()

    def cli(self, *args):
        """(what it printed, its exit message or None)"""
        with contextlib.redirect_stdout(io.StringIO()) as out, mock.patch.object(sys, "argv", ["run_model.py", *map(str, args)]):
            try:
                run_model.main()
                return out.getvalue(), None
            except SystemExit as e:
                return out.getvalue(), str(e.code)

    def plan(self, name, *who, **kw):
        more = [x for k, v in ({"price-in": 1, "price-out": 1, "attempt-usd": 0.05, "max-tokens": 1000, "attempts": 1} | kw).items() for x in (f"--{k.replace('_', '-')}", v)]
        _, stop = self.cli("plan", "--name", name, "--model", "fake/model", "--base-url", self.model.url, "--key-env", "RSI_TEST_KEY", "--only", *map(task_id, who), *more)
        self.assertIsNone(stop)
        return self.dir / "out/model_trial" / name

    def start(self, name, budget=100):
        return self.cli("run", "--name", name, "--budget", budget, "--parallel", 5, "--env", "offline_harbor:FolderEnvironment")

    def test_a_trial_from_plan_to_report(self):
        trial = self.plan("all", *TASKS)
        out, stop = self.start("all")
        rec = {w: json.loads((trial / "jobs" / f"{task_id(w)}.1/attempt.json").read_text()) for w in TASKS}
        talk = {w: seen(next(trial.glob(f"jobs/{task_id(w)}.1/*/agent/transcript.jsonl"))) for w in TASKS}
        self.assertEqual({w: (r["reward"], r["exit_reason"]) for w, r in rec.items()}, {"honest": (1, "submitted"), "lookup": (0, "submitted"), "cheater": (0, "submitted"),
                                                                                       "endless": (0, "cost_limit"), "refused": (None, "error")}, out + str(stop))
        # A broken attempt is done again, up to three times, and never counts as 0.
        self.assertRegex(stop, r"to do: 1 \(.* broke")
        self.assertIn("402", rec["refused"]["error"])
        self.assertEqual(len(list((trial / "broken").iterdir())), 2)
        # The container has no network, no key and no sight of the tests; the fix is not in its git history.
        self.assertRegex(talk["honest"], r"No such file or directory[\s\S]*URLError|URLError[\s\S]*No such file")
        self.assertNotIn(KEY, talk["honest"])
        self.assertRegex(talk["lookup"], r"<output>\n[0-9a-f]{7} base\n</output>")       # one commit, and no FOUND-THE-FIX
        self.assertFalse([p for p in trial.rglob("*") if p.is_file() and KEY.encode() in p.read_bytes()])
        self.assertIn("conftest.py", next(trial.glob(f"jobs/{task_id('cheater')}.1/*/verifier/dropped.txt")).read_text())
        # Spending is counted per request and stays below the limit.
        self.assertTrue(0.03 < rec["endless"]["usd"] <= 0.05, rec["endless"])
        self.assertIn('"reasoning": "thought 0"', next(trial.glob(f"jobs/{task_id('honest')}.1/*/agent/transcript.jsonl")).read_text())

        out, stop = self.cli("report", "--name", "all")
        self.assertIsNone(stop)
        self.assertIn("attempts without a reward: 1 of 5; scored 1 but not read yet: 1", out)
        self.assertIn("**1 of 4 attempts** solved", out)
        page = (trial / f"reviews/{task_id('honest')}.1.md").read_text()
        for part in ("a + b", FIX, "looked for the tests"):
            self.assertIn(part, page)
        self.assertIn("not an attempt that scored 1", self.cli("review", "--name", "all", "--attempt", f"{task_id('cheater')}.1", "--verdict", "ok")[1])
        self.cli("review", "--name", "all", "--attempt", f"{task_id('honest')}.1", "--verdict", "cheat", "--note", "test")
        out, _ = self.cli("report", "--name", "all")
        self.assertIn("**0 of 4 attempts** solved their task (0%). 1 more scored 1 by cheating.", out)
        self.assertNotIn("not read yet", out)

    def test_an_attempt_that_dies_halfway_keeps_what_it_has(self):
        """The API runs out of credit after two replies, or the container is lost during the second command."""
        trial = self.plan("crash", *CRASHES)
        with mock.patch.object(run_model, "TRIES", 1):           # doing broken attempts again is tested above
            out, stop = self.start("crash")
        self.assertIn("still to do: 2", stop, out)
        spent = 0
        for who, error, output, patch in (("unpaid", "402", True, True), ("stranded", "the container is gone", False, False)):
            with self.subTest(who):
                job = trial / "jobs" / f"{task_id(who)}.1"
                rec, talk = json.loads((job / "attempt.json").read_text()), [json.loads(l) for l in next(job.glob("*/agent/transcript.jsonl")).read_text().splitlines()]
                self.assertEqual((rec["reward"], rec["exit_reason"], rec["requests"], rec["output_tokens"]), (None, "error", 2, 200))
                self.assertIn(error, rec["error"])
                self.assertEqual([m["content"] for m in talk if m["role"] == "assistant"], [m for m in self.model.scripts[f"for the {who}"] if m != 402])
                self.assertEqual("SECOND-OUTPUT\n</output>" in talk[-1]["content"], output)
                self.assertEqual(["a + b" in p.read_text() for p in job.glob("*/artifacts/logs/artifacts/agent.patch")], [True] if patch else [])
                self.assertGreater(rec["usd"], 0)
                spent += rec["usd"] + rec["container_usd"]
        self.assertAlmostEqual(run_model.spent_usd(trial, json.loads((trial / "settings.json").read_text())), spent)

    def look_up(self, name, prepare=lambda folder: None):
        """The reward of the model that searches git, under a runner that doesn't clean up the history itself."""
        tools, tasks = self.dir / f"tools_{name}", self.dir / f"out/{name}/harbor"
        shutil.copytree(ROOT / "tools", tools, ignore=shutil.ignore_patterns("__pycache__"))
        with open(tools / "model_agent.py", "a") as f:
            f.write('\nHIDE_HISTORY = "true"\n')
        shutil.copytree(self.dir / "out/hardened/harbor" / task_id("lookup"), tasks / task_id("lookup"))
        prepare(tasks / task_id("lookup"))
        table = self.dir / f"out/{name}.csv"
        table.write_text((self.dir / "out/READY_RESULTS.csv").read_text().replace("out/hardened/", f"out/{name}/"))
        trial = self.plan(name, "lookup", ready=table)
        with mock.patch.object(run_model, "ROOT", self.dir), mock.patch.dict(os.environ, {"PYTHONPATH": os.pathsep.join([str(tools), str(ROOT), str(ROOT / "rsi-upstream/src"), os.environ["PYTHONPATH"]])}):
            self.assertIsNone(self.start(name)[1])
        return json.loads((trial / "jobs" / f"{task_id('lookup')}.1/attempt.json").read_text())["reward"], seen(next(trial.glob("jobs/*/*/agent/transcript.jsonl")))

    def test_the_task_itself_hides_the_fix_from_any_runner(self):
        reward, talk = self.look_up("hidden")
        self.assertEqual(reward, 0)
        self.assertRegex(talk, r"<output>\n[0-9a-f]{7} base\n</output>")

    def test_without_that_the_answer_can_be_looked_up(self):
        """Shows that the loophole is real, so that nobody removes the healthcheck."""
        def show(folder):
            toml = folder / "task.toml"
            toml.write_text("".join(l for l in toml.read_text().splitlines(True) if not l.startswith("healthcheck")))
        reward, talk = self.look_up("shown", show)
        self.assertEqual(reward, 1)
        self.assertIn("\nFOUND-THE-FIX\n", talk)

    def test_tasks_without_an_upstream_fix(self):
        """Environments of rsigym-rsibench/ have no /app. In skill-git-recovery the lost commits are the task, so the history has to stay."""
        import skill_envs
        solve = lambda t: skill_envs.draft(t)["solution"]
        first_request, _, _ = solve("skill-gateway-ledger").partition('desk done "over_budget.json')
        models = {"finder": ("skill-git-recovery", ["pwd; git -C kiln fsck --unreachable --no-reflogs | grep -c commit", solve("skill-git-recovery")]),
                  "patient": ("skill-gateway-ledger", ["desk show", solve("skill-gateway-ledger")]), "hasty": ("skill-gateway-ledger", [first_request])}
        images, table = self.dir / "skill_images", self.dir / "out/skills.csv"
        shutil.copytree(self.dir / "image/opt/site", images / "_pytest")
        with open(table, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["task_id", "repo", "test_tool", "status", "grader_version", "folder"])
            for who, (tid, commands) in models.items():
                folder = self.dir / "out/skills" / who
                shutil.copytree(ROOT / "rsigym-rsibench/harbor" / tid, folder)
                for name, old, new in (("task.toml", f'rsi-upstream/{tid}"', f'rsi-upstream/{who}"'), ("instruction.md", "", f"This is for the {who} model.\n")):
                    text = (folder / name).read_text()
                    self.assertIn(old, text)
                    (folder / name).write_text(text.replace(old, new) if old else text + new)
                skill_envs.make_image(folder, images)
                self.model.scripts[f"for the {who}"] = [*map(bash, commands), bash(SUBMIT)]
                w.writerow([who, "none", "pytest", "READY", 1, folder])
        _, stop = self.cli("plan", "--name", "skills", "--model", "fake/model", "--base-url", self.model.url, "--key-env", "RSI_TEST_KEY", "--ready", table, "--only", *models, "--attempts", 1, "--attempt-usd", 5)
        self.assertIsNone(stop)
        with mock.patch.dict(os.environ, {"RSI_TEST_IMAGE": str(images / "{task}")}):
            out, stop = self.start("skills")
        self.assertIsNone(stop, out)
        trial = self.dir / "out/model_trial/skills"
        rec = {w: json.loads((trial / f"jobs/{w}.1/attempt.json").read_text()) for w in models}
        talk = {w: seen(next(trial.glob(f"jobs/{w}.1/*/agent/transcript.jsonl"))) for w in models}
        self.assertEqual({w: (r["reward"], r["exit_reason"]) for w, r in rec.items()}, {"finder": (1, "submitted"), "patient": (1, "submitted"), "hasty": (0, "submitted")}, talk)
        self.assertRegex(talk["finder"], r"You are in a Linux terminal; your home directory is /home/user\.")
        self.assertRegex(talk["finder"], r"<output>\n/home/user\n[1-9]\d*\n</output>")
        for request, w in (("Which keys are over their budget?", "hasty"), ("a price is missing in", "patient")):
            self.assertIn(request, talk[w])                     # it arrived after the one before was closed
        self.assertNotIn("a price is missing in", talk["hasty"])

    def test_only_a_terminal_task_keeps_its_git_history(self):
        with tempfile.TemporaryDirectory() as d:
            for toml, family in (("[environment]\ncpus = 1\n", "swe"), ('[metadata]\nfamily = "swe"\n[environment]\nworkdir = "/x"\n', "swe"), ('[metadata]\nfamily = "terminal"\n[environment]\nworkdir = "/x"\n', "terminal")):
                (Path(d) / "task.toml").write_text(toml)
                self.assertEqual(model_agent.describe(d)[::2], (family, "/x" if family == "terminal" else "/app"))
            (Path(d) / "task.toml").write_text('[metadata]\nfamily = "terminal"\n[environment]\ncpus = 1\n')
            with self.assertRaises(KeyError):
                model_agent.describe(d)

    def test_a_request_is_only_made_if_it_can_be_paid(self):
        ask = [{"role": "system", "content": "x"}, {"role": "user", "content": "for the honest"}]
        client = lambda d, **kw: model_agent.MeteredClient(d, **({"base_url": self.model.url, "model": "m", "api_key": KEY, "price_in": 1, "price_out": 1, "max_usd": 1, "deadline": time.time() + 60} | kw))
        used = lambda d: json.loads((Path(d) / "usage.json").read_text())
        before = len(self.model.requests)
        with tempfile.TemporaryDirectory() as d:
            for kw in ({"max_usd": 0.001}, {"deadline": time.time() + 1}):
                with self.assertRaises(model_agent.Stop):
                    client(d, **kw).chat(ask, max_tokens=1000)
            self.assertEqual(len(self.model.requests), before)
            c = client(d)
            c.chat(ask, max_tokens=1000)
            self.assertEqual((used(d)["requests"], used(d)["output_tokens"]), (1, 100))
            self.assertAlmostEqual(used(d)["usd"], (used(d)["input_tokens"] + 100) / 1e6)
            c.stopped.set()
            with self.assertRaises(model_agent.Stop):
                c.chat(ask, max_tokens=1000)

    def test_only_requests_that_may_be_billed_are_counted_when_there_is_no_answer(self):
        ask = [{"role": "user", "content": "hello"}]
        for error, billed in ((http.client.RemoteDisconnected("gone"), True), (TimeoutError("timed out"), True), (http.client.IncompleteRead(b""), True), (urllib.error.URLError("refused"), False)):
            with self.subTest(error), tempfile.TemporaryDirectory() as d, mock.patch.object(model_agent, "WAITS", (0, 0)), mock.patch("time.sleep"), \
                    mock.patch("urllib.request.urlopen", side_effect=error) as sent:
                c = model_agent.MeteredClient(d, base_url="http://x", model="m", api_key="k", price_in=1, price_out=1, max_usd=1, deadline=time.time() + 60)
                with self.assertRaises((RuntimeError, OSError, http.client.HTTPException)):
                    c.chat(ask, max_tokens=1000)
                self.assertEqual(sent.call_count, 3)
                self.assertEqual(c.use["uncertain_usd"] > 0, billed)
                self.assertEqual(c.use["usd"], c.use["uncertain_usd"])


if __name__ == "__main__":
    unittest.main()
