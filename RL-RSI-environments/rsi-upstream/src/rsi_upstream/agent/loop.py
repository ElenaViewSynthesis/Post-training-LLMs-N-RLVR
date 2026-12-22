"""Agent loop: model proposes a command, the sandbox executes it, the real output goes back."""

from __future__ import annotations

import shlex
import time
from dataclasses import dataclass, field
from typing import Any

from ..sandbox import Sandbox
from ..schema import TaskBundle, Trajectory
from .formats import ActionFormat
from .llm import ChatClient

CWD_FILE = "/tmp/.rsi_cwd"


@dataclass
class LoopConfig:
    step_limit: int = 100
    max_format_errors: int = 3          # consecutive
    command_timeout: int = 180
    max_obs_chars: int = 10_000         # head+tail truncation, as mini-swe-agent does
    wall_clock_sec: int = 3600
    sampling: dict[str, Any] = field(default_factory=lambda: {"temperature": 1.0, "top_p": 0.95, "max_tokens": 4096})


def truncate(out: str, limit: int) -> str:
    if len(out) <= limit:
        return out
    half = limit // 2
    return (out[:half] + f"\n<output_truncated>{len(out) - limit} characters elided</output_truncated>\n"
            + out[-half:])


class AgentLoop:
    def __init__(self, client: ChatClient, fmt: ActionFormat, cfg: LoopConfig | None = None) -> None:
        self.client, self.fmt, self.cfg = client, fmt, cfg or LoopConfig()

    def _run(self, sb: Sandbox, cmd: str, workdir: str) -> tuple[int, str]:
        # Each command gets a fresh shell; the working directory persists through CWD_FILE.
        script = (f"cd \"$(cat {CWD_FILE} 2>/dev/null || echo {shlex.quote(workdir)})\" 2>/dev/null || "
                  f"cd {shlex.quote(workdir)}\n{cmd}\n__rc=$?\npwd > {CWD_FILE}\nexit $__rc")
        res = sb.exec(script, timeout=self.cfg.command_timeout, workdir=workdir)
        out = res.output
        if res.timed_out:
            out += f"\n<timeout>command exceeded {self.cfg.command_timeout}s and was killed</timeout>"
        return res.returncode, truncate(out, self.cfg.max_obs_chars)

    def run(self, bundle: TaskBundle, sb: Sandbox) -> Trajectory:
        wd = bundle.environment.get("workdir", "/testbed")
        sb.exec(f"rm -f {CWD_FILE}")
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.fmt.system_prompt()},
            {"role": "user", "content": self.fmt.instance_prompt(bundle.instruction, wd, bundle.family)},
        ]
        t0, steps, fmt_errors, exit_reason = time.time(), 0, 0, "step_limit"
        usage: list[dict[str, Any]] = []
        while steps < self.cfg.step_limit:
            if time.time() - t0 > self.cfg.wall_clock_sec:
                exit_reason = "wall_clock"
                break
            res = self.client.chat(messages, **self.cfg.sampling)
            usage.append(res.usage)
            messages.append({"role": "assistant", "content": res.text})
            steps += 1
            act = self.fmt.parse(res.text)
            if act.error:
                fmt_errors += 1
                if fmt_errors >= self.cfg.max_format_errors:
                    exit_reason = "format_errors"
                    break
                messages.append({"role": "user", "content": self.fmt.format_error(act.error)})
                continue
            fmt_errors = 0
            if act.submit:
                exit_reason = "submitted"
                break
            outputs = []
            for cmd in act.commands:
                rc, out = self._run(sb, cmd, wd)
                outputs.append((cmd, rc, out))
            messages.append({"role": "user", "content": self.fmt.observation(outputs)})
        patch = None
        if bundle.family == "swe":
            patch = sb.exec("git add -A -- . ':(exclude)*.pyc' ':(exclude)**/__pycache__/**' >/dev/null 2>&1; "
                            "git diff --cached; git reset -q >/dev/null 2>&1", workdir=wd, timeout=300).output
        return Trajectory(task_id=bundle.task_id, family=bundle.family, action_format=self.fmt.name,
                          messages=messages, model=self.client.model, sampling=dict(self.cfg.sampling),
                          steps=steps, exit_reason=exit_reason, final_patch=patch,
                          meta={"wall_sec": round(time.time() - t0, 1), "usage": usage})
