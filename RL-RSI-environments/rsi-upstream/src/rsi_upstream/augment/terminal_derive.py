"""Derived Terminal-Bench 2 tasks (derive split only; encrypted tasks are excluded upstream of this).

original         the benchmark task as an RL task: its own image and tests/test.sh
reparam_variant  (needs a served model) a new task of the same skill with different files, data,
                 parameters and expected outputs, written as six sections and kept only if it executes
                 correctly in the original task's image: setup runs, the initial-state test passes, the
                 final-state test fails before any attempt and passes after the reference solution.
                 The draft must also differ from the original (n-gram novelty check on the instruction).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..sandbox import SandboxFactory
from ..schema import Provenance, TaskBundle, stable_id
from ..synth.terminal_gen import check_draft, parse_sections
from ..textnorm import Shingler
from .bench import BenchItem
from .swe_derive import LICENSES, derived_meta


# Benchmark images do not all ship pytest; bake it in at image build time (sandboxes run offline).
ENSURE_PYTEST = ("(python3 -m pytest --version >/dev/null 2>&1) || python3 -m pip install -q --break-system-packages pytest "
                 "|| python3 -m pip install -q pytest || (apt-get update -qq && apt-get install -y -qq python3-pytest)")


def _plain_files(item: BenchItem, sub: str, limit: int = 12000) -> str:
    d = Path(item.task_dir) / sub
    parts = []
    if d.is_dir():
        for p in sorted(d.rglob("*")):
            if p.is_file() and p.suffix != ".enc" and p.stat().st_size < 200_000:
                parts.append(f"--- {sub}/{p.relative_to(d)}\n{p.read_text(errors='replace')}")
    return "\n".join(parts)[:limit]


def original_bundle(item: BenchItem, release_canary: str) -> TaskBundle:
    return TaskBundle(
        task_id=f"orig-{item.benchmark}-{stable_id(item.item_id)}", family="terminal", instruction=item.instruction,
        # Terminal-Bench tasks default to network_mode "public" and their test.sh installs uv/pytest,
        # so the sandbox keeps network unless the task opts out.
        environment={"image": item.image, "workdir": item.workdir, "setup": [], "harbor_task_dir": item.task_dir,
                     "network": item.meta.get("network_mode", "public") != "no-network"},
        verifier={"grader": "harbor-upstream", "harbor_task_dir": item.task_dir,
                  "harbor_tests_dir": str(Path(item.task_dir) / "tests")},
        solution={"script": (Path(item.task_dir) / "solution" / "solve.sh").read_text(errors="replace")
                  if (Path(item.task_dir) / "solution" / "solve.sh").exists() else None},
        payload={"task_name": item.item_id, "category": item.meta.get("category")},
        provenance=Provenance(source="benchmark-derived:original", source_id=item.item_id,
                              upstream_license=LICENSES["terminal-bench-2"], parents=[item.item_id]),
        meta=derived_meta(item, "original", release_canary, difficulty=item.meta.get("difficulty"),
                          category=item.meta.get("category")))


VARIANT_SYSTEM = """You write NEW training tasks for terminal agents by varying an existing task. Keep the skill
being exercised, but change the concrete files, directory layout, data, parameters and expected outputs so
that a solution to the original would not solve the variant as-is. The environment image is the same as
the original's (same installed tools); there is no network. Respond only with these XML sections:

<task>the user's request: concrete paths, formats and success criteria, no commands</task>
<truth>privileged ground truth the tests rely on; never shown to the agent</truth>
<setup>bash run as root before the agent starts; creates the initial state; offline and deterministic</setup>
<initial_test>pytest file asserting the initial state</initial_test>
<final_test>pytest file passing only when the variant is solved</final_test>
<solution>bash script solving the variant from the initial state</solution>"""

VARIANT_USER = """Original task (working directory {workdir}):

{instruction}

Original reference solution and tests, for understanding the skill only (do not reuse their exact data):
{solution}
{tests}"""


def reparam_variant(item: BenchItem, client: Any, factory: SandboxFactory, release_canary: str, *,
                    repair_rounds: int = 2, max_overlap: float = 0.5,
                    sampling: dict[str, Any] | None = None) -> TaskBundle | None:
    sh = Shingler("words", 6)
    orig = sh.hashes(item.instruction)
    msgs = [{"role": "system", "content": VARIANT_SYSTEM},
            {"role": "user", "content": VARIANT_USER.format(workdir=item.workdir, instruction=item.instruction[-8000:],
                                                            solution=_plain_files(item, "solution", 6000),
                                                            tests=_plain_files(item, "tests", 8000))}]
    for rnd in range(repair_rounds + 1):
        text = client.chat(msgs, **(sampling or {"temperature": 0.9, "top_p": 0.95, "max_tokens": 8000})).text
        sec = parse_sections(text)
        if sec is None:
            feedback = "Missing one or more required XML sections."
        else:
            new = sh.hashes(sec["task"])
            overlap = len(new & orig) / max(1, len(new))
            if overlap > max_overlap:
                feedback = f"Too close to the original task ({overlap:.0%} of its 6-grams are copied); change more."
            else:
                env = {"image": item.image, "workdir": item.workdir, "run": [ENSURE_PYTEST],
                       "setup": [f"mkdir -p {item.workdir}\n{sec['setup']}"]}
                ok, feedback = check_draft(factory, sec, env)
                if ok:
                    return TaskBundle(
                        task_id=f"var-{item.benchmark}-{stable_id(item.item_id, sec['task'])}", family="terminal",
                        instruction=sec["task"], environment=env,
                        verifier={"final_test": sec["final_test"], "initial_test": sec["initial_test"]},
                        solution={"script": sec["solution"]},
                        payload={"truth": sec["truth"], "task_name": f"variant-of-{item.item_id}",
                                 "category": item.meta.get("category")},
                        provenance=Provenance(source="benchmark-derived:reparam_variant", source_id=item.item_id,
                                              upstream_license=LICENSES["terminal-bench-2"], parents=[item.item_id],
                                              generator={"model": getattr(client, "model", "?"), "repair_round": rnd}),
                        meta=derived_meta(item, "reparam_variant", release_canary, instruction_overlap=round(overlap, 3),
                                          category=item.meta.get("category")))
        msgs += [{"role": "assistant", "content": text},
                 {"role": "user", "content": f"Validation failed: {feedback}\nReturn all six corrected sections."}]
    return None
