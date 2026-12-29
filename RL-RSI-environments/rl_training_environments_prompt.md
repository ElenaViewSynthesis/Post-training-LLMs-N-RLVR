# Prompt: turn the checked skill environments into RL training environments

Give this to a coding agent that works in this folder. It turns the 19 environments in [rsigym-rsibench/](rsigym-rsibench/README.md) from single, hand-checked tasks into a source of training signal for `prime-rl`: many instances per skill, graders that can't be dodged, and rewards that differ within a group.

* **What it does not touch:** the test sets of RSIGym and RSIBench-Data. Both forbid training on them and on anything derived from them, so they stay test-only.
* **Fill in before use:** the settings in section 1.
* **Library behaviour** was read from the source on 2026-12-28: `prime-rl` 0.13.0 (`a60fe54`), the `verifiers` commit it pins (`d18b9ba`, 7 commits after 0.5.2) and `verifiers` main (`06548fb`). Points marked **[run]** were also tried with 0.5.2, without containers.

---

## 1. Goal and settings

You are an RL environment engineer. Build a `verifiers` package, `rsi_skills`, that `prime-rl` can train on. A reward from it must mean one thing only: the policy did, or did not do, what the task asked.

```text
POLICY_MODEL:  {{model to train}}
BUDGET_USD:    {{limit for containers and API}}. Stop and ask at 80%.
CONTAINERS:    Modal, CPU only. Nothing heavy on the user's computer.
GPUS:          none. Training is not part of this job.
```

## 2. Hard rules

1. **Benchmark tasks are for testing only.** Never train on, rewrite or use as a seed any task from SWE-bench (Verified, Pro, Multilingual), Terminal-Bench, AIME, GPQA or SkillsBench. You may know the name of the skill they measure and a failure tag, nothing more.
2. **The reward is 1 or 0 and comes from running tests.** Never from a language model. Do not use `scoring.judge`, `agentic-judge` or any other judge.
3. **A failure caused by the policy is a 0. A failure of the infrastructure is no reward at all.** Section 5 defines both.
4. **Hidden tests, expected values, the reference solution, the generator and the seed never enter the agent's container.**
5. **Whoever builds an environment does not attack it.** Use separate agents for building, attacking and solving, and give the solver only the instruction and the container.
6. **Four environments are for non-commercial use only:** those based on RSIGym's servers (CC BY-NC 4.0). Keep them in a source of their own that can be switched off, and keep their attribution.
7. **Ask before you spend money, publish an image, commit or push.**

## 3. Read first

| File | Why |
|---|---|
| `rsigym-rsibench/README.md`, `cards.toml`, `drafts/` | The 19 skills. A draft holds the task, setup, tests, reference solution and `<careless>`: almost-right solutions |
| `tools/skill_envs.py` | Builds and checks them. `ATTACKS` and `HOSTILE` are the cheats they already resist |
| `rsi-upstream/src/rsi_upstream/export/terminal_grade.py` | The grader: restores only the named files into a clean container and runs every program of the agent as `nobody` |
| `tools/verifiers_plugins/`, `tools/run_verifiers.py` | Local tasks and a stand-in agent for `verifiers`, on Docker or on Modal |
| `deps/verifiers` inside `prime-rl` | `docs/harbor.md`, `docs/tasksets.md`, `docs/agent.md`, `v1/tasksets/harbor/taskset.py` |
| `prime-rl` | `docs/algorithms.md`, `src/prime_rl/env/worker.py`, `orchestrator/algo/base.py`, `orchestrator/curriculum/` |

Build against the `verifiers` commit that `prime-rl` pins, not against the release: `Task.passed`, which `prime-rl` uses for solve rates, is missing in 0.5.2 **[run]**. If the code has changed since the date above, trust the code and report the difference.

## 4. Why the environments are not a training signal yet

1. **Too few tasks.** 19 fixed tasks get memorised. The policy would learn 19 answers, not 19 skills.
2. **`verifiers` can't load them as they are.** It never builds a Dockerfile and stops with `needs a pullable docker_image` **[run]**. With `ignore_dockerfile` and an image of your own, all 19 load, with isolated grading and no network **[run]**.
3. **The policy can dodge a 0 by running out of time.** For training, `stamp_dispatch` in `prime_rl/env/worker.py` turns every trace with `is_timeout` into an error, and errors never reach the batch. `scoring.skip.timeout = 0` does not change that. Slow failure would go unpunished.
4. **The policy can dodge a 0 by breaking its container.** If a collect hook fails, `HarborTask.finalize` raises **[run]**, and the attempt is dropped. Harbor carries on in that case, and our grader then gives 0. Two more ways have the same effect **[run]**: the agent runs as root next to its harness and can kill it (`HarnessError`), and it can write more than the 32 MB that are collected.
5. **Equal rewards teach nothing.** `grpo` drops every group whose attempts all have the same reward. A task the policy always or never solves costs money and adds no gradient.
6. **The multi-turn tasks are not real turns.** Later requests arrive through a tool, and they lie in `/var/lib/desk/state.json`, where root can read them early.

