#!/bin/bash
set -euo pipefail
cd /home/user/incident
cat RUNBOOK.md clocks.csv
ls -l logs/*
head -5 logs/*/syslog
python3 - <<'PY'
import csv, gzip, json, re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

LINE = re.compile(r'<(\d+)>1 (\S+) (\S+) (\S+) \S+ (\S+) (-|(?:\[[^ \]]+(?: [^ =]+="(?:\\.|[^"\\])*")*\])+)(?: (.*))?')
ELEMENT = re.compile(r'\[([^ \]]+)((?: [^ =]+="(?:\\.|[^"\\])*")*)\]')
VALUE = re.compile(r' ([^ =]+)="((?:\\.|[^"\\])*)"')
ahead = {r["host"]: timedelta(seconds=float(r["seconds_ahead"])) for r in csv.DictReader(open("clocks.csv"))}

messages = []
for folder in sorted(Path("logs").iterdir()):
    with gzip.open(folder / "syslog.1.gz", "rt") as f:
        lines = f.read().splitlines()
    lines += (folder / "syslog").read_text().splitlines()
    for line in dict.fromkeys(lines):
        pri, time, host, app, msgid, data, _ = LINE.fullmatch(line).groups()
        request = next((dict(VALUE.findall(values)) for name, values in ELEMENT.findall(data) if name == "req@48577"), {})
        messages.append({"time": datetime.fromisoformat(time).astimezone(timezone.utc) - ahead[folder.name], "severity": int(pri) % 8, "host": host, "app": app, "msgid": msgid, "id": request.get("id"), "order": request.get("order")})
messages.sort(key=lambda m: m["time"])

groups = []
for m in messages:
    if m["severity"] <= 3:
        if not groups or m["time"] - groups[-1][-1]["time"] > timedelta(minutes=10):
            groups.append([])
        groups[-1].append(m)
incident = max(groups, key=len)
order_of = {m["id"]: m["order"] for m in messages if m["msgid"] == "REQ"}
sold = {}
for m in messages:
    if m["msgid"] == "SOLD":
        sold[m["order"]] = m["time"]
lost = {order_of[e["id"]] for e in incident if e["id"] and not sold.get(order_of[e["id"]], e["time"]) > e["time"]}
stamp = lambda m: m["time"].strftime("%Y-%m-%dT%H:%M:%SZ")
report = {"start": stamp(incident[0]), "end": stamp(incident[-1]), "cause": {k: incident[0][k] for k in ("host", "app", "msgid")},
          "errors": dict(Counter(e["host"] for e in incident)), "lost_orders": sorted(lost)}
Path("incident.json").write_text(json.dumps(report, indent=1) + "\n")
PY
cat incident.json
