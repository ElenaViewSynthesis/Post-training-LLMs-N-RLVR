#!/bin/bash
set -euo pipefail
cd /home/user/billing
desk --help
desk show
cat docs/billing.md prices.json budgets.json
ledgerctl --help
ledgerctl correct --help
head -3 requests/2026-03-04.jsonl
ledgerctl entries > /tmp/first_page.json
head -c 600 /tmp/first_page.json
cat > /tmp/settle.py <<'PY'
"""settle.py ledger | report"""
import glob, json, subprocess, sys
from collections import defaultdict
from datetime import datetime, timezone

moment = lambda text: datetime.fromisoformat(text).astimezone(timezone.utc)
prices = sorted(json.load(open("prices.json")), key=lambda p: moment(p["from"]))


def cost(a):
    came = moment(a["received"])
    price = [p for p in prices if p["model"] == a["model"] and moment(p["from"]) <= came][-1]
    nano = lambda name: round(price.get(name, price["input"]) * 1000)
    usage = a["usage"]
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return (usage["prompt_tokens"] - cached) * nano("input") + cached * nano("cached_input") + usage["completion_tokens"] * nano("output")


answered = {}
for name in glob.glob("requests/*.jsonl"):
    for text in open(name):
        attempt = json.loads(text)
        if attempt["status"] == 200:
            answered[attempt["id"]] = attempt


def ledger():
    entries, more = [], True
    while more:
        page = json.loads(subprocess.run(["ledgerctl", "entries", "--after", str(entries[-1]["number"] if entries else 0)], capture_output=True, text=True, check=True).stdout)
        entries += page["entries"]
        more = page["more"]
    return entries


def differences():
    diff = defaultdict(int)
    for a in answered.values():
        diff[a["id"], a["key"]] += cost(a)
    for e in ledger():
        if e["ref"].startswith("rq-202603"):
            diff[e["ref"], e["key"]] -= e["nano_usd"]
    return {k: v for k, v in diff.items() if v}


def add(ref, key, amount):
    return subprocess.run(["ledgerctl", "correct", ref, key, str(amount), "sum differs from the log"], capture_output=True).returncode


if sys.argv[1] == "ledger":
    # some corrections fail and some answers get lost, so only another look at the ledger tells what is still missing
    while todo := differences():
        print(len(todo), "corrections")
        for (ref, key), amount in todo.items():
            assert add(ref, key, amount) in (0, 70, 75)
else:
    budgets, spent, over = json.load(open("budgets.json")), defaultdict(int), {}
    for a in sorted(answered.values(), key=lambda a: (moment(a["received"]), a["id"])):
        spent[a["key"]] += cost(a)
        if spent[a["key"]] > budgets[a["key"]]:
            over.setdefault(a["key"], a)
    json.dump([{"key": k, "ref": a["id"], "received": moment(a["received"]).strftime("%Y-%m-%dT%H:%M:%SZ"), "nano_usd": spent[k]} for k, a in over.items()], open("over_budget.json", "w"), indent=1)
PY
python3 /tmp/settle.py ledger
desk done "the ledger agrees with the log"
python3 /tmp/settle.py report
desk done "over_budget.json is there"
python3 - <<'PY'
import json
prices = json.load(open("prices.json"))
prices.append({"model": "cedar", "from": "2026-03-06T00:00:00Z", "input": 0.4, "cached_input": 0.1, "output": 1.6})
prices.sort(key=lambda p: (p["model"], p["from"]))
json.dump(prices, open("prices.json", "w"), indent=1)
PY
python3 /tmp/settle.py ledger
python3 /tmp/settle.py report # once more
cat over_budget.json
desk done "added the price of cedar, corrected the ledger and renewed the report"
desk show
