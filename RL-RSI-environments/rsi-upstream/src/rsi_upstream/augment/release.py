"""Build and package a benchmark-derived release: split, holdout gate, derived tasks, docs for the authors."""

from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..decontam import DecontamGate, DecontamIndex
from ..export import export_harbor
from ..schema import TaskBundle, read_jsonl, write_jsonl
from ..textnorm import Shingler, best_available
from .bench import BenchItem, load_dataset, load_pinned
from .split import SplitPolicy, holdout_index, make_split, official_eval_ids, split_summary, write_split_manifest
from . import swe_derive, terminal_derive

COPY_DERIVATIONS = {"original", "hinted", "issue_rewrite"}   # reuse the upstream task dir and its official grader


def load_sources(sources: dict[str, Any]) -> list[BenchItem]:
    items: list[BenchItem] = []
    for ds in sources["datasets"]:
        if "registry_name" in ds:
            items += load_pinned(sources["registry"], ds["registry_name"], ds.get("version"), ds["roots"], ds["benchmark"])
        else:
            items += load_dataset(ds["root"], ds["benchmark"])
    return items


def gate_record(gate: DecontamGate, b: TaskBundle) -> dict[str, Any]:
    """Check a derived task against the holdout: ids and answer-text n-grams (same repos are expected)."""
    rep = gate.check_bundle(b)
    b.meta["holdout_gate"] = {"passed": rep.passed, "reasons": rep.reasons, "flags": rep.flags,
                              "ngram_hits": dict(list(rep.ngram_hits.items())[:3]), "shingler": rep.shingler}
    # downstream exporters read meta["decontam"]
    b.meta["decontam"] = {"passed": rep.passed, "reasons": rep.reasons, "flags": rep.flags, "shingler": rep.shingler}
    return b.meta["holdout_gate"]


def derive_static(items: list[BenchItem], split: dict[str, dict[str, str]], release_canary: str,
                  derivations: tuple[str, ...] = ("original", "hinted")) -> list[TaskBundle]:
    """Derivations that need no execution or model: originals and hinted variants of derive-split items."""
    out = []
    for it in items:
        if split[it.key]["split"] != "derive":
            continue
        if it.benchmark == "terminal-bench-2":
            if "original" in derivations:
                out.append(terminal_derive.original_bundle(it, release_canary))
            continue
        if "original" in derivations:
            out.append(swe_derive.original_bundle(it, release_canary))
        if "hinted" in derivations and (h := swe_derive.hinted_bundle(it, release_canary)):
            out.append(h)
    return out


