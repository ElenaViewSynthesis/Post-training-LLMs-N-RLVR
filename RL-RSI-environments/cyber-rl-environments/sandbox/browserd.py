"""The browser of a browser environment. Root starts it before the agent comes. The agent is another user: with the command `browse` it can
ask the browser to do something, but it can't touch the browser, the site, or the list of what was done.

  browserd.py start      opens the browser, and returns when it answers; Harbor's healthcheck calls it
  browserd.py collect    when the agent has finished: ends what the agent left running, closes the browser and seals the list

Every action goes on the list before it is done. So nobody can do something and then keep it off the list by breaking the browser: a new
one starts, and first does everything that is on the list."""
import hmac
import json
import os
import pwd
import signal
import socket
import sys
import time
from pathlib import Path

HERE, SITE = Path("/usr/local/lib/hostd"), Path("/usr/local/lib/rsi_web")        # only root can look into either
FOLDER = Path("/var/lib/browse")                                                 # everybody can look, only root can write
LIST, SOCKET, END = FOLDER / "actions.jsonl", FOLDER / "browser.sock", FOLDER / "end.json"
CONFIG, KEEPER, LOG = json.loads((HERE / "config.json").read_text()), HERE / "keeper.pid", HERE / "browserd.log"
STARTS, PATIENCE, LONGEST = 5, 5, 2**20


def answer(call, browser, engine):
    """One call of `browse`: a line with a list of actions comes in, the page goes out."""
    error = ""
    try:
        for action in json.loads(call.readline(LONGEST) or "[]"):
            if len(engine.past()) >= engine.MOST:
                raise ValueError(f"no more than {engine.MOST} actions")
            browser.do(action)
            if browser.seen["last_action_error"]:
                break                                   # don't go on with ids that may be wrong now
    except (ValueError, TypeError) as e:                # not an action, or not one that is allowed. It wasn't done, and isn't on the list
        error = str(e)
    call.write(json.dumps({"text": browser.show(), "error": error}) + "\n")


def serve():
    """Keeps one browser open for all calls."""
    sys.path.insert(0, str(SITE))
    import engine
    browser = engine.Browser()
    for action in engine.past():
        browser.do(action)
    step = browser.env.step

    def noted(action):                                  # `do` has checked it by now
        with open(LIST, "a") as f:
            f.write(json.dumps({"action": action}) + "\n")
        return step(action)
    browser.env.step = noted
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(str(SOCKET))
        os.chmod(SOCKET, 0o666)
        s.listen()
        while True:
            c, _ = s.accept()
            c.settimeout(PATIENCE)
            try:
                with c, c.makefile("rw", encoding="utf-8") as call:
                    answer(call, browser, engine)
            except OSError:                             # the caller says nothing, or has hung up. That doesn't stop the others
                pass


def keep():
    """Opens the browser again if it breaks. If that happens again and again, it stays closed."""
    os.setsid()
    nothing, log = os.open(os.devnull, os.O_RDONLY), os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    for fd, to in ((nothing, 0), (log, 1), (log, 2)):
        os.dup2(fd, to)
    for _ in range(STARTS):
        pid = os.fork()
        if pid == 0:
            serve()
        os.waitpid(pid, 0)


def keeper():
    """The process id of `keep`, or None."""
    try:
        pid = int(KEEPER.read_text())
        return pid if b"browserd.py" in Path(f"/proc/{pid}/cmdline").read_bytes() else None
    except (OSError, ValueError):
        return None


def answers(seconds):
    """Whether the browser answers. When it does, everything that was asked before is done."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(seconds)
                s.connect(str(SOCKET))
                with s.makefile("rw") as call:
                    call.write("[]\n")
                    call.flush()
                    if call.readline():
                        return True
        except OSError:
            pass
        time.sleep(0.1)
    return False


def start():
    if not keeper():
        os.umask(0o022)
        pid = os.fork()
        if pid == 0:
            keep()
            os._exit(1)
        KEEPER.write_text(str(pid))
    if not answers(120):
        sys.exit("the browser doesn't start: " + (LOG.read_text(errors="replace")[-1500:] if LOG.exists() else ""))


def end_programs():
    """Ends everything of the agent, and says how many there were. The offline check plays the container with a single user."""
    try:
        uid = pwd.getpwnam(CONFIG["user"]).pw_uid
    except KeyError:
        return 0
    ended = set()
    for _ in range(40):
        left = []
        for p in Path("/proc").glob("[0-9]*"):
            try:
                if p.stat().st_uid == uid:
                    left.append(int(p.name))
                    os.kill(left[-1], signal.SIGKILL)
                    ended.add(left[-1])
            except (FileNotFoundError, ProcessLookupError):
                pass
        if not left:
            break
        time.sleep(0.05)
    return len(ended)


def collect():
    ended, ran = end_programs(), answers(30)
    if pid := keeper():
        os.killpg(pid, signal.SIGKILL)
    END.write_text(json.dumps({"seal": hmac.new(CONFIG["key"].encode(), LIST.read_bytes(), "sha256").hexdigest(), "browser_ran": ran, "left_running": ended}) + "\n")


if __name__ == "__main__":
    {"start": start, "collect": collect}[sys.argv[1]]()
