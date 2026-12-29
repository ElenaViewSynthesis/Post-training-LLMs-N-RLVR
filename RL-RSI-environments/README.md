# RL-RSI-environments

RL / RSI environments: benchmark-derived Harbor task releases (SWE-bench Verified / Pro / Multilingual, Terminal-Bench 2, sibling-bug tasks) built with `rsi-upstream bench-derive`, then filtered, hardened and checked for RL with `rl_filter`.

Which tasks are ready to use: [rl_filter/README.md](rl_filter/README.md#results). What comes next: [docs/NEXT_STEPS.md](docs/NEXT_STEPS.md).

## How it works

A task goes in, an agent works on it in a container, and a clean container decides whether it gets a 1 or a 0. From many of these rewards, a model can learn. The picture is animated and goes through one training step. **No training has been run yet, and no real model has tried the new tasks.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/harness-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/harness.svg">
  <img src="docs/assets/harness.svg" width="884" alt="Map of the system. On top, four sources of tasks: rsi-upstream, rl_filter, rsigym-rsibench and the generators. Below them the runners on the trusted side: Harbor with run_model.py and ModelAgent, and verifiers with rsi_skills, the guard, the interception server and the browser server. To the right the policy model and the trainer prime-rl. Below, the agent's container with the harness, and a clean grading container with the hidden tests. At the bottom the results: 1, 0 or no reward, and the trace. Rewards go to the trainer, and new weights to the model.">
</picture>

**Interactive version:** the Claude artifact [RSI harness map](https://claude.ai/artifact/UsJGJgSWbgMaysLDWkjsSq) has seven routes through this map to play or step through, a clockwork of the loops with sliders, 70 recorded rollouts, and the servers. The same page is in [`docs/assets/harness.html`](docs/assets/harness.html). GitHub only shows its source, so download the file and open it in a browser.

- **Two runners.** Harbor checks tasks and lets a model try them: [`tools/run_model.py`](tools/run_model.py) keeps to a budget, and the agent loop runs outside the container. `verifiers` runs rollouts for training: [`rsi_skills`](rl-training-environments/README.md) loads the tasks and sends later requests as real messages.
- **Servers.** The interception server sits between harness and model. It keeps every message and the API key, and stops a rollout at its limits. For [tasks in a browser](browsergym-environments/README.md), a browser server holds the site, so that the agent can't look into its files.
- **Grading.** Only the files that a task names leave the agent's container. Hidden tests decide, never a language model.
- **The guard.** An agent that breaks its container or kills its harness gets a 0. If a machine failed, there is no reward, and the rollout is left out.

### The loops

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/loops-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/loops.svg">
  <img src="docs/assets/loops.svg" width="860" alt="Six loops inside each other, from outside to inside. Training run: 50 steps. Training step: 4 tasks, 8 rollouts of each. Task: 8 rollouts, compared with each other. Rollout: one agent, one container, one reward. Request: 1 to 3, each a real message. Turn: 100 at most in a rollout; ask, reply, act, look.">
</picture>

The numbers are those of the example config, [`train.toml`](rl-training-environments/configs/train.toml). Other loops start only when something goes wrong: a silent API is asked again up to five times, a broken attempt of a trial gets three tries in all, and a task that can be cheated is repaired and checked again.

After a change to `docs/assets/harness.html`, run `python docs/assets/make_svg.py`: it makes both pictures from that page.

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

### Training with `verifiers` and `prime-rl`

Prime Intellect's [`verifiers`](https://github.com/PrimeIntellect-ai/verifiers) runs the tasks in `environments/ready/verifiers/`, and its trainer [`prime-rl`](https://github.com/PrimeIntellect-ai/prime-rl) learns from the rewards. Both start the task containers with Docker on the machine they run on.

**No training has been run yet.** The settings below were validated on 2026-12-27 with `verifiers` 0.5.2 and the config classes of `prime-rl`, without starting a container or a GPU. Read the [warnings](environments/README.md#before-training-on-them) first.

#### 1. Install `verifiers`

```bash
uv venv --python 3.12 ~/.venvs/verifiers
uv pip install --python ~/.venvs/verifiers/bin/python "verifiers[harbor]==0.5.2"

export PATH="$HOME/.venvs/verifiers/bin:$PATH"
export PYTHONPATH="$PWD/tools/verifiers_plugins"        # adds rsi_harbor, which reads tasks from a folder
TASK=orig-swe-bench-pro-02d4a8e000                      # any folder in environments/ready/verifiers
```

#### 2. Check one task, without a model

Free. A stand-in agent applies the real fix, so the reward should be 1.

```bash
NO_MODEL=unused vf-run rsi_harbor --env.taskset.path environments/ready/verifiers --env.taskset.tasks $TASK \
  --env.agent.runtime.type docker --env.agent.harness.id rsi_stand_in \
  --client.base-url http://127.0.0.1:9/v1 --client.api-key-var NO_MODEL -m none -o out/verifiers
```

#### 3. Let a model try one task

**Costs API money.** There is no limit in dollars here, only in tokens and turns.

```bash
export OPENROUTER_API_KEY=<key>

vf-run rsi_harbor --env.taskset.path environments/ready/verifiers --env.taskset.tasks $TASK \
  --env.agent.runtime.type docker --env.agent.harness.id bash \
  --env.agent.max-turns 100 --env.agent.max-total-tokens 3000000 \
  --client.base-url https://openrouter.ai/api/v1 --client.api-key-var OPENROUTER_API_KEY \
  -m prime-intellect/intellect-4 -r 1 -c 1 -o out/verifiers
```

Every attempt is saved in `out/verifiers/<run>/traces.jsonl`. Add `--dry-run` to only check the settings.

#### 4. Split the tasks

By project, so that validation uses code the model never trained on. This example keeps openlibrary and NodeBB for validation: 123 tasks to train, 37 to validate.

```bash
mkdir -p out/train out/validation
awk -F, '$2 == "READY" { print ($5 == "openlibrary" || $5 == "NodeBB") ? "validation" : "train", $13 }' environments/index.csv |
  while read -r part folder; do ln -sfn "$PWD/$folder" "out/$part/$(basename "$folder")"; done
```

#### 5. Write the training config

For Qwen3-8B with LoRA on 4x H100: two GPUs train, two answer.

```bash
cat > out/train.toml <<EOF
max_steps = 50
seq_len = 40960                       # the most Qwen3-8B can read

[model]
name = "Qwen/Qwen3-8B"

[trainer.model.lora]
rank = 32
alpha = 64

[trainer.optim]
lr = 1e-5

[deployment]
num_train_gpus = 2
num_infer_gpus = 2

[inference.vllm]
max_model_len = 40960
tool_call_parser = "hermes"
reasoning_parser = "qwen3"

[orchestrator]
batch_size = 32                       # attempts per step

[orchestrator.train]
group_size = 4                        # attempts per task

[[orchestrator.train.source]]
name = "train"
env.taskset.id = "rsi_harbor"
env.taskset.path = "$PWD/out/train"
env.agent.harness.id = "bash"
env.agent.runtime.type = "docker"
env.agent.timeout.rollout = 3600      # seconds

[orchestrator.eval]
interval = 10                         # steps

[[orchestrator.eval.source]]
name = "validation"
env.taskset.id = "rsi_harbor"
env.taskset.path = "$PWD/out/validation"
env.agent.harness.id = "bash"
env.agent.runtime.type = "docker"
env.agent.timeout.rollout = 3600

[ckpt]
interval = 10                         # steps
keep_last = 3
EOF
```

The learning rate, LoRA size and batch size are starting points, not tested values.

#### 6. Train

On a rented x86-64 GPU server with Docker, 64 or more CPU cores, 256 GB of memory and 1 TB of disk; the task images alone are 219 GB. **This costs GPU money.** Set a spending limit with the provider first.

```bash
HERE=$PWD                             # this folder; PYTHONPATH from step 1 must still be set
git clone https://github.com/PrimeIntellect-ai/prime-rl.git ~/prime-rl
cd ~/prime-rl
git submodule update --init -- deps/verifiers deps/renderers deps/prime-envs deps/pydantic-config
uv sync --all-extras

# checks the settings only
uv run rl @ $HERE/out/train.toml --output-dir $HERE/out/training --dry-run

# one small step on 2 GPUs, to see that everything works together
uv run rl @ $HERE/out/train.toml --output-dir $HERE/out/training --max-steps 1 --orchestrator.batch-size 8 \
  --deployment.num-train-gpus 1 --deployment.num-infer-gpus 1

# the real run, on 4 GPUs
uv run rl @ $HERE/out/train.toml --output-dir $HERE/out/training
```

Stop if the reward suddenly jumps, and read those attempts: that is what a newly found cheat looks like. The planned stages, their cost and when to go on are in [NEXT_STEPS.md](docs/NEXT_STEPS.md#gpu-plan).

## Folder structure

```
RL-RSI-environments/
├── README.md
├── inspect_environments_prompt.md   # read-only review prompt for the environments/ folder
├── oracle_check_prompt.md           # prompt for checking five published environments on Modal; not run yet
├── task_augmentation_prompt.md      # prompt that turns a seed task into a harder, multi-step one
├── rl_training_environments_prompt.md   # prompt that turns checked environments into training signal for prime-rl
├── prompt_injection_environments_prompt.md   # prompt for environments with planted instructions, with citations of 28 benchmarks; the first 12 exist
│
├── environments/                    # the environments themselves; start with its README.md
│   ├── index.csv                    # one row per task: status, reason, folders
│   ├── ready/                       # 160 hardened and checked tasks, for Harbor and for verifiers
│   └── original/                    # all 1,486 tasks before filtering and hardening
│
├── rsigym-rsibench/                 # 19 RL environments for skills that RSIGym and RSIBench-Data measure; start with its README.md
│
├── rl-training-environments/        # generators for training tasks, and rsi_skills, which loads them into prime-rl; start with its README.md
│
├── browsergym-environments/         # 15 training tasks in a real web browser, made with BrowserGym; start with its README.md
│
├── cyber-rl-environments/           # 12 environments for resisting planted instructions (prompt injection); start with its README.md
│
├── docs/
│   ├── NEXT_STEPS.md                # open steps, GPU plan and costs
│   ├── assets/                      # the diagrams of "How it works", and the script that makes the pictures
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
│   ├── metered.py                   # the model client of all trials: never starts a request it can't pay for
│   ├── run_web_model.py             # lets a real model try the browser tasks within a budget; not run yet
│   ├── run_web_model_modal.py       # the same on one Modal machine without a GPU
│   ├── publish_environments.py      # brings environments/ up to date with a local build; --check only compares
│   ├── skill_envs.py                # builds and checks rsigym-rsibench/ and the generated tasks, offline and free
│   ├── skill_envs_modal.py          # the same checks in real containers on Modal
│   ├── training_envs_modal.py       # complete rollouts of rl-training-environments/ with Docker on Modal
│   ├── injection_envs.py            # builds cyber-rl-environments/, tries them without containers and compares them with benchmarks
│   ├── injection_envs_modal.py      # checks them in real containers on Modal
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
* **Non-commercial use only:** the material taken from RSIGym and RSIBench-Data, both CC BY-NC 4.0. That includes the selection of holdout tasks, the format of the meta-tasks, the four environments in `rsigym-rsibench/` that are based on RSIGym's servers, and the `trainer-*` tasks in `rl-training-environments/`.
* **Benchmarks:** SWE-bench and SWE-bench Multilingual are MIT, Terminal-Bench 2 is Apache-2.0. SWE-bench Pro's code repository is MIT, but its dataset page names no license.
* **The other tasks** in `environments/original/` come from more projects. Check the license of each one you use.

More detail: [environments/original/DATASHEET.md](environments/original/DATASHEET.md) and [rsi-upstream/README.md](rsi-upstream/README.md#licensing).
