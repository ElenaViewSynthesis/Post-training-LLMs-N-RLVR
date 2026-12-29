"""Harbor task folders as training tasks for `verifiers` and `prime-rl`. One image serves all of them: the setup of a task runs when its container starts."""
import hashlib, io, json, tarfile, time, tomllib
from importlib import resources
from pathlib import Path
from typing import Literal

import verifiers.v1 as vf
from verifiers.v1.tasksets.harbor.taskset import HarborConfig, HarborData, HarborTask, HarborTaskConfig, HarborTaskset, parse_task
from verifiers.v1.utils.artifacts import ARTIFACTS_DIR

from .guard import blame_agent, box_is_alive
from .web.state import SkillState

SKILLS = tomllib.loads(resources.files("rsi_skills").joinpath("skills.toml").read_text(encoding="utf-8"))


class SkillData(HarborData):
    skill: str = ""
    level: int = 0
    seed: int | None = None
    later_requests: list[str] = []
    """What the user says after the first turn. It stays with the evaluator until then."""
    site_sha256: str = ""
    """For browser tasks: which version of the site the grader has."""


class SkillTaskConfig(HarborTaskConfig):
    agent_seconds: float = 3000
    """Time for one attempt. Going over it is a 0. Keep `timeout.rollout` well above: it is for hung machines, and drops the attempt."""
    browser_only: bool = False
    """For browser tasks: the agent gets the browser as a tool, and its container knows nothing about the site. Use it with a harness that has no shell, such as `null`."""


def packed(name, data):
    """A tar archive with one file."""
    buffer, about = io.BytesIO(), tarfile.TarInfo(name)
    about.size = len(data)
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        tar.addfile(about, io.BytesIO(data))
    return buffer.getvalue()


class SkillTask(HarborTask, vf.Task[SkillData, SkillState, SkillTaskConfig]):
    data: SkillData
    config: SkillTaskConfig
    grades = False

    @classmethod
    def toolsets(cls, config):
        if not config.browser_only:
            return super().toolsets(config)
        from .web.tool import Browser, BrowserConfig
        return [*super().toolsets(config), Browser(BrowserConfig())]

    def grading_task(self, runtime, *, scoring):
        task = super().grading_task(runtime, scoring=scoring)
        task.grades = True
        return task

    async def setup(self, runtime, deployment=None):
        """Runs in the agent's container and again in the grader's, before the network is cut."""
        if self.config.browser_only and not self.grades:
            return                              # the site is in the browser's server; nothing here could tell about it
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

    @vf.stop
    async def browser_is_gone(self, trace: vf.Trace) -> bool:
        return bool(trace.state.broken)         # `finalize` makes an error of it, so the attempt is dropped

    async def finalize(self, trace, runtime, sidecars=None):
        if self.config.browser_only:
            trace.info["browser_actions"] = list(trace.state.actions)
            if trace.state.broken:
                raise RuntimeError(f"the browser broke: {trace.state.broken}")
            done = "".join(json.dumps({"action": a}) + "\n" for a in trace.state.actions).encode()
            trace.state.artifacts = {ARTIFACTS_DIR: packed(f"{ARTIFACTS_DIR[1:]}/state.tar", packed("./var/lib/browse/actions.jsonl", done))}
            return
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
            if c.task.browser_only:
                about = {**about, **self.in_the_browser_only(folder)}
            plain = parse_task(folder, idx, c.model_copy(update={"ignore_dockerfile": bool(c.image)}))
            if plain.upload_environment:
                raise ValueError(f"{folder.name}: environment/ would end up in the agent's container")
            scoring = plain.scoring.model_copy(update={"skip": {"truncated": 0.0, **plain.scoring.skip}})       # out of turns or tokens
            yield SkillTask(SkillData(**{**plain.model_dump(), "id": folder.name, "image": c.image or plain.image, "scoring": scoring, **about}), c.task)


    @staticmethod
    def in_the_browser_only(folder):
        """What changes for the agent when it gets the browser as a tool."""
        from .families.web import HOW as in_a_shell
        from .web.tool import HOW, fingerprint
        said = (folder / "instruction.md").read_text(encoding="utf-8")
        if in_a_shell not in said:
            raise ValueError(f"{folder.name}: browser_only is for browser tasks of this version")
        return {"prompt": said.replace(in_a_shell, HOW).strip(), "site_sha256": fingerprint((folder / "environment/setup.sh").read_text(encoding="utf-8"))}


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
