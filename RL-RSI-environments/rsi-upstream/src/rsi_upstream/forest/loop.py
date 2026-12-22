"""The forest: K asynchronous workers, Diagnose -> Propose -> Validate (screen) -> Evaluate -> Review."""

from __future__ import annotations

import concurrent.futures as cf
import time
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .memory import Lesson, Node, SharedMemory
from .policy import PolicyContext
from .space import ConfigSpace


class Evaluator(Protocol):
    def screen(self, config: dict[str, Any]) -> dict[str, Any]:
        """Cheap gate (small generation batch: yield, validity, decontam rate). Must return {"ok": bool, ...}."""

    def evaluate(self, config: dict[str, Any]) -> dict[str, Any]:
        """Full run on the held-out synthetic dev split. Must return {"utility": float, "metrics": {...},
        optionally "diagnosis": str}."""


@dataclass
class ForestConfig:
    workers: int = 3                 # K=3 was the Godel Forest cost/performance choice
    nodes_per_worker: int = 6
    wall_clock_sec: int = 16 * 3600
    seed: int = 0


class Forest:
    def __init__(self, space: ConfigSpace, evaluator: Evaluator, policy_factory: Callable[[str], Any],
                 memory: SharedMemory, cfg: ForestConfig | None = None) -> None:
        self.space, self.evaluator, self.policy_factory = space, evaluator, policy_factory
        self.memory, self.cfg = memory, cfg or ForestConfig()
        self.t0 = time.time()

    def _worker(self, wid: str) -> None:
        policy = self.policy_factory(wid)
        diagnosis = ""
        for _ in range(self.cfg.nodes_per_worker):
            if time.time() - self.t0 > self.cfg.wall_clock_sec:
                return
            tree = self.memory.nodes(worker=wid)
            ctx = PolicyContext(worker=wid, tree=tree, shared=self.memory.snapshot(), diagnosis=diagnosis)
            prop = policy.propose(ctx)
            by_id = {n.node_id: n for n in self.memory.nodes()}
            parent = by_id.get(prop.parent) if prop.parent else None
            base = parent.config if parent else self.space.default()
            node = Node(node_id=Node.new_id(), worker=wid, parent=parent.node_id if parent else None,
                        depth=(parent.depth + 1) if parent else 0, config=self.space.apply(base, prop.changes),
                        hypothesis=prop.hypothesis)
            try:
                node.screen = self.evaluator.screen(node.config)
                if hasattr(policy, "observe"):
                    policy.observe("screen", {"node_id": node.node_id, **node.screen})
                if not node.screen.get("ok"):
                    node.status = "pruned"
                else:
                    res = self.evaluator.evaluate(node.config)
                    node.utility = float(res["utility"])
                    node.metrics = res.get("metrics", {})
                    diagnosis = res.get("diagnosis", diagnosis)
                    node.status = "evaluated"
                    if hasattr(policy, "observe"):
                        policy.observe("evaluate", {"node_id": node.node_id, "utility": node.utility,
                                                    "metrics": node.metrics, "diagnosis": diagnosis})
            except Exception as e:   # infra failure: record and move on, never crash the forest
                node.status = "failed"
                node.metrics = {"error": repr(e)[:500]}
            self.memory.publish_node(node)
            parent_u = parent.utility if parent else None
            rev = policy.review(ctx, node, parent_u)
            delta = None if node.utility is None or parent_u is None else node.utility - parent_u
            self.memory.add_lesson(Lesson(
                lesson_id=Node.new_id(), worker=wid, node_id=node.node_id, hypothesis=node.hypothesis,
                delta=delta, attribution=rev.attribution, rule=rev.rule,
                polarity="+" if (delta or 0) > 0 and node.status == "evaluated" else "-"))

    def run(self) -> Node | None:
        with cf.ThreadPoolExecutor(max_workers=self.cfg.workers) as ex:
            futs = [ex.submit(self._worker, f"agent{i + 1}") for i in range(self.cfg.workers)]
            for f in futs:
                f.result()
        ev = [n for n in self.memory.nodes() if n.status == "evaluated" and n.utility is not None]
        return max(ev, key=lambda n: n.utility) if ev else None
