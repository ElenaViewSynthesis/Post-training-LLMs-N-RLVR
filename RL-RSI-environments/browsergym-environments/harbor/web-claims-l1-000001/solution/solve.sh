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


do("goto", "http://claims.internal/policy")
half_up, each_guest, small = says("half a cent is rounded up"), says("for each guest"), re.search(r"Amounts below (\d+)\.00 EUR", page)
never = re.search(r"Receipts of the kind (\w[\w ]*?) can't be claimed", page)[1]
table = [r for r in rows() if len(r) == 2]
kinds = {a: b for a, b in table if not re.fullmatch(r"[\d.]+", b)}
limits = {a: round(float(b) * 100) for a, b in table if re.fullmatch(r"\d+\.\d\d", b)}
rates = {"EUR": 10000} | {a: round(float(b) * 10000) for a, b in table if re.fullmatch(r"\d+\.\d{4}", b)}
click("link", "Claims")
have = {r[0] for r in rows()}
click("link", "Receipts")
mine = []
while True:
    mine += [r for r in rows() if r[2] == 'Jonas Ekberg' and r[1].startswith('2026-05') and r[0] not in have and r[3] != never]
    if not there("link", "Next"):
        break
    click("link", "Next")
for no, *_ in mine:
    do("goto", f"http://claims.internal/receipt?no={no}")
    facts = dict(r for r in rows() if len(r) == 2)
    number, currency = facts["Amount"].split()
    exact = round(float(number) * 100) * rates[currency]
    cents = (exact + 5000) // 10000 if half_up else exact // 10000
    if small and cents < int(small[1]) * 100:
        continue
    category = kinds[facts["Kind"]]
    limit = limits[category] * (int(facts.get("Guests", 1)) if each_guest else 1)
    click("link", "New claim")
    fill("Receipt number", no)
    click("button", "Continue")
    choose("Category", category)
    fill("Amount in EUR", f"{cents // 100}.{cents % 100:02}")
    fill("Project", facts["Project"])
    if cents > limit:
        click("checkbox", "Ask for approval")
    click("button", "Continue")
    click("button", "File claim")
    assert says(f"Claim for receipt {no} filed.")
PY
python3 -B /tmp/solve.py
wc -l /var/lib/browse/actions.jsonl
