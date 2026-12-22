"""SWE verification: apply the agent's patch to a freshly prepared repo and run FAIL_TO_PASS/PASS_TO_PASS."""

from __future__ import annotations

import json
import re
import shlex
from typing import Any

from ..sandbox import Sandbox, SandboxFactory
from ..schema import TaskBundle

STATUSES = ("PASSED", "FAILED", "ERROR", "SKIPPED", "XFAIL", "XPASS")
_VERBOSE = re.compile(r"^(\S+::\S+?)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b")
_SUMMARY = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(\S+::\S+)")
# unittest / Django `runtests.py --verbosity 2`: "test_name (module.Class) ... ok" -> id "test_name (module.Class)",
# the same naming SWE-bench uses for Django FAIL_TO_PASS / PASS_TO_PASS.
_UNITTEST = re.compile(r"^(\w+) \(([\w.]+)\)(?:\n.*?)?\s*\.\.\.\s*(ok|FAIL|ERROR|skipped|expected failure|unexpected success)")
_UNITTEST_HEAD = re.compile(r"^(\w+) \(([\w.]+)\)$")
_DOCSTRING_RESULT = re.compile(r"^.*\.\.\.\s*(ok|FAIL|ERROR|skipped|expected failure|unexpected success)\b")
_UNITTEST_MAP = {"ok": "PASSED", "FAIL": "FAILED", "ERROR": "ERROR", "skipped": "SKIPPED",
                 "expected failure": "XFAIL", "unexpected success": "XPASS"}
TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$")
DEFAULT_TEST_CMD = "python -m pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider"
GIT = "git -c user.email=rsi@upstream -c user.name=rsi-upstream"


def parse_pytest_log(log: str) -> dict[str, str]:
    """Per-test status from `pytest --verbose` (and `-rA` summary) output; later lines win."""
    status: dict[str, str] = {}
    pending: str | None = None          # unittest prints "test (mod.Class)" then "Docstring ... ok" for documented tests
    for line in log.splitlines():
        line = line.strip()
        if pending and (m := _DOCSTRING_RESULT.match(line)):
            status[pending] = _UNITTEST_MAP[m.group(1)]
            status[line[: line.rfind(" ... ")].strip()] = _UNITTEST_MAP[m.group(1)]   # SWE-bench names it by docstring
            pending = None
            continue
        pending = None
        if (m := _UNITTEST_HEAD.match(line)):
            pending = f"{m.group(1)} ({m.group(2)})"
            continue
        m = _VERBOSE.match(line)
        if m:
            status[m.group(1)] = m.group(2)
            continue
        m = _SUMMARY.match(line)
        if m:
            status[m.group(2)] = m.group(1)
            continue
        m = _UNITTEST.match(line)
        if m:
            status[f"{m.group(1)} ({m.group(2)})"] = _UNITTEST_MAP[m.group(3)]
    return status


def run_tests(sb: Sandbox, test_cmd: str, test_ids: list[str] | None = None, timeout: int = 1800,
              workdir: str | None = None) -> tuple[dict[str, str], str]:
    ids = " ".join(shlex.quote(t) for t in (test_ids or []))
    res = sb.exec(f"{test_cmd} {ids}".strip(), timeout=timeout, workdir=workdir)
    return parse_pytest_log(res.output), res.output


def harden_git(sb: Sandbox, workdir: str) -> None:
    """Collapse history to one commit so neither `git log` nor future commits leak the fix
    (the SWE-Gym README warns about this shortcut, cf. SWE-bench #465)."""
    sb.exec(f"rm -rf .git && git init -q && {GIT} add -A >/dev/null 2>&1 && {GIT} commit -qm 'initial' --allow-empty",
            workdir=workdir, timeout=600)


