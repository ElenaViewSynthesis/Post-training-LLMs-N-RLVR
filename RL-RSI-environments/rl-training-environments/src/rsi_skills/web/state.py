"""What the tool server and the evaluator share. The agent can't reach it."""
import verifiers.v1 as vf


class SkillState(vf.State):
    actions: list[str] = []
    """What the agent did in the browser, if it has the browser as a tool."""
    broken: str = ""
    """Why the browser doesn't work any more, if that isn't the agent's fault. Such an attempt gets no reward."""
