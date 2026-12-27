"""Harbor agent for D1: records whether /tests, /solution and, for tasks in /app, more than one git commit are visible during the agent phase.

Harbor's oracle agent uploads /solution itself, so it can't be used for this check.
Run with PYTHONPATH set to the folder that contains rl_filter; output goes to the trial's agent logs dir.
"""
from harbor.agents.base import BaseAgent


class ProbeAgent(BaseAgent):
    @staticmethod
    def name():
        return "rl-filter-probe"

    def version(self):
        return "1.0.0"

    async def setup(self, environment):
        pass

    async def run(self, instruction, environment, context):
        r = await environment.exec(command="for d in /tests /solution; do if [ -e $d ]; then echo PRESENT $d; ls -la $d; else echo ABSENT $d; fi; done; "
                                         "[ ! -d /app/.git ] || echo COMMITS $(git -C /app cat-file --batch-all-objects --batch-check | grep -c ' commit ')")
        (self.logs_dir / "probe.txt").write_text(f"exit={r.return_code}\n{r.stdout or ''}\n{r.stderr or ''}", encoding="utf-8")
