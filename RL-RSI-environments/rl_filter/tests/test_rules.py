import json, tempfile, unittest
from helpers import CFG, GOLD, H, M, P, S, T, V, clean_files, make_release
from rl_filter.__main__ import decide
from rl_filter.load import load_release


class Rules(unittest.TestCase):
    def decide(self, tid, edit=None, **kw):
        files = clean_files(tid)
        if edit:
            edit(files)
        with tempfile.TemporaryDirectory() as d:
            tasks, _ = load_release(make_release(d, {tid: files}, **kw))
        row = decide(tasks, CFG)[0]
        return row["status"], {f["id"]: f for f in row["rules_fired"]}

    def check(self, tid, rule, status, edit=None, **kw):
        got, fired = self.decide(tid, edit, **kw)
        self.assertIn(rule, fired)
        self.assertEqual(got, status)
        return fired[rule]

    def test_clean_tasks_are_candidates(self):
        for tid in (V, H, P, T):
            self.assertEqual(self.decide(tid)[0], "CANDIDATE", tid)

    # REJECT rules
    def test_excluded_benchmark(self): self.check(M, "G-EXCLUDED-BENCH", "REJECT")
    def test_flaky_task(self):
        cfg = CFG | {"scope": CFG["scope"] | {"flaky_tasks": [P]}}
        with tempfile.TemporaryDirectory() as d:
            tasks, _ = load_release(make_release(d, {P: clean_files(P), V: clean_files(V)}))
        rows = {r["task_id"]: r for r in decide(tasks, cfg)}
        self.assertEqual((rows[P]["status"], rows[V]["status"]), ("REJECT", "CANDIDATE"))
        self.assertIn("G-FLAKY", [f["id"] for f in rows[P]["rules_fired"]])

    def test_index_registry(self): self.check(V, "G-INDEX", "REJECT", registry=[])
    def test_index_not_exported(self): self.check(V, "G-INDEX", "REJECT", exported={V: False})
    def test_index_id_mismatch(self): self.check(V, "G-INDEX", "REJECT", lambda f: f.update({"rsi_derived.json": '{"task_id": "other"}'}))
    def test_missing_file(self): self.check(V, "G-FILES", "REJECT", lambda f: f.pop("solution/solve.sh"))

    def test_gold_in_instruction(self):
        hit = self.check(V, "V-GOLD-IN-INSTR", "REJECT", lambda f: f.update({"instruction.md": "Broken.\nUse return compute_total(a, b)\n"}))
        self.assertEqual(hit["evidence"], f"{V}/instruction.md:2")

    def test_sibling_unparseable(self):
        self.check(S, "S-UNPARSEABLE-KEYS", "REJECT", lambda f: f.update({"tests/expected.json": '{"fail_to_pass": ["An invalid login works."], "pass_to_pass": []}'}))

    def test_sibling_commit_bypass(self):
        self.check(S, "S-COMMIT-BYPASS", "REJECT", lambda f: f.update({"tests/test.sh": "git diff --cached HEAD > x\ngit reset --hard -q HEAD\n"}))

    # blocking HOLD rules
    def cfg_edit(self, **kw):
        def edit(f):
            f["tests/config.json"] = json.dumps(json.loads(f["tests/config.json"]) | kw)
        return edit

    def test_holds(self):
        add = lambda s: lambda f: f.update({"instruction.md": f["instruction.md"] + s})
        half = GOLD + "+    another_line_here()\n"
        def partial(f):
            self.cfg_edit(patch=half)(f); add("return compute_total(a, b)")(f)
        cases = [(V, "V-GOLD-PARTIAL", partial), (V, "V-DIFF-IN-INSTR", add("```diff\n")), (V, "V-WEAK-F2P", self.cfg_edit(FAIL_TO_PASS='["a::b"]')),
                 (V, "V-NO-P2P", self.cfg_edit(PASS_TO_PASS="[]")), (V, "V-NAMES-F2P", self.cfg_edit(FAIL_TO_PASS='["a::test_negative", "a::b", "a::c"]')),
                 (V, "V-ERROR-TEXT", add("Traceback (most recent)\nValueError: x\n")), (P, "P-NO-P2P", self.cfg_edit(PASS_TO_PASS="[]")),
                 (P, "P-JSON-ESCAPED", add('"a' + "\\n" * 6 + '"')), (P, "P-WEAK-F2P", self.cfg_edit(FAIL_TO_PASS='["a::b"]')),
                 (H, "H-PR-LINK", add("Hints from the issue discussion:\nsee https://github.com/o/r/pull/12\n")),
                 (H, "H-CODE-IN-HINT", add("Hints from the issue discussion:\n```\nx\n```\n")),
                 (T, "T-GRADER-IN-IMAGE", lambda f: f.update({"environment/Dockerfile": "FROM a:1\nCOPY tests/test_outputs.py /app\n"})),
                 (V, "G-CANARY", lambda f: f.update({"task.toml": "[environment]\n"}))]
        for tid, rule, edit in cases:
            with self.subTest(rule):
                self.check(tid, rule, "HOLD", lambda f: (f.update({"instruction.md": "The negative test_negative total.\n"}) if rule == "V-NAMES-F2P" else None, edit(f)))

    def test_code_outside_hint_is_not_a_hint_leak(self):
        _, fired = self.decide(H, lambda f: f.update({"instruction.md": "```\nx\n```\nHints from the issue discussion:\nplain\n"}))
        self.assertNotIn("H-CODE-IN-HINT", fired)


if __name__ == "__main__":
    unittest.main()
