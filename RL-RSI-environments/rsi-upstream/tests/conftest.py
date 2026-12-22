import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

MODULE = '''
def clamp(x, lo, hi):
    """Clamp x into [lo, hi]."""
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def window_sum(xs, k):
    total = 0
    for i in range(len(xs) - k + 1):
        total = max(total, sum(xs[i:i + k]))
    return total


def is_valid_name(name):
    return bool(name) and name[0].isalpha() and all(c.isalnum() or c == "_" for c in name)


def describe(n, verbose=False):
    if n < 0 and not verbose:
        label = "negative"
    else:
        label = "non-negative"
    seen = []
    seen.append(label)
    return label


class Stack:
    def __init__(self):
        self.items = []

    def push(self, x):
        self.items.append(x)

    def pop(self):
        if not self.items:
            raise IndexError("pop from empty stack")
        return self.items.pop()
'''

TESTS = '''
import pytest
from mini import clamp, window_sum, is_valid_name, Stack

def test_clamp_low():
    assert clamp(-5, 0, 10) == 0

def test_clamp_high():
    assert clamp(50, 0, 10) == 10

def test_clamp_mid():
    assert clamp(5, 0, 10) == 5

def test_clamp_edges():
    assert clamp(0, 0, 10) == 0 and clamp(10, 0, 10) == 10

def test_window_sum():
    assert window_sum([1, 2, 3, 4], 2) == 7

def test_window_sum_full():
    assert window_sum([1, 2, 3], 3) == 6

def test_valid_name():
    assert is_valid_name("a_1")

def test_invalid_name():
    assert not is_valid_name("1a") and not is_valid_name("") and not is_valid_name("a-b")

def test_stack():
    s = Stack(); s.push(1); s.push(2)
    assert s.pop() == 2 and s.pop() == 1

def test_stack_empty():
    with pytest.raises(IndexError):
        Stack().pop()
'''


@pytest.fixture()
def mini_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "mini_repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "mini.py").write_text(textwrap.dedent(MODULE))
    (repo / "tests" / "test_mini.py").write_text(textwrap.dedent(TESTS))
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(git + ["add", "-A"], cwd=repo, check=True)
    subprocess.run(git + ["commit", "-qm", "init"], cwd=repo, check=True)
    return repo


@pytest.fixture()
def py() -> str:
    return sys.executable
