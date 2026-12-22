"""rsi-upstream command line. Run `rsi-upstream <cmd> --help`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .schema import TaskBundle, Trajectory, load_tasks, read_jsonl, write_jsonl


def _gate(args: argparse.Namespace):
    if not getattr(args, "index", None):
        return None
    from .decontam import DecontamGate, DecontamIndex
    return DecontamGate(DecontamIndex.load(args.index), repo_policy=args.repo_policy,
                        max_shared_ngrams=args.max_shared_ngrams)


def _add_gate_args(p: argparse.ArgumentParser, required: bool = False) -> None:
    p.add_argument("--index", required=required, help="decontam index dir (rsi-upstream index build)")
    p.add_argument("--repo-policy", default="exclude", choices=["exclude", "file_guard", "allow"])
    p.add_argument("--max-shared-ngrams", type=int, default=7)


def _client(args: argparse.Namespace):
    from .agent.llm import ChatClient
    return ChatClient(args.base_url, args.model, api_key=args.api_key)


def _add_llm_args(p: argparse.ArgumentParser, required: bool = True) -> None:
    p.add_argument("--base-url", required=required, help="OpenAI-compatible endpoint, e.g. https://<app>.modal.run/v1")
    p.add_argument("--model", required=required, help="served model name")
    p.add_argument("--api-key", default=None)


def _add_sandbox_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--sandbox", default="modal", choices=["modal", "docker", "local"])
    p.add_argument("--allow-unsafe-local", action="store_true", help="permit the local (non-isolated) backend")


def _factory(args: argparse.Namespace):
    from .sandbox import make_factory
    return make_factory(args.sandbox, allow_unsafe=args.allow_unsafe_local)


def cmd_index_build(a: argparse.Namespace) -> None:
    from .decontam import build_index, collect_eval_items
    from .textnorm import Shingler, best_available
    sh = best_available() if a.tokenizer == "auto" else Shingler(a.tokenizer, 13 if a.tokenizer == "cl100k" else 10)
    items = collect_eval_items(a.rsigym, a.rsibench, a.extra_harbor or [], a.hf or [])
    idx = build_index(items, sh, sources=[s for s in (a.rsigym, a.rsibench, *(a.extra_harbor or []), *(a.hf or [])) if s])
    idx.save(a.out)
    print(json.dumps(idx.stats(), indent=1))


def cmd_index_check(a: argparse.Namespace) -> None:
    gate = _gate(a)
    reports, failed = [], 0
    for row in read_jsonl(a.input):
        if "messages" in row and "task_id" not in row:
            rep = gate.check_messages(row.get("meta", {}).get("task_id", "record"), row["messages"])
        elif "family" in row and "verifier" in row:
            rep = gate.check_bundle(TaskBundle.from_dict(row))
        else:
            rep = gate.check_trajectory(Trajectory.from_dict(row))
        failed += not rep.passed
        reports.append(rep.to_dict())
    write_jsonl(a.out, reports)
    print(json.dumps({"checked": len(reports), "failed": failed, "report": a.out}))


def cmd_swe_seeds(a: argparse.Namespace) -> None:
    from .pipeline import gate_bundles
    from .sources import bundle_from_swe_smith, bundle_from_swebench_row, load_hf_rows, load_jsonl_rows
    rows = load_hf_rows(a.hf, a.split) if a.hf else load_jsonl_rows(a.jsonl)
    out = []
    for i, row in enumerate(rows):
        if a.limit and i >= a.limit:
            break
        b = bundle_from_swe_smith(row) if a.source == "swe-smith" else \
            bundle_from_swebench_row(row, source=a.source, image_template=a.image_template)
        if b is not None:
            out.append(b)
    kept, reports = gate_bundles(out, _gate(a))
    write_jsonl(a.out, kept)
    if reports:
        write_jsonl(Path(a.out).with_suffix(".decontam.jsonl"), reports)
    print(json.dumps({"loaded": len(out), "kept": len(kept)}))


def cmd_swe_mutate(a: argparse.Namespace) -> None:
    from .pipeline import gate_bundles
    from .synth.swe_issue import write_issue
    from .sources import swe_smith_catalog
    from .synth.swe_mutate import MutationConfig, SweMutationSynth
    image = a.image or next((r["image"] for r in swe_smith_catalog() if r["full_name"].lower() == a.repo.lower()), None)
    env = {"image": image, "workdir": a.workdir, "setup": [], "local_dir": a.repo_dir}
    sb = _factory(a)(env)
    from .sources.swe import SWE_SMITH_TEST_CMD
    from .verify.swe import DEFAULT_TEST_CMD
    test_cmd = a.test_cmd or (SWE_SMITH_TEST_CMD if (image or "").startswith("swebench/swesmith.") and a.sandbox != "local"
                              else DEFAULT_TEST_CMD)
    try:
        cfg = MutationConfig(n_candidates=a.n, test_cmd=test_cmd, seed=a.seed)
        synth = SweMutationSynth(sb, repo=a.repo, base_commit=a.commit,
                                 environment={k: v for k, v in env.items() if v is not None and k != "local_dir"},
                                 cfg=cfg, upstream_license=a.license)
        bundles = list(synth.run())
    finally:
        sb.close()
    client = _client(a) if a.base_url else None
    bundles = [b for b in (write_issue(b, client) for b in bundles) if b is not None]
    kept, reports = gate_bundles(bundles, _gate(a))
    write_jsonl(a.out, kept)
    print(json.dumps({"validated": len(bundles), "kept_after_decontam": len(kept), "out": a.out}))


def cmd_terminal_gen(a: argparse.Namespace) -> None:
    from .pipeline import gate_bundles
    from .synth.terminal_gen import TerminalGenConfig, TerminalTaskSynth
    synth = TerminalTaskSynth(_client(a), _factory(a), TerminalGenConfig(seed=a.seed))
    bundles = [b for b in (synth.generate_one() for _ in range(a.n)) if b is not None]
    kept, _ = gate_bundles(bundles, _gate(a))
    write_jsonl(a.out, kept)
    print(json.dumps({"attempted": a.n, "validated": len(bundles), "kept_after_decontam": len(kept)}))


def cmd_rollout(a: argparse.Namespace) -> None:
    from .agent.loop import LoopConfig
    from .agent.llm import ChatClient
    from .pipeline import RolloutConfig, pass_rates, run_rollouts
    from .schema import append_jsonl
    bundles = load_tasks(a.tasks)
    cfg = RolloutConfig(k=a.k, action_format=a.format, terminal_format=a.terminal_format,
                        loop=LoopConfig(step_limit=a.step_limit, sampling={"temperature": a.temperature,
                                                                          "top_p": 0.95, "max_tokens": a.max_tokens}),
                        max_workers=a.workers)
    Path(a.out).unlink(missing_ok=True)
    trajs = run_rollouts(bundles, lambda: ChatClient(a.base_url, a.model, api_key=a.api_key), _factory(a), cfg,
                         _gate(a), on_result=lambda t: append_jsonl(a.out, t))
    print(json.dumps({"trajectories": len(trajs), "pass_rates": pass_rates(trajs)}, indent=1)[:4000])


def cmd_export_sft(a: argparse.Namespace) -> None:
    from .export import SFTFilter, build_sft_records, to_prime_rl, validate_records
    bundles = {b.task_id: b for b in load_tasks(a.tasks)}
    trajs = [Trajectory.from_dict(r) for r in read_jsonl(a.trajs)]
    recs, stats = build_sft_records(trajs, bundles, SFTFilter(max_per_task=a.max_per_task,
                                                              allow_scripted=a.allow_scripted), _gate(a))
    errs = validate_records(recs)
    if errs:
        sys.exit("validation errors:\n" + "\n".join(errs[:20]))
    rows = [to_prime_rl(r) for r in recs] if a.style == "prime-rl" else recs
    write_jsonl(a.out, rows)
    print(json.dumps({"stats": stats, "out": a.out, "style": a.style}))


def cmd_export_harbor(a: argparse.Namespace) -> None:
    from .export import export_harbor
    bundles = load_tasks(a.tasks)
    out = export_harbor(bundles, a.out, dataset_name=a.name, image_registry=a.image_registry,
                        registry_root=a.registry_root)
    print(json.dumps({"tasks": len(bundles), "out": str(out)}))


def cmd_meta_build(a: argparse.Namespace) -> None:
    from .meta import MetaTaskSpec, build_meta_task, split_family
    bundles = load_tasks(a.tasks)
    splits = split_family(bundles, seed=a.seed)
    spec = MetaTaskSpec(name=a.name, family=bundles[0].family, target_model=a.target_model,
                        budget_usd=a.budget_usd)
    d = build_meta_task(a.out, spec, splits)
    print(json.dumps({"task_dir": str(d), **{k: len(v) for k, v in splits.items()}}))


def cmd_bench_derive(a: argparse.Namespace) -> None:
    from .augment.release import build_release
    from .augment.split import SplitPolicy
    from .textnorm import Shingler, best_available
    extra = [b for f in (a.extra or []) for b in load_tasks(f)]
    sh = best_available() if a.tokenizer == "auto" else Shingler(a.tokenizer, 13 if a.tokenizer == "cl100k" else 10)
    res = build_release(json.loads(Path(a.sources).read_text()), a.out,
                        policy=SplitPolicy(holdout_official=not a.no_official_holdout,
                                           full_set_holdout_frac=a.full_set_holdout_frac, seed=a.seed),
                        derivations=tuple(a.derivations.split(",")), extra_bundles=extra,
                        release_canary=a.release_canary, image_registry=a.image_registry,
                        registry_root=a.registry_root, shingler=sh, max_shared_ngrams=a.max_shared_ngrams)
    print(json.dumps({k: v for k, v in res.items() if k != "holdout_index"}, indent=1))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="rsi-upstream", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("index-build", help="build the decontamination index from the benchmark releases")
    p.add_argument("--rsigym", help="RSIGym checkout (rsi_task/**/audit/test_data.json)")
    p.add_argument("--rsibench", help="RSIBench-Data checkout (benchmarks/*/datasets)")
    p.add_argument("--extra-harbor", nargs="*", help="extra Harbor dataset dirs (harbor download --export)")
    p.add_argument("--hf", nargs="*", help="HF eval sets, e.g. SWE-bench/SWE-bench_Multilingual")
    p.add_argument("--tokenizer", default="auto", choices=["auto", "cl100k", "words"])
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_index_build)

    p = sub.add_parser("index-check", help="gate any JSONL of task bundles, trajectories or SFT records")
    p.add_argument("input")
    p.add_argument("--out", required=True)
    _add_gate_args(p, required=True)
    p.set_defaults(fn=cmd_index_check)

    p = sub.add_parser("swe-seeds", help="upstream SWE instances (SWE-smith / SWE-Gym / swe-factory) -> bundles")
    p.add_argument("--source", required=True, choices=["swe-smith", "swe-gym", "swe-factory"])
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--hf", help="HF dataset, e.g. SWE-bench/SWE-smith or SWE-Gym/SWE-Gym")
    g.add_argument("--jsonl")
    p.add_argument("--split", default="train")
    p.add_argument("--image-template", help="per-instance image, e.g. 'org/sweb.eval.x86_64.{instance_id}'")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--out", required=True)
    _add_gate_args(p)
    p.set_defaults(fn=cmd_swe_seeds)

    p = sub.add_parser("swe-mutate", help="synthesize validated bug tasks on one repo snapshot")
    p.add_argument("--repo", required=True, help="owner/name")
    p.add_argument("--commit", required=True)
    p.add_argument("--image", help="sandbox image with the repo installed (e.g. a SWE-smith image)")
    p.add_argument("--repo-dir", help="local checkout (local sandbox only)")
    p.add_argument("--workdir", default="/testbed")
    p.add_argument("--test-cmd", default=None,
                   help="defaults to SWE-smith's conda pytest command for SWE-smith images, plain pytest otherwise")
    p.add_argument("--license", default=None)
    p.add_argument("--n", type=int, default=40)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", required=True)
    _add_llm_args(p, required=False)
    _add_sandbox_args(p)
    _add_gate_args(p)
    p.set_defaults(fn=cmd_swe_mutate)

    p = sub.add_parser("terminal-gen", help="synthesize execution-validated terminal tasks")
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", required=True)
    _add_llm_args(p)
    _add_sandbox_args(p)
    _add_gate_args(p)
    p.set_defaults(fn=cmd_terminal_gen)

    p = sub.add_parser("rollout", help="roll out tasks with an open model and verify by execution")
    p.add_argument("--tasks", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--k", type=int, default=4)
    p.add_argument("--format", default="xml_tool_call", choices=["xml_tool_call", "markdown_bash", "terminus2_json"])
    p.add_argument("--terminal-format", default="terminus2_json", choices=["xml_tool_call", "markdown_bash", "terminus2_json"])
    p.add_argument("--step-limit", type=int, default=100)
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--workers", type=int, default=16)
    _add_llm_args(p)
    _add_sandbox_args(p)
    _add_gate_args(p)
    p.set_defaults(fn=cmd_rollout)

    p = sub.add_parser("export-sft", help="verified trajectories -> SFT JSONL")
    p.add_argument("--tasks", required=True)
    p.add_argument("--trajs", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--style", default="messages", choices=["messages", "prime-rl"])
    p.add_argument("--max-per-task", type=int, default=2)
    p.add_argument("--allow-scripted", action="store_true")
    _add_gate_args(p)
    p.set_defaults(fn=cmd_export_sft)

    p = sub.add_parser("export-harbor", help="task bundles -> Harbor dataset (+ registry.json) for RL")
    p.add_argument("--tasks", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--name", default="rsi-upstream")
    p.add_argument("--image-registry", help="e.g. ghcr.io/<you>/rsi-upstream (then run scripts/build_push_images.sh)")
    p.add_argument("--registry-root", help="absolute path the task dirs will live at when Harbor runs")
    p.set_defaults(fn=cmd_export_harbor)

    p = sub.add_parser("meta-build", help="RSIGym-style research-agent task over a synthetic family")
    p.add_argument("--tasks", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--target-model", default="Qwen/Qwen3-8B")
    p.add_argument("--budget-usd", type=float, default=150.0)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_meta_build)

    p = sub.add_parser("bench-derive", help="benchmark-derived release: split, holdout gate, derived tasks, datasheet")
    p.add_argument("--sources", required=True, help="JSON: Harbor registry + pinned task-dir checkouts (see configs/)")
    p.add_argument("--out", required=True)
    p.add_argument("--derivations", default="original,hinted", help="static derivations: original,hinted")
    p.add_argument("--extra", nargs="*", help="JSONL of already-built derived bundles (siblings, rewrites, variants)")
    p.add_argument("--no-official-holdout", action="store_true",
                   help="also derive from the official eval subsets (then no clean scores remain for them)")
    p.add_argument("--full-set-holdout-frac", type=float, default=1 / 3,
                   help="holdout share for benchmarks evaluated in full (Terminal-Bench 2)")
    p.add_argument("--release-canary", default=None, help="reuse a GUID (default: new uuid4)")
    p.add_argument("--image-registry", default=None)
    p.add_argument("--registry-root", default=None)
    p.add_argument("--tokenizer", default="auto", choices=["auto", "cl100k", "words"])
    p.add_argument("--max-shared-ngrams", type=int, default=7)
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(fn=cmd_bench_derive)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