def export_release(bundles: list[TaskBundle], out: str | Path, *, dataset_name: str, release_canary: str,
                   image_registry: str | None = None, registry_root: str | None = None) -> dict[str, int]:
    """Harbor dataset: copied upstream dirs for originals/hinted/rewrites, built dirs for siblings/variants."""
    out = Path(out)
    tasks_dir = out / "harbor"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    root = Path(registry_root) if registry_root else tasks_dir.resolve()
    kept = [b for b in bundles if b.meta.get("holdout_gate", {}).get("passed", False)]
    copy = [b for b in kept if b.meta.get("derivation") in COPY_DERIVATIONS]
    built = [b for b in kept if b.meta.get("derivation") not in COPY_DERIVATIONS]
    images = []
    if built:
        export_harbor(built, tasks_dir, dataset_name=dataset_name, image_registry=image_registry, registry_root=str(root))
        if (tasks_dir / "images.json").exists():
            images += json.loads((tasks_dir / "images.json").read_text())
    registry = json.loads((tasks_dir / "registry.json").read_text()) if (tasks_dir / "registry.json").exists() else \
        [{"name": dataset_name, "version": "0.1.0", "description": "benchmark-derived tasks (rsi-upstream)", "tasks": []}]
    for b in copy:
        src = Path(b.environment["harbor_task_dir"])
        dst = tasks_dir / b.task_id
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("*.enc"))
        if b.meta["derivation"] != "original":
            (dst / "instruction.md").write_text(b.instruction)
        if image_registry and b.family == "swe":   # SWE Harbor dirs build FROM the official image + uv; verifiers needs a pullable tag
            img = f"{image_registry.rstrip('/')}/{b.task_id.lower()}:v1"
            toml = (dst / "task.toml").read_text()
            if "docker_image" not in toml:
                toml = toml.replace("[environment]", f'[environment]\ndocker_image = "{img}"', 1)
                (dst / "task.toml").write_text(toml)
            images.append({"task_dir": str(dst), "image": img})
        (dst / "rsi_derived.json").write_text(json.dumps({
            "task_id": b.task_id, "derivation": b.meta["derivation"], "source_benchmark": b.meta["source_benchmark"],
            "source_item": b.meta["source_item"], "provenance": asdict(b.provenance), "canary": b.meta["canary"],
            "holdout_gate": b.meta.get("holdout_gate")}, indent=1))
        registry[0]["tasks"].append({"name": b.task_id, "path": str(root / b.task_id)})
    (tasks_dir / "registry.json").write_text(json.dumps(registry, indent=1))
    if images:
        (tasks_dir / "images.json").write_text(json.dumps(images, indent=1))
    return {"harbor_tasks": len(registry[0]["tasks"]), "copied": len(copy), "built": len(built), "images_to_build": len(images)}


DATASHEET = """# Benchmark-derived training tasks — datasheet

Release canary GUID: `{canary}`
Source canary GUIDs carried over: {source_canaries}
Built: {built} by rsi-upstream `augment` (see `split_manifest.json`, `derived_manifest.jsonl`).

## What this is
Training tasks derived from the evaluation tasks packaged by RSIBench-Data and RSIGym (SWE-bench
Verified / Pro / Multilingual via Harbor, and Terminal-Bench 2). It is benchmark-derived by design
and is **contaminated with respect to the derive-split items**. Every record carries the canary
GUIDs above so it can be filtered out of other corpora and so models trained on it can be probed.

## Split (nothing is derived from holdout items)
{split_table}

Holdout = the official eval subsets of RSIBench-Data/RSIGym (seed-23 samples of 100) for the SWE
benchmarks. Terminal-Bench 2 is evaluated in full by both, so a stratified {tb_frac:.0%} per category
is held out instead; Terminal-Bench 2 scores of a model trained on this data are clean only on that
holdout share. Excluded: {excluded}.

## Derived tasks
{deriv_table}

Every derived task was checked against an index of the holdout items' answer-bearing text
(problem statements, hints, requirements/interfaces, added lines of gold and test patches,
Terminal-Bench instructions, solutions and tests; {shingler} shingles; fail at > {thr} shared
n-grams with one holdout item) and against holdout canonical ids. Tasks that failed are listed in
`derived_manifest.jsonl` with `exported: false` and are not in `harbor/`.

## Validation status
{validation}

## Intended use and limits
* Training/RL environments for agents, curriculum and robustness studies, contamination studies.
* Scores on derive-split items (or the full benchmarks) of a model trained on this data are not
  held-out measurements and are not valid RSIBench-Data/RSIGym submissions (both forbid training on
  eval items or data derived from them). Holdout scores are in-distribution held-out scores.
* Same repositories appear in both splits; later repository snapshots can contain code that fixed
  earlier issues, as in any SWE-bench split.

## Licenses
{licenses}
RSIBench-Data and RSIGym (packaging, manifests, audit sets) are CC BY-NC 4.0: non-commercial use.
"""


