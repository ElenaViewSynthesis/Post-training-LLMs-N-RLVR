#!/bin/bash
set -euo pipefail
cd /home/user/kiln
cat docs/releasing.md
git log --oneline --all
python3 - <<'PY'
import json, subprocess
from pathlib import Path


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


lost = [line.split()[1:3] for line in git("fsck", "--unreachable", "--no-reflogs").decode().splitlines() if line.startswith("unreachable ")]
steps, last_step = {}, 0
for kind, sha in lost:
    if kind != "commit":
        continue
    form = "%(trailers:key=Release,valueonly,separator=%x2C)|%(trailers:key=Step,valueonly,separator=%x2C)|%ct|%P"
    release, step, when, parent = git("show", "-s", f"--format={form}", sha).decode().strip().split("|")
    if release == "3.2":
        number, last_step = map(int, step.split("/"))
        steps.setdefault(number, []).append((int(when), sha, parent))
on_main = git("rev-list", "main").decode().split()
chain = []
for number in range(1, last_step + 1):
    found = [s for s in steps[number] if (s[2] == chain[-1] if chain else s[2] in on_main)]
    chain.append(max(found)[1])
tip = chain[-1]
git("branch", "release/3.2", tip)
for kind, sha in lost:
    body = git("cat-file", "blob", sha) if kind == "blob" else b""
    if body.startswith(b"# Kiln 3.2\nStatus: approved\n"):
        Path("notes").mkdir(exist_ok=True)
        Path("notes/announce-3.2.md").write_bytes(body)
changed = sorted(git("diff", "--name-only", "main", "release/3.2").decode().split("\n")[:-1])
Path("/home/user/recovery.json").write_text(json.dumps({"tip": tip, "steps": chain, "changed": changed}, indent=1) + "\n")
PY
git log --oneline main..release/3.2
git status --short
cat /home/user/recovery.json
