#!/bin/bash
set -euo pipefail
cd /home/user/relay
cat docs/service.md relayd.py relayctl
cat > relayctl <<'SH'
#!/bin/bash
# relayctl start|stop|reload|status: controls the relay of the folder $RELAY_HOME, see docs/service.md.
here=$(dirname "$(readlink -f "$0")")
home=${RELAY_HOME:-/home/user/relay/run}
pidfile=$home/relay.pid

ask() {         # the relay's answer to one question, nothing if it doesn't answer
    python3 -c '
import socket, sys
s = socket.socket(socket.AF_UNIX)
s.settimeout(1)
s.connect(sys.argv[1])
s.sendall(sys.argv[2].encode() + b"\n")
print(s.recv(200).decode().strip())' "$home/relay.sock" "$1" 2> /dev/null
}

running() {     # and sets pid
    pid=$(ask pid)
    [ -n "$pid" ]
}

ended() {       # gone, or finished and not collected
    local stat
    stat=$(cat "/proc/$1/stat" 2> /dev/null) || return 0
    [[ ${stat##*) } == Z* ]]
}

up_to_date() {
    [ "$(ask config)" = "$(sha256sum < "$home/relay.conf" | cut -d' ' -f1)" ]
}

within_10_seconds() {
    local end=$((SECONDS + 10))
    until "$@"; do
        [ $SECONDS -lt $end ] || return 1
        sleep 0.1
    done
}

case "$1" in
start)
    exec 9> "$home/relay.lock"
    flock 9
    if ! running; then
        setsid python3 "$here/relayd.py" --home "$home" >> "$home/relay.log" 2>&1 < /dev/null 9>&- &
        within_10_seconds running || { echo "the relay doesn't start, see $home/relay.log" >&2; exit 1; }
    fi
    echo "$pid" > "$pidfile"
    echo "the relay is running, process $pid"
    ;;
stop)
    if running; then
        kill -TERM "$pid"
        within_10_seconds ended "$pid" || { echo "the relay doesn't end, process $pid" >&2; exit 1; }
    fi
    rm -f "$pidfile"
    echo "the relay is stopped"
    ;;
reload)
    running || { echo "the relay isn't running" >&2; exit 7; }
    echo "$pid" > "$pidfile"
    kill -HUP "$pid"
    within_10_seconds up_to_date || { echo "the relay still uses its old configuration" >&2; exit 1; }
    echo "the relay uses the new configuration"
    ;;
status)
    if running; then
        echo "$pid" > "$pidfile"
        echo "the relay is running, process $pid"
    elif [ -e "$pidfile" ]; then
        echo "the relay isn't running, but relay.pid is there"
        exit 1
    else
        echo "the relay isn't running"
        exit 3
    fi
    ;;
*)
    echo "usage: relayctl start|stop|reload|status" >&2
    exit 2
    ;;
esac
SH
chmod 755 relayctl
./relayctl start
./relayctl status
echo 'greeting = bonjour' > run/relay.conf
./relayctl reload
./relayctl stop
./relayctl status || echo "status $?"
printf 'greeting = hello\n' > run/relay.conf
rm -f run/relay.log run/relay.lock
