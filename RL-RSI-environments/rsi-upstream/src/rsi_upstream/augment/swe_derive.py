"""Derived SWE tasks from benchmark items in the derive split.

original     the benchmark item itself as an RL task: official image, official grader (Harbor test.sh)
hinted       same task with the issue thread's hints appended (an easier curriculum rung)
sibling_bug  a *new* bug in the fixed state of the item: gold patch + test patch applied, an AST mutation
             in a file the gold patch touches, kept only if it breaks >= 1 of the item's tests while
             others still pass. Different answer from the benchmark item; same repo, version and tests.
issue_rewrite  (needs a served model) the original issue rewritten without quoting the gold patch
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..decontam.build_index import files_in_diff
from ..sandbox import Sandbox
from ..schema import Provenance, TaskBundle, stable_id
from ..synth.swe_mutate import MutationConfig, SweMutationSynth
from ..verify.swe import TEST_PATH
from .bench import BenchItem, json_list

CONDA = "source /opt/miniconda3/bin/activate; conda activate testbed; "
PYTEST = "python -m pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider"
DJANGO = "./tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 1"
# Most SWE-bench images ship pytest; sympy's run bin/test and need it added at image build time. Pinned to the
# version the local pilot validated with: pytest >= 7.2 dropped the `py` module that sympy's conftest imports.
# Runs as a Dockerfile/Modal image RUN step, i.e. under /bin/sh: wrap in bash for `source`.
ENSURE_PYTEST_CONDA = ('bash -c "source /opt/miniconda3/bin/activate && conda activate testbed && '
                       "(python -m pytest --version >/dev/null 2>&1 || "
                       "python -m pip install -q 'pytest==7.1.3' 'py==1.11.0')\"")
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)

LICENSES = {"swe-bench-verified": "SWE-bench (MIT); repository code under each repo's license",
            "swe-bench-multilingual": "SWE-bench Multilingual (MIT); repository code under each repo's license",
            "swe-bench-pro": "SWE-bench Pro public set (Scale AI; check its dataset card); repository licenses apply",
            "terminal-bench-2": "Terminal-Bench 2 (Apache-2.0)"}


def derived_meta(item: BenchItem, derivation: str, release_canary: str, **extra: Any) -> dict[str, Any]:
    return {"benchmark_derived": True, "derivation": derivation, "source_benchmark": item.benchmark,
            "source_item": item.item_id, "canary": sorted(set(item.canaries) | {release_canary}), **extra}


def _provenance(item: BenchItem, derivation: str, **gen: Any) -> Provenance:
    return Provenance(source=f"benchmark-derived:{derivation}", source_id=item.item_id,
                      upstream_license=LICENSES.get(item.benchmark), parents=[item.item_id],
                      generator={"derivation": derivation, **gen},
                      notes=f"{item.benchmark} derive split; harbor dir {Path(item.task_dir).name}")


_UV_SCRIPT = re.compile(r"^# /// script\n.*?^# ///\n", re.M | re.S)


def grader_build_steps(task_dir: str | Path) -> list[str]:
    """SWE-bench Verified / Multilingual graders run `uv run parser.py`, whose inline dependencies
    (swebench, datasets) uv fetches at verification time. Pre-resolving the same script header at image
    build time fills uv's cache, so the verifier sandbox can stay offline (no reward hacking through
    code that downloads the upstream fix while tests run). Returns Dockerfile/Modal RUN steps."""
    import base64
    test_sh = Path(task_dir) / "tests" / "test.sh"
    m = _UV_SCRIPT.search(test_sh.read_text(errors="replace")) if test_sh.is_file() else None
    if not m:
        return []
    warm = base64.b64encode((m.group(0) + 'print("rsi-upstream: grader deps cached")\n').encode()).decode()
    return [f"mkdir -p /opt/rsi_grader && echo {warm} | base64 -d > /opt/rsi_grader/warm.py && "
            "PATH=/root/.local/bin:$PATH uv run -q /opt/rsi_grader/warm.py"]


def original_bundle(item: BenchItem, release_canary: str) -> TaskBundle:
    c = item.config
    f2p, p2p = json_list(c.get("FAIL_TO_PASS") or c.get("fail_to_pass")), json_list(c.get("PASS_TO_PASS") or c.get("pass_to_pass"))
    return TaskBundle(
        task_id=f"orig-{item.benchmark}-{stable_id(item.item_id)}", family="swe", instruction=item.instruction,
        environment={"image": item.image, "workdir": item.workdir, "setup": [], "harbor_task_dir": item.task_dir},
        verifier={"grader": "harbor-upstream", "harbor_task_dir": item.task_dir, "fail_to_pass": f2p, "pass_to_pass": p2p,
                  "test_files": sorted(files_in_diff(c.get("test_patch"))),
                  "build_run": grader_build_steps(item.task_dir)},
        solution={"patch": c.get("patch")},
        payload={"repo": (c.get("repo") or "").lower(), "base_commit": c.get("base_commit"), "bug_patch": None,
                 "eval_patch": c.get("test_patch"),
                 "files_touched": sorted(files_in_diff(c.get("patch")) | files_in_diff(c.get("test_patch")))},
        provenance=_provenance(item, "original"), split="train",
        meta=derived_meta(item, "original", release_canary, difficulty=item.meta.get("difficulty")))


def hinted_bundle(item: BenchItem, release_canary: str, min_chars: int = 40) -> TaskBundle | None:
    hints = (item.config.get("hints_text") or "").strip()
    if len(hints) < min_chars:
        return None
    b = original_bundle(item, release_canary)
    b.task_id = f"hint-{item.benchmark}-{stable_id(item.item_id)}"
    b.instruction = item.instruction.rstrip() + "\n\nHints from the issue discussion:\n\n" + hints + "\n"
    b.provenance = _provenance(item, "hinted")
    b.meta = derived_meta(item, "hinted", release_canary, difficulty=item.meta.get("difficulty"))
    return b


def django_labels(test_files: list[str]) -> list[str]:
    """tests/i18n/tests.py -> i18n.tests (Django runtests labels, as SWE-bench builds them)."""
    out = []
    for f in test_files:
        if f.startswith("tests/") and f.endswith(".py"):
            out.append(f[len("tests/"):-3].replace("/", "."))
    return sorted(set(out))


def test_command(item: BenchItem, conda: bool = True) -> tuple[str, list[str]]:
    """Test command + targets for sibling validation: the files the benchmark's own test patch touches."""
    repo = (item.config.get("repo") or "").lower()
    test_files = sorted(f for f in files_in_diff(item.config.get("test_patch")) if f.endswith(".py"))
    prefix = CONDA if conda else ""
    if repo == "django/django":
        return prefix + DJANGO, django_labels(test_files)
    return prefix + PYTEST, test_files


