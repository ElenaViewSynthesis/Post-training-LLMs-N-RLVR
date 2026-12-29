"""The generators: same arguments, same bytes; and hidden tests that notice every bug of the pool but never fail the right solution.
Needs only Python 3.12 and pytest. RSI_PART=1/2 runs the first half of the slow ones."""
import os, random, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/rsi_skills"))
from families import FAMILIES, LEVELS, family, name_of, parse  # noqa: E402
from families import trainer_policy, trainer_queue  # noqa: E402
from families.repair import apply  # noqa: E402

PART, PARTS = map(int, os.environ.get("RSI_PART", "1/1").split("/"))


class Generators(unittest.TestCase):
    def test_same_arguments_same_bytes(self):
        for skill in FAMILIES:
            for level in LEVELS:
                a, b = family(skill).make(7, level), family(skill).make(8, level)
                self.assertEqual(a, family(skill).make(7, level))
                self.assertNotEqual((a["setup"], a["final_test"]), (b["setup"], b["final_test"]))
                self.assertEqual(parse(name_of(skill, level, 7)), (skill, level, 7))

    def test_names_are_free(self):
        """A package can't have the name of a module that Python brings along: nobody could import it."""
        for names in (trainer_policy.PACKAGES, trainer_queue.PACKAGES):
            self.assertEqual(set(names) & {*sys.stdlib_module_names, "pytest", "pluggy", "iniconfig", "packaging", "pygments"}, set())

    def test_nothing_leaks(self):
        """What the agent sees must not say what is wrong."""
        for skill in FAMILIES:
            for level in LEVELS:
                d = family(skill).make(3, level)
                seen = d["task"] + d["setup"]
                for said in [*d["truth"].partition(": ")[2].split("; "), *d.get("later_requests", [])]:
                    self.assertNotIn(said, seen)

    def test_policy_cases_notice_every_mistake(self):
        for level in LEVELS:
            for seed in range(5):
                trainer_policy.make(seed, level)            # checks it for the whole pool, and raises if it can't


@unittest.skipUnless(os.name == "posix", "needs Linux")
class Queue(unittest.TestCase):
    def grade(self, code, test):
        """0 if all hidden tests pass, otherwise pytest's exit code"""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "q.py").write_text(code)
            (Path(d) / "test_q.py").write_text(test.replace("/home/user/q", d))
            env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "TMPDIR": d}     # each scene of the hidden tests makes a folder and leaves it there
            p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "test_q.py"], cwd=d, capture_output=True, text=True, env=env)
            return p.returncode, p.stdout[-1500:]

    def versions(self):
        """The rules in all combinations: (rules, right code, hidden tests)"""
        for per_key, priority in ((False, False), (True, False), (False, True), (True, True)):
            r = trainer_queue.rules(random.Random(1), 1) | {"per_key": per_key, "priority": priority}
            yield r, trainer_queue.right_code(r, "q"), trainer_queue.hidden_test(r, "q")

    def test_every_bug_is_noticed(self):
        jobs = [(name, apply(right, *change), test) for r, right, test in self.versions() for name, change in sorted(trainer_queue.bugs(r).items())]
        jobs = jobs[PART - 1::PARTS]
        with ThreadPoolExecutor(8) as ex:
            missed = [name for (name, _, _), (code, _) in zip(jobs, ex.map(lambda j: self.grade(*j[1:]), jobs)) if code != 1]
        self.assertEqual(missed, [])

    def test_the_right_solution_always_passes(self):
        """20 times for each combination of rules, 8 at once."""
        jobs = [(right, test) for _, right, test in self.versions() for _ in range(20)][PART - 1::PARTS]
        with ThreadPoolExecutor(8) as ex:
            failed = [out for code, out in ex.map(lambda j: self.grade(*j), jobs) if code]
        self.assertEqual(failed, [])


if __name__ == "__main__":
    unittest.main()
