"""Shared evolution memory: nodes, leaderboard, lessons. File-locked, no synchronisation barriers."""

from __future__ import annotations

import fcntl
import json
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterator


@dataclass
class Node:
    node_id: str
    worker: str
    parent: str | None
    depth: int
    config: dict[str, Any]
    hypothesis: str
    status: str = "proposed"              # proposed | pruned | evaluated | failed
    screen: dict[str, Any] = field(default_factory=dict)
    utility: float | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    created: float = field(default_factory=time.time)

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex[:10]


@dataclass
class Lesson:
    lesson_id: str
    worker: str
    node_id: str
    hypothesis: str
    delta: float | None          # utility change vs parent (None when pruned before evaluation)
    attribution: str             # which config change the outcome is attributed to
    rule: str                    # actionable rule, ~100 tokens max
    polarity: str                # "+" seeds branches, "-" is a guardrail


class SharedMemory:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = self.root / ".lock"
        self._lock.touch(exist_ok=True)

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with self._lock.open("r") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def _append(self, name: str, row: dict[str, Any]) -> None:
        with self._locked(), (self.root / name).open("a") as f:
            f.write(json.dumps(row) + "\n")

    def _read(self, name: str) -> list[dict[str, Any]]:
        p = self.root / name
        if not p.exists():
            return []
        with self._locked():
            return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]

    def publish_node(self, node: Node) -> None:
        self._append("nodes.jsonl", asdict(node))

    def add_lesson(self, lesson: Lesson) -> None:
        lesson.rule = " ".join(lesson.rule.split()[:80])
        self._append("lessons.jsonl", asdict(lesson))

    def nodes(self, worker: str | None = None) -> list[Node]:
        latest: dict[str, dict[str, Any]] = {}
        for row in self._read("nodes.jsonl"):
            latest[row["node_id"]] = row          # later records of a node supersede earlier ones
        out = [Node(**r) for r in latest.values()]
        return [n for n in out if worker is None or n.worker == worker]

    def leaderboard(self, top_k: int = 10) -> list[dict[str, Any]]:
        ev = [n for n in self.nodes() if n.status == "evaluated" and n.utility is not None]
        ev.sort(key=lambda n: n.utility, reverse=True)
        return [{"node_id": n.node_id, "worker": n.worker, "utility": round(n.utility, 4), "depth": n.depth,
                 "hypothesis": n.hypothesis[:160]} for n in ev[:top_k]]

    def lessons(self, n: int = 20) -> list[dict[str, Any]]:
        return self._read("lessons.jsonl")[-n:]

    def snapshot(self, top_k: int = 8, n_lessons: int = 16) -> dict[str, Any]:
        return {"leaderboard": self.leaderboard(top_k), "lessons": self.lessons(n_lessons)}
