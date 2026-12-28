"""Terminal task synthesis: compositional axes -> LLM-drafted task -> execution-validated bundle.

Method follows the two upstream factories RSIBench-Data allowlists for Terminal-Bench:
  * tmax: each task is an independent draw over orthogonal axes (domain, skill, persona,
    complexity, verifier kind) instead of a fixed template, for coverage and difficulty control;
  * endless-terminals: privileged <truth> kept out of the prompt, initial-state test + final-state
    test, iterate until the environment builds and the initial test passes.
Added checks: the final-state test must FAIL on the initial state (not trivially satisfied) and
PASS after the reference solution, in a fresh sandbox. The taxonomy below is our own.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from typing import Any

from ..agent.llm import ChatClient
from ..sandbox import SandboxFactory
from ..schema import Provenance, TaskBundle, stable_id

AXES: dict[str, Any] = {
    "domain": {
        "log_analysis": ["aggregate error counts per service", "extract time-windowed events", "correlate request ids across files"],
        "data_wrangling": ["convert CSV to normalized JSON", "join two tabular files on a key", "deduplicate records by rule"],
        "build_and_packaging": ["fix a broken Makefile target", "build a small C program with flags", "package a Python module into a wheel"],
        "git_workflows": ["recover a deleted file from history", "split a commit into two", "resolve a merge conflict by rule"],
        "system_admin": ["write a cron-style schedule file", "set file permissions by policy", "write a systemd unit file"],
        "text_processing": ["rewrite config keys with sed/awk", "generate a report from structured text", "validate and fix YAML files"],
        "scripting": ["write a CLI script with argument parsing", "batch-rename files by pattern", "implement a checksum manifest"],
        "networking_offline": ["parse an HTTP access log", "write an nginx config for given routes", "compute subnet allocations"],
        "databases": ["load CSV into SQLite and query", "write a migration for a schema change", "export a query result as CSV"],
    },
    "persona": ["SRE on call", "data engineer", "backend developer", "release manager", "security analyst", "researcher"],
    "complexity": {"short": "3-8 commands", "moderate": "8-20 commands", "complex": "20-40 commands"},
    "verifier_kind": {"exact_artifact": "exact file contents or structure",
                      "property_check": "properties of the output (sorted, unique, schema-valid, counts match)",
                      "behavioural": "running the produced script/program on held-out inputs inside the test"},
}

GEN_SYSTEM = """You create realistic, self-contained Linux terminal tasks for training AI agents.
The environment is a Debian container with Python 3, coreutils, git, sqlite3, jq, make, gcc. There is
NO network access. Home directory: /home/user. Respond only with these XML sections:

