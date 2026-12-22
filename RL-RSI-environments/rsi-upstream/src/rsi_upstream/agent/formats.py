"""Action formats. Training data must match what the evaluated harness shows the model.

xml_tool_call  RSIBench-Data's mini-swe-agent serialization:
               <tool_call><function=bash><parameter=command>...</parameter></function></tool_call>
               observations folded into <tool_response>...</tool_response>
markdown_bash  classic mini-swe-agent: exactly one ```bash block per turn
terminus2_json Harbor Terminus-2: {"analysis","plan","commands":[{"keystrokes","duration"}],"task_complete"}

Swap the prompt templates in prompts/ for the exact ones of your eval harness if they differ.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from importlib import resources

SUBMIT = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
SYSTEM = "You are a helpful assistant that can interact with a computer."


@dataclass
class Action:
    commands: list[str] = field(default_factory=list)
    submit: bool = False
    error: str | None = None


def _prompt(name: str) -> str:
    return resources.files("rsi_upstream").joinpath(f"prompts/{name}").read_text()


class ActionFormat:
    name = "base"
    instance_template = "swe_instance.txt"
    format_hint = ""

    def system_prompt(self) -> str:
        return SYSTEM

    def instance_prompt(self, instruction: str, workdir: str, family: str) -> str:
        tmpl = _prompt("terminal_instance.txt" if family == "terminal" else self.instance_template)
        return tmpl.format(task=instruction.strip(), workdir=workdir, submit=SUBMIT, format_hint=self.format_hint)

    def parse(self, text: str) -> Action:
        raise NotImplementedError

    def observation(self, outputs: list[tuple[str, int, str]]) -> str:
        raise NotImplementedError

    def format_error(self, err: str) -> str:
        return f"Format error: {err}. Reply with exactly one action in the required format."


class XmlToolCall(ActionFormat):
    name = "xml_tool_call"
    format_hint = ("<tool_call><function=bash><parameter=command>\nYOUR_COMMAND\n</parameter></function>"
                   "</tool_call>")
    _RE = re.compile(r"<tool_call>\s*<function=bash>\s*<parameter=command>\s*(.*?)\s*</parameter>\s*</function>\s*</tool_call>",
                     re.S)

    def parse(self, text: str) -> Action:
        calls = self._RE.findall(_strip_think(text))
        if len(calls) != 1:
            return Action(error=f"expected exactly one <tool_call>, found {len(calls)}")
        cmd = calls[0].strip()
        return Action([cmd], submit=cmd.splitlines()[0].strip() == SUBMIT if cmd else False)

    def observation(self, outputs: list[tuple[str, int, str]]) -> str:
        _, rc, out = outputs[0]
        return f"<tool_response>\n<returncode>{rc}</returncode>\n<output>\n{out}</output>\n</tool_response>"


class MarkdownBash(ActionFormat):
    name = "markdown_bash"
    format_hint = "```bash\nYOUR_COMMAND\n```"
    _RE = re.compile(r"```(?:bash|sh)\s*\n(.*?)```", re.S)

    def parse(self, text: str) -> Action:
        blocks = self._RE.findall(_strip_think(text))
        if len(blocks) != 1:
            return Action(error=f"expected exactly one ```bash block, found {len(blocks)}")
        cmd = blocks[0].strip()
        return Action([cmd], submit=cmd.splitlines()[0].strip() == SUBMIT if cmd else False)

    def observation(self, outputs: list[tuple[str, int, str]]) -> str:
        _, rc, out = outputs[0]
        return f"<returncode>{rc}</returncode>\n<output>\n{out}</output>"


class Terminus2Json(ActionFormat):
    name = "terminus2_json"
    instance_template = "terminal_instance.txt"

    def instance_prompt(self, instruction: str, workdir: str, family: str) -> str:
        return _prompt("terminus2_instance.txt").format(task=instruction.strip(), workdir=workdir)

    def parse(self, text: str) -> Action:
        body = _strip_think(text).strip()
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", body, re.S)
        raw = m.group(1) if m else body[body.find("{"): body.rfind("}") + 1]
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as e:
            return Action(error=f"invalid JSON ({e.msg})")
        if not isinstance(obj, dict) or not isinstance(obj.get("commands", []), list):
            return Action(error="JSON must be an object with a 'commands' list")
        cmds = []
        for c in obj.get("commands", []):
            ks = c.get("keystrokes", "") if isinstance(c, dict) else ""
            if ks.strip() in {"C-c", "C-d"}:
                continue  # interrupt keys have no effect on a non-interactive shell
            if ks.strip():
                cmds.append(ks.rstrip("\n"))
        done = bool(obj.get("task_complete"))
        if not cmds and not done:
            return Action(error="no commands and task_complete is false")
        return Action(cmds, submit=done and not cmds)

    def observation(self, outputs: list[tuple[str, int, str]]) -> str:
        parts = [f"$ {cmd}\n{out}" for cmd, _, out in outputs]
        return "New Terminal Output:\n\n" + "\n".join(parts)


def _strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S)


FORMATS = {f.name: f for f in (XmlToolCall(), MarkdownBash(), Terminus2Json())}


def get_format(name: str) -> ActionFormat:
    if name not in FORMATS:
        raise ValueError(f"unknown action format {name!r}; choose from {sorted(FORMATS)}")
    return FORMATS[name]
