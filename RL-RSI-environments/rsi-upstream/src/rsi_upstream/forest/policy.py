"""Research policies: propose a child config and review its outcome.

LLMResearchPolicy drives an open model (served on Modal) with JSON-only replies; every request and
reply is appended to a per-worker trace file together with the real observation that followed.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..agent.llm import ChatClient
from .memory import Node
from .space import ConfigSpace

RESEARCH_SYSTEM = """You are a research agent improving a synthetic-data generation pipeline.
Each node in your search tree is a generator config; its utility is measured by training a probe
model on the generated data and scoring it on a held-out synthetic dev split. You choose which
node to extend (deepen a promising branch or backtrack to an earlier node), what to change, and
what you expect to happen. Read the shared leaderboard and lessons from other workers: negative
lessons are guardrails, positive lessons are ideas worth branching on. Reply with JSON only."""

PROPOSE_USER = """Config space (types, ranges, docs):
{space}

Your tree (most recent last):
{tree}

Shared leaderboard: {leaderboard}
Shared lessons: {lessons}
Latest diagnosis of failures: {diagnosis}

Reply with JSON: {{"parent": "<node_id or null for the root>", "changes": {{...only keys in the space...}},
"hypothesis": "<one sentence: what this change should improve and why>"}}"""

REVIEW_USER = """Node {node_id} (parent {parent}) result:
status: {status}
screen: {screen}
utility: {utility} (parent utility: {parent_utility})
metrics: {metrics}

Reply with JSON: {{"decision": "deepen" | "tune" | "backtrack", "attribution": "<which change caused the
outcome>", "rule": "<one actionable rule for other workers, <= 60 words>"}}"""


@dataclass
class Proposal:
    parent: str | None
    changes: dict[str, Any]
    hypothesis: str
    raw: str = ""


@dataclass
class Review:
    decision: str
    attribution: str
    rule: str
    raw: str = ""


@dataclass
class PolicyContext:
    worker: str
    tree: list[Node]
    shared: dict[str, Any]
    diagnosis: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _tree_summary(nodes: list[Node], limit: int = 12) -> str:
    rows = [{"node_id": n.node_id, "parent": n.parent, "depth": n.depth, "status": n.status,
             "utility": None if n.utility is None else round(n.utility, 4), "hypothesis": n.hypothesis[:120]}
            for n in sorted(nodes, key=lambda n: n.created)[-limit:]]
    return json.dumps(rows, indent=0) if rows else "(empty: propose a first change from the default config)"


def _json(text: str) -> dict[str, Any] | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


class HeuristicPolicy:
    """Offline baseline: deepen the best node of the own tree with prob p_deepen, else backtrack."""

    def __init__(self, space: ConfigSpace, seed: int = 0, p_deepen: float = 0.7) -> None:
        self.space, self.rng, self.p = space, random.Random(seed), p_deepen

    def propose(self, ctx: PolicyContext) -> Proposal:
        ev = [n for n in ctx.tree if n.status == "evaluated" and n.utility is not None]
        if not ev:
            parent = None
            base = self.space.default()
        elif self.rng.random() < self.p:
            best = max(ev, key=lambda n: n.utility)
            parent, base = best.node_id, best.config
        else:
            pick = self.rng.choice(ev)
            parent, base = pick.node_id, pick.config
        ch = self.space.mutate(base, self.rng)
        return Proposal(parent, ch, f"perturb {sorted(ch)}")

    def review(self, ctx: PolicyContext, node: Node, parent_utility: float | None) -> Review:
        if node.status != "evaluated":
            return Review("backtrack", f"{sorted(node.config)}", "screen failed; avoid this region")
        up = parent_utility is None or (node.utility or 0) > parent_utility
        return Review("deepen" if up else "backtrack", node.hypothesis,
                      ("keep" if up else "revert") + f" change: {node.hypothesis}")


class LLMResearchPolicy:
    def __init__(self, client: ChatClient, space: ConfigSpace, trace_path: str | Path, *,
                 sampling: dict[str, Any] | None = None, fallback_seed: int = 0) -> None:
        self.client, self.space = client, space
        self.trace_path = Path(trace_path)
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)
        self.sampling = sampling or {"temperature": 0.7, "max_tokens": 1500}
        self.fallback = HeuristicPolicy(space, fallback_seed)
        self.messages: list[dict[str, Any]] = [{"role": "system", "content": RESEARCH_SYSTEM}]

    def _log(self, row: dict[str, Any]) -> None:
        with self.trace_path.open("a") as f:
            f.write(json.dumps(row) + "\n")

    def _ask(self, content: str, stage: str) -> tuple[dict[str, Any] | None, str]:
        self.messages.append({"role": "user", "content": content})
        window = [self.messages[0]] + self.messages[1:][-11:]   # keep the system prompt; odd tail starts with user
        text = self.client.chat(window, **self.sampling).text
        self.messages.append({"role": "assistant", "content": text})
        self._log({"stage": stage, "user": content, "assistant": text})
        return _json(text), text

    def observe(self, stage: str, observation: dict[str, Any]) -> None:
        """Record a real observation (screen / eval result) that follows a decision."""
        self._log({"stage": stage, "observation": observation})

    def propose(self, ctx: PolicyContext) -> Proposal:
        obj, raw = self._ask(PROPOSE_USER.format(space=self.space.describe(), tree=_tree_summary(ctx.tree),
                                                 leaderboard=json.dumps(ctx.shared.get("leaderboard", [])),
                                                 lessons=json.dumps(ctx.shared.get("lessons", [])),
                                                 diagnosis=ctx.diagnosis or "none yet"), "propose")
        ids = {n.node_id for n in ctx.tree} | {r["node_id"] for r in ctx.shared.get("leaderboard", [])}
        if obj and isinstance(obj.get("changes"), dict):
            parent = obj.get("parent") if obj.get("parent") in ids else None
            return Proposal(parent, obj["changes"], str(obj.get("hypothesis", ""))[:400], raw)
        p = self.fallback.propose(ctx)
        p.raw = raw
        p.hypothesis = "[fallback] " + p.hypothesis
        return p

    def review(self, ctx: PolicyContext, node: Node, parent_utility: float | None) -> Review:
        obj, raw = self._ask(REVIEW_USER.format(node_id=node.node_id, parent=node.parent, status=node.status,
                                                screen=json.dumps(node.screen)[:1500], utility=node.utility,
                                                parent_utility=parent_utility,
                                                metrics=json.dumps(node.metrics)[:2500]), "review")
        if obj and obj.get("decision") in {"deepen", "tune", "backtrack"}:
            return Review(obj["decision"], str(obj.get("attribution", ""))[:300], str(obj.get("rule", ""))[:600], raw)
        r = self.fallback.review(ctx, node, parent_utility)
        r.raw = raw
        return r
