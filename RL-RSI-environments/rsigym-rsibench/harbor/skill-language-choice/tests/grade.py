"""Grades a terminal task in a fresh container. Shipped as tests/grade.py; needs only pytest.

The agent is root in its own container, so nothing that runs there is trusted. Of its files, only the ones named in
deliverables.json cross over, as plain files in an archive. They replace the originals here, and then the tests run.
Every program that a test starts runs as `nobody`: it can't read the tests, write the reward or touch the grader.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

TESTS, LOGS = Path("/tests"), Path("/logs")
STATE, OUT = LOGS / "artifacts/state.tar", LOGS / "verifier"
NOBODY, MAX_FILES, MAX_BYTES, LIMIT_SEC = 65534, 20_000, 256 * 2**20, 900
PATH = "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin"


def restore(names):
    """Puts the agent's deliverables in place of the originals. Returns what was left out: links, devices, other paths."""
    for name in names:
        if os.path.isdir(name) and not os.path.islink(name):
            shutil.rmtree(name)
        else:
            Path(name).unlink(missing_ok=True)
    left_out, files, size = [], 0, 0
    with tarfile.open(STATE) as tar:
        for m in tar:
            path = os.path.normpath("/" + m.name)
            if not (m.isreg() or m.isdir()) or not any(path == n or path.startswith(n + "/") for n in names):
                left_out.append(path)
                continue
            files, size = files + 1, size + m.size
            if files > MAX_FILES or size > MAX_BYTES:
                raise ValueError("too large")
            if m.isdir():
                os.makedirs(path, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                shutil.copyfileobj(tar.extractfile(m), f)
            os.chmod(path, 0o755 if m.mode & 0o111 else 0o644)
    return left_out


def can_drop():
    """Whether this container has a user `nobody` to switch to. A sandbox with a single user doesn't."""
    ranges = [line.split() for line in Path("/proc/self/uid_map").read_text().splitlines()]
    return os.geteuid() == 0 and any(int(a) <= NOBODY < int(a) + int(n) for a, _, n in ranges)


def end_programs():
    """Nothing that a test started may still run when the reward is written."""
    for p in Path("/proc").glob("[0-9]*"):
        try:
            if p.stat().st_uid == NOBODY:
                os.kill(int(p.name), signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError):
            pass


def run_tests():
    """In a process of its own, so that a crash can't take the grader with it."""
    import pytest
    drop, start, results = can_drop(), subprocess.Popen.__init__, {}

    def init(popen, *args, **kw):
        if drop:
            kw = {"user": NOBODY, "group": NOBODY, "extra_groups": [], **kw}
        kw["env"] = {"PATH": PATH, "HOME": "/tmp", "LANG": "C.UTF-8", **(kw.get("env") or {})}
        start(popen, *args, **{"cwd": "/tmp", **kw})
    subprocess.Popen.__init__ = init

    class Plugin:
        @pytest.fixture
        def tmp_path(self):
            """pytest's own is closed to `nobody`."""
            d = Path(tempfile.mkdtemp(prefix="work_", dir="/tmp"))
            d.chmod(0o777)
            return d

        def pytest_runtest_logreport(self, report):
            if report.when == "call" or report.failed:
                results[report.nodeid.split("::", 1)[-1]] = "passed" if report.passed else str(report.longrepr)[-600:]

    code = pytest.main(["-q", "-p", "no:cacheprovider", "--noconftest", "-c", os.devnull, "--rootdir", str(TESTS),
                        str(TESTS / "test_final_state.py")], plugins=[Plugin()])
    (OUT / "tests.json").write_text(json.dumps({"programs_ran_as": "nobody" if drop else "the same user", "results": results}))
    return int(code)


def grade():
    names = json.loads((TESTS / "deliverables.json").read_text())
    if not STATE.exists():
        # Mostly an agent that broke its container, and that must not be a way around the 0. If the machine lost the container,
        # Harbor reports an error for the run: such runs don't count, whatever the reward says.
        return 0, "nothing arrived from the agent's container", {}
    try:
        left_out = restore(names)
    except (OSError, ValueError, EOFError, tarfile.TarError) as e:
        return 0, f"the deliverables can't be unpacked: {type(e).__name__}: {e}", {}
    with open(OUT / "test_output.txt", "w") as log:
        try:
            code = subprocess.run([sys.executable, "-I", __file__, "--tests"], stdin=subprocess.DEVNULL, stdout=log,
                                  stderr=subprocess.STDOUT, timeout=LIMIT_SEC).returncode
        except subprocess.TimeoutExpired:
            return 0, "the tests took too long", {}
    if code in (3, 4, 5):
        sys.exit(f"pytest ended with {code}: the grader is broken")
    info = {"left_out": left_out[:20], **(json.loads((OUT / "tests.json").read_text()) if (OUT / "tests.json").exists() else {})}
    return int(code == 0), {0: "all tests passed", 1: "tests failed"}.get(code, f"the tests ended with {code}"), info


if __name__ == "__main__":
    if sys.argv[1:] == ["--tests"]:
        sys.exit(run_tests())
    os.umask(0o022)
    OUT.mkdir(parents=True, exist_ok=True)
    for folder in (TESTS, LOGS):
        folder.chmod(0o700)
    reward, reason, detail = grade()
    end_programs()
    (OUT / "grade.json").write_text(json.dumps({"reward": reward, "reason": reason, **detail}, indent=1))
    (OUT / "reward.txt").write_text(f"{reward}\n")
    print(reward, reason)