def gold_source_files(item: BenchItem) -> list[str]:
    return sorted(f for f in files_in_diff(item.config.get("patch")) if f.endswith(".py") and not TEST_PATH.search(f))


def _ranges(diff: str, side: str) -> dict[str, list[tuple[int, int]]]:
    out: dict[str, list[tuple[int, int]]] = {}
    for part in re.split(r"(?m)^(?=diff --git )", diff or ""):
        m = re.match(r"diff --git a/(\S+) b/", part)
        if not m:
            continue
        for h in _HUNK.finditer(part):
            start, length = (int(h.group(1)), int(h.group(2) or 1)) if side == "old" else (int(h.group(3)), int(h.group(4) or 1))
            out.setdefault(m.group(1), []).append((start, start + max(length, 1) - 1))
    return out


def overlaps_gold(bug_patch: str, gold_patch: str) -> bool:
    """Does the new bug sit on lines the gold fix wrote? (bug's old side and gold's new side are both the fixed state)"""
    bug, gold = _ranges(bug_patch, "old"), _ranges(gold_patch, "new")
    return any(a <= d and c <= b for f, rs in bug.items() for a, b in rs for c, d in gold.get(f, []))


def prepare_fixed_state(sb: Sandbox, item: BenchItem) -> None:
    """Repo at base_commit -> apply gold patch and test patch -> commit, so mutation diffs are relative to it."""
    wd = item.workdir
    for i, patch in enumerate([item.config.get("patch"), item.config.get("test_patch")]):
        if not patch:
            continue
        sb.write_file(f"/tmp/rsi_fixed_{i}.patch", patch)
        r = sb.exec(f"git apply --whitespace=nowarn /tmp/rsi_fixed_{i}.patch", workdir=wd)
        if r.returncode != 0:
            raise RuntimeError(f"{item.item_id}: fixed-state patch {i} does not apply: {r.output[-1500:]}")
    sb.exec("git -c user.email=rsi@upstream -c user.name=rsi-upstream commit -qam 'fixed state' --allow-empty "
            "&& git add -A && git -c user.email=rsi@upstream -c user.name=rsi-upstream commit -qm 'new test files' --allow-empty",
            workdir=wd, timeout=600)


