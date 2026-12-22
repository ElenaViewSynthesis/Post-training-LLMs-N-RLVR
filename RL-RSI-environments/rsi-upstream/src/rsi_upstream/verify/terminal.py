"""Terminal verification: the final-state test is copied in only after the agent stops."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..sandbox import Sandbox
from ..schema import TaskBundle

FINAL_TEST_PATH = "/tmp/rsi_verifier/test_final_state.py"


def verify_harbor_tests(bundle: TaskBundle, sb: Sandbox, timeout: int = 1800) -> dict[str, Any]:
    """Benchmark originals: copy the task's own tests/ to /tests, run test.sh, read Harbor's reward file.
    Upstream test scripts may install tools (uv, pytest) and so need network in the verification step."""
    tests_dir = Path(bundle.verifier["harbor_tests_dir"])
    for f in sorted(tests_dir.rglob("*")):
        if f.is_file() and f.suffix != ".enc":
            sb.write_file(f"/tests/{f.relative_to(tests_dir)}", f.read_text(errors="replace"))
    sb.exec("mkdir -p /logs/verifier && rm -f /logs/verifier/reward.txt /logs/verifier/reward.json", timeout=60)
    r = sb.exec("bash /tests/test.sh", timeout=timeout, workdir=bundle.environment.get("workdir", "/app"))
    raw = sb.exec("cat /logs/verifier/reward.json 2>/dev/null || cat /logs/verifier/reward.txt 2>/dev/null", timeout=60).output.strip()
    try:
        val = json.loads(raw)
        reward = float(val.get("reward", 0.0)) if isinstance(val, dict) else float(val)
    except (ValueError, json.JSONDecodeError):
        return {"reward": 0.0, "reason": "no_reward_file", "log_tail": r.output[-1500:]}
    return {"reward": reward, "reason": "solved" if reward >= 1.0 else "tests_failed",
            "log_tail": "" if reward >= 1.0 else r.output[-1500:]}


def verify_terminal(bundle: TaskBundle, sb: Sandbox, timeout: int = 600) -> dict[str, Any]:
    """Run test_final_state.py in the sandbox the agent used (state *is* the answer)."""
    if bundle.verifier.get("harbor_tests_dir"):
        return verify_harbor_tests(bundle, sb)
    sb.write_file(FINAL_TEST_PATH, bundle.verifier["final_test"])
    r = sb.exec(f"python3 -m pytest -q -p no:cacheprovider {FINAL_TEST_PATH}", timeout=timeout,
                workdir=bundle.environment.get("workdir", "/home/user"))
    sb.exec("rm -rf /tmp/rsi_verifier")
    passed = r.returncode == 0
    return {"reward": 1.0 if passed else 0.0, "reason": "solved" if passed else "final_state_failed",
            "log_tail": "" if passed else r.output[-1500:]}