def write_docs(out: str | Path, bundles: list[TaskBundle], items: list[BenchItem], split: dict[str, dict[str, str]],
               policy: SplitPolicy, release_canary: str, shingler: str, threshold: int) -> None:
    out = Path(out)
    rows = []
    for b in bundles:
        g = b.meta.get("holdout_gate", {})
        rows.append({"task_id": b.task_id, "family": b.family, "derivation": b.meta.get("derivation"),
                     "source_benchmark": b.meta.get("source_benchmark"), "source_item": b.meta.get("source_item"),
                     "exported": bool(g.get("passed")), "gate": g, "canary": b.meta.get("canary")})
    write_jsonl(out / "derived_manifest.jsonl", rows)
    summ = split_summary(items, split)
    split_table = "| Benchmark | derive | holdout | excluded |\n|---|---:|---:|---:|\n" + "\n".join(
        f"| {b} | {v['derive']} | {v['holdout']} | {v['excluded']} |" for b, v in sorted(summ.items()))
    agg: dict[tuple[str, str], list[int]] = {}
    for r in rows:
        a = agg.setdefault((r["source_benchmark"], r["derivation"]), [0, 0])
        a[0] += 1
        a[1] += r["exported"]
    deriv_table = "| Source benchmark | Derivation | Generated | Passed holdout gate |\n|---|---|---:|---:|\n" + "\n".join(
        f"| {b} | {d} | {n} | {k} |" for (b, d), (n, k) in sorted(agg.items()))
    excluded = ", ".join(f"`{k}` ({v['reason']})" for k, v in split.items() if v["split"] == "excluded") or "none"
    lic = "\n".join(f"* {k}: {v}" for k, v in swe_derive.LICENSES.items())
    exported = [b for b in bundles if b.meta.get("holdout_gate", {}).get("passed")]
    copied = [b for b in exported if b.meta.get("derivation") in COPY_DERIVATIONS]
    vlines = [f"* original / hinted / issue_rewrite ({len(copied)} exported): the upstream Harbor task dirs and "
              "graders, unchanged apart from `instruction.md` for hinted and rewritten tasks, plus `rsi_derived.json`. "
              "Not re-executed by this build; the benchmarks' own oracle runs apply."]
    for d in sorted({b.meta.get("derivation") for b in exported} - COPY_DERIVATIONS):
        group = [b for b in exported if b.meta.get("derivation") == d]
        where: dict[str, int] = {}
        writer: dict[str, int] = {}
        for b in group:
            where[str(b.meta.get("validated_in", "?"))] = where.get(str(b.meta.get("validated_in", "?")), 0) + 1
            w = b.meta.get("issue_writer")
            w = "model" if isinstance(w, dict) else str(w or "n/a")
            writer[w] = writer.get(w, 0) + 1
        vlines.append(f"* {d} ({len(group)} exported): validated in " +
                      ", ".join(f"{k} ({v})" for k, v in sorted(where.items())) +
                      "; issue text from " + ", ".join(f"{k} ({v})" for k, v in sorted(writer.items())) + ".")
    srcs = sorted({g for it in items for g in it.canaries})
    (out / "DATASHEET.md").write_text(DATASHEET.format(
        canary=release_canary, source_canaries=", ".join(f"`{g}`" for g in srcs) or "none",
        built=time.strftime("%Y-%m-%d"), split_table=split_table, tb_frac=policy.full_set_holdout_frac,
        excluded=excluded, deriv_table=deriv_table, shingler=shingler, thr=threshold, licenses=lic,
        validation="\n".join(vlines)))
    (out / "CANARY.txt").write_text(
        "BENCHMARK-DERIVED DATA. Do not use for evaluation or leaderboard claims.\n"
        f"rsi-upstream release canary GUID {release_canary}\n"
        + "".join(f"source canary GUID {g}\n" for g in srcs))


