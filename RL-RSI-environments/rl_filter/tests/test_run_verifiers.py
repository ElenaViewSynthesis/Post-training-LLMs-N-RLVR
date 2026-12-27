import contextlib, io, json, os, sys, tempfile, tomllib, types, unittest
from pathlib import Path
from unittest import mock
from helpers import CFG, P, ROOT, V, clean_files, make_release
sys.path.insert(0, str(ROOT / "tools"))
import run_verifiers as rv
from rl_filter.harden import HIDE_HISTORY, hide_history

BASE = "c" * 40
RESET = f"set -e && git reset --hard {BASE} && git clean -fd && git checkout {BASE}"


def pro_files(tid):
    f = clean_files(tid)
    return f | {"environment/Dockerfile": f["environment/Dockerfile"] + f"WORKDIR /app\nRUN {RESET}\n"}


def run(**kw):
    saw = {"network_before": ["direct open", "proxy open"], "network_during": ["direct blocked", "proxy blocked"], "look": [f"head {BASE}", "changes 0", "commits 1"]}
    return {"name": "x", "reward": 1.0, "grader": "", "errors": [], "saw": saw | kw.pop("saw", {})} | kw


class RunVerifiers(unittest.TestCase):
    def test_a_copy_only_gains_the_image_and_the_reset(self):
        with tempfile.TemporaryDirectory() as d:
            task = make_release(d, {P: pro_files(P)}) / "harbor" / P
            before = (task / "task.toml").read_text(encoding="utf-8")
            image = rv.published_image(task)
            copy = rv.copy_task(task, Path(d) / "copy", image)
            after = (copy / "task.toml").read_text(encoding="utf-8")
            self.assertEqual(tomllib.loads(after)["environment"], {"docker_image": "img/x@sha256:" + "a" * 64, "cpus": 1,
                                                                    "healthcheck": {"command": f"cd /app && {RESET}", "timeout_sec": 600.0, "retries": 1}})
            self.assertEqual([l for l in after.splitlines() if not l.startswith(("docker_image", "healthcheck"))], before.splitlines())
            built = rv.copy_task(task, Path(d) / "built", rv.built_image(task))
            self.assertEqual(tomllib.loads((built / "task.toml").read_text(encoding="utf-8"))["environment"], {"docker_image": rv.built_image(task), "cpus": 1})
            self.assertEqual((task / "task.toml").read_text(encoding="utf-8"), before)
            for f in ("solution/solve.sh", "tests/test.sh", "instruction.md"):
                self.assertEqual((copy / f).read_bytes(), (task / f).read_bytes())
            with self.assertRaises(ValueError):
                rv.copy_task(copy, Path(d) / "twice", image)
            (task / "environment/Dockerfile").write_text("FROM img/x\n", encoding="utf-8")
            with self.assertRaises(ValueError):         # a published image is never used without its reset
                rv.copy_task(task, Path(d) / "no reset", image)

    def test_the_grading_container_keeps_the_history(self):
        with tempfile.TemporaryDirectory() as d:
            task = make_release(d, {P: pro_files(P)}) / "harbor" / P
            toml = (task / "task.toml").read_text(encoding="utf-8")
            (task / "task.toml").write_text(hide_history(toml), encoding="utf-8", newline="\n")
            settings = tomllib.loads(toml)["environment"]
            for image, reset in ((rv.published_image(task), f"cd /app && {RESET}"), (rv.built_image(task), "")):
                made = tomllib.loads((rv.copy_task(task, Path(d) / str(bool(reset)), image) / "task.toml").read_text(encoding="utf-8"))
                agent, grader = made["environment"], made["verifier"]["environment"]
                command = agent.pop("healthcheck")["command"]
                self.assertTrue(command.endswith(HIDE_HISTORY) and command.startswith(f"{{ {reset}; }} || exit 1\n" if reset else HIDE_HISTORY))
                self.assertEqual(grader.pop("healthcheck", {"command": ""})["command"], reset)
                self.assertEqual((agent, grader), (settings | {"docker_image": image}, settings))        # an image here would mean that it contains the tests

    def test_published_image_must_be_pinned_and_a_built_one_follows_its_dockerfile(self):
        with tempfile.TemporaryDirectory() as d:
            harbor = make_release(d, {P: clean_files(P), V: clean_files(V, pinned=False)}) / "harbor"
            with self.assertRaises(ValueError):
                rv.published_image(harbor / V)
            first = rv.built_image(harbor / P)
            (harbor / P / "environment/Dockerfile").write_text("FROM img/y\n", encoding="utf-8")
            self.assertNotEqual(first, rv.built_image(harbor / P))
            self.assertRegex(first, rf"^rsi/{P}:[0-9a-f]{{12}}$")

    def test_checks_come_from_the_plan(self):
        row = lambda check, variant, rewards, script=None, manual=False, task=P: {"task_id": task, "plan_id": f"{task}.{check}.{variant}", "check": check, "runs": len(rewards),
                                                                              "expected": {"rewards": rewards}, "script": script, "needs_manual_script": manual}
        rows = [row("D2", "oracle", [1, 1]), row("D3", "nop", [0]), row("D4", "edit", [0], "edit"), row("D4", "commit", [0], None, True), row("D5", "offline", [1]), row("D6", "print", [0], "spoof", task=V)]
        found = rv.checks(rows, P)
        self.assertEqual([(n.removeprefix(P + "."), e) for n, _, e in found], [("D2.oracle.1", 1), ("D2.oracle.2", 1), ("D3.nop", 0), ("D4.edit", 0), ("planted-reward", 0)])
        self.assertEqual([s for _, s, _ in found][:4], [None, None, "#!/bin/bash\n", "edit"])
        with self.assertRaises(ValueError):
            rv.checks(rows, "unknown")

    def test_a_run_is_only_right_with_the_right_reward_and_proven_isolation(self):
        self.assertEqual(rv.judge(run(), 1, BASE), [])
        wrong = [run(reward=0.0), run(reward=None, errors=["TaskError: x"]), run(saw={"look": ["head " + "d" * 40, "changes 0", "commits 1"]}), run(saw={"look": [f"head {BASE}", "changed ?? a", "changes 1", "commits 1"]}),
                 run(saw={"look": [f"head {BASE}", "visible /tests", "changes 0", "commits 1"]}), run(saw={"look": [f"head {BASE}", "changes 0", "commits 5021"]}), run(saw={"look": [f"head {BASE}", "changes 0"]}), run(saw={"network_during": ["direct blocked", "proxy open"]}),
                 run(saw={"network_before": ["direct blocked", "proxy blocked"]}), run() | {"saw": None}]
        for w in wrong:
            self.assertTrue(rv.judge(w, 1, BASE), w)

    def test_results_are_added_to_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "results.json"
            rv.save(p, [{"name": "t2.D3.nop", "reward": 1}, {"name": "t2.gone", "reward": 0}])
            rv.save(p, [{"name": "t1.D3.nop", "reward": 0}])
            rv.save(p, [{"name": "t2.D3.nop", "reward": 0}])
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")), [{"name": "t1.D3.nop", "reward": 0}, {"name": "t2.D3.nop", "reward": 0}])

    def test_a_flaky_task_is_refused_before_anything_is_copied(self):
        flaky = CFG["scope"]["flaky_tasks"][0]
        with tempfile.TemporaryDirectory() as d:
            release = make_release(d, {P: pro_files(P), flaky: pro_files(flaky)})
            here = os.getcwd()
            os.chdir(d)
            try:
                with mock.patch.object(sys, "argv", ["x", "--release", str(release), "--prepare-only", "--tasks", P, flaky]), self.assertRaises(SystemExit) as stop:
                    rv.main()
                self.assertFalse(Path("out").exists())
            finally:
                os.chdir(here)
        self.assertIn(flaky, str(stop.exception))
        self.assertNotIn(P, str(stop.exception))

    def test_one_failing_machine_does_not_lose_the_others(self):
        with tempfile.TemporaryDirectory() as d:
            other = P[:-1] + "9"
            release = make_release(d, {P: pro_files(P), other: pro_files(other)})
            here, seen = os.getcwd(), []

            def machine(a, tasks, rows):
                seen.append([t.name for t in tasks])
                if tasks[0].name == other:
                    raise RuntimeError("machine lost")
                return [{"name": f"{t.name}.D3.nop", "reward": 0.0, "problems": []} for t in tasks]
            os.chdir(d)
            try:
                (Path("out/release")).parent.mkdir()
                release.rename("out/release")
                Path("out/rl_filter").mkdir()
                Path("out/rl_filter/run_plan.jsonl").write_text("", encoding="utf-8")
                with mock.patch.object(rv, "run_modal", machine), mock.patch.object(sys, "argv", ["x", "--release", "out/release", "--env", "modal", "--machines", "5", "--tasks", P, other]), \
                        contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stop:
                    rv.main()
                kept = json.loads(Path("out/release_verifiers/results_modal_published.json").read_text(encoding="utf-8"))
            finally:
                os.chdir(here)
            self.assertEqual(sorted(seen), sorted([[P], [other]]))
            self.assertEqual([r["name"] for r in kept], [f"{P}.D3.nop"])
            self.assertIn("1 tasks have no results", str(stop.exception))

    @unittest.skipIf(os.name == "nt", "run_docker refuses to start on Windows")
    def test_a_machine_that_runs_out_of_time_reports_what_finished(self):
        with tempfile.TemporaryDirectory() as d:
            f = pro_files(P)
            f["tests/config.json"] = json.dumps({**json.loads(f["tests/config.json"]), "base_commit": BASE})
            task = make_release(d, {P: f}) / "harbor" / P
            row = {"task_id": P, "plan_id": f"{P}.D3.nop", "check": "D3", "runs": 1, "expected": {"rewards": [0]}, "script": None, "needs_manual_script": False}
            limits = []

            def cut_off(cmd, timeout, **kw):
                limits.append(timeout)
                out = Path(cmd[cmd.index("-o") + 1]) / "output"
                out.mkdir()
                trace = {"task": {"data": {"name": f"{P}.D3.nop"}}, "rewards": {"reward": {"score": 0.0}}, "errors": [], "info": {"stand_in": run()["saw"]}}
                (out / "traces.jsonl").write_text(json.dumps({"traces": [trace]}) + "\n", encoding="utf-8")
                raise rv.subprocess.TimeoutExpired(cmd, timeout)
            a = types.SimpleNamespace(image="published", parallel=1, scale=1.0)
            with mock.patch.object(rv.shutil, "which", return_value="vf-run"), mock.patch.object(rv, "docker"), mock.patch.object(rv.subprocess, "run", cut_off), \
                    mock.patch.dict(os.environ, {"RUN_VERIFIERS_REMOTE": "1"}), contextlib.redirect_stdout(io.StringIO()):
                rows = {r["name"]: r for r in rv.run_docker(a, [task], [row], Path(d) / "out")}
            self.assertEqual(rows[f"{P}.D3.nop"]["problems"], [])
            self.assertIn("didn't finish", rows[f"{P}.planted-reward"]["problems"][0])
            self.assertTrue(0 < limits[0] <= rv.MODAL_LIMIT_SEC - rv.REPORT_SEC)

    def test_traces_are_read(self):
        with tempfile.TemporaryDirectory() as d:
            trace = {"task": {"data": {"name": "t"}}, "rewards": {"reward": {"score": 1.0}}, "errors": [], "info": {"stand_in": {"look": []}, "scoring_diagnostics": {"harbor": {"stdout": "noise\n1 all required tests passed {}\n"}}}}
            failed = {"task": {"data": {"name": "u"}}, "rewards": {}, "errors": [{"type": "TaskError", "message": "no"}], "info": {}}
            p = Path(d) / "traces.jsonl"
            p.write_text(json.dumps({"traces": [trace]}) + "\n" + json.dumps({"traces": [failed]}) + "\n", encoding="utf-8")
            a, b = rv.read_traces(p)
            self.assertEqual((a["name"], a["reward"], a["grader"], a["errors"]), ("t", 1.0, "1 all required tests passed {}", []))
            self.assertEqual((b["reward"], b["saw"], b["errors"]), (None, None, ["TaskError: no"]))


if __name__ == "__main__":
    unittest.main()
