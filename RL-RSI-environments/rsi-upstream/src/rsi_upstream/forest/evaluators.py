"""Pool-based evaluator: a node's config selects tasks from a pre-built, decontaminated task pool,
rolls them out with the teacher, filters and exports SFT data, trains a probe, and scores it on a
held-out synthetic dev split. Compute backends are injected (Modal functions in scripts/run_forest.py,
fakes in tests), so the evaluator logic is backend-agnostic.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Callable

from ..export import SFTFilter, build_sft_records
from ..pipeline import pass_rates
from ..schema import TaskBundle, Trajectory

RolloutFn = Callable[[list[TaskBundle], dict[str, Any]], list[Trajectory]]   # (tasks, config) -> trajectories
TrainFn = Callable[[list[dict[str, Any]]], str]                               # sft records -> checkpoint id
EvalFn = Callable[[str | None, list[TaskBundle]], dict[str, Any]]             # (ckpt or None=base, dev) -> {"score"}


def _source_of(b: TaskBundle) -> str:
    s = b.provenance.source
    return "mutation" if s.startswith("mutation") else s


@dataclass
class PoolEvaluator:
    pool: list[TaskBundle]
    dev: list[TaskBundle]
    rollout_fn: RolloutFn
    train_fn: TrainFn
    eval_fn: EvalFn
    screen_tasks: int = 24
    train_tasks: int = 300
    min_screen_yield: float = 0.1
    seed: int = 0
    _base_score: float | None = None

    def select(self, cfg: dict[str, Any], n: int, salt: int) -> list[TaskBundle]:
        rng = random.Random(self.seed * 1000 + salt)
        mix = cfg.get("source_mix", {})
        mw = cfg.get("mutator_weights", {})
        cand = [b for b in self.pool if len(b.verifier.get("fail_to_pass", [1])) <= cfg.get("max_f2p", 10**9)]
        weights = [mix.get(_source_of(b), 1.0) * (mw.get(b.payload.get("mutator"), 1.0) if b.payload.get("mutator") else 1.0)
                   for b in cand]
        if not cand or sum(weights) == 0:
            return []
        picked: dict[str, TaskBundle] = {}
        for _ in range(n * 4):
            b = rng.choices(cand, weights=weights)[0]
            picked.setdefault(b.task_id, b)
            if len(picked) >= n:
                break
        return list(picked.values())

    def screen(self, cfg: dict[str, Any]) -> dict[str, Any]:
        tasks = self.select(cfg, self.screen_tasks, salt=1)
        if not tasks:
            return {"ok": False, "reason": "config selects no tasks"}
        trajs = self.rollout_fn(tasks, cfg)
        pr = pass_rates(trajs)
        solved = sum(1 for t in trajs if t.reward == 1.0)
        yld = sum(v["any"] for v in pr.values()) / max(1, len(tasks))
        learnable = sum(0 < v["pass_rate"] < 1 for v in pr.values()) / max(1, len(tasks))
        infra = sum(t.exit_reason == "error" for t in trajs) / max(1, len(trajs))
        return {"ok": yld >= self.min_screen_yield and solved >= 3 and infra < 0.3, "tasks": len(tasks),
                "yield": round(yld, 3), "learnable_frac": round(learnable, 3), "solved_trajs": solved,
                "infra_error_rate": round(infra, 3)}

    def evaluate(self, cfg: dict[str, Any]) -> dict[str, Any]:
        if self._base_score is None:
            self._base_score = float(self.eval_fn(None, self.dev)["score"])
        tasks = self.select(cfg, self.train_tasks, salt=2)
        trajs = self.rollout_fn(tasks, cfg)
        pr = pass_rates(trajs)
        band = cfg.get("difficulty_band", "any")
        keep_ids = {k for k, v in pr.items() if band == "any" or (band == "learnable" and 0 < v["pass_rate"] < 1)
                    or (band == "hard" and 0 < v["pass_rate"] <= 0.25)}
        by_id = {b.task_id: b for b in tasks}
        recs, stats = build_sft_records([t for t in trajs if t.task_id in keep_ids], by_id,
                                        SFTFilter(max_per_task=int(cfg.get("max_per_task", 2))))
        if not recs:
            return {"utility": self._base_score, "metrics": {"records": 0, "filter": stats},
                    "diagnosis": "no verified trajectories survived filtering"}
        ckpt = self.train_fn(recs)
        res = self.eval_fn(ckpt, self.dev)
        reasons: dict[str, int] = {}
        for t in trajs:
            r = t.verify_detail.get("reason", t.exit_reason)
            reasons[r] = reasons.get(r, 0) + 1
        return {"utility": float(res["score"]),
                "metrics": {"records": len(recs), "filter": stats, "base_dev_score": self._base_score,
                            "dev_score": res["score"], "teacher_outcomes": reasons, "tasks": len(tasks)},
                "diagnosis": res.get("diagnosis") or f"teacher outcomes {reasons}"}
