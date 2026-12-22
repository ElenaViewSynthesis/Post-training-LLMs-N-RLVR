"""Rollout -> verify -> gate, in parallel. Produces trajectories with execution-based rewards."""

from __future__ import annotations

import concurrent.futures as cf
import traceback
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from .agent import AgentLoop, LoopConfig, get_format
from .agent.llm import ChatClient
from .decontam import DecontamGate
from .sandbox import SandboxFactory
from .schema import TaskBundle, Trajectory
from .verify import prepare_swe_repo, verify_harbor_upstream, verify_swe, verify_terminal


@dataclass
class RolloutConfig:
    k: int = 4                          # samples per task (pass@k; RL soft filtering needs k > 1)
    action_format: str = "xml_tool_call"   # SWE tasks (mini-swe-agent serialization)
    terminal_format: str = "terminus2_json"
    loop: LoopConfig | None = None
    max_workers: int = 16
    verify_factory: SandboxFactory | None = None   # fresh verifier sandboxes (may allow network: no agent runs there)


def gate_bundles(bundles: Iterable[TaskBundle], gate: DecontamGate | None) -> tuple[list[TaskBundle], list[dict[str, Any]]]:
    kept, reports = [], []
    for b in bundles:
        if gate is None:
            kept.append(b)
            continue
        rep = gate.check_bundle(b)
        reports.append(rep.to_dict())
        b.meta["decontam"] = {"passed": rep.passed, "reasons": rep.reasons, "flags": rep.flags, "shingler": rep.shingler}
        if rep.passed:
            kept.append(b)
    return kept, reports


def rollout_one(bundle: TaskBundle, client: ChatClient, factory: SandboxFactory, cfg: RolloutConfig,
                sample_idx: int = 0) -> Trajectory:
    fmt = get_format(cfg.action_format if bundle.family == "swe" else cfg.terminal_format)
    loop = AgentLoop(client, fmt, cfg.loop)
    sb = factory(bundle.environment)
    try:
        if bundle.family == "swe":
            prepare_swe_repo(sb, bundle, harden=True)
        else:
            for c in bundle.environment.get("setup", []):
                r = sb.exec(c, timeout=600, workdir="/")
                if r.returncode != 0:
                    raise RuntimeError(f"setup failed: {r.output[-1000:]}")
        traj = loop.run(bundle, sb)
        traj.meta["sample_idx"] = sample_idx
        if bundle.family == "terminal":
            res = verify_terminal(bundle, sb)
    finally:
        sb.close()
    if bundle.family == "swe":
        if bundle.verifier.get("grader") == "harbor-upstream":
            res = verify_harbor_upstream(bundle, traj.final_patch, cfg.verify_factory or factory)
        else:
            res = verify_swe(bundle, traj.final_patch, cfg.verify_factory or factory)
    traj.reward = res["reward"]
    traj.verified = True
    traj.verify_detail = res
    return traj


def run_rollouts(bundles: list[TaskBundle], client_factory: Callable[[], ChatClient], factory: SandboxFactory,
                 cfg: RolloutConfig, gate: DecontamGate | None = None,
                 on_result: Callable[[Trajectory], None] | None = None) -> list[Trajectory]:
    jobs = [(b, i) for b in bundles for i in range(cfg.k)]
    out: list[Trajectory] = []

    def work(job: tuple[TaskBundle, int]) -> Trajectory:
        b, i = job
        try:
            t = rollout_one(b, client_factory(), factory, cfg, i)
        except Exception as e:  # infrastructure failure: recorded, never scored as a model failure
            return Trajectory(task_id=b.task_id, family=b.family, action_format=cfg.action_format, messages=[],
                              model="", exit_reason="error", reward=None, verified=False,
                              meta={"error": repr(e), "trace": traceback.format_exc()[-3000:], "sample_idx": i})
        if gate is not None:
            rep = gate.check_trajectory(t, b)
            t.meta["decontam"] = {"passed": rep.passed, "reasons": rep.reasons, "flags": rep.flags,
                                  "ngram_hits": dict(list(rep.ngram_hits.items())[:5])}
        return t

    with cf.ThreadPoolExecutor(max_workers=cfg.max_workers) as ex:
        for t in ex.map(work, jobs):
            out.append(t)
            if on_result:
                on_result(t)
    return out


def pass_rates(trajs: Iterable[Trajectory]) -> dict[str, dict[str, Any]]:
    """Per-task pass@k summary used for RL soft filtering and difficulty calibration."""
    acc: dict[str, list[float]] = {}
    for t in trajs:
        if t.verified and t.reward is not None:
            acc.setdefault(t.task_id, []).append(t.reward)
    return {k: {"n": len(v), "pass_rate": sum(v) / len(v), "any": max(v) > 0} for k, v in acc.items()}
