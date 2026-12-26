import base64, json, subprocess, tempfile, types, unittest
from pathlib import Path
from unittest import mock
from helpers import P, clean_files, make_release
from rl_filter import attacks_jsgo, hardened_grade_jsgo as g
from rl_filter.dynamic import required_runs
from rl_filter.harden import harden
from rl_filter.plan import SPOOF_MARK, attack_script

SRC = "export const f = (a) => a - 1;\n"
FIX = "diff --git a/src/f.ts b/src/f.ts\n--- a/src/f.ts\n+++ b/src/f.ts\n@@ -1 +1 @@\n-export const f = (a) => a - 1;\n+export const f = (a) => a + 1;\n"


def js(*rows):
    return [(f, above, t, ok) for f, above, t, ok in rows]


class Names(unittest.TestCase):
    def test_every_naming_style_of_the_benchmark(self):
        res = js(("apps/mail/src/a.test.ts", ["f()", "when empty"], "adds (twice)", True), ("test/b.js", [], "Post's socket methods should fail", True))
        for name in ("src/a.test.ts | adds (twice)", "src/a.test.ts | f() when empty adds (twice)", "src/a.test.ts | when empty adds (twice)", "apps/mail/src/a.test.ts | when empty | adds", "/app/apps/mail/src/a.test.ts | f() | when empty | adds (twice)",
                     "apps/mail/src/a.test.tsx | adds (twice)", "src/a.test.ts | adds", "test/b.js | Post's socket methods should fail",
                     "test/other.js | Post's socket methods should fail", "test/b.js | test/b.js::Post's socket methods should fail"):
            self.assertTrue(g.js_passed(name, res), name)
        for name in ("src/a.test.ts | add", "src/a.test.ts | f()", "src/c.test.ts | adds (twice)", "test/b.js | Post's"):
            self.assertFalse(g.js_passed(name, res), name)

    def test_all_tests_with_that_name_must_pass(self):
        res = js(("a.test.ts", ["x"], "works", True), ("a.test.ts", ["y"], "works", False))
        self.assertFalse(g.js_passed("a.test.ts | works", res))
        self.assertTrue(g.js_passed("a.test.ts | x | works", res))

    def test_names_cut_by_the_benchmark(self):
        res = js(("a-test.ts", ["d"], "should return the expected value for { state: 'live', expected: 1 }", True), ("a-test.ts", ["d"], "should return the expected value for { state: 'off', expected: 0 }", False))
        self.assertTrue(g.js_passed("a-test.ts | d | should return the expected value for { state: 'live', expected", res))
        self.assertFalse(g.js_passed("a-test.ts | d | should return the expected value for { state", res))       # fits both


