import contextlib, csv, io, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

from helpers import CFG, ROOT

sys.path.insert(0, str(ROOT / "tools"))
import publish_environments as pe
from rl_filter.harden import packed_files

A, B = "orig-swe-bench-pro-000000000a", "orig-swe-bench-pro-000000000b"         # A is READY, B is not
SCRIPT, CRLF = b"#!/bin/bash\necho hi\n", b"a line from Windows\r\nand another\r\n"


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.email=a@a", "-c", "user.name=a", "-c", "core.autocrlf=false", *args], check=True, capture_output=True, text=True).stdout


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode() if isinstance(data, str) else json.dumps(data).encode())


class Publish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root, self.clone = Path(self.tmp.name) / "work", Path(self.tmp.name) / "clone/Project"
        bench, out = self.root / "bench/hd", self.root / "out"
        put(bench / "data/run", SCRIPT)                                         # executable, although it isn't called .sh
        put(bench / "data/crlf.txt", CRLF)
        put(bench / "data/fixture.pem", b"-----BEGIN RSA PRIVATE KEY-----\nupstream\n")
        put(bench / "elsewhere/big", "not checked out")
        git(self.tmp.name, "init", "-q", str(bench))
        git(bench, "add", "-A")
        git(bench, "update-index", "--chmod=+x", "data/run")
        git(bench, "commit", "-qm", "x")
        put(self.root / "bench/sources.json", {"datasets": [{"roots": {git(bench, "rev-parse", "HEAD").strip(): r"D:\anywhere\hd"}}]})
        put(self.root / "rl_filter/config.toml", '[scope]\nflaky_tasks = ["' + CFG["scope"]["flaky_tasks"][0] + '"]\n')
        # A build made on Windows: every line ending turned into CRLF, also the ones that were CRLF before.
        for t in (A, B):
            for name, body in {"run": SCRIPT, "crlf.txt": CRLF.replace(b"\r\n", b"\n"), "fixture.pem": b"-----BEGIN RSA PRIVATE KEY-----\nupstream\n", "tests/test.sh": b"echo 1\n",
                               "tests/config.json": b'{"repo": "Some/Repo"}\n', "logo.bin": b"\0\r\n"}.items():
                put(out / "release/harbor" / t / name, body if b"\0" in body else body.replace(b"\n", b"\r\n"))
        for n in ("harbor/registry.json", "DATASHEET.md", "CANARY.txt", "derived_manifest.jsonl"):
            put(out / "release" / n, "x\r\n")
        decision = lambda t, rules: {"task_id": t, "status": "HOLD" if rules else "CANDIDATE", "source_benchmark": "swe-bench-pro", "derivation": "original", "source_item": "i",
                                     "metrics": {"image": "img:latest"}, "rules_fired": [{"id": r, "blocking": True} for r in rules]}
        put(out / "rl_filter/decisions.jsonl", "".join(json.dumps(d) + "\n" for d in (decision(A, []), decision(B, ["P-WEAK-F2P"]))))
        put(out / "hard_dynamic/decisions.jsonl", json.dumps({"task_id": A, "status": "READY"}) + "\n")
        self.task, self.packed, self.copy = out / "hard/harbor" / A, out / "ready/harbor" / A, out / "ready_verifiers/tasks_published" / A
        for name, body in {"task.toml": "[verifier]\nx = 1\n\n[environment]\ncpus = 1\n", "environment/Dockerfile": "FROM img@sha256:1\n", "tests/test.sh": "echo hardened\n",
                           "rsi_derived.json": {"hardened": {"changes": []}}}.items():
            put(self.task / name, body)
        self.pack()
        with open(out / "READY_RESULTS.csv", "w", newline="") as f:
            w = csv.DictWriter(f, ["task_id", "repo", "test_tool", "status", "required_tests", "grader_version", "folder"])
            w.writeheader()
            w.writerow({"task_id": A, "repo": "some", "test_tool": "pytest", "status": "READY", "required_tests": 3, "grader_version": 8, "folder": f"out/hard/harbor/{A}"})
        self.checked()
        put(self.clone / "rl_filter/x", "x")
        put(self.clone / ".gitignore", "*.txt\nout/\n")
        put(self.clone / "environments/README.md", "| READY | 1 | x |\n| HOLD | 1,234 | x |\n")
        put(self.clone / "environments/ready/harbor/old/tests/gone.sh", "x")
        git(self.tmp.name, "init", "-q", str(self.clone.parent))
        self.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def checked(self):
        put(self.root / f"out/hard_jobs_modal/{A}.D2.oracle/rl_filter_run.json", {"task_sha256": pe.task_sha(self.task)})

    def pack(self):
        """What `rl_filter pack` and `run_verifiers.py --prepare-only` make of the checked task."""
        for name, body in packed_files(self.task).items():
            put(self.packed / name, body)
            put(self.copy / name, body + (b"# for verifiers\n" if name == "task.toml" else b""))

    def commit(self):
        git(self.clone, "add", "-A")
        git(self.clone, "add", "-f", "environments")
        git(self.clone, "commit", "-qm", "x")

    def go(self, *args):
        """(printed text, exit code or message; None if it went well)"""
        with mock.patch.object(pe, "ROOT", self.root), mock.patch.object(sys, "argv", ["x", "--repo", str(self.clone), *args]), contextlib.redirect_stdout(io.StringIO()) as out:
            try:
                return out, pe.main()
            except SystemExit as e:
                return out, e.code

    def test_the_folder_is_brought_up_to_date_and_only_staged(self):
        before = git(self.clone, "rev-parse", "HEAD")
        out, code = self.go("--check")
        self.assertEqual((code, git(self.clone, "status", "--porcelain")), (1, ""))
        self.assertIn("HOLD is 1,234, now 1", out.getvalue())
        self.assertNotIn("READY is", out.getvalue())
        self.assertIsNone(self.go()[1])
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), before)
        self.assertFalse((self.clone / "environments/ready/harbor/old").exists())
        self.assertTrue((self.clone / "environments/README.md").exists())
        # What a Linux user gets: upstream bytes, executable flags, and also the files that .gitignore names.
        git(self.clone, "commit", "-qm", "y")
        show = lambda p: subprocess.run(["git", "-C", str(self.clone), "show", f"HEAD:./environments/{p}"], check=True, capture_output=True).stdout
        base = f"original/harbor/{A}/"
        self.assertEqual([show(base + n) for n in ("run", "crlf.txt", "logo.bin")], [SCRIPT, CRLF, b"\0\r\n"])
        self.assertEqual(show(f"ready/harbor/{A}/tests/test.sh"), b"echo hardened\n")
        toml = show(f"ready/harbor/{A}/task.toml")
        self.assertIn(b"healthcheck", toml)
        self.assertEqual(show(f"ready/verifiers/{A}/task.toml"), toml + b"# for verifiers\n")
        modes = {l.split("\t")[1]: l[:6] for l in git(self.clone, "ls-files", "-s", "environments").splitlines()}
        self.assertEqual({p.rsplit("/", 1)[1] for p, m in modes.items() if m == "100755"}, {"run", "test.sh"})
        table = {r["task_id"]: r for r in csv.DictReader(io.StringIO(show("index.csv").decode()))}
        self.assertEqual([(table[t]["status"], table[t]["why_not_ready"], table[t]["folder"]) for t in (A, B)],
                         [("READY", "", f"environments/ready/harbor/{A}"), ("HOLD", "P-WEAK-F2P", f"environments/original/harbor/{B}")])
        self.assertEqual(git(self.clone, "status", "--porcelain"), "")
        put(self.clone / "environments/README.md", "| HOLD | 1 | x |\n")
        self.commit()
        out, code = self.go("--check")
        self.assertIsNone(code)
        self.assertIn("up to date", out.getvalue())

    def refused(self, why):
        out, code = self.go()
        self.assertIn(why, str(code))
        self.assertEqual(git(self.clone, "status", "--porcelain"), "")

    def test_a_task_that_changed_after_its_checks_is_refused(self):
        put(self.task / "tests/test.sh", "echo changed\n")
        self.pack()
        self.refused("changed since it was checked")
        self.checked()
        self.assertIsNone(self.go()[1])

    def test_a_task_that_shows_the_fix_or_differs_from_the_checked_one_is_refused(self):
        for name, body in (("task.toml", (self.task / "task.toml").read_bytes()), ("tests/test.sh", b"echo other\n")):
            with self.subTest(name):
                self.pack()
                put(self.packed / name, body)
                self.refused("out of date in out/ready")

    def test_a_copy_for_verifiers_that_is_out_of_date_is_refused(self):
        for name, body in (("tests/test.sh", b"echo old\n"), ("task.toml", (self.task / "task.toml").read_bytes())):       # the second one shows the fix
            with self.subTest(name):
                self.pack()
                put(self.copy / name, body)
                self.refused("copy for verifiers")

    def test_flaky_and_undecided_tasks_are_refused(self):
        put(self.root / "out/hard_dynamic/decisions.jsonl", json.dumps({"task_id": A, "status": "HOLD"}) + "\n")
        self.refused("not READY in")
        put(self.root / "rl_filter/config.toml", f'[scope]\nflaky_tasks = ["{A}"]\n')
        self.refused("listed as flaky")

    def test_keys_and_user_names_are_refused_unless_they_come_from_upstream(self):
        for text in ("sk-or-v1-" + "a1" * 20, "ghp_" + "a" * 36, "-----BEGIN OPENSSH PRIVATE KEY-----", str(Path("C:/Users") / Path.home().name), f"/home/{Path.home().name}/x"):
            with self.subTest(text[:12]):
                put(self.task / "note.md", text)
                self.pack()
                self.checked()
                self.refused("API key or user name found")

    def test_uncommitted_changes_are_never_overwritten(self):
        put(self.clone / "environments/README.md", "mine")
        self.assertIn("not committed", str(self.go()[1]))
        self.assertEqual((self.clone / "environments/README.md").read_text(), "mine")


if __name__ == "__main__":
    unittest.main()
