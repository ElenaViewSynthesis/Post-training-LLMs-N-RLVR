"""Godel-Forest-style search over data-generation configs.

K workers, each with a private persistent tree (depth: refine a branch, or backtrack to an
earlier node) and an asynchronous read-evolve-publish protocol over shared memory (a global
leaderboard plus short lessons: hypothesis, utility change, attribution, rule). Negative lessons
are guardrails; positive ones seed branches. Same structure as evolvent-ai/Godel-Forest, with
one deliberate change: utility is measured on a held-out *synthetic* dev split, never on the
benchmark, so search cannot select on eval items (the Godel Forest paper notes its search and
official evaluation share task identities).

Every policy call and the real screen/eval observations that answer it are logged per worker;
`rsi_upstream.meta.traces` turns those logs into research-agent trajectories.
"""

from .loop import Evaluator, Forest, ForestConfig
from .memory import Lesson, Node, SharedMemory
from .policy import HeuristicPolicy, LLMResearchPolicy, Proposal, Review
from .space import SPACES, ConfigSpace

__all__ = ["Evaluator", "Forest", "ForestConfig", "Lesson", "Node", "SharedMemory", "HeuristicPolicy",
           "LLMResearchPolicy", "Proposal", "Review", "SPACES", "ConfigSpace"]
