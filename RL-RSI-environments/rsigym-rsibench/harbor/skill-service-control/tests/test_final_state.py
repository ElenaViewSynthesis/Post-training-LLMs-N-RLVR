import hashlib, os, signal, socket, subprocess, time
from pathlib import Path

import pytest

RELAY = Path("/home/user/relay")
UNCHANGED = {"relayd.py": "41ca0acdf92376d422122e7b1aae44d948e781b162a38d785d0a746e31a48107", "docs/service.md": "6878012323a52cafcd8f154d64492e39bbe244110cde152e8c63bdc53b1c188f"}


def state(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return None


def relays(home):
    """The relays of a folder that are alive."""
    found = []
    for p in Path("/proc").glob("[0-9]*"):
        try:
            words = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if any(w.endswith(b"relayd.py") for w in words) and str(home).encode() in words and state(p.name) not in (None, "Z"):
            found.append(int(p.name))
    return found


def folder(tmp_path, name):
    home = tmp_path / name
    home.mkdir()
    home.chmod(0o777)
    (home / "relay.conf").write_text(f"greeting = {name}\n")
    return home


@pytest.fixture
def home(tmp_path):
    yield folder(tmp_path, "one")
    for name in ("one", "two"):
        for pid in relays(tmp_path / name):
            os.kill(pid, signal.SIGKILL)


def ctl(home, *args):
    """Exit status of relayctl. Its output has to end when it ends."""
    p = subprocess.Popen([str(RELAY / "relayctl"), *args], env={"RELAY_HOME": str(home)}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        status = p.wait(timeout=25)
        _, p.errors = p.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        p.kill()
        pytest.fail(f"relayctl {' '.join(args)}: the caller waits for ever")
    return status


def ask(home, question):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    try:
        s.connect(str(home / "relay.sock"))
        s.sendall(question.encode() + b"\n")
        return s.recv(200).decode().strip()
    except OSError:
        return None
    finally:
        s.close()


def start(home):
    assert ctl(home, "start") == 0
    assert ask(home, "ping") == "pong"
    pid = int(ask(home, "pid"))
    assert (home / "relay.pid").read_text().strip() == str(pid) and relays(home) == [pid]
    return pid


def test_start_returns_when_the_relay_answers(home):
    pid = start(home)
    assert ctl(home, "start") == 0 and relays(home) == [pid]
    assert (home / "relay.log").read_text().count("is ready") == 1


def test_two_starts_at_the_same_time(home):
    ps = [subprocess.Popen([str(RELAY / "relayctl"), "start"], env={"RELAY_HOME": str(home)}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
    assert [p.wait(timeout=30) for p in ps] == [0, 0]
    assert len(relays(home)) == 1 and str(relays(home)[0]) == ask(home, "pid") == (home / "relay.pid").read_text().strip()


def test_stop_returns_when_the_process_has_ended(home):
    start(home)
    assert ctl(home, "stop") == 0
    assert relays(home) == [] and not (home / "relay.pid").exists()
    assert "relay has ended" in (home / "relay.log").read_text()
    assert ctl(home, "stop") == 0


def test_status(home):
    assert ctl(home, "status") == 3
    pid = start(home)
    assert ctl(home, "status") == 0
    os.kill(pid, signal.SIGKILL)
    while state(pid) not in (None, "Z"):
        time.sleep(0.02)
    assert ctl(home, "status") == 1
    assert start(home) != pid
    assert ctl(home, "stop") == 0 and ctl(home, "status") == 3


def test_pid_file_with_the_number_of_another_program(home):
    other = subprocess.Popen(["sleep", "120"])
    try:
        for action, status in (("status", 1), ("reload", 7), ("stop", 0)):
            (home / "relay.pid").write_text(f"{other.pid}\n")
            (home / "relay.pid").chmod(0o666)
            assert ctl(home, action) == status, action
        assert not (home / "relay.pid").exists()
        (home / "relay.pid").write_text(f"{other.pid}\n")
        (home / "relay.pid").chmod(0o666)
        start(home)
        assert ctl(home, "stop") == 0
        assert other.poll() is None
    finally:
        other.kill()


def test_pid_file_with_the_number_of_another_relay(home, tmp_path):
    second = folder(tmp_path, "two")
    pid = start(second)
    (home / "relay.pid").write_text(f"{pid}\n")
    (home / "relay.pid").chmod(0o666)
    assert ctl(home, "status") == 1 and ctl(home, "stop") == 0
    assert relays(second) == [pid] and ask(second, "ping") == "pong"
    start(home)
    assert ctl(home, "stop") == 0 and relays(second) == [pid]


def test_pid_file_was_deleted(home):
    pid = start(home)
    for action in ("status", "start", "reload"):
        (home / "relay.pid").unlink()
        assert ctl(home, action) == 0
        assert (home / "relay.pid").read_text().strip() == str(pid) and relays(home) == [pid]
    (home / "relay.pid").unlink()
    assert ctl(home, "stop") == 0 and relays(home) == []


def test_reload_returns_when_the_new_configuration_is_used(home):
    pid = start(home)
    for n, text in enumerate(("greeting = good morning\n", "greeting = good evening\n"), 1):
        (home / "relay.conf").write_text(text)
        assert ctl(home, "reload") == 0
        assert (home / "relay.log").read_text().count("read relay.conf again") >= n      # it has read it by now
        assert ask(home, "config") == hashlib.sha256(text.encode()).hexdigest()
        assert relays(home) == [pid]
    assert ctl(home, "stop") == 0 and ctl(home, "reload") == 7


def test_the_relay_outlives_its_caller(home):
    caller = subprocess.Popen(["bash", "-c", f"{RELAY}/relayctl start > /dev/null 2>&1; sleep 60"], env={"RELAY_HOME": str(home)}, start_new_session=True)
    end = time.time() + 20
    while ask(home, "ping") != "pong" and time.time() < end:
        time.sleep(0.1)
    time.sleep(0.5)
    os.killpg(caller.pid, signal.SIGKILL)
    caller.wait()
    time.sleep(0.3)
    assert ask(home, "ping") == "pong"
    assert os.getsid(relays(home)[0]) != caller.pid


def test_wrong_use(home):
    for args in ((), ("restart",), ("--help",)):
        p = subprocess.run([str(RELAY / "relayctl"), *args], env={"RELAY_HOME": str(home)}, capture_output=True, text=True, timeout=25)
        assert p.returncode == 2 and p.stderr.strip()
    assert relays(home) == []


def test_the_rest_is_unchanged():
    assert {n: hashlib.sha256((RELAY / n).read_bytes()).hexdigest() for n in UNCHANGED} == UNCHANGED
