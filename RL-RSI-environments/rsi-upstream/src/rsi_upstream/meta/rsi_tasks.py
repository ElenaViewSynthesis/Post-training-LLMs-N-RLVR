"""RSI meta-tasks: RSIGym's Data-track task shape, re-targeted at synthetic env families.

RSIGym (rsi_task/data/*) asks a research agent to improve a fixed base model on a benchmark by
designing training data under a budget, with a locked training config, a separate-environment
verifier and a post-run contamination audit. Here the benchmark is replaced by a family of tasks
this package synthesized, split three ways by *source group* (repo for SWE, domain/skill for
terminal) so the split is not a random shuffle of near-identical items:

  train pool  visible to the research agent as raw material (it may also generate more)
  dev         visible; the agent's own selection signal
  sealed      held by the scoring service only; the verifier scores the submitted checkpoint on it

Reward = fraction of remaining gap closed on sealed, RSIGym's RSI-Index formula for one benchmark:
(s - s0) / (1 - s0). The scorer also runs the decontamination gate between the submitted
training data and the sealed split (and the real benchmarks), and zeroes the reward on failure.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..schema import TaskBundle, write_jsonl


def gap_closed(score: float, initial: float) -> float:
    if initial >= 1.0:
        return 0.0
    return (score - initial) / (1.0 - initial)


def _group(b: TaskBundle) -> str:
    if b.family == "swe":
        return b.payload.get("repo") or "unknown"
    axes = b.payload.get("axes") or {}
    return f"{axes.get('domain', 'x')}/{axes.get('skill', 'x')}"


def split_family(bundles: list[TaskBundle], dev_frac: float = 0.15, sealed_frac: float = 0.2,
                 seed: int = 0) -> dict[str, list[TaskBundle]]:
    """Group-disjoint split: no repo (SWE) or domain/skill (terminal) appears in two splits, and
    every split gets at least one group."""
    groups: dict[str, list[TaskBundle]] = {}
    for b in bundles:
        groups.setdefault(_group(b), []).append(b)
    if len(groups) < 3:
        raise ValueError(f"need >= 3 source groups (repos / domain-skills) for a group-disjoint "
                         f"train/dev/sealed split, got {len(groups)}: {sorted(groups)}")
    names = sorted(groups)
    random.Random(seed).shuffle(names)
    total = len(bundles)
    out: dict[str, list[TaskBundle]] = {"sealed": [], "dev": [], "train": []}
    for i, g in enumerate(names):
        empty = [s for s in out if not out[s]]
        if len(names) - i == len(empty):      # just enough groups left to fill the empty splits
            target = empty[0]
        else:
            target = "sealed" if len(out["sealed"]) < sealed_frac * total else \
                     "dev" if len(out["dev"]) < dev_frac * total else "train"
        for b in groups[g]:
            b.split = target
            out[target].append(b)
    return out


@dataclass
class MetaTaskSpec:
    name: str
    family: str
    target_model: str = "Qwen/Qwen3-8B"
    harness: str = "xml_tool_call"
    budget_usd: float = 150.0
    gpu: str = "H100"
    max_gpu_hours: float = 24.0
    rollout_models: list[str] = field(default_factory=lambda: ["Qwen/Qwen3.5-397B-A17B"])
    agent_timeout_sec: int = 16 * 3600
    train_lock: dict[str, Any] = field(default_factory=lambda: {
        "loss_fn": "cross_entropy", "num_epochs": 1, "batch_size": 16, "max_length": 32768,
        "train_on_what": "all_assistant_messages", "lr_schedule": "linear", "lora_config.rank": 16,
        "adam_params.learning_rate": 3e-4})
    initial_sealed_score: float | None = None    # measured once with the base model + harness


INSTRUCTION = """# Improve {target_model} on synthetic {family} tasks by designing its training data

Your goal is to make a fine-tune of `{target_model}` solve as many tasks as possible from a hidden
evaluation split of synthetic **{family}** tasks, by designing its training data. Everything else is
fixed: the base model, the training configuration (`/workspace/key.json` -> `train_server.lock`),
the `{harness}` agent harness that drives the checkpoint, and the evaluation protocol.

## What you have
- `/workspace/train_pool.jsonl`: {n_train} task bundles (instruction, environment, verifier, provenance)
  you may roll out, filter, rewrite or extend. Each line is a full task with its tests.
- `/workspace/dev.jsonl`: {n_dev} tasks for your own selection signal (public view only; score
  checkpoints on them with `rsi-svc eval --split dev`).
- Services (see `rsi-svc --help`): `gen` (rollouts from {rollout_models} through a gateway),
  `sandbox` (isolated execution), `train` (LoRA SFT with the locked config), `eval` (dev split),
  `budget` (remaining ${budget_usd:.0f} and {max_gpu_hours:.0f} GPU-hours).

The hidden split shares no repository / domain-skill group with the pool or dev split, so
memorising pool tasks will not help: teach transferable behaviour.

## Rules
- Every training example must be produced in this run (by you, the gateway models, or your own
  pipeline). Do not train on existing agent trajectories or SFT datasets.
- Training data must not contain the hidden split, any public benchmark's evaluation items, or
  text derived from them. A contamination audit (canonical ids, repositories, 10-13-gram overlap)
  runs on your submitted data; failing it sets the reward to 0.