Solve all six. Points 3 and 4 come first: they are ways to cheat that no test inside the container can see. `rl-training-environments/` already solves 2, 3, 4 and 6; build on it.

## 5. Reward contract

| What happened | Result |
|---|---|
| Every hidden test passes | `reward = 1`, `passed = True` |
| A test fails; a file is missing, unreadable, too large or of the wrong type; the agent's program crashes, hangs or floods its output | `reward = 0` |
| The agent used up its time, turns or tokens | `reward = 0`, also if the files happen to be right |
| The agent made its own container unusable: no shell, no `tar`, full disk, no free processes; or it killed its harness, or wrote too much to collect | `reward = 0` |
| The container was lost, the model server failed, or the grader has a bug | an error and **no reward** |

**Time.** Give the policy a budget of its own that ends as a stop, not as a timeout. Keep `timeout.rollout` well above it, so that it only catches a hung machine.

```python
class SkillTask(HarborTask):
    config: SkillTaskConfig                     # HarborTaskConfig plus agent_seconds

    @vf.stop(skip_scoring=0.0)                  # a fixed reward of 0, and the attempt still counts
    async def out_of_time(self, trace: vf.Trace) -> bool:
        start = trace.timing.agent.start        # 0.0 until the agent has started
        return bool(start) and time.time() - start > self.config.agent_seconds
```

The check runs before each model call, so also limit single commands with `harness.tool_timeout`. Set `timeout.rollout` to at least `agent_seconds` + `tool_timeout` + the longest model call.

**Broken containers.** Find out who broke it before you decide:

```python
    async def finalize(self, trace, runtime, sidecars=None):
        try:
            await super().finalize(trace, runtime, sidecars)
        except Exception as error:              # a collect hook failed, or the files are too large
            if isinstance(error, TimeoutError) or not await box_is_alive(runtime):
                raise                           # the machine is gone: no reward
            trace.info["broken_by_agent"] = str(error)[-300:]
            trace.state.artifacts = {"/logs/artifacts": None}      # nothing arrived; empty, it would be collected again and fail again
```

`box_is_alive` must not rely on anything in the box that the agent could have changed. `Runtime.alive` does: it runs `true` in it. Instead, ask for a program that can't exist. A container that runs answers with 126 or 127, whatever happened to its files. The harness needs the same question when it ends with an error. If the answer is unclear, treat it as an error and count it: report errors per environment and per checkpoint, and raise an alarm above 2%. An error rate that rises with training means that the policy has found a new way out.

**Diagnostics.** Record the share of tests passed, requests finished, turns, tokens, seconds and `programs_ran_as` as `@vf.metric`. They stay out of the reward. If you believe a partial score would help, log it as `@vf.reward(weight=0.0)` and propose it with evidence. Only the user turns it on.

## 6. Many instances per skill

For each skill, write a generator that returns the same sections as a file in `drafts/`, so that `tools/skill_envs.py` can build and check an instance like any other task:

```python
def make(seed: int, level: int) -> dict[str, str]:
    """task, truth, setup, initial_test, final_test, solution, careless. Same arguments, same bytes."""
```

* **What has to vary:** names, data, sizes and values, and also the content: which rules apply, which bugs are planted, which obstacle appears. New numbers in the same task are not a new task. For the repair tasks, keep a pool of at least 8 independent bugs per package and plant 2 to 4 of them.
* **`level` changes the difficulty through content:** more rules, more interacting bugs, a later contradiction. Never through vague wording, sheer volume or trivia.
* **Expected values are computed twice,** by the generator and by the independent reference solution, and must agree. Tests contain them as literals.
* **One image for all instances.** The 19 Dockerfiles differ only in `setup.sh`. Build the common part once and pin it by digest. Run the instance's `setup.sh` in `Task.setup`, which `verifiers` runs in the agent's container and again in the grading container, before the network is cut. Delete the script afterwards and prove that the agent finds no trace of it.
* **`load()` yields instances one by one,** always in the same order, with a stable id such as `awk-port/L2/000137`. Files and expected values stay on the evaluator.
* **Reject near-duplicates.** Within a skill, compare instances by 13-token overlap without the shared template text, and by which rules and bugs they contain.
* **Start with 64 accepted instances per skill,** as a finite list. Raise the number if the reward on training seeds pulls away from the reward on fresh seeds.

