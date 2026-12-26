"""Build hardened copies of SWE-bench Pro tasks in a separate release folder. The input release is only read."""
import json, re, shutil
from pathlib import Path

from .hardened_grade_jsgo import TOOLS

REPOS = ("ansible/ansible", "qutebrowser/qutebrowser", "internetarchive/openlibrary")     # graded by pytest
VERSION = 8          # 2: control tests. 3: expected failures, ansible tasks with several test files. 4: crashing tests, "//" in names.
                     # 5: garbled instructions decoded. 6: names the benchmark cut mid-word. 7: Jest, Mocha and Go. 8: more Jest names, longer Jest time limit
COLLECT = ("mkdir -p /logs/artifacts; cd /app; rm -f .git/index.lock; git add -A >/dev/null 2>&1; "
           "git diff --cached --binary --no-renames --no-ext-diff --no-textconv --ignore-submodules=all {base} "
           "> /logs/artifacts/agent.patch || : > /logs/artifacts/agent.patch")
TEST_SH = """#!/bin/bash
# Hardened grader: see grade.py. Runs in a fresh container; the agent's container only supplied a diff.
python3 -I /tests/grade.py
"""


def _write(p, text):
    p.write_text(text, encoding="utf-8", newline="\n")


def _unix_newlines(folder):
    """Undo git's Windows checkout conversion (core.autocrlf): the scripts don't run on Linux with CRLF."""
    for p in sorted(x for x in folder.rglob("*") if x.is_file()):
        raw = p.read_bytes()
        if b"\0" in raw or b"\r\n" not in raw:
            continue
        if raw.count(b"\n") != raw.count(b"\r\n"):
            raise ValueError(f"{p}: mixed line endings, can't tell which are intended")
        p.write_bytes(raw.replace(b"\r\n", b"\n"))


def decode_instruction(text):
    """Some Pro instructions hold the description, requirements and interfaces as JSON strings with a literal \\n for
    every line break. Decode those three lines; any other shape is returned unchanged."""
    lines = text.split("\n")
    quoted = [i for i, l in enumerate(lines) if l.startswith('"')]
    if len(quoted) != 3 or text.count("\\n") <= 5:
        return text
    try:
        decoded = [json.loads(lines[i]) for i in quoted]
    except ValueError:
        return text
    for i, d in zip(quoted, decoded):
        lines[i] = d.replace("\r\n", "\n").strip("\n")
    return "\n".join(lines)


def harden_task(src, dst, digest):
    """digest: sha256:... of the image the task was validated with."""
    cfg = json.loads((src / "tests/config.json").read_text(encoding="utf-8"))
    if cfg["repo"] not in REPOS and cfg["repo"] not in TOOLS:
        raise ValueError(f"{src.name}: no hardened grader for {cfg['repo']}")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"{src.name}: bad image digest {digest!r}")
    shutil.copytree(src, dst)
    _unix_newlines(dst)
    toml = (dst / "task.toml").read_text(encoding="utf-8")
    if re.search(r"(?m)^(network_mode|environment_mode|allow_internet)\s*=|^\[\[?verifier\.", toml):
        raise ValueError(f"{src.name}: task.toml already sets what hardening would add")
    for table, line in (("verifier", 'environment_mode = "separate"'), ("environment", 'network_mode = "no-network"')):
        toml, n = re.subn(rf"(?m)^\[{table}\]\n", lambda m: m.group(0) + line + "\n", toml)
        if n != 1:
            raise ValueError(f"{src.name}: expected one [{table}] table")
    toml = toml.rstrip("\n") + f"\n\n[[verifier.collect]]\ncommand = {json.dumps(COLLECT.format(base=cfg['base_commit']))}\ntimeout_sec = 300.0\n"
    _write(dst / "task.toml", toml)
    df = (dst / "environment/Dockerfile").read_text(encoding="utf-8")
    df, n = re.subn(r"(?m)^FROM\s+([^\s:@]+)[^\s]*", lambda m: f"FROM {m.group(1)}@{digest}", df)
    if n != 1:
        raise ValueError(f"{src.name}: expected one FROM line")
    _write(dst / "environment/Dockerfile", df)
    _write(dst / "tests/test.sh", TEST_SH)
    shutil.copyfile(Path(__file__).with_name("hardened_grade.py" if cfg["repo"] in REPOS else "hardened_grade_jsgo.py"), dst / "tests/grade.py")
    before = (dst / "instruction.md").read_text(encoding="utf-8")
    after = decode_instruction(before)
    _write(dst / "instruction.md", after)
    meta = json.loads((dst / "rsi_derived.json").read_text(encoding="utf-8"))
    meta["hardened"] = {"version": VERSION, "changes": [*(["instruction decoded from JSON strings"] if after != before else []), "separate grading container", "test and settings changes dropped",
                                                        "results from the JUnit report" if cfg["repo"] in REPOS else "results from the test tool's structured report", "always-failing control tests", "network off", "image pinned by digest", "Unix line endings"]}
    _write(dst / "rsi_derived.json", json.dumps(meta, indent=1) + "\n")


def harden(release, dest, digests):
    """digests: {task_id: image digest}. Writes a small release that the filter can read."""
    release, dest = Path(release), Path(dest)
    if dest.resolve().is_relative_to(release.resolve()):
        raise ValueError("refusing to write inside the release")
    (dest / "harbor").mkdir(parents=True)                       # never overwrites an earlier build
    for tid in sorted(digests):
        harden_task(release / "harbor" / tid, dest / "harbor" / tid, digests[tid])
    _write(dest / "harbor/registry.json", json.dumps([{"name": "rsi-upstream-hardened", "tasks": [{"name": t, "path": f"{dest.as_posix()}/harbor/{t}"} for t in sorted(digests)]}], indent=1))
    with open(release / "derived_manifest.jsonl", encoding="utf-8") as f:
        _write(dest / "derived_manifest.jsonl", "".join(l for l in f if json.loads(l)["task_id"] in digests))
    return dest
