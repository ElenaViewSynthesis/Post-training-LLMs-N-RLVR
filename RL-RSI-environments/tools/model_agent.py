"""Harbor agent that lets a model work on a task through any OpenAI-compatible API. tools/run_model.py starts it.

The model is called from the machine that runs Harbor. The container only receives shell commands, so it needs no network
and never holds the API key. Everything is saved while the attempt runs, so a crash loses nothing:

  agent/transcript.jsonl  every message, with the model's reasoning if the API returns it
  agent/usage.json        tokens, cost and why the attempt ended, up to date after every request
"""
import asyncio, json, os, shlex, time, tomllib
from pathlib import Path

from harbor.agents.base import BaseAgent
from rl_filter.harden import HIDE_HISTORY
from metered import MeteredClient, Stop
from rsi_upstream.agent import AgentLoop, LoopConfig, get_format
from rsi_upstream.sandbox.base import ExecResult
from rsi_upstream.schema import Provenance, TaskBundle

WORKDIR = "/app"                                # of the SWE-bench Pro tasks; others name theirs in task.toml
KEEP = 20000                                    # bytes kept from each end of a long output; the loop shortens it further


def describe(folder):
    """(family, source, folder to work in) of a task. Only one that calls itself a terminal task is taken for one: all others get
    their git history cleaned, because the upstream fix could be in it."""
    task = tomllib.loads((Path(folder) / "task.toml").read_text(encoding="utf-8"))
    about = task.get("metadata", {})
    if about.get("family") != "terminal":
        return "swe", "swe-bench-pro", WORKDIR
    return "terminal", about.get("source", "unknown"), task["environment"]["workdir"]


class HarborSandbox:
    """What the agent loop expects of a sandbox, on top of a Harbor environment. The loop runs in a thread of its own."""

    def __init__(self, environment, loop, workdir):
        self.environment, self.loop, self.workdir, self.running = environment, loop, workdir, None

    def exec(self, cmd, timeout=180, workdir=None):
        inner = f"cd {shlex.quote(workdir or self.workdir)} 2>/dev/null\n{cmd}"
        # Through a file: a background process that keeps the output open can't block the command, and huge output stays inside.
        script = (f"o=/tmp/.rsi_out; timeout -k 5 {timeout} bash -c {shlex.quote(inner)} >$o 2>&1 </dev/null; rc=$?; "
                  f"if [ $(wc -c <$o) -gt {2 * KEEP} ]; then head -c {KEEP} $o; printf '\\n[...]\\n'; tail -c {KEEP} $o; else cat $o; fi; exit $rc")
        self.running = asyncio.run_coroutine_threadsafe(self.environment.exec(command=script, timeout_sec=timeout + 60), self.loop)
        r = self.running.result(timeout + 120)
        return ExecResult(r.return_code, r.stdout or "", r.return_code in (124, 137))

    def close(self):
        if self.running:
            self.running.cancel()


class ModelAgent(BaseAgent):
    def __init__(self, logs_dir, model_name=None, *, settings, **kw):
        super().__init__(logs_dir, model_name, **kw)
        self.settings = json.loads(Path(settings).read_text(encoding="utf-8"))

    @staticmethod
    def name():
        return "rsi-model"

    def version(self):
        return "1.0.0"

    async def setup(self, environment):
        self.family, self.source, self.workdir = describe(environment.environment_dir.parent)
        if self.family == "terminal":               # there is no upstream fix, and a git history can be the task itself
            if (await environment.exec(command=f"test -d {shlex.quote(self.workdir)}", timeout_sec=60)).return_code:
                raise RuntimeError(f"the task's folder {self.workdir} is missing")
            return
        # Tasks made with rl_filter's `pack` do this themselves. Again here for older copies, and because it fails if the fix is still there.
        r = await environment.exec(command=HIDE_HISTORY, timeout_sec=300)
        if r.return_code:
            raise RuntimeError(f"could not hide the upstream fix: {(r.stdout or '')[-500:]} {(r.stderr or '')[-500:]}")

    async def run(self, instruction, environment, context):
        s = self.settings
        client = MeteredClient(self.logs_dir, base_url=s["base_url"], model=s["model"], api_key=os.environ.get(s["key_env"]) or "none", price_in=s["price_in"],
                               price_out=s["price_out"], max_usd=s["attempt_usd"], deadline=time.time() + s["minutes"] * 60)
        loop = AgentLoop(client, get_format(s["format"]), LoopConfig(step_limit=s["steps"], wall_clock_sec=s["minutes"] * 60, sampling={
            "temperature": s["temperature"], "top_p": s["top_p"], "max_tokens": s["max_tokens"]}))
        bundle = TaskBundle(task_id=self.logs_dir.parent.name, family=self.family, instruction=instruction, environment={"workdir": self.workdir}, verifier={},
                            provenance=Provenance(source=self.source))
        sandbox = HarborSandbox(environment, asyncio.get_running_loop(), self.workdir)
        why = "error"
        try:
            t = await asyncio.to_thread(loop.run, bundle, sandbox)
            client.log(t.messages)
            why = t.exit_reason
        except Stop as e:
            why = str(e)
        except asyncio.CancelledError:              # Harbor's own time limit: the thread must not go on spending
            why = "cancelled"
            client.stopped.set()
            sandbox.close()
            raise
        finally:
            client.save(exit_reason=why)
            context.n_input_tokens, context.n_output_tokens, context.cost_usd = client.use["input_tokens"], client.use["output_tokens"], client.use["usd"]
