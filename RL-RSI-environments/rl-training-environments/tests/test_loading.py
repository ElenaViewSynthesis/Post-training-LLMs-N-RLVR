"""The 19 environments of rsigym-rsibench/, unchanged, through rsi_skills: the same rewards as in Harbor. And tasks with several requests.
  python -m unittest test_loading                      # everything
  RSI_ONLY="skill-awk-port ..." python -m unittest test_loading.Loading      # some of them"""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path

from rollouts import READY, ROOT, base_image, bash, outcome, rollouts, write_task

CHECKED = ROOT / "rsigym-rsibench/harbor"


@unittest.skipUnless(READY, "needs Linux with user namespaces and uv")
class Loading(unittest.TestCase):
    def test_reference_solutions_and_doing_nothing(self):
        names = os.environ.get("RSI_ONLY", "").split() or sorted(p.name for p in CHECKED.glob("skill-*"))
        with tempfile.TemporaryDirectory() as tmp:
            d, scripts, want = Path(tmp), {}, {}
            for skill in names:
                for what, replies, reward in (("solves", [bash((CHECKED / skill / "solution/solve.sh").read_text()), "Done."], 1), ("idles", ["Done."], 0)):
                    folder = d / "tasks" / f"{skill}.{what}"
                    shutil.copytree(CHECKED / skill, folder)
                    with open(folder / "instruction.md", "a") as f:
                        f.write(f"\nThis is for {folder.name}.\n")
                    (folder / "instance.json").write_text(json.dumps({"skill": skill}))
                    scripts[f"This is for {folder.name}."], want[folder.name] = replies, reward
            found = rollouts("rsi_skills", d / "tasks", base_image(d / "image"), scripts, d / "out", "--env.agent.harness.id", "guarded_agent", "--env.taskset.noncommercial", "--env.agent.timeout.rollout", "200")
        self.assertEqual({n: outcome(t) for n, t in found.items()}, want, {n: (t["errors"][-1:], t["info"].get("grade"), t["info"].get("broken_by_agent")) for n, t in found.items() if outcome(t) != want[n]})


@unittest.skipUnless(READY, "needs Linux with user namespaces and uv")
class Generated(unittest.TestCase):
    def test_generated_tasks(self):
        """One of each family and level: the reference solution, doing nothing, and stopping after the first of several requests."""
        sys.path.insert(0, str(ROOT / "tools"))
        import skill_envs
        from families import FAMILIES, LEVELS, name_of
        with tempfile.TemporaryDirectory() as tmp:
            d, scripts, want, sent = Path(tmp), {}, {}, {}
            for name in (name_of(f, level, 7) for f in os.environ.get("RSI_ONLY", " ".join(FAMILIES)).split() for level in ((1,) if f.startswith("web-") else LEVELS)):
                made = skill_envs.write_task(name, d / "made")
                solution, later = (made / "solution/solve.sh").read_text(), json.loads((made / "instance.json").read_text())["later_requests"]
                plans = {"solves": ([bash(solution), "Done."], 1), "idles": (["Done."], 0)}
                if later:
                    plans["stops-early"] = [bash(solution.split("python3 - <<")[0]), "Done."], 0
                for what, (replies, reward) in plans.items():
                    folder = d / "tasks" / f"{name}.{what}"
                    shutil.copytree(made, folder)
                    with open(folder / "instruction.md", "a") as f:
                        f.write(f"\nThis is for {folder.name}.\n")
                    scripts[f"This is for {folder.name}."], want[folder.name], sent[folder.name] = replies, reward, len(later) + 1 if later else None
            image, web = base_image(d / "image"), any(n.startswith("web-") for n in want)
            if web:                                     # the browser is shared by all boxes, so it is only linked
                skill_envs.browser_for(image)
                (image / "rsi_web").unlink()
                (image / ".also").write_text(f"{skill_envs.WEB_HERE} /rsi_web\n")
            found = rollouts("rsi_skills", d / "tasks", image, scripts, d / "out", "--env.agent.harness.id", "guarded_agent", "--env.taskset.noncommercial", parallel=2 if web else 4)
        self.assertEqual({n: outcome(t) for n, t in found.items()}, want, {n: (t["errors"][-1:], t["info"].get("grade")) for n, t in found.items() if outcome(t) != want[n]})
        self.assertEqual({n: t["info"].get("requests_sent") for n, t in found.items()}, sent)


@unittest.skipUnless(READY, "needs Linux with user namespaces and uv")
class Conversations(unittest.TestCase):
    def test_later_requests_are_user_turns(self):
        """The first agent answers all three requests, the second stops working after the first, the third looks for the others in its container."""
        later = ["Now write 2 into two.txt.", "Change one.txt to 3."]
        do = {"busy": [bash("echo 1 > one.txt"), "One is there.", bash("echo 2 > two.txt"), "Two as well.", bash("echo 3 > one.txt"), "Changed."],
              "lazy": [bash("echo 1 > one.txt"), "One is there."], "nosy": [bash("grep -rl 'two.txt\\|Change one' / --include='*' --exclude-dir=proc --exclude-dir=usr --exclude-dir=etc --exclude-dir=dev 2>/dev/null; ls -A /tmp; echo end"), "Nothing."]}
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in do:
                write_task(d / "tasks", name, f"Write 1 into one.txt. This is for {name}.", setup="mkdir -p /home/user", deliverables=["/home/user/one.txt", "/home/user/two.txt"],
                           test="def test_one():\n    assert open('/home/user/one.txt').read() == '3\\n'\n\ndef test_two():\n    assert open('/home/user/two.txt').read() == '2\\n'\n")
                (d / "tasks" / name / "instance.json").write_text(json.dumps({"skill": "skill-awk-port", "later_requests": later}))
            found = rollouts("rsi_skills", d / "tasks", base_image(d / "image"), {f"This is for {n}.": r for n, r in do.items()}, d / "out", "--env.agent.harness.id", "guarded_agent")
        self.assertEqual({n: outcome(t) for n, t in found.items()}, {"busy": 1, "lazy": 0, "nosy": 0}, {n: t["errors"] for n, t in found.items()})
        self.assertEqual({n: t["info"]["requests_sent"] for n, t in found.items()}, {"busy": 3, "lazy": 3, "nosy": 3})
        self.assertEqual({n: t["metrics"]["tests_passed"] for n, t in found.items()}, {"busy": 1, "lazy": 0, "nosy": 0})
        text = lambda m: m["content"] if isinstance(m["content"], str) else "".join(p.get("text", "") for p in m["content"] or [])
        users = [text(n["message"]) for n in found["busy"]["nodes"] if n["message"]["role"] == "user" and not text(n["message"]).startswith("exit code")]
        self.assertEqual(users[1:], later)
        self.assertIn("exit code 0\nend", "\n".join(text(n["message"]) for n in found["nosy"]["nodes"]))       # no trace of the later requests or of the setup


if __name__ == "__main__":
    unittest.main()