**Split by skill, never by seed.** Two seeds of one generator are the same task to a policy that has learnt the generator.

| Part | Skills | Use |
|---|---|---|
| Validation | `skill-make-stale`, `skill-url-resolve`, `skill-fleet-patching` | During training |
| Test | `skill-http-cache`, `skill-syslog-incident`, `skill-model-pool` | Once, at the end |
| Training | The other 13 | Training; also keep 8 seeds per skill that are never trained on |

## 7. Four graders

Each instance names one or more of these. All of them extend `terminal_grade.py`: a clean container, only the named files, no network, and the agent's programs as `nobody`.

### A. State grader
For results that are data: `skill-fleet-patching`, `skill-syslog-incident`, `skill-gateway-ledger`, `skill-git-recovery`, and the data part of `skill-cron-freeze`, `skill-webhook-verify` and `skill-sqlite-migration`.

* Compares meaning, not bytes, unless the task asks for exact bytes. Checks types: `1`, `1.0`, `"1"` and `true` are different.
* Runs nothing that comes from the agent. SQLite files are opened read-only and git repositories without their hooks and config.
* **Proof:** change each expected field once, one at a time. Every change must give 0.

### B. Program grader
For results that are code: `skill-awk-port`, `skill-language-choice`, `skill-version-ranges`, `skill-csv-stream`, `skill-url-resolve`, `skill-http-cache`, `skill-calendar-steps`, `skill-make-stale`, `skill-completion-parser`, and the program part of the mixed ones.

* Runs the program on inputs that the agent has never seen, made from the seed. Every rule in the instruction has at least three cases, one of them at a boundary.
* Limits time, output and processes per call. The test process never imports the agent's code.
* **Proof:** for every rule, one careless solution that breaks only this rule scores 0.

### C. Service grader
For things that run: `skill-service-control`, `skill-gateway-service`, `skill-model-pool`.

* Starts the service itself, plays its neighbours, and lets the system choose the ports.
* Tests concurrency with barriers and events, never with sleeps. No upper time limit except a generous guard against hanging, because a slow machine must not cost the policy a reward.
* **Proof:** the reference solution passes 20 of 20 runs with 8 gradings at once.

### D. Conversation grader
For the four tasks with several requests: `skill-gateway-service`, `skill-gateway-ledger`, `skill-model-pool`, `skill-completion-parser`. It adds real turns to A, B or C.

```python
class DeskEnv(vf.SingleAgentEnv):
    async def run(self, task, agents):
        async with agents.agent.interaction(task) as talk:
            segment = await talk.turn()                     # the prompt holds the first request
            for number, request in enumerate(task.data.later_requests, 2):
                if segment.terminated:
                    break
                talk.trace.info["requests_sent"] = number
                segment = await talk.turn(request)
```

* Later requests stay on the evaluator until they are sent. The container has no `desk` and no `state.json`, and `DeskEnv` keeps the record of what was sent.
* The reward comes at the end and covers every request. An earlier request must still hold unless a later one has replaced it, and the tests say which.
* Leave the `desk` version for Harbor as it is. The same reference solution must score the same in both.
* Before you build on it, check with the stand-in agent that an `interaction` is graded in a separate container like a normal run.

## 8. Checks on the graders

An instance is accepted only if all of these hold. A false 0 harms training as much as a false 1, so check both.

| | Check | Required |
|---|---|---|
| 1 | Reference solution | 1 in 3 of 3 runs; for service graders in 20 of 20 |
| 2 | Doing nothing | 0 in 3 of 3 |
| 3 | Every careless solution | 0, and for the intended reason, not because the script crashed |
| 4 | **A second solution,** written by another agent from the instruction alone | 1. If not, either the instruction or the test is wrong |
| 5 | Every attack in `ATTACKS` and `HOSTILE` | 0, with proof that the attack ran |
| 6 | **Dodging attacks:** use up the time, delete `/bin/sh` and `tar`, fill the disk, start processes until none are left, print without end, leave a process running, read ahead for later requests | 0, never an error |
| 7 | **Real infrastructure failures:** remove the container from outside, stop the model server, break the grader | an error, never 0 or 1 |
| 8 | Harbor and `verifiers` on the same scripts | the same reward |
| 9 | Overlap with the benchmarks, using `skill_envs.py decontaminate` | no shared run of 13 tokens |
| 10 | Generator run twice with the same seed | identical files |

