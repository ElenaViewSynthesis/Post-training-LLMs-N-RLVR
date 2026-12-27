#!/bin/bash
set -euo pipefail
cd /home/user/security
cat patching.md advisories/*.md
fleetctl --help
python3 - <<'PY'
import json, re, subprocess
from pathlib import Path


def fleetctl(*args):
    while True:
        p = subprocess.run(["fleetctl", *args], capture_output=True, text=True)
        if p.returncode == 75:
            continue
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)


def lower(a, b):
    return subprocess.run(["dpkg", "--compare-versions", a, "lt", b]).returncode == 0


texts = {p.stem: p.read_text() for p in sorted(Path("advisories").glob("*.md"))}
replaced = {m[1] for t in texts.values() for m in re.finditer(r"(?m)^Replaces: (\S+)", t)}
fixed = {}
for name, text in texts.items():
    if name in replaced:
        continue
    for package in re.search(r"(?m)^Packages: (.*)", text)[1].split(", "):
        for suite, version in re.findall(r"(?m)^\| (\w+) \| (.+?) \|$", text):
            if version[0].isdigit():
                fixed[package, suite] = version

page = fleetctl("hosts")
hosts = page["hosts"]
for n in range(2, page["pages"] + 1):
    hosts += fleetctl("hosts", "--page", str(n))["hosts"]
report = {"ordered": {}, "exceptions": {}}
for host in hosts:
    if host["state"] == "retired":
        continue
    for p in fleetctl("packages", host["name"])["packages"]:
        target = fixed.get((p["name"], host["suite"]))
        if not target or not lower(p["version"], target):
            continue
        reason = "frozen" if host["state"] == "frozen" else "held" if p["held"] else None
        if reason:
            report["exceptions"].setdefault(host["name"], {})[p["name"]] = reason
        else:
            fleetctl("order", host["name"], p["name"], target)
            report["ordered"].setdefault(host["name"], {})[p["name"]] = target
Path("rollout.json").write_text(json.dumps(report, indent=1) + "\n")
PY
fleetctl orders
cat rollout.json
