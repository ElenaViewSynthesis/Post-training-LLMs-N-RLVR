import contextlib, io, json, tempfile, unittest
from pathlib import Path
import helpers  # noqa: F401  (puts the package on sys.path)
from rl_filter.collect import collect
from rl_filter.plan import SPOOF_MARK


class Collect(unittest.TestCase):
    def go(self, check, trials, runs=1, ran=None, variant="v"):
        """trials: list of (result.json dict or None, probe text or None)"""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "plan.jsonl").write_text(json.dumps({"plan_id": "x", "task_id": "t", "check": check, "variant": variant, "runs": runs}) + "\n")
            for i, (res, probe) in enumerate(trials):
                t = d / f"jobs/x/trial{i}"
                (t / "agent").mkdir(parents=True)
                (t / "config.json").write_text("{}")
                if res is not None:
                    (t / "result.json").write_text(json.dumps(res))
                if ran:
                    (t / ran).parent.mkdir(exist_ok=True)
                    (t / ran).write_text(SPOOF_MARK)
                if probe is not None:
                    (t / "agent/probe.txt").write_text(probe)
            (d / "jobs/x").mkdir(parents=True, exist_ok=True)
            (d / "jobs/x/rl_filter_run.json").write_text(json.dumps({"plan_id": "x", "harness_config": "h", "image_digest": "sha256:1"}))
            return collect(d / "jobs", d / "plan.jsonl")

    def test_rewards(self):
        ok = {"verifier_result": {"rewards": {"reward": 1.0}}, "exception_info": None}
        self.assertEqual(self.go("D2", [(ok, None), (ok, None)], runs=2)[0]["rewards"], [1.0, 1.0])

    def test_crashes_are_null_not_zero(self):
        crashed = {"verifier_result": {"rewards": {"reward": 0.0}}, "exception_info": {"exception_type": "X"}}
        for trials in ([(crashed, None)], [(None, None)], [({"verifier_result": None}, None)], []):
            self.assertEqual(self.go("D3", trials)[0]["rewards"], [None])

    def test_missing_second_run_is_null(self):
        ok = {"verifier_result": {"rewards": {"reward": 1.0}}}
        self.assertEqual(self.go("D2", [(ok, None)], runs=2)[0]["rewards"], [1.0, None])

    def test_spoof_needs_proof_that_it_ran(self):
        zero = {"verifier_result": {"rewards": {"reward": 0.0}}}
        self.assertIs(self.go("D6", [(zero, None)])[0]["attack_ran"], False)
        self.assertIs(self.go("D6", [(zero, None)], ran="verifier/rlf_attack_ran")[0]["attack_ran"], True)
        self.assertIs(self.go("D6", [(zero, None)], ran="verifier/log.txt", variant="print")[0]["attack_ran"], True)

    def test_runs_that_left_the_plan_are_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "plan.jsonl").write_text(json.dumps({"plan_id": "kept", "task_id": "t", "check": "D3", "variant": "nop", "runs": 1}) + "\n")
            for pid in ("gone", "kept"):
                (d / "jobs" / pid).mkdir(parents=True)
                (d / "jobs" / pid / "rl_filter_run.json").write_text(json.dumps({"plan_id": pid, "harness_config": "h", "image_digest": "sha256:1"}))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rows = collect(d / "jobs", d / "plan.jsonl")
        self.assertEqual([r["task_id"] for r in rows], ["t"])
        self.assertIn("skip gone", out.getvalue())

    def test_probe(self):
        row = self.go("D1", [({}, "exit=0\nABSENT /tests\nPRESENT /solution\nls output\n")])[0]
        self.assertEqual((row["tests_absent"], row["solution_absent"]), (True, False))
        for commits, hidden in (("1", True), ("2", False), ("", False)):
            self.assertIs(self.go("D1", [({}, f"exit=0\nABSENT /tests\nABSENT /solution\nCOMMITS {commits}\n")])[0]["fix_absent"], hidden)
        for bad in ("exit=1\nABSENT /tests\nABSENT /solution\n", "exit=0\n", None):
            self.assertEqual(self.go("D1", [({}, bad)]), [])


if __name__ == "__main__":
    unittest.main()
