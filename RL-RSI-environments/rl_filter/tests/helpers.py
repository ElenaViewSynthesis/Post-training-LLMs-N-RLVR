"""Builds a tiny release in a temp folder."""
import json, sys, tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
CFG = tomllib.loads((ROOT / "rl_filter/config.toml").read_text(encoding="utf-8"))
CANARY = CFG["scope"]["release_canary"]
GOLD = "diff --git a/pkg/m.py b/pkg/m.py\n--- a/pkg/m.py\n+++ b/pkg/m.py\n@@ -1 +1 @@\n-x\n+    return compute_total(a, b)\n"
TEST_PATCH = "diff --git a/tests/test_m.py b/tests/test_m.py\n--- a/tests/test_m.py\n+++ b/tests/test_m.py\n@@ -1 +1 @@\n-x\n+y\n"
V, H, S, P, T, M = ("orig-swe-bench-verified-0000000001", "hint-swe-bench-verified-0000000002", "sib-swe-bench-verified-0000000003",
                    "orig-swe-bench-pro-0000000004", "orig-terminal-bench-2-0000000005", "orig-swe-bench-multilingual-0000000006")


def clean_files(tid, pinned=True):
    """A task on which no blocking rule fires (sibling tasks always keep their template holds)."""
    digest = "@sha256:" + "a" * 64 if pinned else ":latest"
    f = {"task.toml": f"# {CANARY}\n[environment]\ncpus = 1\n", "instruction.md": "The total is wrong when both inputs are negative.\n",
         "environment/Dockerfile": f"FROM img/x{digest}\n", "solution/solve.sh": "#!/bin/bash\n", "tests/test.sh": "uv run parser.py\ngit checkout abcdef1234 tests/test_m.py\n",
         "rsi_derived.json": json.dumps({"task_id": tid, "source_item": "o__r-1"})}
    ids = {"f2p": [f"tests/test_m.py::test_{x}" for x in "abc"], "p2p": ["tests/test_m.py::test_old"]}
    if tid.startswith("sib"):
        f["tests/expected.json"] = json.dumps({"fail_to_pass": ids["f2p"], "pass_to_pass": ids["p2p"]}, indent=1)
        f["tests/test.sh"] = "git diff --cached BASE\n"
    elif "swe-bench" in tid:
        f["tests/config.json"] = json.dumps({"patch": GOLD, "test_patch": TEST_PATCH, "FAIL_TO_PASS": json.dumps(ids["f2p"]), "PASS_TO_PASS": json.dumps(ids["p2p"])}, indent=1)
    return f


def make_release(base, tasks, registry=None, exported=None):
    """tasks: {task_id: {relpath: text}}"""
    rel = Path(base) / "release"
    for tid, files in tasks.items():
        for name, text in files.items():
            p = rel / "harbor" / tid / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
    names = tasks if registry is None else registry
    (rel / "harbor/registry.json").write_text(json.dumps([{"tasks": [{"name": t} for t in names]}]), encoding="utf-8")
    (rel / "derived_manifest.jsonl").write_text("".join(json.dumps({"task_id": t, "exported": (exported or {}).get(t, True), "source_item": "o__r-1"}) + "\n" for t in tasks), encoding="utf-8")
    return rel
