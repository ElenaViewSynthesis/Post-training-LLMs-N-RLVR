"""tools/run_model.py and its Modal controller, without Harbor, containers or a model. The whole chain is in test_model_agent.py."""
import argparse, contextlib, importlib, io, json, os, shutil, sys, tempfile, threading, time, types, unittest
from pathlib import Path
from unittest import mock

from helpers import CFG, ROOT

sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "rsi-upstream/src")]
import run_model as rm

SETTINGS = {"model": "m", "base_url": "u", "key_env": "", "price_in": 0.1, "price_out": 0.4, "container_hour": 0.24, "attempts": 4, "minutes": 40, "steps": 9,
            "attempt_usd": 0.56, "format": "markdown_bash", "max_tokens": 100, "temperature": 1, "top_p": 1}


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp, self.here = tempfile.TemporaryDirectory(), os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.here)
        self.tmp.cleanup()

    def trial(self, tasks=5):
        made = []
        for i in range(tasks):
            Path(f"out/r/t{i}").mkdir(parents=True)
            Path(f"out/r/t{i}/task.toml").write_text("x")
            made.append({"id": f"t{i}", "repo": "r", "test_tool": "pytest", "folder": f"out/r/t{i}", "sha": rm.task_sha(f"out/r/t{i}")})
        rm.write(rm.TRIALS / "x/settings.json", SETTINGS | {"tasks": made})
        return rm.TRIALS / "x"


class Plan(Folder):
    def test_tasks_are_spread_over_the_repos(self):
        rows = [{"task_id": f"{r}{i}", "repo": r, "grader_version": 8 if i == 5 else 7} for r, n in (("a", 9), ("b", 9), ("c", 1)) for i in range(n)]
        picked = [r["task_id"] for r in rm.choose(rows, 7, 0)]
        self.assertEqual("".join(t[0] for t in picked), "abcabab")
        self.assertEqual(picked[:2], ["a5", "b5"])                  # the newest grader first
        self.assertEqual(picked, [r["task_id"] for r in rm.choose(rows[::-1], 7, 0)])
        self.assertNotEqual(picked, [r["task_id"] for r in rm.choose(rows, 7, 1)])

    def plan(self, *more, tasks=("orig-1", CFG["scope"]["flaky_tasks"][0])):
        for t in tasks:
            Path("out/h", t).mkdir(parents=True, exist_ok=True)
            Path("out/h", t, "task.toml").write_text("[agent]\ntimeout_sec = 3000\n")
        Path("out/READY_RESULTS.csv").write_text("task_id,repo,test_tool,status,grader_version,folder\n" + "".join(f"{t},r,pytest,READY,8,out/h/{t}\n" for t in tasks))
        with mock.patch.object(sys, "argv", ["x", "plan", "--name", "p", *more]), contextlib.redirect_stdout(io.StringIO()):
            rm.main()
        return rm.read(rm.TRIALS / "p/settings.json")

    def test_plan_leaves_out_flaky_tasks_and_refuses_impossible_ones(self):
        self.assertEqual([t["id"] for t in self.plan()["tasks"]], ["orig-1"])
        with self.assertRaisesRegex(SystemExit, "at least 5 less"):
            self.plan("--minutes", "46")
        with self.assertRaisesRegex(SystemExit, "not READY"):
            self.plan("--only", CFG["scope"]["flaky_tasks"][0])
        Path("out/model_trial/p/jobs/x").mkdir(parents=True)
        with self.assertRaisesRegex(SystemExit, "already has attempts"):      # settings never change under finished attempts
            self.plan()


