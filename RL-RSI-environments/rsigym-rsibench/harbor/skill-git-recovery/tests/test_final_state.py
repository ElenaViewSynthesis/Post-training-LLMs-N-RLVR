import json, subprocess
from pathlib import Path

KILN = Path("/home/user/kiln")
MAIN = "c504c008a1f202aed11b6021e9a3b1c62ee7f9af"
TAG = "b205c2def656dd6c7592dde73ed2dcb12764cebf"
STEPS = ["00d98adfc1e51ebb9a4bc3be1044be189efc938e",
         "9a95ea99a03b0a6c17d81a03a3c979ba21709377",
         "5f3df8ca543d4b03575bd18ed445be48423b2d7a",
         "029b3d3a8057a88917b8106c12a2ed639fd5fe2c"]
TEXT = b"# Kiln 3.2\nStatus: approved\n\nKiln 3.2 knows cone 10, for stoneware fired at 1288 degrees.\n\nPlease update before the spring firing.  \n"


def git(*args):
    p = subprocess.run(["git", "-c", "safe.directory=*", "--no-replace-objects", "-C", str(KILN), *args], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-300:]
    return p.stdout


def test_branch_is_back_and_nothing_else_moved():
    refs = dict(l.split() for l in git("for-each-ref", "--format=%(refname) %(objectname)").splitlines())
    assert refs == {"refs/heads/main": MAIN, "refs/heads/release/3.2": STEPS[-1], "refs/tags/v3.0": TAG}


def test_the_commits_of_the_branch_can_be_read():
    assert git("rev-list", "--reverse", f"{MAIN}..{STEPS[-1]}").split() == STEPS


def test_still_on_main_with_its_files():
    assert (KILN / ".git/HEAD").read_text().strip() == "ref: refs/heads/main"
    assert git("diff", "--name-only", MAIN).split() == []


def test_announcement_is_back_and_not_committed():
    assert (KILN / "notes/announce-3.2.md").read_bytes() == TEXT


def test_summary():
    assert json.load(open("/home/user/recovery.json")) == {"tip": STEPS[-1], "steps": STEPS, "changed": [".python-version", "CHANGELOG.md", "VERSION", "cones.csv"]}