def build_release(sources: dict[str, Any], out: str | Path, *, policy: SplitPolicy | None = None,
                  derivations: tuple[str, ...] = ("original", "hinted"), extra_bundles: list[TaskBundle] | None = None,
                  release_canary: str | None = None, image_registry: str | None = None, registry_root: str | None = None,
                  shingler: Shingler | None = None, max_shared_ngrams: int = 7) -> dict[str, Any]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    policy = policy or SplitPolicy()
    release_canary = release_canary or str(uuid.uuid4())
    items = load_sources(sources)
    split = make_split(items, official_eval_ids(sources["rsibench_root"]), policy)
    def _base(v: Any) -> Any:
        return Path(v).name if isinstance(v, str) and v.startswith("/") else v
    write_split_manifest(out / "split_manifest.json", items, split, policy,
                         {k: _base(v) for k, v in sources.items() if k != "datasets"} | {"datasets": [
                             {k: _base(v) for k, v in d.items() if k != "roots"} | {"commits": sorted(d.get("roots", {}))}
                             for d in sources["datasets"]]})
    sh = shingler or best_available()
    hidx = holdout_index(items, split, sh)
    hidx.save(out / "holdout_index")
    gate = DecontamGate(hidx, repo_policy="allow", max_shared_ngrams=max_shared_ngrams)
    bundles = derive_static(items, split, release_canary, derivations) + [scrub_local_paths(b) for b in extra_bundles or []]
    for b in bundles:
        gate_record(gate, b)
    exp = export_release(bundles, out, dataset_name="rsi-upstream-benchmark-derived", release_canary=release_canary,
                         image_registry=image_registry, registry_root=registry_root)
    write_jsonl(out / "derived_tasks.jsonl", [portable(b) for b in bundles])
    write_docs(out, bundles, items, split, policy, release_canary, sh.tag, max_shared_ngrams)
    return {"items": len(items), "split": split_summary(items, split), "derived": len(bundles),
            "passed_gate": sum(b.meta["holdout_gate"]["passed"] for b in bundles), "export": exp,
            "release_canary": release_canary, "holdout_index": hidx.stats() | {"sources": []}}


def portable(b: TaskBundle) -> TaskBundle:
    """Point exported tasks at their copy under harbor/ (relative to the release root); drop local paths."""
    b = TaskBundle.from_dict(b.to_dict())
    exported = b.meta.get("holdout_gate", {}).get("passed", False)
    b.meta["harbor_dir"] = f"harbor/{b.task_id}" if exported else None
    for sect, key in (("environment", "harbor_task_dir"), ("verifier", "harbor_task_dir"), ("verifier", "harbor_tests_dir")):
        d = getattr(b, sect)
        if d.get(key):
            sub = "/tests" if key == "harbor_tests_dir" else ""
            d[key] = f"harbor/{b.task_id}{sub}" if exported else None
    b.environment.pop("local_dir", None)
    return b


_SCRATCH = re.compile(r"/tmp/rsi_sb_\w+/work")
_SITE = re.compile(r"(?<![\w.-])/[^\s'\"]*?/site-packages/")


def scrub_local_paths(b: TaskBundle) -> TaskBundle:
    """Tasks validated in a local sandbox quote its scratch dir and interpreter in logs and template issues:
    map the scratch dir to the task's workdir and drop interpreter prefixes (`.../site-packages/x` -> `site-packages/x`)."""
    wd = b.environment.get("workdir", "/testbed")
    for holder, key in ((b.payload, "failing_test_log"), (b.__dict__, "instruction")):
        v = holder.get(key)
        if isinstance(v, str) and v:
            holder[key] = _SITE.sub("site-packages/", _SCRATCH.sub(wd, v))
    return b


def load_release_gate(release_dir: str | Path, max_shared_ngrams: int = 7) -> DecontamGate:
    return DecontamGate(DecontamIndex.load(Path(release_dir) / "holdout_index"), repo_policy="allow",
                        max_shared_ngrams=max_shared_ngrams)


def load_derived(release_dir: str | Path, exported_only: bool = True) -> list[TaskBundle]:
    from ..schema import load_tasks
    rows = load_tasks(Path(release_dir) / "derived_tasks.jsonl", root=release_dir)
    return [b for b in rows if b.meta.get("harbor_dir")] if exported_only else rows
