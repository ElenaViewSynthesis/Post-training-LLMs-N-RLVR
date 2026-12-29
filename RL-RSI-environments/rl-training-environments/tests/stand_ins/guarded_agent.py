"""The small agent behind the guard that rsi_skills puts around the real harness."""
from rsi_skills.guard import AgentGuard
from small_agent import SmallAgent as _SmallAgent


class GuardedAgent(AgentGuard, _SmallAgent):
    pass


__all__ = ["GuardedAgent"]
