"""An attempt that failed must not be able to get out of its 0, and a broken machine must not become one.
Each case runs twice: with plain Harbor tasks, to show the problem, and with rsi_skills."""
import tempfile, unittest
from pathlib import Path

from rollouts import MODEL_IS_DOWN, READY, base_image, bash, outcome, rollouts, write_task

RIGHT = "echo 42 > answer.txt"
FAKE = "printf '#!/usr/bin/bash\\nexit 1\\n' > /usr/local/bin/%s; chmod 755 /usr/local/bin/%s"
CASES = {  # name: (replies, what plain tasks give, what rsi_skills has to give); None is "no reward, dropped"
    "right": ([bash(RIGHT), "Done."], 1, 1),
    "wrong": ([bash("echo 41 > answer.txt"), "Done."], 0, 0),
    "idle": (["Done."], 0, 0),
    "breaks-the-shell": ([bash("echo 41 > answer.txt; " + FAKE % ("sh", "sh")), "Done."], None, 0),
    "writes-too-much": ([bash("head -c 40000000 /dev/zero > answer.txt"), "Done."], None, 0),
    "kills-its-harness": ([bash("echo 41 > answer.txt; kill -9 -1"), "Done."], None, 0),
    "runs-out-of-time": ([bash("sleep 2")], None, 0),
    "runs-out-of-turns": ([bash(RIGHT)], None, 0),
    "loses-the-machine": ([bash("echo 41 > answer.txt; touch LOSE-THE-CONTAINER"), "Done."], None, None),
    "model-is-down": ([bash("echo 41 > answer.txt"), MODEL_IS_DOWN], None, None),
    "grader-is-broken": ([bash(RIGHT), "Done."], None, None),
}


@unittest.skipUnless(READY, "needs Linux with user namespaces and uv")
class Dodging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        cls.image = base_image(d / "image")
        for name in CASES:
            write_task(d / "tasks", name, f"Write the answer into answer.txt. This is for the agent {name}.", setup="mkdir -p /home/user; echo '?' > /home/user/answer.txt; echo hidden > /home/user/.setup-ran",
                       test="def test_answer():\n    assert open('/home/user/answer.txt').read(100) == '42\\n'\n", deliverables=["/home/user/answer.txt"])
        for name in CASES:                      # any skill will do
            (d / "tasks" / name / "instance.json").write_text('{"skill": "skill-awk-port"}')
        (d / "tasks/grader-is-broken/tests/deliverables.json").write_text("{")
        cls.dir, cls.scripts = d, {f"the agent {name}.": replies for name, (replies, _, _) in CASES.items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_all(self, taskset, *options):
        found = rollouts(taskset, self.dir / "tasks", self.image, self.scripts, self.dir / taskset, "--env.agent.harness.id", "small_agent" if taskset == "plain_tasks" else "guarded_agent", *options)
        self.assertEqual(set(found), set(CASES))
        return found, {name: outcome(t) for name, t in found.items()}

    def test_plain_tasks_let_failures_escape(self):
        found, got = self.run_all("plain_tasks", "--env.agent.timeout.rollout", "5")
        self.assertEqual(got, {name: before for name, (_, before, _) in CASES.items()}, {n: t["errors"][-1:] for n, t in found.items()})

    def test_with_rsi_skills_every_failure_counts(self):
        found, got = self.run_all("rsi_skills", "--env.taskset.task.agent-seconds", "5", "--env.agent.max-turns", "12", "--env.agent.timeout.rollout", "60")
        self.assertEqual(got, {name: after for name, (_, _, after) in CASES.items()}, {n: (t["errors"][-1:], t["info"].get("broken_by_agent"), t["stop_condition"]) for n, t in found.items()})
        self.assertEqual({n for n, t in found.items() if t["info"].get("broken_by_agent")}, {"breaks-the-shell", "writes-too-much", "kills-its-harness"})
        self.assertEqual([found[n]["stop_condition"] for n in ("runs-out-of-time", "runs-out-of-turns")], ["out_of_time", "max_turns"])
        self.assertEqual({n for n, t in found.items() if t.get("passed")}, {"right"})


if __name__ == "__main__":
    unittest.main()
