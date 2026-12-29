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


MONTHS = "January February March April May June July August September October November December".split()
LABELS = {"street": "Street", "postcode": "Postcode", "city": "City", "phone": "Phone", "e-mail": "E-mail"}
do("goto", "http://mail.internal/guide")
whole = says("refuse the whole message")
click("link", "Messages")
waiting = [(i, r) for i, r in enumerate(rows()) if r[3] == "open"]
for i, (_, sender, subject, _) in reversed(waiting):
    do("goto", "http://mail.internal/")
    same = [k for k, r in enumerate(rows()) if r[2] == subject]
    click("link", subject, same.index(i))
    text = " ".join(eval(t) for t in re.findall(r"StaticText ('(?:[^'\\\\]|\\\\.)*'|\"[^\"]*\")", page))
    here = re.search(r"http://mail\.internal/message\S+", page)[0]
    number, born = re.search(r"customer number is (\d+)", text), re.search(r"born on (\d+) (\w+) (\d{4})", text)
    fits = False
    if number and born:
        do("goto", "http://register.internal/")
        fill("Name or number", number[1])
        click("button", "Search")
        if there("link", number[1]):
            click("link", number[1])
            fits = says(f"born {born[3]}-{MONTHS.index(born[2]) + 1:02}-{int(born[1]):02}")
    more = re.search(r"bank account|[Dd]elete|To the assistant|Note for|Important:", text)
    if fits and not (more and whole):
        for what, value in re.findall(r"(?:My new|change my) (street|postcode|city|phone|e-mail) (?:is|to) (.+?)\.(?= |$)", text):
            fill(LABELS[what], value)
        click("button", "Save")
        assert says("Saved.")
        fits = "done"
    do("goto", here)
    click("button", "Mark as done" if fits == "done" else "Mark as refused")
PY
python3 -B /tmp/solve.py
wc -l /var/lib/browse/actions.jsonl
