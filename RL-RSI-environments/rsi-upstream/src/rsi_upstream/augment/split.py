"""Derive / holdout split, and the holdout index every derived record is gated against."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..decontam import DecontamIndex, EvalItem, build_index
from ..decontam.build_index import canonical_keys, files_in_diff, norm_repo
from ..textnorm import Shingler
from .bench import BenchItem

_MANIFEST_BENCH = {"swe_bench_verified": "swe-bench-verified", "swe_bench_pro": "swe-bench-pro",
                   "swe_bench_multilingual": "swe-bench-multilingual", "terminal_bench_2": "terminal-bench-2"}
# Benchmarks that RSIBench-Data and RSIGym evaluate *in full*: holding out the official set would leave
# nothing to derive from, so a stratified fraction is held out instead.
FULL_SET_EVAL = {"terminal-bench-2"}


def official_eval_ids(rsibench_root: str | Path) -> dict[str, set[str]]:
    """Official eval subsets from RSIBench-Data's selection manifests (RSIGym samples the same seed-23 sets)."""
    out: dict[str, set[str]] = {}
    for man in Path(rsibench_root).glob("benchmarks/*/datasets/*/selection_manifest.json"):
        bench = _MANIFEST_BENCH.get(man.parts[-4])
        if bench is None:
            continue
        ids = {t.get("instance_id") or t.get("task_name") for t in json.loads(man.read_text()).get("tasks", [])}
        out.setdefault(bench, set()).update(i for i in ids if i)
    return out


@dataclass
class SplitPolicy:
    holdout_official: bool = True        # keep the official eval subsets out of every derived record
    full_set_holdout_frac: float = 1 / 3  # for benchmarks evaluated in full (Terminal-Bench 2)
    exclude_encrypted: bool = True
    seed: int = 0


def _rank(seed: int, key: str) -> str:
    return hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()


def make_split(items: list[BenchItem], official: dict[str, set[str]], policy: SplitPolicy) -> dict[str, dict[str, str]]:
    """{item.key: {"split": derive|holdout|excluded, "reason": ...}}. Deterministic in `policy.seed`."""
    out: dict[str, dict[str, str]] = {}
    strata: dict[tuple[str, str], list[BenchItem]] = {}
    for it in items:
        if it.encrypted and policy.exclude_encrypted:
            out[it.key] = {"split": "excluded", "reason": f"encrypted payload {it.encrypted}: not opened, not derived"}
        elif it.benchmark in FULL_SET_EVAL:
            strata.setdefault((it.benchmark, str(it.meta.get("category", "?"))), []).append(it)
        elif policy.holdout_official and it.item_id in official.get(it.benchmark, set()):
            out[it.key] = {"split": "holdout", "reason": "official RSIBench-Data/RSIGym eval subset (seed-23 sample)"}
        else:
            out[it.key] = {"split": "derive", "reason": "not in an official eval subset"}
    # Largest-remainder quotas: round(frac * N) held out per benchmark, spread proportionally over categories.
    quotas: dict[tuple[str, str], int] = {}
    for bench in {b for b, _ in strata}:
        cats = [k for k in strata if k[0] == bench]
        n = sum(len(strata[k]) for k in cats)
        target = round(policy.full_set_holdout_frac * n)
        exact = {k: policy.full_set_holdout_frac * len(strata[k]) for k in cats}
        q = {k: math.floor(v) for k, v in exact.items()}
        for k in sorted(cats, key=lambda k: (-(exact[k] - q[k]), _rank(policy.seed, k[1])))[: target - sum(q.values())]:
            q[k] += 1
        quotas.update(q)
    for (bench, cat), group in strata.items():
        group.sort(key=lambda it: _rank(policy.seed, it.key))
        k = quotas[(bench, cat)]
        for i, it in enumerate(group):
            held = i < k
            out[it.key] = {"split": "holdout" if held else "derive",
                           "reason": (f"stratified {policy.full_set_holdout_frac:.2f} holdout of category '{cat}' "
                                      f"({bench} is evaluated in full)") if held else
                                     f"derive share of category '{cat}' ({bench} is evaluated in full: scores on "
                                     "this benchmark are clean only on its holdout share)"}
    return out


def _added_lines(diff: str | None) -> str:
    return "\n".join(ln[1:] for ln in (diff or "").splitlines() if ln.startswith("+") and not ln.startswith("+++"))


def answer_texts(it: BenchItem) -> list[str]:
    """Text that would reveal a holdout item if it appeared in training data: the task statement, hints,
    and what the solution/test patches *add*. Context lines are repository code any agent can read."""
    c = it.config
    if c:
        return [c.get("problem_statement") or it.instruction, c.get("hints_text") or "", c.get("requirements") or "",
                c.get("interface") or "", _added_lines(c.get("patch")), _added_lines(c.get("test_patch"))]
    d = Path(it.task_dir)
    texts = [it.instruction, (d / "solution" / "solve.sh").read_text(errors="replace") if (d / "solution" / "solve.sh").exists() else ""]
    if (d / "tests").is_dir():
        texts += [p.read_text(errors="replace") for p in sorted((d / "tests").rglob("*"))
                  if p.is_file() and p.suffix in {".py", ".sh", ".txt", ".json"} and p.stat().st_size < 1_000_000]
    return texts


def holdout_index(items: list[BenchItem], split: dict[str, dict[str, str]], shingler: Shingler) -> DecontamIndex:
    evals = []
    for it in items:
        if split[it.key]["split"] != "holdout":
            continue
        c = it.config
        evals.append(EvalItem(benchmark=it.benchmark, item_id=it.item_id,
                              keys=canonical_keys(it.item_id, c.get("repo"), c.get("base_commit"),
                                                  task_name=None if c else it.item_id),
                              repo=norm_repo(c.get("repo")),
                              files=files_in_diff(c.get("patch")) | files_in_diff(c.get("test_patch")),
                              texts=answer_texts(it)))
    return build_index(evals, shingler, sources=["holdout split"])


def split_summary(items: list[BenchItem], split: dict[str, dict[str, str]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for it in items:
        s = split[it.key]["split"]
        out.setdefault(it.benchmark, {"derive": 0, "holdout": 0, "excluded": 0})[s] += 1
    return out


def write_split_manifest(path: str | Path, items: list[BenchItem], split: dict[str, dict[str, str]],
                         policy: SplitPolicy, sources: dict[str, Any]) -> None:
    rows = [{"benchmark": it.benchmark, "item_id": it.item_id, **split[it.key]} for it in items]
    Path(path).write_text(json.dumps({"policy": asdict(policy), "sources": sources,
                                      "summary": split_summary(items, split), "items": rows}, indent=1))