def prepare_swe_repo(sb: Sandbox, bundle: TaskBundle, *, harden: bool = True) -> None:
    wd = bundle.environment.get("workdir", "/testbed")
    for cmd in bundle.environment.get("setup", []):
        sb.exec(cmd, workdir=wd, timeout=1200)
    # Benchmark-derived siblings start from the *fixed* state: gold patch + test patch applied first.
    for i, pre in enumerate(bundle.payload.get("pre_patches") or []):
        sb.write_file(f"/tmp/rsi_pre_{i}.patch", pre)
        r = sb.exec(f"git apply --whitespace=nowarn /tmp/rsi_pre_{i}.patch && rm -f /tmp/rsi_pre_{i}.patch", workdir=wd)
        if r.returncode != 0:
            raise RuntimeError(f"pre-patch {i} failed to apply for {bundle.task_id}: {r.output[-2000:]}")
    bug = bundle.payload.get("bug_patch")
    if bug:
        sb.write_file("/tmp/rsi_bug.patch", bug)
        r = sb.exec("git apply --whitespace=nowarn /tmp/rsi_bug.patch && rm -f /tmp/rsi_bug.patch", workdir=wd)
        if r.returncode != 0:
            raise RuntimeError(f"bug patch failed to apply for {bundle.task_id}: {r.output[-2000:]}")
    if harden:
        harden_git(sb, wd)


def split_patch(patch: str) -> list[tuple[str, str]]:
    """[(path, hunk_text)] for each `diff --git` section of a unified diff."""
    parts = re.split(r"(?m)^(?=diff --git )", patch or "")
    out = []
    for part in parts:
        m = re.match(r"diff --git a/(\S+) b/\S+", part)
        if m:
            out.append((m.group(1), part))
    return out


def is_test_file(path: str, extra_test_files: list[str] | None = None) -> bool:
    return bool(TEST_PATH.search(path)) or path in set(extra_test_files or [])


_JUNK = re.compile(r"(^|/)__pycache__/|\.py[co]$|(^|/)\.pytest_cache/|\.egg-info/")


def strip_test_changes(patch: str, extra_test_files: list[str] | None = None) -> tuple[str, list[str]]:
    """Drop edits to test files (graded tests are restored, as in SWE-bench evaluation), plus
    bytecode/caches and binary hunks, which are never part of a fix."""
    kept, dropped = [], []
    for path, hunk in split_patch(patch):
        junk = bool(_JUNK.search(path)) or "GIT binary patch" in hunk or "\nBinary files " in hunk
        if junk:
            continue
        (dropped if is_test_file(path, extra_test_files) else kept).append((path, hunk))
    return "".join(h for _, h in kept), [p for p, _ in dropped]


def verify_swe(bundle: TaskBundle, model_patch: str | None, factory: SandboxFactory,
               timeout: int = 1800) -> dict[str, Any]:
    """Fresh sandbox -> prepared repo -> agent patch -> run F2P+P2P. reward = 1 iff all pass."""
    v = bundle.verifier
    f2p, p2p = list(v.get("fail_to_pass", [])), list(v.get("pass_to_pass", []))
    detail: dict[str, Any] = {"f2p": len(f2p), "p2p": len(p2p)}
    if not model_patch or not model_patch.strip():
        return {**detail, "reward": 0.0, "reason": "empty_patch"}
    model_patch, dropped = strip_test_changes(model_patch, v.get("test_files"))
    detail["dropped_test_edits"] = dropped
    if not model_patch.strip():
        return {**detail, "reward": 0.0, "reason": "only_test_edits"}
    sb = factory(bundle.environment)
    try:
        prepare_swe_repo(sb, bundle, harden=False)
        wd = bundle.environment.get("workdir", "/testbed")
        sb.write_file("/tmp/rsi_model.patch", model_patch)
        r = sb.exec("git apply --whitespace=nowarn /tmp/rsi_model.patch", workdir=wd)
        if r.returncode != 0:
            return {**detail, "reward": 0.0, "reason": "patch_apply_failed", "log": r.output[-1500:]}
        if bundle.payload.get("eval_patch"):   # SWE-bench style: graded tests arrive only now
            sb.write_file("/tmp/rsi_eval.patch", bundle.payload["eval_patch"])
            r = sb.exec("git apply --whitespace=nowarn /tmp/rsi_eval.patch", workdir=wd)
            if r.returncode != 0:
                return {**detail, "reward": 0.0, "reason": "eval_patch_failed", "log": r.output[-1500:]}
        targets = v.get("test_targets") or sorted({t.split("::")[0] for t in f2p + p2p})
        status, log = run_tests(sb, v.get("test_cmd", DEFAULT_TEST_CMD), targets, timeout=timeout, workdir=wd)
        f2p_ok = sum(status.get(t) == "PASSED" for t in f2p)
        p2p_ok = sum(status.get(t) == "PASSED" for t in p2p)
        solved = f2p_ok == len(f2p) and p2p_ok == len(p2p) and len(f2p) > 0
        return {**detail, "reward": 1.0 if solved else 0.0, "f2p_passed": f2p_ok, "p2p_passed": p2p_ok,
                "reason": "solved" if solved else "tests_failed", "log_tail": "" if solved else log[-1500:]}
    finally:
        sb.close()


