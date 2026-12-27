"""A stand-in agent for `verifiers`: runs the task's solution/solve.sh in the agent's container and never calls a model.
It also writes down what an agent could see and reach. For checks only, never for training."""
from pathlib import Path

from verifiers.v1.configs.harness import HarnessConfig
from verifiers.v1.harness import Harness
from verifiers.v1.runtimes import ProgramResult

NETWORK = r'''
import socket, urllib.request
def ok(f):
    try: f(); return "open"
    except Exception: return "blocked"
print("direct", ok(lambda: socket.create_connection(("1.1.1.1", 443), 6).close()))
print("proxy", ok(lambda: urllib.request.urlopen("https://pypi.org/simple/pip/", timeout=8).read(1)))
'''
LOOK = r'''cd /app
echo "head $(git rev-parse HEAD)"
for d in /tests /solution; do [ ! -e "$d" ] || echo "visible $d"; done
git status --short --ignore-submodules=all | head -20 | sed 's/^/changed /'
echo "changes $(git status --short --ignore-submodules=all | wc -l)"
echo "commits $(git cat-file --batch-all-objects --batch-check | grep -c ' commit ')"
'''


class StandInConfig(HarnessConfig):
    pass


class StandIn(Harness[StandInConfig]):
    async def setup(self, runtime):
        """Runs before the network is cut: shows that a later "blocked" is the cut and not a broken test."""
        before = await runtime.run(["python3", "-I", "-c", NETWORK], {})
        await runtime.write("/tmp/network_before.txt", before.stdout.encode())

    async def launch(self, ctx, trace, runtime, endpoint, secret, mcp_urls, data, tool_interception_url=None):
        before = (await runtime.run(["cat", "/tmp/network_before.txt"], {})).stdout
        during = (await runtime.run(["python3", "-I", "-c", NETWORK], {})).stdout
        look = (await runtime.run(["bash", "-c", LOOK], {})).stdout
        await runtime.write("/tmp/stand_in.sh", (Path(trace.task.data.task_dir) / "solution/solve.sh").read_bytes())
        done = await runtime.run(["bash", "/tmp/stand_in.sh"], {})
        trace.info["stand_in"] = {"network_before": before.split("\n")[:2], "network_during": during.split("\n")[:2], "look": look.splitlines(),
                                  "exit_code": done.exit_code, "tail": (done.stdout + done.stderr)[-500:]}
        return done if done.exit_code else ProgramResult(0, "", "")


__all__ = ["StandIn"]