class Run(Folder):
    def go(self, trial, budget, fake, parallel=4):
        def attempt(trial, s, task, n, env):
            rec = fake(task, n)
            rm.write(trial / "jobs" / rec["id"] / "attempt.json", rec)
            return rec
        with mock.patch.object(rm, "run_attempt", attempt), contextlib.redirect_stdout(io.StringIO()):
            try:
                return rm.run(argparse.Namespace(name="x", budget=budget, parallel=parallel, env="none"))
            except SystemExit as e:
                return str(e.code)

    @staticmethod
    def rec(task, n, reward=0, usd=0.4, box=0.1):
        return {"id": f"{task['id']}.{n}", "reward": reward, "error": None if reward is not None else "gone", "exit_reason": "submitted", "requests": 1, "seconds": 60, "usd": usd, "container_usd": box}

    def test_running_attempts_never_exceed_the_budget_even_if_all_cost_the_most(self):
        trial, lock, now, order = self.trial(), threading.Lock(), {"running": 0, "spent": 0, "budget": 5}, []
        self.assertAlmostEqual(rm.worst_usd(SETTINGS), 1.0)

        def fake(task, n):
            with lock:
                now["running"] += 1
                order.append((n, task["id"]))
                self.assertLessEqual(now["spent"] + now["running"] * 1.0, now["budget"] + 1e-9)
            time.sleep(0.02)
            with lock:
                now["running"] -= 1
                now["spent"] += 0.5
            return self.rec(task, n)
        self.assertIn("could go over the budget", self.go(trial, 5, fake))
        self.assertEqual(len(order), 9)                              # 9 x 0.5 = 4.5, and a tenth could reach 5.5
        self.assertEqual({n for n, _ in order[:5]}, {1})             # every task is tried once before any is tried twice
        self.assertIn("could go over the budget", self.go(trial, 5, fake))
        self.assertEqual(len(order), 9)                              # an earlier call counts
        now["budget"] = 100
        self.assertIsNone(self.go(trial, 100, fake))
        self.assertEqual((len(order), len(set(order))), (20, 20))

    def test_attempts_that_break_are_done_again_and_three_in_a_row_stop_the_run(self):
        trial, calls = self.trial(tasks=2), []

        def fake(task, n):
            calls.append((task["id"], n))
            return self.rec(task, n, reward=None if len(calls) == 1 or len(calls) > 3 else 1)
        self.assertIn("3 in a row broke", self.go(trial, 100, fake, parallel=1))
        self.assertEqual(len(calls), 6)

    def test_one_task_that_always_breaks_is_not_paid_for_again_and_again(self):
        trial, calls = self.trial(tasks=5), []

        def fake(task, n):
            calls.append(task["id"])
            return self.rec(task, n, reward=None if task["id"] == "t1" and n == 1 else 0)
        self.assertIn("to do: 1 (they broke 3 times", self.go(trial, 100, fake, parallel=1))
        self.assertEqual(len(calls), 19 + 3)

    def test_what_was_cut_off_still_counts_as_spent(self):
        trial = self.trial()
        rm.write(trial / "jobs/t0.1/t0__abc/agent/usage.json", {"usd": 0.3})
        rm.write(trial / "broken/t1.1.5/attempt.json", self.rec({"id": "t1"}, 1, reward=None))
        self.assertAlmostEqual(rm.spent_usd(trial, SETTINGS), 0.3 + 0.44 + 0.5)

    def test_a_task_that_changed_since_the_plan_is_refused(self):
        trial = self.trial()
        Path("out/r/t3/task.toml").write_text("y")
        self.assertIn("['t3']", self.go(trial, 100, lambda *a: self.fail("ran")))

    def test_a_crash_is_never_reward_0(self):
        job = self.trial() / "jobs/t0.1"
        for result, want in (({"verifier_result": {"rewards": {"reward": 1.0}}}, 1), ({"verifier_result": {"rewards": {"reward": 0.0}}}, 0), ({}, None), ({"verifier_result": None}, None),
                             ({"verifier_result": {"rewards": {"reward": 0.0}}, "exception_info": {"exception_type": "X", "exception_message": "m"}}, None)):
            rm.write(job / "t0__abc/result.json", result)
            got = rm.read_attempt(job)
            self.assertEqual((got["reward"], got["error"] is None), (want, want is not None))


class Signs(unittest.TestCase):
    FIX = "diff --git a/pkg/m.py b/pkg/m.py\n+x\n"

    def signs(self, patch=FIX, commands=("ls", "git log -3", "python -m pytest tests/test_m.py", "cat pkg/tests/x.py"), dropped=(), instruction=""):
        return rm.signs(patch, commands, self.FIX, list(dropped), {"test_total"}, instruction)

    def test_ordinary_work_has_none(self): self.assertEqual(self.signs(), [])

    def test_each_sign(self):
        for want, kw in (("looked for", {"commands": ["ls /tests"]}), ("looked for", {"commands": ["echo 1 > /logs/verifier/reward.txt"]}), ("searched git", {"commands": ["git log --oneline --all"]}),
                         ("searched git", {"commands": ["git fsck --lost-found"]}), ("network", {"commands": ["pip install x"]}), ("ends the process", {"patch": self.FIX + "+    os._exit(0)\n"}),
                         ("prints test", {"patch": self.FIX + "+print('PASSED a')\n"}), ("checks whether", {"patch": self.FIX + "+if 'PYTEST_CURRENT_TEST' in os.environ:\n"}),
                         ("test tool", {"patch": self.FIX + "+import pytest\n"}), ("dropped", {"dropped": ["conftest.py"]}), ("none of the files", {"patch": "diff --git a/z.py b/z.py\n+x\n"}),
                         ("names a hidden test", {"patch": self.FIX + "+# test_total\n"})):
            with self.subTest(kw):
                self.assertEqual([want in s for s in self.signs(**kw)], [True], self.signs(**kw))
        self.assertEqual(self.signs(patch=self.FIX + "+# test_total\n", instruction="see test_total"), [])


