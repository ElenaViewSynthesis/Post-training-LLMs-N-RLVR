"""Harbor task folders as training tasks for `verifiers` and `prime-rl`. One image serves all of them: the setup of a task runs when its container starts."""
import json, time, tomllib
from importlib import resources
from pathlib import Path
from typing import Literal

import verifiers.v1 as vf
from verifiers.v1.tasksets.harbor.taskset import HarborConfig, HarborData, HarborTask, HarborTaskConfig, HarborTaskset, parse_task
from verifiers.v1.utils.artifacts import ARTIFACTS_DIR

from .guard import blame_agent, box_is_alive

SKILLS = tomllib.loads(resources.files("rsi_skills").joinpath("skills.toml").read_text(encoding="utf-8"))


class SkillData(HarborData):
    skill: str = ""
    level: int = 0
    seed: int | None = None
    later_requests: list[str] = []
    """What the user says after the first turn. It stays with the evaluator until then."""


class SkillTaskConfig(HarborTaskConfig):
    agent_seconds: float = 3000
    """Time for one attempt. Going over it is a 0. Keep `timeout.rollout` well above: it is for hung machines, and drops the attempt."""


class SkillTask(HarborTask):
    data: SkillData
    config: SkillTaskConfig

    async def setup(self, runtime, deployment=None):
        """Runs in the agent's container and again in the grader's, before the network is cut."""
        script = "/tmp/.rsi-setup.sh"
        await runtime.write(script, (Path(self.data.task_dir) / "environment/setup.sh").read_bytes())
        done = await runtime.run(["bash", script], {})
        gone = await runtime.run(["rm", script], {})
        if done.exit_code or gone.exit_code:
            raise RuntimeError(f"the setup failed: {(done.stderr or done.stdout)[-500:]}{gone.stderr[-200:]}")
        await super().setup(runtime, deployment)

    @vf.stop(skip_scoring=0.0)
    async def out_of_time(self, trace: vf.Trace) -> bool:
        start = trace.timing.agent.start        # 0.0 until the agent has started
        return bool(start) and time.time() - start > self.config.agent_seconds

    async def finalize(self, trace, runtime, sidecars=None):
        if "broken_by_agent" not in trace.info:
            try:
                return await super().finalize(trace, runtime, sidecars)
            except Exception as error:  # noqa: BLE001 - a hook that failed or hung, or files that are too large
                if isinstance(error, TimeoutError) or not await box_is_alive(runtime):
                    raise
                blame_agent(trace, f"{type(error).__name__}: {error}")
        trace.state.artifacts = {ARTIFACTS_DIR: None}       # nothing arrived; the grader makes a 0 of it

    async def run_verifier(self, runtime, trace):
        reward = await super().run_verifier(runtime, trace)
        try:
            grade = json.loads(await runtime.read("/logs/verifier/grade.json", max_bytes=1 << 20))
        except Exception:  # noqa: BLE001 - only for diagnostics
            return reward
        tests = grade.get("results", {})
        trace.info["grade"] = {k: grade.get(k) for k in ("reason", "programs_ran_as", "left_out")} | {"failed": sorted(t for t, r in tests.items() if r != "passed")}
        if tests:
            trace.record_metric("tests_passed", sum(r == "passed" for r in tests.values()) / len(tests))
        return reward


class SkillsConfig(HarborConfig):
    path: Path = Path("rl-training-environments/harbor")
    """Folder with one Harbor task per subfolder."""
    image: str = ""
    """The common image, by digest. Without it, each task needs `docker_image` in its task.toml."""
    split: Literal["train", "validation", "test", "all"] = "all"
    grader: Literal["state", "program", "service"] | None = None
    noncommercial: bool = False
    """Also load the environments that are based on RSIGym's servers. They are CC BY-NC 4.0."""
    task: SkillTaskConfig = SkillTaskConfig()


class SkillTaskset(HarborTaskset, vf.Taskset[SkillTask, SkillsConfig]):
    def load(self):
        c, chosen = self.config, []
        for folder in sorted(p.parent for p in c.path.glob("*/task.toml")):
            about = json.loads((folder / "instance.json").read_text(encoding="utf-8")) if (folder / "instance.json").exists() else {"skill": folder.name}
            card = SKILLS[about["skill"]]
            if c.split in ("all", card["split"]) and c.grader in (None, card["graders"][0]) and (c.noncommercial or not card.get("noncommercial")) and (c.tasks is None or folder.name in c.tasks):
                chosen.append((folder, about))
        if not chosen:
            raise ValueError(f"no tasks in {c.path} with these settings (the ones for non-commercial use need noncommercial = true)")
        for idx, (folder, about) in enumerate(chosen):
            plain = parse_task(folder, idx, c.model_copy(update={"ignore_dockerfile": bool(c.image)}))
            if plain.upload_environment:
                raise ValueError(f"{folder.name}: environment/ would end up in the agent's container")
            scoring = plain.scoring.model_copy(update={"skip": {"truncated": 0.0, **plain.scoring.skip}})       # out of turns or tokens
            yield SkillTask(SkillData(**{**plain.model_dump(), "id": folder.name, "image": c.image or plain.image, "scoring": scoring, **about}), c.task)


class SkillEnv(vf.SingleAgentEnv):
    """One agent. If the task has later requests, each comes as a real user turn once the agent has answered the one before."""

    async def run(self, task, agents):
        if not task.data.later_requests:
            await agents.agent.run(task)
            return
        async with agents.agent.interaction(task) as talk:
            segment = await talk.turn()                     # the prompt holds the first request
            talk.trace.info["requests_sent"] = 1
            for number, request in enumerate(task.data.later_requests, 2):
                if segment.terminated or "broken_by_agent" in talk.trace.info:
                    break
                talk.trace.info["requests_sent"] = number
                segment = await talk.turn(request)
