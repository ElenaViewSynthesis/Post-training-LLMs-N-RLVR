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


browse("show")
today = re.search(r"Today is (\d{4}-\d\d-\d\d)", page)[1]
same_day, owners, chain = says("today or earlier"), says("becomes the owner"), says("the successor of the successor")
listed = {r[0]: (r[1], r[2]) for r in rows()}
gone = lambda who: who in listed and (listed[who][0] <= today if same_day else listed[who][0] < today)
click("link", "Users")
login = {}
while True:
    login |= {f"{r[1].split()[1]}, {r[1].split()[0]}": r[0] for r in rows() if r[2] == "active"}
    if not there("link", "Next"):
        break
    click("link", "Next")
for who in listed:
    if not gone(who) or who not in login:
        continue
    heir = listed[who][1]
    while chain and gone(heir):
        heir = listed[heir][1]
    name, to = login[who], login[heir]
    do("goto", f"http://admin.internal/user?name={name}")
    if owners:
        for g in re.findall(r"\] checkbox '(\w+) \(owner\)'", page):
            do("goto", f"http://admin.internal/group?name={g}")
            choose("New owner", to)
            click("button", "Change owner")
        do("goto", f"http://admin.internal/user?name={name}")
    do("hover", find("button", "More"))
    click("link", "Transfer files")
    choose("New owner of the files", to)
    click("button", "Transfer")
    boxes = re.findall(r"\[(\w+)\] checkbox", page)
    for box in boxes:
        do("click", box)
    if boxes:
        click("button", "Remove from the chosen groups")
    do("hover", find("button", "More"))
    click("link", "Disable account")
    fill("Write the name of the user", name)
    click("button", "Disable this account")
    assert says("is disabled")
PY
python3 -B /tmp/solve.py
wc -l /var/lib/browse/actions.jsonl
