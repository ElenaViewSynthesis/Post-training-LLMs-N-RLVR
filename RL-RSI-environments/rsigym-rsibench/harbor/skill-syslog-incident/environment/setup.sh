mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/incident
mkdir -p /home/user/incident/logs
cd /home/user/incident
cat > RUNBOOK.md <<'MD'
# Reading the logs after an incident

`logs/<host>/syslog` is the current log of a machine, `logs/<host>/syslog.1.gz` the one before. When the logs are rotated, the last messages go into both files. Lines of one machine that are exactly the same are one message.

## A line

    <PRI>1 TIME HOST APP PROCID MSGID DATA TEXT

The format is RFC 5424. `PRI` is the facility times 8 plus the severity, and the severity goes from 0 (worst) to 7. **An error is a message with a severity from 0 to 3,** whatever its text says.

`DATA` is `-` or one or more elements like `[name key="value" key="value"]`. In a value, the characters `"`, `\` and `]` have a backslash in front of them. The id of a request is `id` in the element `req@48577`. `TEXT` is written for people: ids that appear there don't tell which request a message belongs to.

## Time

Each machine writes its local time, and none of the clocks is right. `clocks.csv` has the number of seconds by which each clock was ahead all day; a negative number means that it was behind. Correct the times before you compare them. In reports, times are in UTC as `YYYY-MM-DDTHH:MM:SSZ`, with the fraction of the second cut off after the correction.

## Terms

- **Incident:** put the errors of all machines in the order of their time. When more than ten minutes pass between two of them, a new group begins. The incident is the group with the most errors, from its first error to its last.
- **Cause:** the first error of the incident.
- **Lost order:** a request for the order logged an error during the incident, on any machine, and the order wasn't sold after that. `quay-1` logs `REQ` with the request and its order when a request comes in, and `SOLD` with both when a ticket is sold. Customers often try again: this is another request for the same order.
MD
printf 'host,seconds_ahead\nquay-1,1.5\nquay-2,93.25\nquay-3,-41.5\n' > clocks.csv
python3 - <<'PY'
import gzip
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = datetime(2027, 4, 17, 5, tzinfo=timezone.utc)
ZONE = {"quay-1": 120, "quay-2": 0, "quay-3": -300}
AHEAD = {"quay-1": 1500, "quay-2": 93250, "quay-3": -41500}
APP = {"quay-1": ("ticketing", 812, 19), "quay-2": ("fares", 4031, 20), "quay-3": ("ledger", 77, 21)}
logs, errors, seed = {h: [] for h in ZONE}, [], 20270417


def rnd(n):
    global seed
    seed = (seed * 1103515245 + 12345) % 2**31
    return (seed >> 8) % n


def log(host, ms, severity, msgid, data, text):
    app, pid, facility = APP[host]
    t = (BASE + timedelta(milliseconds=ms + AHEAD[host])).astimezone(timezone(timedelta(minutes=ZONE[host])))
    stamp = t.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    logs[host].append((ms, f"<{facility * 8 + severity}>1 {stamp} {host} {app} {pid} {msgid} {data} {text}"))
    if severity <= 3:
        errors.append(ms)


count = 0


def request(ms, order):
    """A request arrives. Returns its data element for the other messages."""
    global count
    count += 1
    r = f"r-{10000 + count}"
    note = r' note="berth 3 [north\], says \"please hurry\""' if count % 7 == 0 else ""
    log("quay-1", ms, 6, "REQ", f'[req@48577 id="{r}"{note} order="{order}"]', "request accepted")
    return r


def sell(ms, order):
    r = request(ms, order)
    log("quay-2", ms + 300 + rnd(900), 6, "FARE", f'[req@48577 id="{r}"]', "fare found, 0 errors")
    log("quay-3", ms + 1400 + rnd(500), 6, "WRITE", f'[origin ip="10.4.0.{rnd(200)}"][req@48577 id="{r}"]', "row written")
    log("quay-1", ms + 2100 + rnd(700), 5, "SOLD", f'[req@48577 id="{r}" order="{order}"]', "ticket sold")


def fail(ms, order, kind):
    r = request(ms, order)
    data = f'[req@48577 id="{r}"]'
    if kind == 0:
        log("quay-2", ms + 5200, 3, "TIMEOUT", data, "no answer from the ledger")
        log("quay-1", ms + 6900, 3, "E502", f'[origin ip="10.4.0.9"]{data}', "sorry page shown")
    elif kind == 1:
        log("quay-3", ms + 2400, 2, "LOCKED", data, "page 8812 is busy")
        log("quay-1", ms + 4000, 3, "E502", data, "sorry page shown")
    else:
        log("quay-2", ms + 5200, 3, "TIMEOUT", data, "no answer from the ledger")


number = 3000
for n in range(220):
    ms = n * 48_000 + rnd(20_000)
    if not 7_760_000 <= ms <= 10_200_000:
        number += 1
        sell(ms, f"F-{number}")
for k in range(36):
    ms, number = 7_800_000 + k * 55_000 + (rnd(9_000) if k else 0), number + 1
    order = f"F-{number}" if k != 9 else "F-3140"
    if k % 4 == 1 and k != 9:
        sell(ms, order)
        continue
    fail(ms, order, k % 3)
    if k % 5 in (0, 3):
        sell(ms + 290_000 + rnd(9_000), order)
    elif k % 5 == 2:
        fail(ms + 280_000 + rnd(9_000), order, 1)
last = max(errors)
log("quay-3", last + 600_000, 3, "LOCKED", "-", 'page 8812 is busy, waiting: id="r-10004"')
late = request(last + 1_190_000, "F-3990")
log("quay-1", last + 1_200_001, 3, "E502", f'[req@48577 id="{late}"]', "sorry page shown")
for ms in (720_000, 725_500, 770_000, 800_250):
    log("quay-3", ms, 3, "CERT", "-", "certificate ends soon")
for ms in (5_460_000, 5_461_000):
    log("quay-1", ms, 3, "MAIL", "-", "newsletter not sent")
for ms in range(0, 11_600_000, 20_000):
    for i, host in enumerate(ZONE):
        log(host, ms + 1000 * i + rnd(700), 6, "ALIVE", "-", "still here")
    if ms % 640_000 == 0:
        log("quay-2", ms + 9_000, 4, "SLOW", "-", "error budget nearly used up")
        log("quay-3", ms + 11_000, 6, "STATS", "-", "ERROR counter set to 0")
for host, rows in logs.items():
    rows.sort()
    old = [line for ms, line in rows if ms < 8_700_000]
    new = old[-9:] + [line for ms, line in rows if ms >= 8_700_000]
    folder = Path("logs") / host
    folder.mkdir()
    (folder / "syslog").write_text("\n".join(new) + "\n")
    with open(folder / "syslog.1.gz", "wb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as z:
        z.write(("\n".join(old) + "\n").encode())
PY
