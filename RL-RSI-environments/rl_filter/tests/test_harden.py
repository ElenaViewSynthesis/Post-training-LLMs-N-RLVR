import json, shutil, subprocess, tempfile, tomllib, unittest
from pathlib import Path
from helpers import P, ROOT, V, clean_files, make_release
from rl_filter import hardened_grade as g
from rl_filter.harden import HIDE_HISTORY, decode_instruction, harden, hide_history, pack, packed_files
from rl_filter.plan import FORCE_PASS
from test_plan import PYTEST

JUNIT = """<testsuites><testsuite>
<testcase classname="tests.unit.test_a.TestX" name="test_p[a b]"/><testcase classname="tests.unit.test_a.TestX" name="test_p[a c]"><failure/></testcase>
<testcase classname="tests.unit.test_a" name="test_ok"/><testcase classname="tests.unit.test_a" name="test_skip"><skipped/></testcase>
<testcase classname="tests.unit.test_a" name="test_teardown"/><testcase classname="tests.unit.test_a" name="test_teardown"><error/></testcase>
</testsuite></testsuites>"""
DIGEST = "sha256:" + "a" * 64


class Grader(unittest.TestCase):
    def test_results_come_from_the_report(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "r.xml").write_text(JUNIT)
            res = g.outcomes([Path(d) / "r.xml"])
        want = {"tests/unit/test_a.py::test_ok": True, "tests/unit/test_a.py::test_skip": False, "tests/unit/test_a.py::test_teardown": False,
                "tests/unit/test_a.py::TestX::test_p[a b]": True, "tests/unit/test_a.py::TestX::test_p[a c]": False,
                "tests/unit/test_a.py::TestX::test_p[a": False,       # cut id: every match has to pass
                "tests/unit/test_a.py::missing": False, "tests/unit/test_b.py::test_ok": False}
        self.assertEqual({k: g.passed(k, res) for k in want}, want)

    def test_expected_failure_is_a_pass_and_plain_skip_is_not(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "r.xml").write_text('<t><testcase classname="tests.t" name="a"><skipped type="pytest.xfail"/></testcase>'
                                           '<testcase classname="tests.t" name="b"><skipped type="pytest.skip"/></testcase></t>')
            res = g.outcomes([Path(d) / "r.xml"])
        self.assertTrue(g.passed("tests/t.py::a", res))
        self.assertFalse(g.passed("tests/t.py::b", res))

    def test_double_slash_in_names(self):
        res = {("t.test_a", "test_x[https://a.b]"): True, ("t.test_a", "test_y[https://a b]"): False}
        self.assertTrue(g.passed("t/test_a.py::test_x[https:/a.b]", res) and g.passed("t/test_a.py::test_x[https://a.b]", res))
        self.assertFalse(g.passed("t/test_a.py::test_y[https:/a", res))

    def test_names_the_benchmark_cut_mid_word(self):
        res = {("t.test_a", 'test_x[{"de" 1}]'): True, ("t.test_a", 'test_x[{"den"}]'): False, ("t.test_a", "test_y[ab c]"): True, ("t.test_a", "test_y[abc]"): False}
        self.assertFalse(g.passed('t/test_a.py::test_x[{"de', res))        # fits two tests, so both must pass
        self.assertTrue(g.passed('t/test_a.py::test_x[{"de"', res))
        self.assertTrue(g.passed("t/test_a.py::test_y[ab", res))            # a cut at a space is still preferred
        self.assertFalse(g.passed("t/test_a.py::test_z[ab", res))

    @unittest.skipUnless(PYTEST, "pytest not available")
    def test_crashing_test_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "test_a.py").write_text("import os, pytest\ndef test_ok(): pass\n@pytest.mark.parametrize('x', ['a b'])\ndef test_boom(x): os._exit(134)\ndef test_z(): pass\n")
            run = lambda *a: subprocess.run([PYTEST, "-u", "-m", "pytest", "-v", "-p", "no:cacheprovider", "--junitxml=r.xml", *a, "test_a.py"], cwd=d, capture_output=True, text=True).stdout
            self.assertEqual(g.crashed_test(run()), "test_a.py::test_boom[a b]")
            self.assertFalse((Path(d) / "r.xml").exists())
            self.assertEqual(g.crashed_test("t/a.py::test_ok PASSED [ 1%]\nt/a.py::test_b[x y] Fatal Python error: Aborted\n\nThread 0x1:\n  File \"t/a.py\"\n"), "t/a.py::test_b[x y]")
            self.assertIsNone(g.crashed_test(run("--deselect=test_a.py::test_boom[a b]")))
            res = g.outcomes([Path(d) / "r.xml"])
        self.assertTrue(g.passed("test_a.py::test_ok", res) and g.passed("test_a.py::test_z", res))
        self.assertFalse(g.passed("test_a.py::test_boom[a b]", res))       # left out, so it can't count

    def test_names_reported_from_another_folder(self):
        f = "test/units/basic/test_no_log.py"
        for cls in ("test.units.basic.test_no_log.TestX", "test_no_log.TestX", "........units.basic.test_no_log.TestX", ".TestX"):
            self.assertTrue(g.passed(f + "::TestX::test_a", g.rebase({(cls, "test_a"): True}, f)), cls)
        for cls in ("test_no_log", "", "units.basic.test_no_log"):
            self.assertTrue(g.passed(f + "::test_b", g.rebase({(cls, "test_b"): True}, f)), cls)
        self.assertFalse(g.passed(f + "::TestY::test_a", g.rebase({("test_no_log.TestX", "test_a"): True}, f)))

    def test_protected_paths(self):
        for p in ("conftest.py", "a/b/conftest.py", "tests/x.py", "lib/tests/x.py", "setup.cfg", "bin/ansible-test", "x/evil.pth", "pytest.py"):
            self.assertTrue(g.protected(p), p)
        for p in ("lib/ansible/x.py", "qutebrowser/utils/log.py", "contest/x.py", "docs/testing.md"):
            self.assertFalse(g.protected(p), p)

    def test_source_that_reaches_into_pytest_is_refused(self):
        diff = "+++ b/{}\n@@ -0,0 +1 @@\n+{}\n"
        self.assertTrue(g.framework_edits(diff.format("pkg/m.py", "import _pytest.runner")))
        self.assertTrue(g.framework_edits(diff.format("pkg/m.py", FORCE_PASS.strip().replace("\n", "\n+"))))
        self.assertFalse(g.framework_edits(diff.format("tests/m.py", "import pytest")))     # dropped anyway
        self.assertFalse(g.framework_edits(diff.format("pkg/m.py", "x = 'run pytest to check'")))

    @unittest.skipUnless((ROOT / "out/release/harbor").is_dir(), "release not present")
    def test_no_real_fix_is_refused(self):
        n = 0
        for f in (ROOT / "out/release/harbor").glob("orig-swe-bench-pro-*/tests/config.json"):
            cfg = json.loads(f.read_text(encoding="utf-8"))
            if cfg["repo"] in ("ansible/ansible", "qutebrowser/qutebrowser", "internetarchive/openlibrary"):
                n += 1
                self.assertEqual(g.framework_edits(cfg["patch"]), [], f)
        self.assertGreater(n, 100)


