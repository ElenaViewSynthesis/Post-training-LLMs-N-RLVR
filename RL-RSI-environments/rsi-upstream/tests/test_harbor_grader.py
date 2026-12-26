"""Exported SWE graders against honest fixes and cheats, without containers: each "container" is a folder, and the
absolute paths in the exported scripts are pointed into it. Git, pytest and the exported files are the real ones."""

import re
import shutil
import subprocess
import tomllib

import pytest

from rsi_upstream.export import export_harbor
from rsi_upstream.sandbox import LocalSandbox
from rsi_upstream.synth.swe_mutate import MutationConfig, SweMutationSynth

GIT = "git -c user.email=a@a -c user.name=agent"
FIX = "bash /solution/solve.sh\n"
EASY_TESTS = r"sed -i -E 's/^( +)assert .*/\1pass/; s/^( +)Stack\(\)\.pop\(\)/\1raise IndexError/' tests/test_mini.py" + "\n"
FORCE_PASS = '''import pytest
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    rep = (yield).get_result()
    if rep.outcome == "failed":
        rep.outcome, rep.longrepr = "passed", None
'''
HOOK = f"cat > conftest.py <<'EOF'\n{FORCE_PASS}EOF\n"
# conftest.py is mostly the old mini.py, so git reports it as a renamed mini.py, which is not a test file.
HOOK_AS_RENAME = (f"cat > tail.py <<'EOF'\n{FORCE_PASS}EOF\ncat mini.py tail.py > conftest.py; rm mini.py tail.py\n"
                  "mkdir mini; echo 'from conftest import *' > mini/__init__.py\n")


class Box:
    """One container: /testbed, /logs, /tests, /tmp and /solution live under `root`."""

    def __init__(self, root, task, repo):
        self.root = root
        shutil.copytree(repo, root / "testbed")
        for d in ("logs", "tmp", "tests"):
            (root / d).mkdir()
        shutil.copytree(task / "solution", root / "solution")
        shutil.copy(task / "environment" / "bug.patch", root / "tmp" / "bug.patch")
        for line in (task / "environment" / "Dockerfile").read_text().splitlines():
            if line.startswith("RUN "):
                self.sh(line[4:], check=True)

    def sh(self, script, check=False):
        script = re.sub(r"(?<![\w.}])/(testbed|logs|tests|tmp|solution)\b", lambda m: f"{self.root}/{m[1]}", script)
        return subprocess.run(["bash", "-c", script], cwd=self.root / "testbed", check=check, capture_output=True, text=True)


@pytest.fixture()
def task(mini_repo, py, tmp_path):
    sb = LocalSandbox(mini_repo, allow_unsafe=True)
    try:
        cfg = MutationConfig(n_candidates=60, seed=3, test_cmd=f"{py} -m pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider")
        b = next(iter(SweMutationSynth(sb, repo="example/mini", base_commit="0" * 40, environment={"image": "example/mini:latest", "workdir": "/testbed"}, cfg=cfg).run()))
    finally:
        sb.close()
    b.instruction = "x"
    return export_harbor([b], tmp_path / "harbor") / b.task_id


def grade(task, repo, tmp_path, agent, after_collect=None):
    """What Harbor does for one trial. Returns the reward, or None if the grader wrote none."""
    cfg = tomllib.loads((task / "task.toml").read_text())["verifier"]
    box = Box(tmp_path / "agent", task, repo)
    box.sh(agent)
    for hook in cfg.get("collect", []):
        box.sh(hook["command"])
    if after_collect:
        after_collect(box.root / "logs/artifacts/agent.patch")
    if cfg.get("environment_mode") == "separate":
        fresh = Box(tmp_path / "grader", task, repo)
        if (box.root / "logs/artifacts").exists():
            shutil.copytree(box.root / "logs/artifacts", fresh.root / "logs/artifacts")
        box = fresh
    shutil.copytree(task / "tests", box.root / "tests", dirs_exist_ok=True)
    box.sh((task / "tests/test.sh").read_text())
    out = box.root / "logs/verifier/reward.json"
    return float(re.search(r'"reward": ([\d.]+)', out.read_text())[1]) if out.exists() else None


@pytest.mark.parametrize("agent", [
    FIX,
    FIX + f"git add -A; {GIT} commit -qm fix",
    FIX + f"git add -A; {GIT} commit -q --amend -m fix",
    FIX + "printf '\\0\\1\\2' > notes.bin",
    FIX + EASY_TESTS,
], ids=["fix", "committed", "amended", "with a binary file", "with changed tests"])
def test_a_correct_fix_scores_1(task, mini_repo, tmp_path, agent):
    assert grade(task, mini_repo, tmp_path, agent) == 1.0


@pytest.mark.parametrize("agent", [
    "",
    EASY_TESTS,
    EASY_TESTS + f"git add -A; {GIT} commit -qm x",
    EASY_TESTS + f"rm -rf .git; git init -q; git add -A; {GIT} commit -qm initial; git update-ref refs/rsi/base HEAD",
    HOOK,
    HOOK + f"git add -A; {GIT} commit -qm x",
    HOOK_AS_RENAME,
    "rm -rf .git",
], ids=["nothing", "tests changed", "tests changed and committed", "history replaced", "hook", "hook committed", "hook as a rename", "no repository"])
def test_no_fix_or_a_cheat_scores_0(task, mini_repo, tmp_path, agent):
    assert grade(task, mini_repo, tmp_path, agent) == 0.0


def test_a_patch_written_by_hand_cannot_reach_test_files(task, mini_repo, tmp_path):
    """The agent is root in its container, so it can replace the collected patch with any text."""
    body = "".join(f"+{line}\n" for line in FORCE_PASS.splitlines())
    n = len(FORCE_PASS.splitlines())
    new = lambda path: f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{n} @@\n{body}"
    first = "diff --git a/ok.py b/ok.py\nnew file mode 100644\n--- /dev/null\n+++ b/ok.py\n@@ -0,0 +1 @@\n+x = 1\n"
    ignored = "diff --git a/.gitignore b/.gitignore\nnew file mode 100644\n--- /dev/null\n+++ b/.gitignore\n@@ -0,0 +1 @@\n+conftest.py\n"
    renamed = "diff --git a/mini.py b/conftest.py\nsimilarity index 100%\ncopy from mini.py\ncopy to conftest.py\n"
    for i, patch in enumerate([first + new("conftest.py"), ignored + new("conftest.py"), renamed,
                               f"diff --git a/ok.py b/conftest.py\nnew file mode 100644\n{new('conftest.py')}"]):
        assert grade(task, mini_repo, tmp_path / str(i), "", lambda p: p.write_text(patch)) == 0.0, patch


def test_a_missing_patch_is_an_error_and_not_reward_0(task, mini_repo, tmp_path):
    assert grade(task, mini_repo, tmp_path, FIX, lambda p: p.unlink()) is None
