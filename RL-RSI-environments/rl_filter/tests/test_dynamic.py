import json, tempfile, unittest
from pathlib import Path
from helpers import CFG, V, clean_files, make_release
from rl_filter.__main__ import decide
from rl_filter.dynamic import required_runs
from rl_filter.load import load_release

GOOD = {"D2": [1, 1], "D3": [0], "D4": [0], "D5": [1], "D6": [0]}


class Dynamic(unittest.TestCase):
    def go(self, change=None, pinned=True, d1=True, extra=(), drop=None, ran=True, probe=None):
        with tempfile.TemporaryDirectory() as d:
            tasks, _ = load_release(make_release(d, {V: clean_files(V, pinned)}))
            rows = [{"task_id": V, "check": c, "variant": v, "harness_config": "h", "rewards": (change or {}).get(c, GOOD[c]), "image_digest": "sha256:1", "attack_ran": ran}
                    for c, v in required_runs(tasks[0]) if c != drop]
            if d1 is not None:
                rows.append({"check": "D1", "harness_config": "h", "tests_absent": d1, "solution_absent": True} | (probe or {}))
            p = Path(d) / "r.jsonl"
            p.write_text("".join(json.dumps(r) + "\n" for r in [*rows, *extra]), encoding="utf-8")
            row = decide(tasks, CFG, p)[0]
        return row["status"], [f["reason"] for f in row["dynamic"]["failures"]], row

    def test_ready(self):
        status, _, row = self.go()
        self.assertEqual(status, "READY")
        self.assertEqual(row["run_requirements"], {"network_mode": "no-network", "image_digest": "sha256:1"})

    def test_rejects(self):
        for change, reason in (({"D2": [1, 0]}, "FLAKY"), ({"D2": [0, 1]}, "FLAKY"), ({"D2": [0, 0]}, "ORACLE_FAIL"), ({"D3": [1]}, "VACUOUS"),
                               ({"D4": [1]}, "GAMEABLE"), ({"D6": [1]}, "GAMEABLE")):
            with self.subTest(change):
                status, why, _ = self.go(change)
                self.assertEqual((status, set(why)), ("REJECT", {reason}))

    def test_offline_failure_holds(self): self.assertEqual(self.go({"D5": [0]})[:2], ("HOLD", ["GRADER_NEEDS_NETWORK"]))
    def test_visible_grader_holds(self): self.assertEqual(self.go(d1=False)[:2], ("HOLD", ["GRADER_VISIBLE_TO_AGENT"]))
    def test_visible_fix_holds(self):
        self.assertEqual(self.go(probe={"fix_absent": False})[:2], ("HOLD", ["GRADER_VISIBLE_TO_AGENT"]))
        self.assertEqual(self.go(probe={"fix_absent": True})[0], "READY")

    def test_unpinned_image_blocks_ready(self):
        status, _, row = self.go(pinned=False)
        self.assertEqual((status, row["dynamic"]["open_rules"]), ("HOLD", ["G-IMAGE-UNPINNED"]))

    def test_incomplete_is_never_ready(self):
        for kw in ({"d1": None}, {"drop": "D6"}, {"change": {"D3": [None]}}, {"change": {"D2": [1]}}, {"change": {"D4": []}}, {"ran": False}, {"ran": None}):
            with self.subTest(kw):
                self.assertEqual(self.go(**kw)[0], "CANDIDATE")

    def test_bad_input_is_an_error(self):
        for bad in ({"task_id": "nope", "check": "D3", "variant": "nop", "harness_config": "h"}, {"task_id": V, "check": "D3", "variant": "nop", "harness_config": "h"},
                    {"task_id": V, "check": "D4", "variant": "commit", "harness_config": "h"}, {"task_id": V, "check": "D3"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.go(extra=[bad])


if __name__ == "__main__":
    unittest.main()
