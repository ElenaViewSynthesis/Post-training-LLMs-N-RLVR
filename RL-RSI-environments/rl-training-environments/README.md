# RL training environments

Training tasks for `prime-rl`, made by generators: any number of variants of a skill, each with hidden tests and a reward of 1 or 0. State of 2026-12-29. **Graders, rollouts and the protection against escaping a 0 are checked in real containers with nine tasks, everything else offline. No model has tried a task, and nothing has been trained.**

The three skills are based on [`train_server`](https://github.com/evolvent-ai/RSIGym/tree/main/train_server), the service through which RSIGym's research agents train their models.

| Skill | What the agent does | Grader | What differs between two tasks |
|---|---|---|---|
| `trainer-policy` | Repairs a package that decides which training settings a key may choose | Program: runs the package on 80 to 200 hidden requests | The fields, 6 rules that can go either way or be added, and 2 to 4 of 12 to 19 possible bugs |
| `trainer-audit` | Repairs a training server's database after a crash and finds wrong bills | State: compares the database and the reports with the right values | The rules for counting, the prices and all of the data |
| `trainer-queue` | Repairs a queue with threads: cancelling, failures, restart, billing | Service: plays the trainer and the auth server, and controls both step by step | Which rules hold, and 2 to 4 of 22 possible bugs |

Five more skills work in a web browser: see [browsergym-environments/](../browsergym-environments/README.md). Their generators are here too, and they need another image.

Levels 1 to 3 add rules and bugs. `trainer-audit` also gets longer: on level 2 a second request follows, and on level 3 a third.

## Where they come from

- **`train_server` is service code,** not test data. The behaviour is adapted from it (evolvent-ai, commit `c2cc090`, CC BY-NC 4.0); the code, documents and data are new and share no run of 13 tokens with it. **These tasks are for non-commercial use only.**
- **From the test sets of RSIGym and RSIBench-Data they take only the kind of work:** small repairs in a code base and work with data and services in a terminal. No task, test or solution of theirs was used, because both projects forbid that. The check in `decontamination.json` finds no run of 13 tokens shared with any of 2,273 benchmark tasks.

## Use

Make tasks, in Linux or WSL, from the folder `RL-RSI-environments`:

```bash
python3 tools/skill_envs.py instances out/instances/train trainer-policy-l1-000000 trainer-audit-l3-000007      # <skill>-l<level>-<seed>
```

`harbor/` holds nine examples: one per skill and level. The same name always gives the same files.

Then, on a machine with Docker, with this package installed next to `verifiers`:

```bash
docker build -t rsi-skills-base rl-training-environments           # one image for all tasks
vf-run rsi_skills --env.taskset.path rl-training-environments/harbor --env.taskset.image rsi-skills-base --env.taskset.noncommercial \
  --env.agent.runtime.type docker --env.agent.max-turns 100 --env.agent.timeout.rollout 4500 -m <model> -n 1
```

- **`verifiers` has to be newer than 0.5.2.** Use the commit that `prime-rl` pins.
- **Training:** [configs/train.toml](configs/train.toml) passes the checks of `prime-rl` 0.13.0. It is a starting point, not a tested recipe.
- **The 19 environments of [rsigym-rsibench/](../rsigym-rsibench/README.md) load the same way.** Point `path` at `rsigym-rsibench/harbor`.
- **Settings:** `split` (`train`, `validation`, `test`), `grader` (`program`, `state`, `service`), and `noncommercial`, without which the tasks under CC BY-NC are left out.

## What a reward means

| What happened | Result |
|---|---|
| Every hidden test passes | 1 |
| A test fails, or a file is missing or can't be read | 0 |
| The agent ran out of time, turns or tokens | 0, even if the files are right |
| The agent broke its container or killed its own harness, or wrote more than 32 MB | 0 |
| The container was lost, the model server failed, or the grader is broken | no reward: the attempt is dropped |

The last two rows need care. `verifiers` reports every broken attempt as an error, and `prime-rl` leaves errors and timeouts out of training. Without protection, a policy could escape every 0 in one of four ways: by being slow, breaking the shell, killing its harness or writing files without end. `tests/test_dodging.py` shows all four with plain Harbor tasks, and that `rsi_skills` turns each into a 0:

- **Time** ends as a stop with a fixed reward of 0. The timeout of `verifiers` is only for hung machines.
- **Everything else** goes through `guard.py`. It asks the container for a program that can't exist. A container that still runs says so, whatever the agent has done to its files. If it answers, the agent is to blame.
- **If it isn't clear who broke something,** the attempt is dropped. Watch the share of errors: if it rises during training, the policy has found a new way out.

Later requests stay outside the container until it is their turn, and then come as real user messages. The reward at the end covers all of them.

## Training plan for $3,800

**A plan, not a report: nothing has been trained and none of this has been spent.** The budget covers a first real training run of Qwen3-8B with [configs/train.toml](configs/train.toml), with everything that has to come before and after it. Each stage needs its own go-ahead.

| Stage | What | GPUs | Hours | Cost | Go on only if |
|---|---|---:|---:|---:|---|
| 1. Try the tasks | INTELLECT-4 through its API: the 19 skills and the 15 browser tasks, 4 attempts each | none | | $29 | Some tasks are solved sometimes, but not always |
| 2. Smoke test | One full step with 2 tasks | 2x H100 | 2 | $17 | The trainer receives a real grader's reward |
| 3. Baseline | Qwen3-8B before training: 8 skills, 3 levels, 10 variants, 4 attempts, so 960 rollouts | 1x H100 | 8 | $34 | Enough tasks are neither too easy nor too hard for this model |
| 4. Pilot | 50 steps, 1,600 rollouts | 4x H100 | 12 | $206 | The score rises on validation skills, and the share of errors doesn't |
| 5. Main run | 500 steps, 16,000 rollouts | 4x H100 | 120 | $2,059 | The gain holds on skills that were never trained |
| 6. Second run | 200 steps with another seed, 6,400 rollouts | 4x H100 | 48 | $824 | It shows the same gain |
| 7. Final test | Before and after, on the test skills and on a benchmark | 1x H100 | 24 | $103 | |
| Reserve | Restarts, a repaired grader, a stage that takes longer | | | $528 | |
| **Total** | **756 GPU hours, about 9 days of machine time** | | **214** | **$3,800** | |

**Where the numbers come from**

- **Price:** $4.29 per H100 and hour, Modal's price on 2026-12-26. The plan is to rent a server with Docker instead, so get a quote first: every dollar less per GPU hour saves $756.
- **Time:** 14.4 minutes per step, the guess from the [GPU plan](../docs/NEXT_STEPS.md#gpu-plan). It assumes about 64 rollouts at a time, 30 minutes each. The pilot replaces this guess, and only then is the length of the main run fixed.
- **Stop at 80%:** at $3,040 everything pauses until somebody decides to go on. By this plan, that happens during the second run.

**The machine:** four H100 with 80 GB each, x86-64, Docker, 64 CPU cores and 512 GB of memory. The task containers run on the server itself, so they cost nothing extra: 2 GB each for the `trainer-*` tasks and 4 GB for the browser tasks, plus a Chromium next to the evaluator for each of those. 200 GB of disk should do, because two small images serve all tasks.

**Who does what:** two GPUs answer with vLLM, two train a LoRA of rank 32. Each step takes 32 rollouts, 8 of each task. Every 10 steps, three skills that are never trained on are tried too, and a checkpoint is saved. Three more skills stay untouched until the final test.

**Before the pilot:**

1. Make the training tasks: `tools/skill_envs.py instances` writes any number of variants, for free.
2. Add the browser tasks to the config as a source of their own, with their own image. The example config has only the `trainer-*` skills.
3. Set a spending limit with the provider and a time limit in the command, and copy checkpoints to permanent storage.
4. Decide who reads the attempts that scored 1. If the reward jumps suddenly, stop and read them first.

A bigger model than Qwen3-8B needs a new calculation. Benchmarks are used for the final test only, never for training.

## Checked

**In real containers** (`checks_modal.json`, Harbor 0.31.0 on Modal, 2026-12-29): the nine examples in `harbor/`, 162 runs without a problem. The reference solution scored 1 and doing nothing scored 0, three times each. 2 to 9 almost-right solutions per task scored 0, each because of the test that is meant for its mistake, and so did 7 or 8 attacks on the grader. In `trainer-policy` and `trainer-queue`, where the tests run the agent's program, a hostile one couldn't read the tests, write the reward, stop the grader or become root.

**Complete rollouts with Docker** (`checks_docker.json`, `verifiers` as pinned by `prime-rl` 0.13.0, 2026-12-29): 40 rollouts of a scripted agent on one Modal machine, all as expected. They cover the nine examples, solved, untouched, stopped early or attacked, and 14 cases about escaping a 0. An agent that deletes every program in its container, kills its harness or writes too much gets a 0. A lost machine, a dead model server and a broken grader give no reward. The agent sees no tests, reaches no internet and can't end its own container.

**Offline,** on 2026-12-28 and 29, with folders in place of containers:

- **99 generated tasks,** 33 of each skill, seeds 0 to 10 on every level (`checks.json`, 1,617 runs). For each: the setup gives the same files twice, the reference solution scores 1 three times, doing nothing scores 0, and so do 2 to 9 almost-right solutions and 7 attacks on the grader.
- **Complete rollouts in `verifiers`,** with a scripted agent instead of a model: one task of each skill and level, and all 19 environments of `rsigym-rsibench/`, which give the same rewards there as in Harbor. Stopping after the first of several requests gives 0.
- **The hidden tests notice mistakes.** In `trainer-policy`, each possible bug shows in at least 3 hidden requests of every task. In `trainer-queue`, each of the 22 bugs is noticed under every combination of rules.
- **They don't punish right solutions.** The right queue passed 80 of 80 runs, with 8 gradings at once.
- **Two ways to every expected value.** In `trainer-policy` and `trainer-audit`, a second, separately written calculation has to agree with the first. That found one gap in the instructions. It can't find a gap that both calculations fill in the same way.
- **Shared text** (`decontamination.json`): 27 tasks, none with 13 tokens in common with a benchmark task.

## Not checked yet

- **The real `bash` harness in real containers.** In the rollouts with Docker, a small scripted agent stood in for it, behind the same guard. Offline, the real one ran in ten rollouts of browser tasks.
- **Difficulty.** Whether the policy solves a task sometimes, but not always. Only that gives a training signal.
- **A second solution by somebody else,** from the instruction alone. It would show whether the instructions are clear enough.
- **`trainer-queue` varies least:** two of its tasks can share up to 69% of the text that isn't the same in all of them. For the other two skills it is 6%.
- **In Harbor,** the later requests of `trainer-audit` don't arrive. Use `verifiers` for levels 2 and 3.

## Files

| | |
|---|---|
| `src/rsi_skills/taskset.py` | Loads tasks, runs their setup, sends later requests |
| `src/rsi_skills/guard.py` | Decides whether the agent or the machine broke an attempt |
| `src/rsi_skills/families/` | The generators. `make(seed, level)` returns the task, the tests, the reference solution and the almost-right solutions |
| `src/rsi_skills/web/` | The browser tasks: the command `browse`, the five sites, `gym.py`, which runs them in BrowserGym itself, and `tool.py`, which gives the agent the browser as its only tool |
| `src/rsi_skills/skills.toml` | Grader and part (training, validation, test) of every skill. Whole skills are held out, never single seeds |
| `harbor/`, `checks.json`, `checks_modal.json`, `checks_docker.json`, `decontamination.json` | Nine examples, and the results of the checks |
| `tests/` | `test_dodging.py`, `test_loading.py` (need `verifiers`) and `test_families.py` run offline and cost nothing. For the browser tasks: `test_web.py`, `test_browser_only.py` and `test_web_model.py`, which need `browsergym-core`. `in_docker.py` does the same with real containers; [tools/training_envs_modal.py](../tools/training_envs_modal.py) starts it on Modal, for about $0.05 |

A new skill needs a module in `families/`, a line in `FAMILIES` and one in `skills.toml`. Then run `python3 tools/skill_envs.py check --quick <names>`.
