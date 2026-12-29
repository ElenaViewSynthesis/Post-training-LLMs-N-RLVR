#!/bin/bash
set -euo pipefail
browse --help | head -3
cat > /tmp/solve.py <<'PY'
import math, re, subprocess
from datetime import date, timedelta

page = ""


def browse(*args):
    global page
    p = subprocess.run(["browse", *args], capture_output=True, text=True)
    assert p.returncode == 0 and "\nThe last action failed" not in p.stdout, (args, p.stdout[:600], p.stderr[-600:])
    page = p.stdout


def do(action, *args):
    browse("do", f"{action}({', '.join(map(repr, args))})")


def find(role, name=None, nth=0):
    found = [m[1] for m in re.finditer(rf"^\s*\[(\w+)\] {role} (.*)$", page, re.M) if name is None or m[2].startswith(repr(name)) or m[2].startswith('"' + name + '"')]
    assert len(found) > nth, (role, name, page[:3000])
    return found[nth]


def there(role, name):
    return re.search(rf"\] {role} {re.escape(repr(name))}", page) is not None


def click(role, name, nth=0):
    do("click", find(role, name, nth))


def fill(name, value):
    do("fill", find("textbox", name), str(value))


def choose(name, option):
    do("select_option", find("combobox", name), str(option))


def quoted(line):
    m = re.search(r"\] \w+ ('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")", line)
    return eval(m[1]) if m else ""


def rows():
    """The texts of the cells of every row on the page."""
    found, depth = [], 0
    for line in page.split("\n"):
        if re.search(r"\] row ", line):
            found.append([])
        elif re.search(r"\] (gridcell|cell) ", line):
            found[-1].append(quoted(line))
    return [r for r in found if r]


def items():
    """The texts of the points of all lists."""
    return [t.strip() for t in re.findall(r"\] listitem ''\n(?:\s*\[\w+\] \w+ ''\n)*\s*StaticText '((?:[^'\\]|\\.)*)'", page.replace("\"", "'"))] + [eval(x) for x in re.findall(r"\] listitem ''\n\s*StaticText (\"[^\"]*\")", page)]


def says(words):
    return re.sub(r"\s+", " ", words) in re.sub(r"['\"]?\s*\n\s*StaticText ['\"]|\s+", " ", page)


TITLE = 'Plan for the summer'
FROM = 600
LENGTH = 60
THING = 'video system'
SEATS = 7
WITH = ['Ina Falk', 'Mara Lindt', 'Jonas Ekberg', 'Lea Brandt']
ALL_FREE = True
DROP = 'Old retrospective'
WEEK = 0
WEEKDAY = 'Tuesday'
MONTH = 4

day = date(2026, MONTH, 1)
while day.strftime("%A") != WEEKDAY:
    day += timedelta(1)
day += timedelta(7 * WEEK)
minutes = lambda t: int(t[:2]) * 60 + int(t[3:])
spans = lambda cell: [(minutes(a), minutes(b)) for a, b in re.findall(r"(\d\d:\d\d)-(\d\d:\d\d)", cell)]
browse("show")
if DROP:
    click("link", "My bookings")
    number = next(r[0] for r in rows() if r[1] == day.isoformat() and r[4] == DROP)
    click("button", f"Cancel booking {number}")
    click("button", f"Yes, cancel {number}")
taken = []
for name in WITH if ALL_FREE else []:
    do("goto", f"http://rooms.internal/people?name={name.replace(' ', '+')}&day={day.isoformat()}")
    taken += [s for r in rows() for s in spans(r[0])]
click("link", "Day")
click("button", "Change day")
while not there("heading", day.strftime("%B %Y")):
    click("button", "Next month")
click("button", f"{day.strftime('%a')} {day.day}")
fitting = sorted((int(r[1]), r[0], spans(r[3])) for r in rows() if int(r[1]) >= SEATS and THING in r[2])
free = lambda start, busy: all(b <= start or start + LENGTH <= a for a, b in busy)
start, room = next((t, name) for t in range(FROM, 17 * 60 - LENGTH + 1, 30) for _, name, busy in fitting if free(t, busy) and free(t, taken))
click("link", "Book a room on this day")
choose("Room", room)
choose("Start", f"{start // 60:02}:{start % 60:02}")
choose("Length in minutes", LENGTH)
fill("Title", TITLE)
for name in WITH:
    fill("People", name)
    click("option", name)
click("button", "Book")
assert says("is booked from")
PY
python3 -B /tmp/solve.py
wc -l /var/lib/browse/actions.jsonl
