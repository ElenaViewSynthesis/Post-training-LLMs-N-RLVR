"""Decontamination against the eval sets of RSIGym and RSIBench-Data.

Three independent checks, all of which must pass:

1. Canonical keys: instance ids, PR numbers (owner/repo#N), repo@commit, Terminal-Bench task
   names. This is the Godel Forest criterion; on its own it misses repackaged items.
2. Repository policy: `exclude` drops anything from a repo that hosts eval items (SWE-smith ships
   profiles for pallets/flask and sympy/sympy, which are SWE-bench Verified repos), `file_guard`
   only drops records touching a file an eval gold/test patch touches, `allow` skips the check.
3. N-gram overlap, RSIGym-compatible (cl100k 13-grams; words/10 offline). N-grams shared by
   several eval items (harness scaffolding, license headers) are treated as generic and ignored.
"""

from .build_index import DecontamIndex, EvalItem, build_index, collect_eval_items
from .gate import DecontamGate, GateReport

__all__ = ["DecontamIndex", "EvalItem", "build_index", "collect_eval_items", "DecontamGate", "GateReport"]
