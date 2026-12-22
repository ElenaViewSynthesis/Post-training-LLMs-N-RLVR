"""Research-agent trajectories from forest logs.

Each worker's trace file holds its propose/review exchanges with the research model and the real
screen/evaluate observations returned by the evaluator. One worker run becomes one multi-turn
trajectory:

  system    research-agent role
  user      context (space, tree, leaderboard, lessons, diagnosis)
  assistant proposal JSON
  user      observation: real screen + evaluation results
  assistant review JSON
  ...

Label: the worker's best node, re-scored on the *sealed* split (not the dev split it searched on),
as gap closed over the default config. Keep traces with label >= min_gain; everything else can
serve as negatives for preference/RL data.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from ..forest.memory import SharedMemory
from ..forest.policy import RESEARCH_SYSTEM


def _worker_messages(trace_file: Path) -> list[dict[str, Any]]:
    msgs: list[dict[str, Any]] = [{"role": "system", "content": RESEARCH_SYSTEM}]
    pending_obs: list[dict[str, Any]] = []
    for line in trace_file.read_text().splitlines():
        row = json.loads(line)
        if "observation" in row:
            pending_obs.append({row["stage"]: row["observation"]})
            continue
        user = row["user"]
        if pending_obs:
            user = "Observations:\n" + json.dumps(pending_obs, indent=1)[:6000] + "\n\n" + user
            pending_obs = []
        msgs += [{"role": "user", "content": user}, {"role": "assistant", "content": row["assistant"]}]
    return msgs


def build_research_traces(forest_dir: str | Path, sealed_score: Callable[[dict[str, Any]], float],
                          *, baseline_config: dict[str, Any], min_gain: float = 0.0) -> tuple[list[dict], list[dict]]:
    """Returns (positives, negatives) as messages records with meta labels.

    `sealed_score(config) -> score in [0, 1]` must evaluate on the sealed synthetic split.
    """
    root = Path(forest_dir)
    mem = SharedMemory(root / "memory")
    base = sealed_score(baseline_config)
    pos, neg = [], []
    for tf in sorted((root / "traces").glob("*.jsonl")):
        worker = tf.stem
        nodes = [n for n in mem.nodes(worker=worker) if n.status == "evaluated" and n.utility is not None]
        if not nodes:
            continue
        best = max(nodes, key=lambda n: n.utility)
        s = sealed_score(best.config)
        label = (s - base) / (1 - base) if base < 1 else 0.0
        rec = {"messages": _worker_messages(tf),
               "meta": {"family": "rsi_meta", "worker": worker, "best_node": best.node_id,
                        "dev_utility": best.utility, "sealed_score": s, "baseline_sealed": base,
                        "gap_closed": label, "n_nodes": len(nodes)}}
        (pos if label >= min_gain and label > 0 else neg).append(rec)
    return pos, neg