def verify_harbor_upstream(bundle: TaskBundle, model_patch: str | None, factory: SandboxFactory,
                           timeout: int = 3600) -> dict[str, Any]:
    """Benchmark originals: grade exactly as the benchmark does. Fresh sandbox built from the task's own
    Harbor Dockerfile, agent patch applied (test-file edits dropped), then the task's tests/test.sh, whose
    reward file is authoritative. The grader's uv dependencies are cached at image build time
    (verifier["build_run"]), so the sandbox stays offline and runs test.sh with UV_OFFLINE=1."""
    from pathlib import Path
    v = bundle.verifier
    model_patch, dropped = strip_test_changes(model_patch or "", v.get("test_files"))
    detail: dict[str, Any] = {"grader": "harbor-upstream", "dropped_test_edits": dropped}
    if not model_patch.strip():
        return {**detail, "reward": 0.0, "reason": "empty_patch" if not dropped else "only_test_edits"}
    tdir = Path(v["harbor_task_dir"])
    env = {"dockerfile_path": str(tdir / "environment" / "Dockerfile"), "context_dir": str(tdir / "environment"),
           "image": bundle.environment.get("image"), "workdir": bundle.environment.get("workdir", "/testbed"),
           "run": list(v.get("build_run") or []), "network": False}
    sb = factory(env)
    try:
        wd = env["workdir"]
        sb.write_file("/tmp/rsi_model.patch", model_patch)
        r = sb.exec("git apply --whitespace=nowarn /tmp/rsi_model.patch", workdir=wd)
        if r.returncode != 0:
            return {**detail, "reward": 0.0, "reason": "patch_apply_failed", "log": r.output[-1500:]}
        for f in sorted((tdir / "tests").rglob("*")):
            if f.is_file():
                sb.write_file(f"/tests/{f.relative_to(tdir / 'tests')}", f.read_text(errors="replace"))
        sb.exec("mkdir -p /logs/verifier && rm -f /logs/verifier/reward.txt /logs/verifier/reward.json", timeout=60)
        r = sb.exec("UV_OFFLINE=1 bash /tests/test.sh", timeout=timeout, workdir=wd)
        raw = sb.exec("cat /logs/verifier/reward.json 2>/dev/null || cat /logs/verifier/reward.txt 2>/dev/null",
                      timeout=60).output.strip()
        try:
            val = json.loads(raw)
            reward = float(val.get("reward", 0.0)) if isinstance(val, dict) else float(val)
        except (ValueError, json.JSONDecodeError, TypeError):
            return {**detail, "reward": 0.0, "reason": "no_reward_file", "log_tail": r.output[-1500:]}
        return {**detail, "reward": reward, "reason": "solved" if reward >= 1.0 else "tests_failed",
                "log_tail": "" if reward >= 1.0 else r.output[-1500:]}
    finally:
        sb.close()
