# RL-RSI-environments

RL / RSI environments: benchmark-derived Harbor task releases (SWE-bench Verified / Pro / Multilingual, Terminal-Bench 2, sibling-bug tasks) built with `rsi-upstream bench-derive`, then filtered, hardened and checked for RL with `rl_filter`.

Which tasks are ready to use: [rl_filter/README.md](rl_filter/README.md#results). What comes next: [docs/NEXT_STEPS.md](docs/NEXT_STEPS.md).

## Running the environments

Use Linux or WSL 2 with [uv](https://docs.astral.sh/uv/), and run everything from this folder (`RL-RSI-environments`). Install Harbor once:

```bash
uv tool install --python 3.12 "harbor[modal]==0.31.0"
```

### One environment, without a model

Free with Docker on your own machine; needs about 4 GB of memory. With `-e modal` it runs on Modal instead, which costs money.

```bash
TASK=environments/ready/harbor/orig-swe-bench-pro-02d4a8e000      # any folder in environments/ready/harbor

harbor run -p $TASK -a oracle -e docker -o out/jobs      # applies the real fix: reward 1
harbor run -p $TASK -a nop    -e docker -o out/jobs      # changes nothing: reward 0
```

### With a real model

`tools/run_model.py` lets a model try READY tasks, saves every attempt and reports how often it succeeds. **Only `run` costs money.** It has been tested offline, but not with a real model yet, so start with one task and one attempt (at most $0.94):

```bash
export OPENROUTER_API_KEY=<key>

python3 tools/run_model.py plan --name try --ready environments/index.csv --tasks 1 --attempts 1
python3 tools/run_model.py run  --name try --budget 1
```

Then the full trial, about $26 by estimate:

```bash
# picks the tasks and estimates the cost; free
python3 tools/run_model.py plan   --name first --ready environments/index.csv --tasks 20 --attempts 4

# COSTS MONEY: the model's API and Modal
python3 tools/run_model.py run    --name first --budget 30 --parallel 8

# writes report.md, attempts.csv and reviews/; free
python3 tools/run_model.py report --name first

# your verdict after reading reviews/<id>.md: ok or cheat
python3 tools/run_model.py review --name first --attempt <id> --verdict ok
```

* **Results** are in `out/model_trial/<name>/`. Git ignores the `out/` folder.
* **Budget:** `--budget` is the limit in dollars for the whole trial, over all calls and including failed attempts. An attempt only starts if the total stays below it even when every running attempt costs the most it can.
* **Broken attempts** (API down, container lost) have no reward and never count as 0. They are tried up to three times, and three in a row stop the run.
* **Containers:** on Modal by default, which needs a login. `run --env docker --parallel 2` uses your own machine, so only the API costs money.
* **Other models:** any OpenAI-compatible API works. Give `plan` the options `--model`, `--base-url`, `--key-env`, `--price-in` and `--price-out`.
* **API key:** it stays outside the containers, which have no network.

### With a real model, on Modal

The same trial without your computer. Do `plan` first, as above, and use the commands below in place of `run`:

```bash
PY="$(dirname "$(readlink -f "$(command -v harbor)")")/python"        # Harbor's own Python, which has modal

$PY -m modal setup                                                    # once: log in
$PY -m modal secret create rsi-model OPENROUTER_API_KEY=<key>         # once: store the API key

$PY tools/run_model_modal.py start  --name first --budget 30          # COSTS MONEY
$PY tools/run_model_modal.py status --name first
$PY tools/run_model_modal.py fetch  --name first                      # then: run_model.py report
$PY tools/run_model_modal.py stop   --name first                      # to end it early
```

The small machine that controls the trial costs about $0.15 an hour on top of the budget.

For Prime Intellect's `verifiers` library, see [environments/README.md](environments/README.md#use). Before training on these tasks, read [its warnings](environments/README.md#before-training-on-them).

## Folder structure

```
RL-RSI-environments/
├── README.md
├── inspect_environments_prompt.md   # read-only review prompt for the environments/ folder
├── task_augmentation_prompt.md      # prompt that turns a seed task into a harder, multi-step one
│
├── environments/                    # the environments themselves; start with its README.md
│   ├── index.csv                    # one row per task: status, reason, folders
│   ├── ready/                       # 160 hardened and checked tasks, for Harbor and for verifiers
│   └── original/                    # all 1,486 tasks before filtering and hardening
│
├── docs/
│   ├── NEXT_STEPS.md                # open steps, GPU plan and costs
│   └── ADR-001-graders-for-jest-mocha-go.md   # why each test tool gets its own grader
│
├── rl_filter/                       # decides which tasks are usable for RL; Python >=3.11, stdlib only
│   ├── README.md                    # rules, checks, results and how to run everything
│   ├── __main__.py                  # commands: filter, materialize, collect, harden, pack
│   ├── config.toml                  # thresholds, rule switches, flaky tasks
│   ├── load.py, rules.py            # read the release, static rules
│   ├── plan.py, attacks_jsgo.py     # run plan and the cheats each task must resist
│   ├── collect.py, dynamic.py       # results of the runs -> READY or not
│   ├── harden.py                    # hardened copies of SWE-bench Pro tasks
│   ├── hardened_grade.py            # grader for pytest
│   ├── hardened_grade_jsgo.py       # grader for Jest, Mocha and Go
│   ├── probe_agent.py               # checks that the agent can't see the tests or the solution
│   ├── assets/                      # architecture diagram
│   └── tests/                       # unittest suites
│
├── tools/
│   ├── inspect_release.py           # the first static checker, kept as a reference
│   ├── run_plan.py                  # runs the checks with Harbor, on Docker or Modal
│   ├── run_plan_modal.py            # the same with the controller on Modal too
│   ├── run_verifiers.py             # prepares and checks tasks for the verifiers library
│   ├── run_model.py                 # lets a real model try READY tasks within a budget; not run yet
│   ├── run_model_modal.py           # the same with the controller on Modal
│   ├── model_agent.py               # its agent: calls the model from outside the container
│   ├── publish_environments.py      # brings environments/ up to date with a local build; --check only compares
│   └── verifiers_plugins/           # local-folder taskset and stand-in agent for verifiers
│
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
    ├── tests/                       # pytest: augment, decontam, forest/meta, exported grader, mutation/formats, pipeline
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

`out/release/harbor/` should then hold 1,486 task folders plus `registry.json`. A copy of the built tasks is in [environments/](environments/README.md). The run results and the fetched benchmarks are not committed here.

On Windows (Git Bash), set `MSYS_NO_PATHCONV=1` for the fetch and `PYTHONUTF8=1` for `bench-derive`. Check out the `harbor-datasets` repos in cone mode with a sparse index (`git config index.sparse true`), because that repo contains file names with `:` that Windows rejects.

## Licenses

The tasks contain code, tests and fixes from other projects, so those projects' licenses apply to them. For the 160 READY tasks, at the version each task uses (looked up on 2026-12-27):

| License | READY tasks | Projects |
|---|---:|---|
| GPL-3.0 | 104 | ansible, qutebrowser, Proton webclients, NodeBB, Vuls, Navidrome |
| AGPL-3.0 | 25 | openlibrary (24), element-web (1) |
| Apache-2.0 | 31 | element-web (26), Teleport (5) |

* **Copyleft:** GPL-3.0 and AGPL-3.0 set conditions for passing on the code, changed or not. Read them before you redistribute these tasks or build on them.
* **Non-commercial use only:** the material taken from RSIGym and RSIBench-Data, both CC BY-NC 4.0. That includes the selection of holdout tasks and the format of the meta-tasks.
* **Benchmarks:** SWE-bench and SWE-bench Multilingual are MIT, Terminal-Bench 2 is Apache-2.0. SWE-bench Pro's code repository is MIT, but its dataset page names no license.
* **The other tasks** in `environments/original/` come from more projects. Check the license of each one you use.

More detail: [environments/original/DATASHEET.md](environments/original/DATASHEET.md) and [rsi-upstream/README.md](rsi-upstream/README.md#licensing).