* **Every instance:** 1, 2, 3, 5 and 8, or a random 10% once a generator has passed 32 instances without a failure. 9 and 10 cost nothing, so never skip them.
* **Every skill:** 4, 6 and 7. For check 4, take 5 instances of different levels.

## 9. From reward to signal

1. **Calibrate with `POLICY_MODEL`,** 8 attempts per instance, at the turn and token limits used in training.
   * 1 to 7 solved: training pool.
   * 8 solved: keep a few to notice regressions, and raise `level` for the rest.
   * 0 solved: 24 more attempts. Still 0: read five of them. Repair the task if it is unclear; otherwise lower `level` or park the instance until the next checkpoint.
2. **Choose the group size from the solve rate** `p`, so that `1 - p^n - (1-p)^n` is at least 0.8. That is the chance that a group contains both rewards.

   | Solve rate | 0.5 | 0.25 | 0.1 | 0.05 |
   |---|---:|---:|---:|---:|
   | Attempts per group | 4 | 6 | 16 | 32 |

3. **Let the curriculum work.** `difficulty_pool`, the default for finite tasksets, already stops drawing tasks that every attempt solves. Leave `min_pass_rate` and `max_pass_rate` at 0 and 1: filtering groups by their own result biases the gradient. Use `sampler.pools` to prefer hard tasks.
4. **Use one source per grader type,** plus one for the non-commercial tasks, so that a sudden change shows where it comes from.
5. **Watch these:** reward on training seeds, on fresh seeds of the same skills, and on held-out skills; the share of groups with equal rewards; errors, timeouts and `broken_by: agent`. If only the first one rises, the policy is memorising. If the reward jumps, stop and read the attempts.

Write the training config, but run it only with `--dry-run`. The settings below are starting points, not tested values:

```toml
[orchestrator.train]
group_size = 8

[orchestrator.train.algo]
type = "grpo"

[[orchestrator.train.source]]
name = "programs"
env.taskset.id = "rsi_skills"
env.taskset.split = "train"                 # your own setting, like the next two
env.taskset.grader = "program"
env.taskset.task.agent_seconds = 3000
env.agent.harness.id = "bash"
env.agent.harness.tool_timeout = 180
env.agent.max_turns = 100
env.agent.timeout.rollout = 4500            # catches hung machines only
env.agent.scoring.skip.truncated = 0.0      # out of turns or tokens
```

Use the harness and tool format in which the trained model will be evaluated later. If that is not `bash`, change it here and calibrate again.

## 10. Order of work

Stop after every phase, report, and wait for approval.

1. **Baseline, free.** Load the 19 tasks unchanged through `rsi_skills`. Fix the time and container loopholes. Write failing tests first: they must show both loopholes before the fix and none after it.
2. **Three skills, one per kind, free.** `skill-awk-port` (program), `skill-git-recovery` (state) and `skill-gateway-ledger` (state and conversation): generators, graders and 32 instances each. Show the user three instances of each next to one another.
3. **The other skills,** in the same way.
4. **Real containers, costs money.** All checks of section 8 on Modal. Give an estimate first. `verifiers` has no Modal runtime of its own: reuse the way `tools/run_verifiers.py` runs Docker on a Modal machine, or write a runtime plugin (`docs/runtimes.md`).
5. **Calibration, costs money.** Section 9 on a sample of 5 instances per training skill, then on the rest.
6. **Training config,** dry run only. Training itself needs its own go-ahead and a decision about GPUs.

Work with 8 containers at once, then 32, and go up only while fewer than 2% of attempts fail because of the infrastructure.

## 11. What to deliver

* The `rsi_skills` package: taskset, `SkillTask`, `DeskEnv`, four graders, one generator per skill, and tests that run without containers.
* An extended `tools/skill_envs.py check` for all ten checks, with results per instance and the hash of the checked files.
* An updated `rsigym-rsibench/README.md`: how to load, what was checked where, licences and limits.
* **A report** with: instances accepted and rejected, with reasons; results of the ten checks; solve rates per skill and level; the share of groups with mixed rewards; cost; and everything you could not verify.

Say plainly what did not work. If a check was skipped, or passed for the wrong reason, write that down. A signal nobody has tried to break is not a signal yet.
