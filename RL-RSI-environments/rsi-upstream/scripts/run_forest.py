"""Run a Godel-Forest-style search over SWE (or terminal) data configs on Modal.

Needs: `modal deploy modal_app.py` (policy endpoint + functions), a decontaminated task pool, and a
group-disjoint dev split. `rsi-upstream meta-build --name swe-v0 --out out/meta` writes both; use its
dev_full.jsonl, because the meta-task's own dev.jsonl has no tests to score with.

  python scripts/run_forest.py --family swe --pool out/meta/meta-swe-v0/environment/train_pool.jsonl \
      --dev out/meta/_scorer_private/swe-v0/dev_full.jsonl \
      --policy-url https://<you>--rsi-upstream-policy.modal.run/v1 --probe-model Qwen/Qwen3-8B --out out/forest
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import modal

from rsi_upstream.agent.llm import ChatClient
from rsi_upstream.forest import SPACES, Forest, ForestConfig, LLMResearchPolicy, SharedMemory
from rsi_upstream.forest.evaluators import PoolEvaluator
from rsi_upstream.schema import TaskBundle, Trajectory, read_jsonl


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="swe", choices=sorted(SPACES))
    ap.add_argument("--pool", required=True)
    ap.add_argument("--dev", required=True)
    ap.add_argument("--policy-url", required=True)
    ap.add_argument("--probe-model", default="Qwen/Qwen3-8B")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--nodes", type=int, default=6)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    rollout = modal.Function.from_name("rsi-upstream", "rollout_shard")
    train = modal.Function.from_name("rsi-upstream", "train_probe")
    evaluate = modal.Function.from_name("rsi-upstream", "eval_checkpoint")
    key = os.environ["RSI_LLM_API_KEY"]
    counter = {"n": 0}

    def rollout_fn(tasks, cfg):
        shards = [tasks[i::8] for i in range(8) if tasks[i::8]]
        rows = [t for batch in rollout.map([[b.to_dict() for b in s] for s in shards],
                                           kwargs={"base_url": a.policy_url, "k": int(cfg.get("k", 4)),
                                                   "step_limit": int(cfg.get("step_limit", 100)),
                                                   "temperature": float(cfg.get("rollout_temperature", 1.0))})
                for t in batch]
        return [Trajectory.from_dict(r) for r in rows]

    def train_fn(records):
        counter["n"] += 1
        data = "\n".join(json.dumps(r) for r in records)
        return train.remote(data, a.probe_model, {"batch_size": 16, "num_epochs": 1, "lora_config.rank": 16},
                            f"forest-{counter['n']}")

    def eval_fn(ckpt, dev):
        return evaluate.remote(ckpt, a.probe_model, [b.to_dict() for b in dev])

    ev = PoolEvaluator(pool=[TaskBundle.from_dict(r) for r in read_jsonl(a.pool)],
                       dev=[TaskBundle.from_dict(r) for r in read_jsonl(a.dev)],
                       rollout_fn=rollout_fn, train_fn=train_fn, eval_fn=eval_fn)
    space = SPACES[a.family]
    forest = Forest(space, ev, lambda wid: LLMResearchPolicy(ChatClient(a.policy_url, "policy", api_key=key), space,
                                                             out / "traces" / f"{wid}.jsonl"),
                    SharedMemory(out / "memory"), ForestConfig(workers=a.workers, nodes_per_worker=a.nodes))
    best = forest.run()
    print(json.dumps({"best": None if best is None else {"node": best.node_id, "utility": best.utility,
                                                          "config": best.config}}, indent=1))


if __name__ == "__main__":
    main()