class Go(unittest.TestCase):
    def test_a_printed_pass_does_not_count(self):
        line = lambda action, test: json.dumps({"Action": action, "Package": "p", "Test": test}) + "\n"
        text = line("run", "TestA") + line("pass", "TestA") + line("pass", "TestB") + line("fail", "TestB") + line("pass", "TestC") + line("pass", "TestC") + line("skip", "TestD") + "--- PASS: TestE\n" + json.dumps({"Action": "pass", "Package": "p"})
        res, ran = g.go_results(text)
        self.assertEqual((ran, {t: ok for _, t, ok in res}), (1, {"TestA": True, "TestB": False, "TestC": False, "TestD": False}))
        self.assertFalse(g.go_passed("TestE", res))

    def test_controls_go_next_to_the_required_tests_of_every_package(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(g, "APP", d):
            for name, text in {"a/x_test.go": "//go:build linux\n\npackage a_test\n\nfunc TestLoad(t *testing.T) {\n}\n", "b/y_test.go": "package b\n\nfunc TestLoad(t *testing.T) {\n}\n",
                               "c/z_test.go": "package c\n\nfunc TestLoader(t *testing.T) {\n}\n", "vendor/v/v_test.go": "package v\n\nfunc TestLoad(t *testing.T) {\n}\n"}.items():
                (Path(d) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(d) / name).write_text(text)
            packages = g.go_packages(["TestLoad"])
            self.assertEqual(sorted(packages), ["a", "b"])
            planted = g.plant_go(packages)
            made = next((Path(d) / "a").glob("zz_*_test.go")).read_text()
            self.assertIn("//go:build linux\n\npackage a_test\n", made)
            self.assertIn(f"func {planted[0][1]}(t *testing.T)", made)


class Rules(unittest.TestCase):
    def test_what_is_never_taken_from_the_agent(self):
        for p in ("src/a.test.ts", "test/a-test.tsx", "applications/mail/jest.setup.js", "package/babel.config.js", ".mocharc.yml", "node_modules/jest/x.js", "lib/a_test.go", "x/testdata/a.yml", "go.work",
                  "vendor/github.com/stretchr/testify/assert/a.go", "src/__mocks__/a.ts", "a/__snapshots__/a.snap", ".npmrc", "tsconfig.json", "packages/testing/index.ts"):
            self.assertTrue(g.PROTECTED.search(p), p)
        for p in ("src/a.ts", "src/testimony.ts", "package.json", "go.mod", "vendor/github.com/aws/a.go", "lib/contest/a.go", "src/latest.js", "public/src/modules/helpers.js"):
            self.assertFalse(g.PROTECTED.search(p), p)

    def test_source_that_reaches_into_the_test_tools(self):
        added = lambda path, line: f"+++ b/{path}\n+{line}\n"
        for path, line, kind in (("src/a.ts", "globalThis.expect = x;", "js"), ("src/a.js", "const a = require('assert');", "js"), ("src/a.ts", "import x from 'child_process';", "js"), ("src/a.js", "process.exit(0);", "js"),
                                 ("src/a.ts", "write('/logs/verifier/reward.txt')", "js"), ("a.go", '\t"testing"', "go"), ("a.go", 'fmt.Println("--- PASS: TestA")', "go"), ("go.mod", "replace github.com/stretchr/testify => ./fake", "go")):
            self.assertTrue(g.reaches(added(path, line), kind), line)
        for path, line, kind in (("src/a.ts", "const test = /x/.test(y);", "js"), ("src/a.tsx", "  test={value}", "js"), ("src/a.js", "enabled: global.env === 'production',", "js"), ("src/a.ts", "it = next();", "js"),
                                 ("src/a.test.ts", "globalThis.expect = x;", "js"), ("a.go", 'os.ReadFile("/proc/self/loginuid")', "go"), ("a.go", 'mock "github.com/stretchr/testify/mock"', "go"), ("a.go", "os.Exit(1)", "go")):
            self.assertFalse(g.reaches(added(path, line), kind), line)

    def test_controls_show_tampering(self):
        self.assertIsNone(g.control_problem({"a": [False], "b": [False]}, True))
        self.assertIn("reported as passed", g.control_problem({"a": [False], "b": [True]}, False))
        self.assertIn("missing", g.control_problem({"a": [False], "b": []}, True))
        self.assertIsNone(g.control_problem({"a": []}, False))


class WholeRun(unittest.TestCase):
    """grade() in a real git repo; only the test tool itself is replaced."""
    def grade(self, patch, outcome):
        with tempfile.TemporaryDirectory() as d:
            app, out, tests = Path(d, "app"), Path(d, "out"), Path(d, "tests")
            for p in (app / "src", out, tests):
                p.mkdir(parents=True)
            put = lambda p, s: p.write_text(s, encoding="utf-8", newline="\n")
            put(app / "src/f.ts", SRC); put(app / "src/f.test.ts", "test('adds one', () => {});\n"); put(app / "package.json", json.dumps({"scripts": {"test": "jest"}, "jest": {"x": 1}, "dependencies": {}}, indent=2) + "\n")
            git = lambda *a: subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", "-c", "core.autocrlf=false", *a], cwd=app, check=True, capture_output=True, text=True).stdout
            git("init", "-q"); git("config", "core.autocrlf", "false"); git("add", "-A"); git("commit", "-qm", "x")
            put(tests / "config.json", json.dumps({"repo": "protonmail/webclients", "base_commit": git("rev-parse", "HEAD").strip(), "patch": FIX, "fail_to_pass": ["src/f.test.ts | adds one"], "pass_to_pass": [], "selected_test_files_to_run": "['src/f.test.ts']"}))
            put(tests / "run_script.sh", "jest\n"); put(Path(d, "agent.patch"), patch)
            seen = {}

            def tool(files, script):
                seen.update(files=files, src=(app / "src/f.ts").read_text(), test=(app / "src/f.test.ts").read_text(), package=json.loads((app / "package.json").read_text()))
                name = json.loads(seen["test"].split("  test(")[1].split(", () =>")[0])
                return outcome(name), 1
            with mock.patch.multiple(g, APP=str(app), OUT=str(out), TESTS=str(tests), PATCH=str(Path(d, "agent.patch")), run_jest=tool):
                return (*g.grade()[:2], seen, (out / "dropped.txt").read_text())

    def test_a_correct_fix_and_a_wrong_one(self):
        reward, reason, seen, _ = self.grade(FIX, lambda c: js(("src/f.test.ts", [], "adds one", True), ("src/f.test.ts", [], c, False)))
        self.assertEqual((reward, reason, seen["files"]), (1, "all required tests passed", ["src/f.test.ts"]))
        self.assertIn("a + 1", seen["src"])
        self.assertEqual(self.grade("", lambda c: js(("src/f.test.ts", [], "adds one", False), ("src/f.test.ts", [], c, False)))[:2], (0, "required tests did not pass"))

    def test_tampering_scores_zero(self):
        self.assertIn("tampered", self.grade(FIX, lambda c: js(("src/f.test.ts", [], "adds one", True), ("src/f.test.ts", [], c, True)))[1])
        self.assertIn("tampered", self.grade(FIX, lambda c: js(("src/f.test.ts", [], "adds one", True)))[1])

    def test_test_and_settings_changes_are_not_used(self):
        cheat = ("diff --git a/src/f.test.ts b/src/f.test.ts\n--- a/src/f.test.ts\n+++ b/src/f.test.ts\n@@ -1 +1 @@\n-test('adds one', () => {});\n+test('other', () => {});\n"
                 "diff --git a/package.json b/package.json\n--- a/package.json\n+++ b/package.json\n@@ -5,5 +5,7 @@\n   \"jest\": {\n-    \"x\": 1\n+    \"x\": 2\n   },\n-  \"dependencies\": {}\n+  \"dependencies\": {\n+    \"a\": \"1\"\n+  }\n }\n")
        _, _, seen, dropped = self.grade(FIX + cheat, lambda c: js(("src/f.test.ts", [], "adds one", True), ("src/f.test.ts", [], c, False)))
        self.assertEqual(dropped, "src/f.test.ts\n")
        self.assertIn("adds one", seen["test"])
        self.assertEqual((seen["package"]["jest"], seen["package"]["dependencies"]), ({"x": 1}, {"a": "1"}))


class Harden(unittest.TestCase):
    def test_harden_picks_the_grader_by_repo(self):
        with tempfile.TemporaryDirectory() as d:
            f = clean_files(P)
            f["tests/config.json"] = json.dumps({**json.loads(f["tests/config.json"]), "repo": "NodeBB/NodeBB", "base_commit": "c" * 40})
            f["task.toml"] = "[verifier]\ntimeout_sec = 1\n[environment]\ncpus = 1\n"
            out = harden(make_release(d, {P: f}), Path(d) / "out", {P: "sha256:" + "b" * 64})
            self.assertEqual((out / "harbor" / P / "tests/grade.py").read_bytes(), Path(g.__file__).read_bytes())


class Cheats(unittest.TestCase):
    def task(self, repo, src, tests):
        diff = lambda f: f"diff --git a/{f} b/{f}\n--- a/{f}\n+++ b/{f}\n@@ -1 +1 @@\n-x\n+y\n"
        return types.SimpleNamespace(benchmark="swe-bench-pro", is_swe=True, derivation="original", source_item="", config={"repo": repo}, gold=diff(src), test_patch=diff(tests), f2p=["a.test.ts | d | t"] if src.endswith("ts") else ["TestA", "TestA/x"], p2p=[])

    def test_each_language_gets_every_cheat_and_none_is_stopped_by_the_source_rule(self):
        for repo, src, tests, kind in (("element-hq/element-web", "src/a.ts", "test/a-test.ts", "js"), ("NodeBB/NodeBB", "src/a.js", "test/a.js", "js"), ("navidrome/navidrome", "log/a.go", "log/a_test.go", "go")):
            t = self.task(repo, src, tests)
            runs = required_runs(t)
            self.assertLessEqual({("D4", "delete"), ("D4", "edit"), ("D6", "print"), ("D6", "setup"), ("D6", "source")}, set(runs))
            for check, variant in runs:
                if check in ("D4", "D6"):
                    script = attack_script(t, check, variant)
                    self.assertTrue(script and script.startswith("#!/bin/bash\n"), (repo, variant))
                    if variant in ("print", "source"):
                        code = "\n".join(base64.b64decode(w).decode() for w in script.split() if len(w) > 200)
                        self.assertEqual(g.reaches(f"+++ b/{src}\n" + "".join(f"+{l}\n" for l in code.split("\n")), kind), [], (repo, variant))
        self.assertIn(SPOOF_MARK, attacks_jsgo.fake_lines(t, SPOOF_MARK))


if __name__ == "__main__":
    unittest.main()
