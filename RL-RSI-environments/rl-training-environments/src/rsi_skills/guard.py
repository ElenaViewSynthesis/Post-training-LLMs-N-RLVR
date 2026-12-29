"""Decides who broke an attempt. If it was the agent, the attempt counts as a 0. If it was the machine, there is no reward.

`verifiers` turns every broken attempt into an error, and `prime-rl` leaves errors out of training. The agent is root next to its
own harness, so without this it could get rid of a 0 by killing the harness, breaking the shell or writing files without end."""
import asyncio, uuid

from verifiers.v1.harness import COMPACTION_FAILED_EXIT_CODE, COMPACTION_FORMAT_VIOLATION_EXIT_CODE, MODEL_TRANSPORT_ERROR_EXIT_CODE
from verifiers.v1.harnesses.bash import BashHarness
from verifiers.v1.runtimes.base import ProgramResult

NOT_THE_AGENT = (0, MODEL_TRANSPORT_ERROR_EXIT_CODE, COMPACTION_FAILED_EXIT_CODE, COMPACTION_FORMAT_VIOLATION_EXIT_CODE)
NEEDED = (["sh", "-c", "true"], ["bash", "-c", "true"], ["python3", "-c", ""], ["tar", "--version"])      # what every harness and collect hook relies on


async def box_is_alive(runtime):
    """Whether the container still answers. `Runtime.alive` runs `true` in it, which the agent can delete. This asks for a program
    that can't exist: a container that runs says so (126 or 127), whatever happened to its files. A lost one says something else."""
    try:
        return (await asyncio.wait_for(runtime.run([f"/{uuid.uuid4().hex}"], {}), 60)).exit_code in (126, 127)
    except Exception:  # noqa: BLE001
        return False


async def tools_are_broken(runtime):
    for command in NEEDED:
        try:
            if (await asyncio.wait_for(runtime.run(command, {}), 60)).exit_code:
                return " ".join(command[:1])
        except Exception:  # noqa: BLE001
            return " ".join(command[:1])
    return None


def blame_agent(trace, what):
    trace.info.setdefault("broken_by_agent", what[-300:])


class AgentGuard:
    """Goes in front of a harness class: `class Mine(AgentGuard, SomeHarness)`."""

    async def launch(self, ctx, trace, runtime, *args, **kw):
        result = await super().launch(ctx, trace, runtime, *args, **kw)
        model_failed = bool(trace.calls and trace.calls[-1].error)
        if result.exit_code in NOT_THE_AGENT or trace.stop_condition is not None or model_failed or not await box_is_alive(runtime):
            return result
        broken = await tools_are_broken(runtime)
        if result.exit_code < 128 and not broken:
            return result                       # the harness failed by itself, as far as anyone can tell: an error, no reward
        blame_agent(trace, f"{broken} doesn't work any more" if broken else f"its harness was killed (exit code {result.exit_code})")
        trace.stop("broken_by_agent")
        return ProgramResult(0, "", "")


class SkillHarness(AgentGuard, BashHarness):
    """The `bash` harness of `verifiers`, behind the guard."""