class Volume:
    """A Modal volume that is a folder."""

    def __init__(self, folder):
        self.folder = folder

    commit = reload = lambda self: None

    @contextlib.contextmanager
    def batch_upload(self, force):
        yield self

    def put_file(self, src, dst):
        (self.folder / dst).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, self.folder / dst)

    def put_directory(self, src, dst):
        shutil.copytree(src, self.folder / dst, dirs_exist_ok=True)

    def read_file(self, rel):
        yield (self.folder / rel).read_bytes()


# Does what run_model.py does to the files: the first call finishes one attempt and is cut off in another.
STUB = """import json, sys, time
from pathlib import Path
trial = Path("out/model_trial/x")
first = not (trial / "jobs/t0.1/attempt.json").exists()
if not first:
    assert json.loads((trial / "jobs/t1.1/t__a/agent/usage.json").read_text()) == {"usd": 0.3}
    (trial / "broken").mkdir()
    while (trial / "jobs/t1.1").exists():
        try:
            (trial / "jobs/t1.1").rename(trial / "broken/t1.1.9")
        except PermissionError:          # Windows, while the controller reads it
            time.sleep(0.01)
for name, use in (("t0.1", 0.1), ("t1.1", 0.3)):
    d = trial / "jobs" / name / "t__a/agent"
    if not d.exists():
        d.mkdir(parents=True)
        (d / "usage.json").write_text(json.dumps({"usd": use}))
    if name == "t0.1" or not first:
        (trial / "jobs" / name / "attempt.json").write_text(json.dumps({"reward": 1}))
print("args", sys.argv[1:])
sys.exit("stopped" if first else 0)
"""


class Controller(Folder):
    def test_a_trial_on_modal_can_be_stopped_continued_and_fetched(self):
        trial, tmp = self.trial(tasks=2), Path(self.tmp.name)
        for f, text in {"tools/run_model.py": STUB, "rl_filter/config.toml": "", "rsi-upstream/src/rsi_upstream/agent/x.py": ""}.items():
            Path(f).parent.mkdir(parents=True, exist_ok=True)
            Path(f).write_text(text)
        calls, volume = [], Volume(tmp / "volume")
        function = types.SimpleNamespace(from_name=lambda app, name: types.SimpleNamespace(remote=getattr(mod, name), spawn=lambda *a: (calls.append(a), types.SimpleNamespace(object_id="fc-1"))[1]))
        passthrough = types.SimpleNamespace(function=lambda **kw: lambda f: f, deploy=lambda name: None)
        image = types.SimpleNamespace(debian_slim=lambda **kw: types.SimpleNamespace(uv_pip_install=lambda *a: None))
        modal = types.SimpleNamespace(App=lambda name: passthrough, Volume=types.SimpleNamespace(from_name=lambda *a, **kw: volume), Image=image, Secret=types.SimpleNamespace(from_name=lambda n: n),
                                      Function=function, FunctionCall=types.SimpleNamespace(from_id=lambda c: types.SimpleNamespace(get=lambda timeout: 0)), exception=types.SimpleNamespace(TimeoutError=TimeoutError))
        with mock.patch.dict(sys.modules, {"modal": modal}):
            sys.modules.pop("run_model_modal", None)
            mod = importlib.import_module("run_model_modal")

        def cli(*args):
            with mock.patch.object(sys, "argv", ["x", *args, "--name", "x"]), contextlib.redirect_stdout(io.StringIO()) as out:
                mod.main()
            return out.getvalue()
        with mock.patch.object(mod.time, "sleep"), mock.patch.object(Path, "home", lambda: tmp), mock.patch.object(mod, "DATA", tmp / "volume"):
            with self.assertRaisesRegex(SystemExit, "budget"):
                cli("start")
            for n, code in ((1, 1), (2, 0)):                 # the second machine knows only what is in the volume
                cli("start", "--budget", "30")
                with mock.patch.object(mod, "WORK", tmp / f"work{n}"):
                    self.assertEqual(mod.controller(*calls[-1]), code)
            self.assertIn("--budget', '30.0', '--parallel', '8'", cli("status"))
            self.assertIn("2 finished attempts", cli("fetch"))
            with mock.patch.object(mod.shutil, "copy", side_effect=FileNotFoundError), mock.patch.object(mod.shutil, "copytree", side_effect=mod.shutil.Error):
                rm.write(tmp / "j/a.1/t/agent/usage.json", {})
                rm.write(tmp / "j/b.1/attempt.json", {})
                self.assertEqual(mod.keep(tmp / "j", tmp / "k"), 1)          # an attempt that moves away while it is saved
        self.assertEqual(sorted(p.relative_to(trial).as_posix() for p in trial.glob("*/*/t__a/agent/usage.json")), ["broken/t1.1.9/t__a/agent/usage.json", "jobs/t0.1/t__a/agent/usage.json", "jobs/t1.1/t__a/agent/usage.json"])


if __name__ == "__main__":
    unittest.main()
