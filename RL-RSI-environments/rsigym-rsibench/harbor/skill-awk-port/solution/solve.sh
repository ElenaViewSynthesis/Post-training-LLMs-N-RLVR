#!/bin/bash
set -euo pipefail
cd /home/user/legacy
cat waste.awk
cat -A weeks/2027-w09.txt
printf 'a;mon;x;1e1;2\na;tue;y;7 pcs;.5\n' > /tmp/try.txt
awk -f waste.awk /tmp/try.txt
mkdir -p /home/user/port
cat > /home/user/port/waste.py <<'PY'
"""waste.py <week file>: weekly waste report, the same byte for byte as the old waste.awk.

Lines: shop;day;product;pieces;price
"""
import re
import sys

NUMBER = re.compile(r"[ \t\n\v\f\r]*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")


def number(text):
    """What awk makes of a text in a sum: the number it starts with, or 0."""
    m = NUMBER.match(text)
    return float(m[1]) if m else 0.0


def report(text):
    total, price, count, most, top = {}, {}, {}, {}, {}
    everything, skipped = 0.0, 0
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    for line in lines:
        line = line.removesuffix("\r")
        if not line.strip(" \t") or line.startswith("#"):
            continue
        fields = line.split(";")
        if fields[0] == "shop":
            continue
        if len(fields) != 5:
            skipped += 1
            continue
        shop, product, pieces = fields[0].upper().replace(" ", ""), fields[2].lower(), number(fields[3])
        if fields[4] != "":
            price[product] = number(fields[4])
        value = pieces * price.get(product, 0.0)
        total[shop] = total.get(shop, 0.0) + value
        everything += value
        count[shop, product] = count.get((shop, product), 0.0) + pieces
        if count[shop, product] > most.get(shop, 0.0):
            most[shop], top[shop] = count[shop, product], product
    out = ["%-6s %10s %6s  %s\n" % ("shop", "value", "share", "most wasted")]
    for shop in sorted(total, key=lambda s: -total[s]):
        out.append("%-6s %10.2f %5.1f%%  %s\n" % (shop, total[shop], 100 * total[shop] / everything if everything else 0, top[shop][:14] if shop in top else "-"))
    out.append("%-6s %10.2f\n" % ("all", everything))
    if skipped:
        out.append("%d lines skipped\n" % skipped)
    return "".join(out)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="ascii", newline="") as f:
        sys.stdout.write(report(f.read()))
PY
for week in weeks/*.txt; do
  cmp <(awk -f waste.awk "$week") <(python3 /home/user/port/waste.py "$week")
done
python3 /home/user/port/waste.py weeks/2027-w09.txt | tee /home/user/port/2027-w09.report
