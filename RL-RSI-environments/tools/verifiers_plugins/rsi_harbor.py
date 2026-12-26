"""A `verifiers` taskset that loads Harbor tasks from a local folder instead of the Harbor Hub.

vf-run rsi_harbor --env.taskset.path <folder with one task per subfolder> ...      (this file's folder must be on PYTHONPATH)
"""
from pathlib import Path

from verifiers.v1.taskset import Taskset
from verifiers.v1.tasksets.harbor.taskset import HarborConfig, HarborTask, HarborTaskset, parse_task


class LocalHarborConfig(HarborConfig):
    path: Path = Path("tasks")


class LocalHarborTaskset(HarborTaskset, Taskset[HarborTask, LocalHarborConfig]):
    def load(self):
        folders = [t.parent.resolve() for t in sorted(self.config.path.glob("*/task.toml")) if self.config.tasks is None or t.parent.name in self.config.tasks]
        if not folders:
            raise ValueError(f"no tasks in {self.config.path}")
        for idx, folder in enumerate(folders):
            yield HarborTask(parse_task(folder, idx, self.config), self.config.task)


__all__ = ["LocalHarborTaskset"]
