"""The environments as `verifiers` takes them without rsi_skills: only the image and the setup are added. Shows what rsi_skills has to fix."""
from pathlib import Path

from verifiers.v1.taskset import Taskset
from verifiers.v1.tasksets.harbor.taskset import HarborConfig, HarborTask, HarborTaskset, parse_task


class PlainConfig(HarborConfig):
    path: Path = Path(".")
    image: str = ""
    ignore_dockerfile: bool = True


class PlainTask(HarborTask):
    async def setup(self, runtime, deployment=None):
        await runtime.write("/tmp/setup.sh", (Path(self.data.task_dir) / "environment/setup.sh").read_bytes())
        done = await runtime.run(["bash", "-c", "bash /tmp/setup.sh && rm /tmp/setup.sh"], {})
        assert done.exit_code == 0, done.stderr


class PlainTasks(HarborTaskset, Taskset[PlainTask, PlainConfig]):
    def load(self):
        for i, folder in enumerate(sorted(p.parent for p in self.config.path.glob("*/task.toml"))):
            yield PlainTask(parse_task(folder, i, self.config).model_copy(update={"image": self.config.image}), self.config.task)


__all__ = ["PlainTasks"]
