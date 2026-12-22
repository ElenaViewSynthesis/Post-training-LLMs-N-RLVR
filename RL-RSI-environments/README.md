# RL-RSI-environments

RL / RSI environments: benchmark-derived Harbor task releases (SWE-bench Verified / Pro / Multilingual, Terminal-Bench 2, sibling-bug tasks) built with `rsi-upstream bench-derive`.

## Folder structure

```
RL-RSI-environments/
├── README.md
├── inspect_environments_prompt.md   # read-only review prompt for published environments
└── rsi-upstream/                    # code that builds the environments
    ├── pyproject.toml               # package "rsi-upstream", Python >=3.11, stdlib-only core
    │                                #   CLIs: rsi-upstream, rsi-svc; extras: tok, hf, modal, harbor, dev
    ├── README.md
    ├── modal_app.py                 # Modal entry point (remote sandboxes / rollouts)
    │
    ├── configs/                     # swe.toml, terminal.toml, forest.toml
    │
    ├── scripts/
    │   ├── fetch_benchmarks.sh      # sparse-clone pinned benchmarks -> sources.json
    │   ├── build_push_images.sh     # build/push task Docker images
    │   ├── calibrate_gate.py        # tune decontamination gate thresholds
    │   ├── pilot_siblings_local.py  # local sibling-bug pilot
    │   ├── probe_sft.py
    │   └── run_forest.py
    │
    ├── src/rsi_upstream/
    │   ├── cli.py                   # index-build, index-check, swe-seeds, swe-mutate, terminal-gen,
    │   │                            #   rollout, export-sft, export-harbor, meta-build, bench-derive
    │   ├── pipeline.py              # end-to-end orchestration
    │   ├── schema.py                # task bundle / record schemas
    │   ├── textnorm.py              # text normalisation for n-gram decontam
    │   ├── sources/                 # upstream tasks: swe.py (SWE-smith / SWE-Gym / swe-factory), terminal.py
    │   ├── synth/                   # swe_mutate.py, swe_issue.py, terminal_gen.py
    │   ├── verify/                  # execution-based checks: swe.py, terminal.py
    │   ├── augment/                 # bench-derive: bench.py, split.py, swe_derive.py,
    │   │                            #   terminal_derive.py, release.py (export, canary, datasheet)
    │   ├── decontam/                # build_index.py, gate.py
    │   ├── export/                  # harbor.py (task dirs + registry.json), sft.py (SFT JSONL)
    │   ├── agent/                   # rollout agent: llm.py, loop.py, formats.py
    │   ├── forest/                  # search loop: loop, policy, memory, evaluators, space
    │   ├── meta/                    # RSIGym-style tasks: rsi_tasks.py, traces.py, svc_client.py
    │   ├── sandbox/base.py          # sandbox abstraction
    │   ├── data/                    # swe_smith_python_repos.json
    │   └── prompts/                 # swe_instance, terminal_instance, terminus2_instance
    │
    ├── tests/                       # pytest: augment, decontam, forest/meta, mutation/formats, pipeline
    │
    └── examples/
        ├── bench_derived/           # derived_siblings_pilot.jsonl (76 sib-* tasks), report
        ├── harbor_dataset/          # sample Harbor export: registry.json, images.json, 3 sqlparse tasks
        │   └── <task_id>/           #   task.toml, instruction.md, environment/{Dockerfile,bug.patch},
        │                            #   solution/solve.sh, tests/{test.sh,grade.py,expected.json}
        ├── sqlparse_swe_tasks.jsonl
        ├── decontam_index_stats.json
        ├── gate_report_flask_example.json
        └── *.PIPELINE_CHECK_ONLY.jsonl   # scripted trajectory / SFT format samples
```

## Building the full release

```bash
cd rsi-upstream
pip install -e .
scripts/fetch_benchmarks.sh ../bench
rsi-upstream bench-derive --sources ../bench/sources.json --out ../out/release \
  --extra examples/bench_derived/derived_siblings_pilot.jsonl \
  --release-canary 0f7a6a07-a881-4409-a38a-a741fdbc5489 --registry-root .
```

`out/release/harbor/` should then hold 1,486 task folders plus `registry.json`. The built release and fetched benchmarks are not committed here.

On Windows (Git Bash), set `MSYS_NO_PATHCONV=1` for the fetch and `PYTHONUTF8=1` for `bench-derive`. Check out the `harbor-datasets` repos in cone mode with a sparse index (`git config index.sparse true`), because that repo contains file names with `:` that Windows rejects.
