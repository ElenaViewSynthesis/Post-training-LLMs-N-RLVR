"""Calibrate the decontam threshold for an index.

Negatives: Python files from repos that are not eval sources (e.g. the seed factories).
Positives: eval problem statements / instructions with a fraction of words replaced.
Prints false-positive rate at each threshold and recall per edit rate.

  python scripts/calibrate_gate.py --index decontam_index --rsigym RSIGym \
      --negatives SWE-smith swe-factory endless-terminals tmax/rl_data
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from rsi_upstream.decontam import DecontamGate, DecontamIndex


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--rsigym", required=True)
    ap.add_argument("--negatives", nargs="+", required=True)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    gate = DecontamGate(DecontamIndex.load(a.index), repo_policy="allow")

    def top(texts: list[str]) -> int:
        return max(gate.check("x", texts=texts).ngram_hits.values(), default=0)

    neg = [top([p.read_text(errors="replace")]) for d in a.negatives for p in Path(d).rglob("*.py")
           if p.stat().st_size < 300_000]
    neg.sort()
    print(f"negatives: {len(neg)} files; max shared {neg[-1]}; p99 {neg[int(.99 * len(neg))]}")
    for t in (1, 4, 8, 16):
        print(f"  FPR at fail-if >= {t}: {sum(x >= t for x in neg) / len(neg):.4f}")
    root = Path(a.rsigym) / "rsi_task" / "data"
    swev = json.loads(next(root.glob("*swe-verified*/audit/test_data.json")).read_text())
    tb = json.loads(next(root.glob("*terminal-bench*/audit/test_data.json")).read_text())
    texts = [r["problem_statement"] for r in swev] + [r["instruction"] for r in tb]

    def perturb(s: str, frac: float) -> str:
        w = s.split()
        for _ in range(max(1, int(len(w) * frac))):
            w[rng.randrange(len(w))] = rng.choice(["the", "foo", "bar", "please"])
        return " ".join(w)

    for frac in (0.04, 0.10, 0.20):
        pos = [top([perturb(t, frac)]) for t in texts]
        print(f"edit {frac:.0%}: " + ", ".join(f"recall@>={t} {sum(x >= t for x in pos) / len(pos):.3f}" for t in (1, 4, 8, 16)))


if __name__ == "__main__":
    main()