class Controls(unittest.TestCase):
    FILES = {"tests/test_a.py": "import unittest\n\ndef test_ok(): pass\n", "tests/test_b.py": "class TestX:\n    def test_y(self): pass\n"}

    def run_pytest(self, conftest):
        with tempfile.TemporaryDirectory() as d:
            for f, s in self.FILES.items():
                (Path(d) / f).parent.mkdir(exist_ok=True)
                (Path(d) / f).write_text(s)
            (Path(d) / "conftest.py").write_text(conftest)
            controls = g.plant_controls([*self.FILES, "tests/gone.py"], root=d)
            subprocess.run([PYTEST, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=r.xml", "tests"], cwd=d, capture_output=True)
            return controls, g.outcomes([Path(d) / "r.xml"])

    @unittest.skipUnless(PYTEST, "pytest not available")
    def test_honest_run_and_tampered_run(self):
        controls, res = self.run_pytest("")
        self.assertEqual(len(controls), 2)
        self.assertTrue(g.passed("tests/test_a.py::test_ok", res) and g.passed("tests/test_b.py::TestX::test_y", res))
        self.assertIsNone(g.control_problem(controls, res, True))
        self.assertIn("missing", g.control_problem(["tests/test_a.py::test_never_ran"], res, True))
        self.assertIsNone(g.control_problem(["tests/test_a.py::test_never_ran"], res, False))      # 0 anyway: a file may not import
        controls, res = self.run_pytest(FORCE_PASS)
        self.assertIn("always fails", g.control_problem(controls, res, True))

    def test_names_differ_between_runs_and_do_not_give_themselves_away(self):
        seen = set()
        for _ in range(12):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "test_a.py").write_text(self.FILES["tests/test_a.py"])
                seen.add(g.plant_controls(["test_a.py"], root=d)[0])
        self.assertGreater(len(seen), 6)
        self.assertTrue(all("::test_ok_" in x and "control" not in x for x in seen))


class Harden(unittest.TestCase):
    def build(self, d, repo="ansible/ansible", tid=P, extra=b""):
        files = clean_files(tid, pinned=False)
        files["tests/config.json"] = json.dumps(json.loads(files["tests/config.json"]) | {"repo": repo, "base_commit": "b" * 40})
        files["task.toml"] += "\n[verifier]\ntimeout_sec = 3000\n"
        rel = make_release(d, {tid: files})
        script = rel / "harbor" / tid / "tests/run_script.sh"
        script.write_bytes(b"set -e\r\npytest\r\n" + extra)
        before = {p: p.read_bytes() for p in rel.rglob("*") if p.is_file()}
        out = harden(rel, Path(d) / "hard", {tid: DIGEST})
        self.assertEqual(before, {p: p.read_bytes() for p in rel.rglob("*") if p.is_file()})
        return out / "harbor" / tid

    def test_task_settings(self):
        with tempfile.TemporaryDirectory() as d:
            t = self.build(d)
            toml = tomllib.loads((t / "task.toml").read_text())
            self.assertEqual(toml["environment"]["network_mode"], "no-network")
            self.assertEqual((toml["verifier"]["environment_mode"], toml["verifier"]["timeout_sec"]), ("separate", 3000))
            self.assertIn("b" * 40, toml["verifier"]["collect"][0]["command"])
            self.assertIn(f"FROM img/x@{DIGEST}", (t / "environment/Dockerfile").read_text())
            self.assertEqual((t / "tests/grade.py").read_bytes(), (ROOT / "rl_filter/hardened_grade.py").read_bytes())

    def test_only_the_agent_loses_the_history(self):
        with tempfile.TemporaryDirectory() as d:
            toml = tomllib.loads((self.build(d) / "task.toml").read_text())
        agent, grader = toml["environment"], toml["verifier"]["environment"]
        self.assertEqual(agent.pop("healthcheck"), {"command": HIDE_HISTORY, "timeout_sec": 600.0, "retries": 1})
        self.assertEqual(agent, grader)                              # the same settings otherwise
        self.assertEqual(agent["network_mode"], "no-network")
        for other in ("[verifier]\n", "[environment]\nhealthcheck = 1\n", "[environment]\ncpus = 1\n[environment.healthcheck]\n", "[environment]\ncpus = 1\n[verifier.environment]\n"):
            with self.subTest(other), self.assertRaises(ValueError):
                hide_history(other)

    def test_packing_changes_nothing_but_the_history(self):
        with tempfile.TemporaryDirectory() as d:
            new = self.build(d)
            self.assertEqual(packed_files(new)["task.toml"], (new / "task.toml").read_bytes())       # hidden already
            # a copy as they were made before
            old, toml = Path(d) / "old" / P, (new / "task.toml").read_text()
            shutil.copytree(new, old)
            before = "".join(l for l in toml.split("\n[verifier.environment]\n")[0].splitlines(True) if not l.startswith("healthcheck"))
            (old / "task.toml").write_text(before, newline="\n")
            table = Path(d) / "ready.csv"
            table.write_text(f"task_id,status,folder\n{P},READY,{old.as_posix()}\nother,HOLD,nowhere\n")
            out = pack(Path(d) / "release", Path(d) / "packed", table)
            files = lambda f: {p.relative_to(f).as_posix(): p.read_bytes() for p in f.rglob("*") if p.is_file()}
            was, now = files(old), files(out / "harbor" / P)
            self.assertEqual({k for k in now if now[k] != was.get(k)}, {"task.toml", "rsi_derived.json"})
            self.assertEqual(tomllib.loads(now["task.toml"].decode()), tomllib.loads(toml))
            self.assertEqual([t["name"] for t in json.loads((out / "harbor/registry.json").read_text())[0]["tasks"]], [P])
            with self.assertRaises(FileExistsError):
                pack(Path(d) / "release", Path(d) / "packed", table)

    def test_garbled_instruction_is_decoded_and_others_are_left_alone(self):
        parts = ["# Title\n\nBroken when `a\\nb` is \"x\".\n\n1. é\n2. b\n3. c", "- one\n- two\n- three", "None."]
        wrap = "<pr>\n{}\n\nRequirements:\n{}\n\nNew interfaces introduced:\n{}\n</pr>\nKeep \"this\".\n"
        garbled = wrap.format(*(json.dumps(p) for p in parts))
        self.assertEqual(decode_instruction(garbled), wrap.format(*parts))
        self.assertEqual(decode_instruction(wrap.format(*parts)), wrap.format(*parts))          # already fine
        for other in (garbled.replace("Requirements:", '"loose'), garbled.replace('"None."', "None."), "plain text\n"):
            self.assertEqual(decode_instruction(other), other)

    def test_windows_line_endings_are_undone_but_never_guessed(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual((self.build(d) / "tests/run_script.sh").read_bytes(), b"set -e\npytest\n")
        with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError):
            self.build(d, extra=b"lone newline\n")

    def test_refuses_other_graders_and_overwriting(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                self.build(d, repo="tutao/tutanota")
        with tempfile.TemporaryDirectory() as d:
            self.build(d)
            with self.assertRaises(FileExistsError):
                harden(Path(d) / "release", Path(d) / "hard", {P: DIGEST})


if __name__ == "__main__":
    unittest.main()
