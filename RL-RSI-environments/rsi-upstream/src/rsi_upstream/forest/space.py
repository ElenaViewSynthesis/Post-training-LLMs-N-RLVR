"""Typed config spaces for data-generation programs. Proposals are clipped to the space, so an
LLM research policy cannot produce an invalid or out-of-range generator config."""

from __future__ import annotations

import copy
import json
import random
from dataclasses import dataclass
from typing import Any

from ..synth.swe_mutate import MUTATORS
from ..synth.terminal_gen import AXES


@dataclass
class ConfigSpace:
    name: str
    params: dict[str, dict[str, Any]]     # name -> {"type": float|int|choice|weights, ...}

    def default(self) -> dict[str, Any]:
        return {k: copy.deepcopy(p["default"]) for k, p in self.params.items()}

    def clip(self, cfg: dict[str, Any]) -> dict[str, Any]:
        out = self.default()
        for k, v in cfg.items():
            p = self.params.get(k)
            if p is None:
                continue
            t = p["type"]
            try:
                if t == "float":
                    out[k] = min(p["max"], max(p["min"], float(v)))
                elif t == "int":
                    out[k] = int(min(p["max"], max(p["min"], int(v))))
                elif t == "choice":
                    out[k] = v if v in p["choices"] else out[k]
                elif t == "weights":
                    w = {kk: max(0.0, float(vv)) for kk, vv in dict(v).items() if kk in p["keys"]}
                    base = dict(out[k])
                    base.update(w)
                    out[k] = base if sum(base.values()) > 0 else out[k]
            except (TypeError, ValueError):
                pass
        return out

    def apply(self, parent: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
        merged = copy.deepcopy(parent)
        for k, v in changes.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
        return self.clip(merged)

    def mutate(self, cfg: dict[str, Any], rng: random.Random, n: int = 2) -> dict[str, Any]:
        """Heuristic proposal: perturb n parameters."""
        changes: dict[str, Any] = {}
        for k in rng.sample(list(self.params), min(n, len(self.params))):
            p = self.params[k]
            if p["type"] == "float":
                changes[k] = cfg[k] + rng.uniform(-1, 1) * (p["max"] - p["min"]) * 0.25
            elif p["type"] == "int":
                changes[k] = cfg[k] + rng.choice([-1, 1]) * max(1, (p["max"] - p["min"]) // 4)
            elif p["type"] == "choice":
                changes[k] = rng.choice(p["choices"])
            elif p["type"] == "weights":
                key = rng.choice(p["keys"])
                changes[k] = {key: cfg[k].get(key, 1.0) * rng.choice([0.0, 0.5, 2.0])}
        return changes

    def describe(self) -> str:
        return json.dumps({k: {kk: vv for kk, vv in p.items() if kk != "default"} | {"default": p["default"]}
                           for k, p in self.params.items()}, indent=1)


SWE_SPACE = ConfigSpace("swe", {
    "source_mix": {"type": "weights", "keys": ["mutation", "swe-smith", "swe-gym", "swe-factory"],
                   "default": {"mutation": 1.0, "swe-smith": 1.0, "swe-gym": 0.5, "swe-factory": 0.5},
                   "doc": "sampling weight of each upstream seed source"},
    "mutator_weights": {"type": "weights", "keys": sorted(MUTATORS), "default": {k: 1.0 for k in sorted(MUTATORS)},
                        "doc": "relative frequency of each AST mutation operator"},
    "max_f2p": {"type": "int", "min": 1, "max": 50, "default": 30, "doc": "reject bugs breaking more tests"},
    "rollout_temperature": {"type": "float", "min": 0.3, "max": 1.2, "default": 1.0},
    "k": {"type": "int", "min": 1, "max": 16, "default": 4, "doc": "rollouts per task"},
    "step_limit": {"type": "int", "min": 20, "max": 200, "default": 100},
    "difficulty_band": {"type": "choice", "choices": ["any", "learnable", "hard"], "default": "learnable",
                        "doc": "keep tasks by pass@k: learnable = 0 < pass < 1"},
    "max_per_task": {"type": "int", "min": 1, "max": 8, "default": 2},
})

TERMINAL_SPACE = ConfigSpace("terminal", {
    "domain_weights": {"type": "weights", "keys": sorted(AXES["domain"]), "default": {k: 1.0 for k in sorted(AXES["domain"])}},
    "complexity_weights": {"type": "weights", "keys": sorted(AXES["complexity"]),
                           "default": {k: 1.0 for k in sorted(AXES["complexity"])}},
    "verifier_weights": {"type": "weights", "keys": sorted(AXES["verifier_kind"]),
                         "default": {k: 1.0 for k in sorted(AXES["verifier_kind"])}},
    "gen_temperature": {"type": "float", "min": 0.3, "max": 1.2, "default": 0.9},
    "repair_rounds": {"type": "int", "min": 0, "max": 4, "default": 2},
    "rollout_temperature": {"type": "float", "min": 0.3, "max": 1.2, "default": 1.0},
    "k": {"type": "int", "min": 1, "max": 16, "default": 4},
    "difficulty_band": {"type": "choice", "choices": ["any", "learnable", "hard"], "default": "learnable"},
})

SPACES = {"swe": SWE_SPACE, "terminal": TERMINAL_SPACE}
