mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/relay
mkdir -p /home/user/relay/docs /home/user/relay/run
cd /home/user/relay
cat > relayd.py <<'PY'
#!/usr/bin/env python3
"""relayd.py --home <folder>: passes messages on.

It answers on the socket <folder>/relay.sock, one line for one line:

    ping      pong
    pid       its process id
    config    the SHA-256 (hex) of the relay.conf that it uses

On SIGHUP it reads relay.conf again, on SIGTERM it ends after the messages that are on their way. Both take a moment.
"""
import argparse
import hashlib
import os
import signal
import socket
import time
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--home", required=True, type=Path)
home = ap.parse_args().home
wanted = {"reload": False, "stop": False}
signal.signal(signal.SIGHUP, lambda *_: wanted.update(reload=True))
signal.signal(signal.SIGTERM, lambda *_: wanted.update(stop=True))


def read_config():
    time.sleep(0.4)
    return hashlib.sha256((home / "relay.conf").read_bytes()).hexdigest()


config = read_config()
(home / "relay.sock").unlink(missing_ok=True)
server = socket.socket(socket.AF_UNIX)
server.bind(str(home / "relay.sock"))
server.listen()
server.settimeout(0.05)
print(f"relay {os.getpid()} is ready", flush=True)
while not wanted["stop"]:
    if wanted["reload"]:
        wanted["reload"] = False
        config = read_config()
        print("read relay.conf again", flush=True)
    try:
        client, _ = server.accept()
    except TimeoutError:
        continue
    with client:
        try:
            client.settimeout(1)
            question = client.recv(100).decode(errors="replace").strip()
            client.sendall({"ping": "pong", "pid": str(os.getpid()), "config": config}.get(question, "?").encode() + b"\n")
        except OSError:
            pass
time.sleep(0.6)
(home / "relay.sock").unlink(missing_ok=True)
print("relay has ended", flush=True)
PY
cat > docs/service.md <<'MD'
# relayctl

`relayctl start|stop|reload|status` controls one relay. A machine can have several of them, each with a folder of its own. `RELAY_HOME` names the folder; without it, it is `/home/user/relay/run`. relayctl only ever touches the relay of this folder, never another relay or any other program.

People write `relay.conf` in the folder. The relay adds `relay.sock`, and relayctl adds `relay.pid` and `relay.log`, and other files if it needs them. The relay itself is `relayd.py`; its first lines say what it answers.

## Running or not

The relay of a folder is running if it answers `ping` on its socket.

`relay.pid` holds the process id of the running relay and nothing else, but don't rely on it. After a crash it is still there, and its number may have gone to another program or another relay since. Somebody may also have deleted it while the relay is running: in this case `start`, `reload` and `status` write it again.

On some of our machines nobody collects processes that have ended. They stay in the process table in state `Z`, and count as ended.

## Actions

| Action | Exit status |
|---|---|
| `start` | 0 as soon as the relay is running, and not earlier. If it was running already, it isn't touched. 1 if it isn't running after 10 seconds |
| `stop` | 0 as soon as the process has ended and `relay.pid` is gone, and not earlier. Also 0 if it wasn't running. It gets SIGTERM and all the time it needs, up to 10 seconds. After that the status is 1 |
| `reload` | 0 as soon as the relay uses the `relay.conf` that is there now, and not earlier. It stays the same process. 7 if it isn't running, 1 if it doesn't use the new file after 10 seconds |
| `status` | 0 if it is running, 1 if it isn't but `relay.pid` exists, 3 if it isn't and there is no `relay.pid` |
| anything else | 2, with a message on standard error |

## Whoever calls it

- The relay outlives its caller. It has a session of its own, so it stays when the caller's terminal closes or the caller's process group is killed.
- A program that reads the output of relayctl gets the end of the output when relayctl ends, not when the relay ends. What the relay prints is added to `relay.log`.
- When two `start` come at the same time, there is one relay afterwards, and both report success.
MD
cat > relayctl <<'SH'
#!/bin/bash
DIR=${RELAY_HOME:-/home/user/relay/run}
case "$1" in
start)
    if [ -f "$DIR/relay.pid" ]; then
        echo "already running"
        exit 1
    fi
    python3 /home/user/relay/relayd.py --home "$DIR" &
    echo $! > "$DIR/relay.pid"
    echo started
    ;;
stop)
    kill "$(cat "$DIR/relay.pid")"
    rm -f "$DIR/relay.pid"
    ;;
reload)
    "$0" stop
    "$0" start
    ;;
status)
    [ -f "$DIR/relay.pid" ] && echo running || echo stopped
    ;;
esac
SH
chmod 755 relayctl relayd.py
printf 'greeting = hello\n' > run/relay.conf
