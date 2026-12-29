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


do("goto", "http://stock.internal/rules")
RULES = page
at_most, count_orders, not_above, cancel = says("at or below its minimum"), says("Open orders count as stock"), says("never go above the target"), says("cancel its open orders")
browse("show")
click("link", "Items")
choose("Supplier", 'Marlowe & Sons')
click("button", "Filter")
numbers = []
while True:
    numbers += [r[0] for r in rows()]
    if not there("link", "Next"):
        break
    click("link", "Next")
drop = []
for no in numbers:
    do("goto", f"http://stock.internal/item?no={no}")
    facts, orders = {}, []
    for r in rows():
        if len(r) == 2 and r[0].isdigit():
            orders.append((r[0], int(r[1])))
        else:
            facts[r[0]] = r[1]
    if facts["State"] != "active":
        drop += [o for o, _ in orders]
        continue
    stock, low, target, pack = (int(facts[k]) for k in ("In stock", "Minimum", "Target", "Pack size"))
    if count_orders:
        stock += sum(n for _, n in orders)
    elif orders:
        continue
    if not (stock <= low if at_most else stock < low):
        continue
    packs = (target - stock) // pack if not_above else math.ceil((target - stock) / pack)
    if packs > 0:
        fill("Quantity", packs * pack)
        click("button", "Order")
        assert says("placed")
if cancel and drop:
    click("link", "Orders")
    for o in drop:
        click("button", f"Cancel order {o}")
PY
python3 -B /tmp/solve.py
wc -l /var/lib/browse/actions.jsonl
