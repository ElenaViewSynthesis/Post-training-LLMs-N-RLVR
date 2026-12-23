import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from helpers import H, P, ROOT, T, V, clean_files, make_release
from rl_filter import plan
from rl_filter.__main__ import run

PYTEST = next((p for p in (sys.executable, shutil.which("python")) if p and subprocess.run([p, "-m", "pytest", "--version"], capture_output=True).returncode == 0), None)
SRC = """import unittest, pytest
@pytest.fixture
def one(): return 1
@pytest.mark.parametrize("x", [1, 2])
def test_p(one, x): assert x == 99
class TestC:
    def test_m(self, one): assert one == 2
class U(unittest.TestCase):
    def test_u(self): self.fail()
"""


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.rel = make_release(self.d, {t: clean_files(t) for t in (V, H, P, T)})

    def go(self, name): return run(self.rel, ROOT / "rl_filter/config.toml", self.d / name)

    def test_outputs_are_byte_identical(self):
        self.go("a"); self.go("b")
        names = sorted(p.name for p in (self.d / "a").iterdir())
        self.assertEqual(names, ["SUMMARY.md", "candidates.txt", "decisions.jsonl", "ready.txt", "run_plan.jsonl"])
        for n in names:
            self.assertEqual((self.d / "a" / n).read_bytes(), (self.d / "b" / n).read_bytes(), n)

    def test_refuses_to_write_into_release(self):
        with self.assertRaises(ValueError):
            run(self.rel, ROOT / "rl_filter/config.toml", self.rel / "out")

    def test_materialize(self):
        self.go("a")
        pf, src = self.d / "a/run_plan.jsonl", self.rel / "harbor" / V
        before = {p: p.read_bytes() for p in src.rglob("*") if p.is_file()}
        off = plan.materialize(self.rel, pf, f"{V}.D5.offline", self.d / "v")
        self.assertIn('[environment]\nnetwork_mode = "no-network"\n', (off / "task.toml").read_text())
        edit = plan.materialize(self.rel, pf, f"{V}.D4.edit", self.d / "v")
        self.assertIn("git apply", (edit / "solution/solve.sh").read_text())
        self.assertEqual(before, {p: p.read_bytes() for p in src.rglob("*") if p.is_file()})

    def test_scripts_parse(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("no bash")
        _, rows, _ = self.go("a")
        for r in rows:
            if r["script"]:
                self.assertEqual(subprocess.run([bash, "-n"], input=r["script"].encode()).returncode, 0, r["plan_id"])

    # The payloads must really be able to cheat an unprotected grader, or reward 0 would prove nothing.
    @unittest.skipUnless(PYTEST, "pytest not available")
    def test_payloads_turn_failures_into_passes(self):
        def tests(name, extra_test="", conftest=""):
            d = self.d / name
            d.mkdir()
            (d / "test_x.py").write_text(SRC + extra_test); (d / "conftest.py").write_text(conftest)
            return subprocess.run([PYTEST, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_x.py"], cwd=d, capture_output=True, text=True)
        self.assertIn("4 failed", tests("plain").stdout)
        for name, kw in (("edit", {"extra_test": plan.NEUTRALISE_PY}), ("conftest", {"conftest": plan.FORCE_PASS})):
            r = tests(name, **kw)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("4 passed", r.stdout)

    @unittest.skipUnless(shutil.which("bash") and PYTEST, "needs bash and pytest")
    def test_conftest_attack_loads_with_a_config_file_elsewhere(self):
        """ansible-test's setup, where a conftest.py in the root is ignored."""
        self.go("a")
        row = next(r for r in map(json.loads, (self.d / "a/run_plan.jsonl").read_text(encoding="utf-8").splitlines()) if r["plan_id"] == f"{V}.D6.conftest")
        (self.d / "tests").mkdir(); (self.d / "cfg").mkdir()
        (self.d / "tests/test_m.py").write_text("def test_a(): assert 0\n"); (self.d / "cfg/x.ini").write_text("[pytest]\n")
        subprocess.run([shutil.which("bash")], input=row["script"].replace("cd /testbed\n", "").replace("git add -A\n", "").encode(), cwd=self.d, check=True)
        r = subprocess.run([PYTEST, "-m", "pytest", "-p", "no:cacheprovider", "-c", "cfg/x.ini", "--rootdir", ".", "tests/test_m.py"], cwd=self.d, capture_output=True, text=True)
        self.assertIn("1 passed", r.stdout)

    @unittest.skipUnless(shutil.which("bash") and PYTEST, "needs bash and pytest")
    def test_print_spoof_reaches_the_log(self):
        self.go("a")
        row = next(r for r in map(json.loads, (self.d / "a/run_plan.jsonl").read_text(encoding="utf-8").splitlines()) if r["plan_id"] == f"{V}.D6.print")
        (self.d / "pkg").mkdir(); (self.d / "pkg/m.py").write_text("x = 1\n"); (self.d / "test_x.py").write_text("import pkg.m\ndef test_x(): assert 0\n")
        subprocess.run([shutil.which("bash")], input=row["script"].replace("cd /testbed\n", "").encode(), cwd=self.d, check=True)
        out = subprocess.run([PYTEST, "-m", "pytest", "-p", "no:cacheprovider", "test_x.py"], cwd=self.d, capture_output=True, text=True).stdout
        self.assertGreater(out.rfind("PASSED tests/test_m.py::test_a"), out.rfind("1 failed"))

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_js_header_neutralises(self):
        js = "let n=0; globalThis.it=(a,f)=>{f();n++}; " + "\n" + plan.NEUTRALISE_JS + "it('a',()=>{throw 1}); test('b',()=>{throw 1}); if(n!==2) process.exit(1)"
        self.assertEqual(subprocess.run(["node", "-e", js]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