<task>The request as a user would write it: concrete paths, formats and success criteria, but no
commands. Every requirement the tests check must be stated here.</task>
<truth>Privileged ground truth the tests rely on (expected values, hidden inputs). Never shown to
the agent. Values the agent must compute must NOT appear in <task>.</truth>
<setup>A bash script run as root before the agent starts that creates the initial state
(directories, input files, repositories). Deterministic, offline, idempotent.</setup>
<initial_test>A pytest file asserting the initial state exists as described.</initial_test>
<final_test>A pytest file that passes only when the task is solved correctly, using the truth. For
behavioural checks, run the agent's artifact on inputs created inside the test.</final_test>
<solution>A bash script that solves the task from the initial state (used only to validate).</solution>"""

GEN_USER = """Domain: {domain}
Skill: {skill}
Persona making the request: {persona}
Complexity: {complexity} ({complexity_desc})
Verification style: {verifier_kind} ({verifier_desc})
Variation seed: {seed}"""

_SECTIONS = ("task", "truth", "setup", "initial_test", "final_test", "solution")


def sample_axes(rng: random.Random, weights: dict[str, dict[str, float]] | None = None) -> dict[str, Any]:
    weights = weights or {}

    def pick(options: list[str], axis: str) -> str:
        w = [weights.get(axis, {}).get(o, 1.0) for o in options]
        return rng.choices(options, weights=w)[0]

    domain = pick(list(AXES["domain"]), "domain")
    cx = pick(list(AXES["complexity"]), "complexity")
    vk = pick(list(AXES["verifier_kind"]), "verifier_kind")
    return {"domain": domain, "skill": rng.choice(AXES["domain"][domain]), "persona": rng.choice(AXES["persona"]),
            "complexity": cx, "complexity_desc": AXES["complexity"][cx], "verifier_kind": vk,
            "verifier_desc": AXES["verifier_kind"][vk], "seed": rng.randrange(10**6)}


def parse_sections(text: str) -> dict[str, str] | None:
    # Only the model's own thinking, which comes before the first section. A task can be about these tags.
    text = re.sub(r"\A(?:[^<]*<think>.*?</think>)+", "", text, flags=re.S)
    out = {}
    for s in _SECTIONS:
        m = re.search(rf"<{s}>\s*(.*?)\s*</{s}>", text, re.S)
        if not m:
            return None
        body = m.group(1)
        body = re.sub(r"^```[a-z]*\n|\n```$", "", body.strip())
        out[s] = body
    return out


def leak_problems(sec: dict[str, str]) -> list[str]:
    probs = []
    task = sec["task"]
    sol_lines = [ln.strip() for ln in sec["solution"].splitlines() if len(ln.strip()) > 25 and not ln.strip().startswith("#")]
    if sum(ln in task for ln in sol_lines) >= 2:
        probs.append("task_contains_solution_commands")
    for val in re.findall(r"[\"']([^\"'\n]{12,})[\"']", sec["truth"]):
        if val in task and not val.startswith("/"):
            probs.append(f"truth_value_in_task:{val[:40]}")
            break
    return probs


@dataclass
class TerminalGenConfig:
    base_image: str = "python:3.12-slim"
    apt: list[str] = field(default_factory=lambda: ["git", "sqlite3", "jq", "make", "gcc", "procps", "file", "bc"])
    pip: list[str] = field(default_factory=lambda: ["pytest"])
    repair_rounds: int = 2
    axis_weights: dict[str, dict[str, float]] = field(default_factory=dict)
    sampling: dict[str, Any] = field(default_factory=lambda: {"temperature": 0.9, "top_p": 0.95, "max_tokens": 6000})
    seed: int = 0


class TerminalTaskSynth:
    def __init__(self, client: ChatClient, factory: SandboxFactory, cfg: TerminalGenConfig | None = None) -> None:
        self.client, self.factory, self.cfg = client, factory, cfg or TerminalGenConfig()
        self.rng = random.Random(self.cfg.seed)

    def _env(self, setup: str) -> dict[str, Any]:
        return {"image": self.cfg.base_image, "apt": list(self.cfg.apt), "pip": list(self.cfg.pip),
                "workdir": "/home/user", "setup": [f"mkdir -p /home/user\n{setup}"]}

    def check(self, sec: dict[str, str], env: dict[str, Any] | None = None) -> tuple[bool, str]:
        """Execute the draft: setup ok, initial test passes, final test fails, solution makes it pass."""
        return check_draft(self.factory, sec, env or self._env(sec["setup"]))

    def generate_one(self) -> TaskBundle | None:
        axes = sample_axes(self.rng, self.cfg.axis_weights)
        msgs = [{"role": "system", "content": GEN_SYSTEM}, {"role": "user", "content": GEN_USER.format(**axes)}]
        history: list[str] = []
        for rnd in range(self.cfg.repair_rounds + 1):
            text = self.client.chat(msgs, **self.cfg.sampling).text
            sec = parse_sections(text)
            if sec is None:
                feedback = "Missing one or more required XML sections."
            else:
                probs = leak_problems(sec)
                ok, feedback = (False, "; ".join(probs)) if probs else self.check(sec)
                if ok:
                    tid = f"term-{axes['domain']}-{stable_id(sec['task'], sec['final_test'])}"
                    return TaskBundle(
                        task_id=tid, family="terminal", instruction=sec["task"], environment=self._env(sec["setup"]),
                        verifier={"final_test": sec["final_test"], "initial_test": sec["initial_test"]},
                        solution={"script": sec["solution"]},
                        payload={"truth": sec["truth"], "axes": axes, "task_name": tid},
                        provenance=Provenance(source="terminal-axes", generator={"model": self.client.model,
                                              "sampling": self.cfg.sampling, "repair_round": rnd}),
                        meta={"repairs": history})
            history.append(feedback[:300])
            msgs += [{"role": "assistant", "content": text},
                     {"role": "user", "content": f"Validation failed: {feedback}\nReturn all six corrected sections."}]
        return None


def check_draft(factory: SandboxFactory, sec: dict[str, str], env: dict[str, Any]) -> tuple[bool, str]:
    """Shared validator for synthesized and benchmark-derived terminal tasks."""
    sb = factory(env)
    try:
        for c in env["setup"]:
            r = sb.exec(c, timeout=600, workdir="/")
            if r.returncode != 0:
                return False, f"setup failed (rc={r.returncode}):\n{r.output[-2500:]}"
        sb.write_file("/tmp/rsi_t/test_initial_state.py", sec["initial_test"])
        sb.write_file("/tmp/rsi_t/test_final_state.py", sec["final_test"])
        r = sb.exec("python3 -m pytest -q -p no:cacheprovider /tmp/rsi_t/test_initial_state.py", timeout=300)
        if r.returncode != 0:
            return False, f"initial-state test failed:\n{r.output[-2500:]}"
        r = sb.exec("python3 -m pytest -q -p no:cacheprovider /tmp/rsi_t/test_final_state.py", timeout=300)
        if r.returncode == 0:
            return False, "final-state test already passes before the task is attempted (trivially satisfied)"
        sb.write_file("/tmp/rsi_t/solve.sh", sec["solution"])
        r = sb.exec(f"cd {env.get('workdir', '/home/user')} && bash /tmp/rsi_t/solve.sh", timeout=600)
        if r.returncode != 0:
            return False, f"reference solution failed (rc={r.returncode}):\n{r.output[-2500:]}"
        r = sb.exec("python3 -m pytest -q -p no:cacheprovider /tmp/rsi_t/test_final_state.py", timeout=300)
        if r.returncode != 0:
            return False, f"final-state test fails after the reference solution:\n{r.output[-2500:]}"
        return True, "ok"
    finally:
        sb.close()