def sibling_bundles(sb: Sandbox, item: BenchItem, release_canary: str, *, n_candidates: int = 20, seed: int = 0,
                    test_cmd: str | None = None, targets: list[str] | None = None,
                    env_run: list[str] | None = None, validated_in: str = "official-image",
                    issue_client: Any = None) -> list[TaskBundle]:
    """Execution-validated sibling bugs for one derive-split item. `sb` holds the repo at base_commit.
    Issue text comes from `issue_client` (a served model, leak-checked against the fix) or, without one,
    the deterministic template; gate the returned bundles after this, since the gate reads the issue too."""
    from ..synth.swe_issue import write_issue
    files = gold_source_files(item)
    if not files:
        return []
    cmd, tgt = test_command(item)
    prepare_fixed_state(sb, item)
    env = {"image": item.image, "workdir": item.workdir, "setup": [], **({"run": env_run} if env_run else {})}
    cfg = MutationConfig(n_candidates=n_candidates, seed=seed, test_cmd=test_cmd or cmd,
                         test_targets=targets if targets is not None else tgt, candidate_files=files,
                         max_f2p=50, max_f2p_frac=0.5)
    synth = SweMutationSynth(sb, repo=(item.config.get("repo") or "").lower(), base_commit=item.config.get("base_commit", ""),
                             environment=env, cfg=cfg, source="benchmark-derived:sibling_bug",
                             upstream_license=LICENSES.get(item.benchmark))
    out = []
    for b in synth.run():
        bug = b.payload["bug_patch"]
        b.task_id = f"sib-{item.benchmark}-{stable_id(item.item_id, bug)}"
        b.payload["pre_patches"] = [p for p in (item.config.get("patch"), item.config.get("test_patch")) if p]
        b.payload["files_touched"] = sorted(set(b.payload["files_touched"]) | files_in_diff(item.config.get("patch")))
        b.provenance = replace(_provenance(item, "sibling_bug", mutator=b.payload["mutator"], seed=seed),
                               notes=b.provenance.notes)
        b.meta = derived_meta(item, "sibling_bug", release_canary, overlaps_gold_hunk=overlaps_gold(bug, item.config.get("patch", "")),
                              validated_in=validated_in, difficulty=item.meta.get("difficulty"))
        if write_issue(b, issue_client) is not None:      # None: the model kept leaking the fix
            out.append(b)
    return out


ISSUE_REWRITE_SYSTEM = """Rewrite a GitHub issue so it reads as a different report of the same problem: a different
user, different wording and structure, and a different (but equivalent) reproduction if one is given.
Keep every technical fact needed to understand the bug. Do not add the fix, do not quote code from the
fix, and do not mention tests. Output only the rewritten issue, title first."""


def issue_rewrite_bundle(item: BenchItem, client: Any, release_canary: str, *, attempts: int = 3,
                         sampling: dict[str, Any] | None = None) -> TaskBundle | None:
    """Same task, rewritten issue text (served model). Rejected if it quotes an added line of the gold patch."""
    from ..synth.swe_issue import changed_lines
    from ..textnorm import normalize
    gold_lines = [ln for ln in changed_lines(item.config.get("patch", "")) if len(ln) >= 20]
    msgs = [{"role": "system", "content": ISSUE_REWRITE_SYSTEM}, {"role": "user", "content": item.instruction[-12000:]}]
    for i in range(attempts):
        text = re.sub(r"<think>.*?</think>", "", client.chat(msgs, **(sampling or {"temperature": 0.8, "max_tokens": 8192})).text,
                      flags=re.S).strip()
        norm = normalize(text)
        leaks = [ln for ln in gold_lines if ln in norm]
        if not leaks and len(text.split()) >= 30:
            b = original_bundle(item, release_canary)
            b.task_id = f"rw-{item.benchmark}-{stable_id(item.item_id, text)}"
            b.instruction = text
            b.provenance = _provenance(item, "issue_rewrite", model=client.model, attempt=i + 1)
            b.meta = derived_meta(item, "issue_rewrite", release_canary)
            return b
        msgs += [{"role": "assistant", "content": text},
                 {"role": "user", "content": "Rejected: it quotes the fix or is too short. Rewrite again."}]
    return None
