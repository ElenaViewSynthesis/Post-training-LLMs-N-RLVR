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


# Does what run_model.py does to the files: the first call finishes one attempt and is cut off in another, the second does that one again.
STUB = """import json, sys, time
from pathlib import Path
trial = Path("out/model_trial/x")
def attempt(name, folder, usd, talk, over=True):
    d = trial / "jobs" / name / folder / "agent"
    d.mkdir(parents=True)
    (d / "usage.json").write_text(json.dumps({"usd": usd}))
    (d / "transcript.jsonl").write_text(talk)
    if over:
        (trial / "jobs" / name / "attempt.json").write_text(json.dumps({"reward": 1}))
first = not (trial / "jobs/t0.1/attempt.json").exists()
if first:
    attempt("t0.1", "t__a", 0.1, "1\\n")
    attempt("t1.1", "t__b", 0.3, "1\\n2", over=False)
else:
    old = trial / "jobs/t1.1/t__b/agent"
    assert ((old / "usage.json").read_text(), (old / "transcript.jsonl").read_text()) == ('{"usd": 0.3}', "1\\n")
    (trial / "broken").mkdir()
    while (trial / "jobs/t1.1").exists():
        try:
            (trial / "jobs/t1.1").rename(trial / "broken/t1.1.9")
        except PermissionError:          # Windows, while the controller reads it
            time.sleep(0.01)
    attempt("t1.1", "t__c", 0.2, "1\\n2\\n")
print("args", sys.argv[1:])
sys.exit("stopped" if first else 0)
"""


class Controller(Folder):
    def setUp(self):
        super().setUp()
        self.local, self.top, self.calls = self.trial(tasks=2), Path(self.tmp.name), []
        for f, text in {"tools/run_model.py": STUB, "rl_filter/config.toml": "", "rsi-upstream/src/rsi_upstream/agent/x.py": ""}.items():
            Path(f).parent.mkdir(parents=True, exist_ok=True)
            Path(f).write_text(text)
        volume = Volume(self.top / "volume")
        spawn = lambda *a: (self.calls.append(a), types.SimpleNamespace(object_id="fc-1"))[1]
        function = types.SimpleNamespace(from_name=lambda app, name: types.SimpleNamespace(remote=getattr(self.mod, name), spawn=spawn))
        passthrough = types.SimpleNamespace(function=lambda **kw: lambda f: f, deploy=lambda name: None)
        image = types.SimpleNamespace(debian_slim=lambda **kw: types.SimpleNamespace(uv_pip_install=lambda *a: None))
        modal = types.SimpleNamespace(App=lambda name: passthrough, Volume=types.SimpleNamespace(from_name=lambda *a, **kw: volume), Image=image, Secret=types.SimpleNamespace(from_name=lambda n: n),
                                      Function=function, FunctionCall=types.SimpleNamespace(from_id=lambda c: types.SimpleNamespace(get=lambda timeout: 0)), exception=types.SimpleNamespace(TimeoutError=TimeoutError))
        with mock.patch.dict(sys.modules, {"modal": modal}):
            sys.modules.pop("run_model_modal", None)
            self.mod = importlib.import_module("run_model_modal")
        for p in (mock.patch.object(self.mod.time, "sleep"), mock.patch.object(Path, "home", lambda: self.top), mock.patch.object(self.mod, "DATA", self.top / "volume")):
            p.start()
            self.addCleanup(p.stop)

    def cli(self, *args):
        with mock.patch.object(sys, "argv", ["x", *args, "--name", "x"]), contextlib.redirect_stdout(io.StringIO()) as out:
            self.mod.main()
        return out.getvalue()

    def controller(self, machine):
        """`start`, and what Modal then does on a new machine, which knows only what is in the volume."""
        self.cli("start", "--budget", "30")
        with mock.patch.object(self.mod, "WORK", self.top / machine):
            return self.mod.controller(*self.calls[-1])

    def test_a_trial_on_modal_can_be_stopped_continued_and_fetched(self):
        with self.assertRaisesRegex(SystemExit, "budget"):
            self.cli("start")
        for machine, code, finished in (("work1", 1, 1), ("work2", 0, 2)):
            self.assertEqual(self.controller(machine), code)
            self.assertIn(f"{finished} finished attempts", self.cli("fetch"))
        self.assertIn("--budget', '30.0', '--parallel', '8'", self.cli("status"))
        # The attempt that was cut off is only in broken/ now, although it was fetched under its old name before.
        for name in ("usage.json", "transcript.jsonl"):
            self.assertEqual(sorted(p.relative_to(self.local).as_posix() for p in self.local.glob(f"*/*/*/agent/{name}")),
                             [f"broken/t1.1.9/t__b/agent/{name}", f"jobs/t0.1/t__a/agent/{name}", f"jobs/t1.1/t__c/agent/{name}"])

    def test_what_is_saved_while_an_attempt_runs_breaks_and_is_done_again(self):
        trial, kept = self.top / "work/out/model_trial/x", self.top / "volume/x/kept"

        def attempt(folder, talk, **record):
            rm.write(trial / "jobs/t0.1" / folder / "agent/usage.json", {})
            rm.write(trial / "jobs/t0.1" / folder / "agent/transcript.jsonl", talk)
            if record:
                rm.write(trial / "jobs/t0.1/attempt.json", record)

        def check(**want):
            """Which conversation and reward the volume has for the attempt, and for the try that broke."""
            got = {d: ({p.parts[-3]: p.read_text() for p in kept.glob(f"{d}/*/*/agent/transcript.jsonl")}, [rm.read(p)["reward"] for p in kept.glob(f"{d}/*/attempt.json")]) for d in ("jobs", "broken")}
            self.assertEqual(got, {"broken": ({}, [])} | want)

        def steps():
            """What run_model.py does between two saves."""
            attempt("t__a", "1\n2")
            yield
            check(jobs=({"t__a": "1\n"}, []))                          # never half a line
            attempt("t__a", "1\n2\n", reward=None)
            yield
            check(jobs=({"t__a": "1\n2\n"}, [None]))
            (trial / "broken").mkdir()
            (trial / "jobs/t0.1").rename(trial / "broken/t0.1.5")
            attempt("t__b", "3\n")
            yield
            check(jobs=({"t__b": "3\n"}, []), broken=({"t__a": "1\n2\n"}, [None]))
            attempt("t__b", "3\n4\n", reward=1)
            yield
        run = steps()
        with mock.patch.object(self.mod.subprocess, "Popen", return_value=types.SimpleNamespace(poll=lambda: next(run, 0), returncode=0)):
            self.assertEqual(self.controller("work"), 0)
        check(jobs=({"t__b": "3\n4\n"}, [1]), broken=({"t__a": "1\n2\n"}, [None]))

    def test_an_attempt_that_moves_away_while_it_is_saved_is_no_error(self):
        rm.write(self.top / "trial/jobs/a.1/t/agent/usage.json", {})
        rm.write(self.top / "trial/jobs/b.1/attempt.json", {})
        with mock.patch.object(self.mod.shutil, "copy", side_effect=FileNotFoundError), mock.patch.object(self.mod.shutil, "copytree", side_effect=self.mod.shutil.Error):
            self.assertEqual(self.mod.keep(self.top / "trial", self.top / "kept"), 1)


if __name__ == "__main__":
    unittest.main()
