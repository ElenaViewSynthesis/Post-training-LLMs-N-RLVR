"""Reproduces section 2 of rl_filter_pipeline_prompt.md from the real release."""
import json, tempfile, unittest
from collections import Counter
from pathlib import Path
from helpers import ROOT
from rl_filter.__main__ import run

EXPECTED = {  # group: (tasks, static ok, fix, drop, strict candidates)
    "swe-bench-verified/original": (364, 331, 22, 11, 41), "swe-bench-verified/hinted": (229, 147, 53, 29, 17),
    "swe-bench-verified/sibling_bug": (76, 0, 45, 31, 0), "swe-bench-pro/original": (513, 298, 215, 0, 85), "terminal-bench-2/original": (56, 55, 1, 0, 55)}


@unittest.skipUnless((ROOT / "out/release/harbor").is_dir(), "release not present")
class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.rows, cls.plan, _ = run(ROOT / "out/release", ROOT / "rl_filter/config.toml", cls.out)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def test_static_counts(self):
        got = {}
        for g in EXPECTED:
            rr = [r for r in self.rows if f"{r['source_benchmark']}/{r['derivation']}" == g]
            v = Counter(r["metrics"]["static_verdict"] for r in rr)
            strict = sum(r["metrics"]["static_verdict"] == "ok" and (r["metrics"].get("f2p", 3) >= 3 and r["metrics"].get("p2p", 1) >= 1) for r in rr)
            got[g] = (len(rr), v["ok"], v["fix"], v["drop"], strict)
        self.assertEqual(got, EXPECTED)

    def test_status_counts(self):
        """17 strict hinted tasks become 10: H-CODE-IN-HINT postdates the old checker. One REJECT is the flaky task."""
        self.assertEqual(Counter(r["status"] for r in self.rows), {"REJECT": 365, "HOLD": 930, "CANDIDATE": 191})
        held = [r for r in self.rows if r["derivation"] == "hinted" and r["status"] == "HOLD" and [f["id"] for f in r["rules_fired"] if f["blocking"]] == ["H-CODE-IN-HINT"]]
        self.assertEqual(len(held), 7)

    def test_every_finding_has_evidence_and_plan_is_candidates_only(self):
        self.assertFalse([f for r in self.rows for f in r["rules_fired"] if f["evidence"].endswith(":0") and f["id"] != "S-NO-PROVENANCE"])
        cands = {r["task_id"] for r in self.rows if r["status"] == "CANDIDATE"}
        self.assertEqual({p["task_id"] for p in self.plan}, cands)
        first = [p for p in self.plan if p["batch"] == 1]
        self.assertEqual(len({p["task_id"] for p in first}), 30)
        self.assertTrue(all(p["task_id"].startswith("orig-swe-bench-pro-") for p in first))
        self.assertFalse([p["plan_id"] for p in first if p["needs_manual_script"]])

    def test_matches_committed_output(self):
        """A second process's output on disk must be byte-identical."""
        done = ROOT / "out/rl_filter"
        if not (done / "SUMMARY.md").exists():
            self.skipTest("no earlier output")
        for n in ("decisions.jsonl", "run_plan.jsonl", "SUMMARY.md", "candidates.txt", "ready.txt"):
            self.assertEqual((done / n).read_bytes(), (self.out / n).read_bytes(), n)


if __name__ == "__main__":
    unittest.main()