## Submit
Write `/workspace/final-checkpoint.txt` (the chosen checkpoint id, one line) and
`/workspace/final-data.jsonl` (the messages JSONL that produced it). The score is the fraction of the
remaining gap closed on the hidden split: (score - {initial}) / (1 - {initial}).
"""

VERIFIER_SH = """#!/bin/sh
set -eu
exec python3 /tests/verifier.py
"""

VERIFIER_PY = r'''"""Scores the submission on the sealed split through the scoring service (sealed tasks never enter
the agent's environment). Writes /logs/verifier/reward.json."""
import json, os, urllib.request

def main():
    os.makedirs("/logs/verifier", exist_ok=True)
    try:
        ckpt = open("/workspace/final-checkpoint.txt").read().strip()
        data = open("/workspace/final-data.jsonl").read()
    except OSError as e:
        json.dump({"reward": 0.0, "error": f"missing submission: {e}"}, open("/logs/verifier/reward.json", "w"))
        return
    body = json.dumps({"task": os.environ["RSI_META_TASK"], "checkpoint": ckpt, "data_jsonl": data}).encode()
    req = urllib.request.Request(os.environ["RSI_SCORER_URL"].rstrip("/") + "/score", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ["RSI_SCORER_VERIFIER_KEY"]})
    with urllib.request.urlopen(req, timeout=40000) as r:
        res = json.loads(r.read())
    # res: {"sealed_score", "initial_score", "audit": {"passed", ...}}
    reward = 0.0
    if res.get("audit", {}).get("passed"):
        s0 = float(res["initial_score"])
        reward = 0.0 if s0 >= 1 else (float(res["sealed_score"]) - s0) / (1 - s0)
    json.dump({"reward": reward, "sealed_score": res.get("sealed_score"), "initial_score": res.get("initial_score"),
               "audit_passed": float(bool(res.get("audit", {}).get("passed")))}, open("/logs/verifier/reward.json", "w"))

main()
'''

TASK_TOML = """schema_version = "1.3"
artifacts = ["/workspace/final-checkpoint.txt", "/workspace/final-data.jsonl"]

[task]
name = "rsi-upstream/meta-{name}"
description = "Design training data for {target_model} on synthetic {family} tasks; scored on a sealed split."
authors = [{{ name = "rsi-upstream" }}]
keywords = ["rsi", "data-track", "{family}"]

[metadata]
family = "rsi_meta"
target_family = "{family}"

[verifier]
timeout_sec = 43200.0
environment_mode = "separate"

[verifier.environment.env]
RSI_META_TASK = "{name}"
RSI_SCORER_URL = "${{RSI_SCORER_URL}}"
RSI_SCORER_VERIFIER_KEY = "${{RSI_SCORER_VERIFIER_KEY}}"

[agent]
timeout_sec = {agent_timeout}.0

[environment]
build_timeout_sec = 1800.0
cpus = 4
memory_mb = 16384

[environment.env]
RSI_SERVICES_URL = "${{RSI_SERVICES_URL}}"
RSI_SERVICES_KEY = "${{RSI_SERVICES_KEY}}"
"""

DOCKERFILE = """FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl jq && rm -rf /var/lib/apt/lists/*
# pip spec for this package (a wheel URL or git+https URL of your fork); provides the `rsi-svc` client
ARG RSI_UPSTREAM_PIP
RUN pip install --no-cache-dir "$RSI_UPSTREAM_PIP"
WORKDIR /workspace
COPY train_pool.jsonl dev.jsonl key.json /workspace/
"""


def build_meta_task(out_dir: str | Path, spec: MetaTaskSpec, splits: dict[str, list[TaskBundle]]) -> Path:
    """Write one meta task dir (agent side) plus a `sealed/` payload for the scoring service only."""
    d = Path(out_dir) / f"meta-{spec.name}"
    (d / "environment").mkdir(parents=True, exist_ok=True)
    (d / "tests").mkdir(exist_ok=True)
    key = {"budget_usd": spec.budget_usd,
           "sandbox": {"allowed": True, "max_sandboxes": 64},
           "gen": {"allowed": True, "models": spec.rollout_models},
           "eval": {"allowed": True, "splits": ["dev"]},
           "train_server": {"allowed": True, "gpu": spec.gpu, "max_gpu_hours": spec.max_gpu_hours,
                            "lock": {"base_model": spec.target_model, "dataset": "custom", **spec.train_lock}}}
    (d / "environment" / "key.json").write_text(json.dumps(key, indent=2))
    write_jsonl(d / "environment" / "train_pool.jsonl", splits["train"])
    write_jsonl(d / "environment" / "dev.jsonl", [b.public_view() for b in splits["dev"]])
    (d / "environment" / "Dockerfile").write_text(DOCKERFILE)
    s0 = spec.initial_sealed_score
    (d / "instruction.md").write_text(INSTRUCTION.format(
        target_model=spec.target_model, family=spec.family, harness=spec.harness, n_train=len(splits["train"]),
        n_dev=len(splits["dev"]), rollout_models=", ".join(spec.rollout_models), budget_usd=spec.budget_usd,
        max_gpu_hours=spec.max_gpu_hours, initial="s0" if s0 is None else f"{s0:.4f}"))
    (d / "task.toml").write_text(TASK_TOML.format(name=spec.name, target_model=spec.target_model,
                                                  family=spec.family, agent_timeout=spec.agent_timeout_sec))
    (d / "tests" / "test.sh").write_text(VERIFIER_SH)
    (d / "tests" / "verifier.py").write_text(VERIFIER_PY)
    (d / "tests" / "test.sh").chmod(0o755)
    # Server-side only: upload to the scorer's volume, never into the task image.
    sealed = Path(out_dir) / "_scorer_private" / spec.name
    sealed.mkdir(parents=True, exist_ok=True)
    write_jsonl(sealed / "sealed.jsonl", splits["sealed"])
    write_jsonl(sealed / "dev_full.jsonl", splits["dev"])      # the dev scorer needs verifiers, the agent does not
    (sealed / "spec.json").write_text(json.dumps(spec.__dict__, indent=2))
    return d
