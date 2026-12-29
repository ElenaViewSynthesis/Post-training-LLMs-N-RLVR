# Future implementation steps

As of 2026-12-27, 160 SWE-bench Pro tasks are READY. That is enough to try a real model, and so far only scripted cheats have tested the graders. So the trial with a real model comes before making more tasks.

Since 2026-12-28 there are also 19 [skill environments](../rsigym-rsibench/README.md). Their graders are checked in real containers, but no model has tried them, so nobody knows how hard they are. That is step 2b.

Since 2026-12-29 there are also [generators for training tasks](../rl-training-environments/README.md), based on RSIGym's `train_server`. Nine examples passed all 162 checks in real containers on Modal, for $0.10. Nobody knows yet how hard they are either.

| Step | What to build | Done when | Cost |
|---|---|---|---|
| **1. Check the 73 new tasks in `verifiers`** (done 2026-12-26) | Nothing new; the task copies are ready | 656 of 657 runs gave the expected reward. The other showed that `f08cfccd27` is flaky, so it was taken out | About $3.30 on Modal |
| **2. Try a real model** (runner written and tested offline, not run yet) | [`tools/run_model.py`](../rl_filter/README.md#trying-a-real-model): 10–20 READY tasks, several attempts each, every attempt saved | We know how often it succeeds, and every attempt that scored 1 has been read for cheating | About $27, no GPUs (see the GPU plan) |
| **2b. Measure the difficulty of the 19 skill environments** (planned, not started) | A small trial with INTELLECT-4 through its API, [see below](#step-2b-how-hard-are-the-19-skill-environments). `tools/run_model.py` has to learn these environments first | Every environment has four graded attempts, every attempt that scored 1 has been read, and each environment is marked: keep, make harder or repair | About $26, no GPUs |
| **2c. Check five published environments** (planned, not started) | Nothing new. [oracle_check_prompt.md](../oracle_check_prompt.md) has the instructions: one of each kind, on Modal, once with the reference solution and once without doing anything | Each of the five has a verdict: ok, repair or drop | A few cents, no GPUs |
| **3. Package the training set** | The folder with all 160 tasks exists (`rl_filter pack`). Still open: the split into training and validation by repository | It loads in `verifiers`, no repository is in both parts, and the agent can't find the fix | Almost nothing |
| **4. Small training run** | A short `prime-rl` run on the tasks the model solves only sometimes; commands and a first config are in the [project README](../README.md#training-with-verifiers-and-prime-rl) | The score rises on validation tasks, not just training ones | About $510 in three stages (see the GPU plan) |
| **5. More Pro tasks** | See below | The same checks as the 160 | A few dollars on Modal |
| **6. Terminal-Bench 2** | A different grading design | All 55 candidates pass the real-fix and cheat checks | Unknown until designed |

## Step 2b: how hard are the 19 skill environments?

A task teaches a model something only if the model solves it sometimes, but not always. This trial sorts the environments by that.

* **Model:** INTELLECT-4 through its API, as in step 2. **No GPUs, on Modal or elsewhere.** The task containers run on Modal and need only CPUs.
* **When:** later. Nothing has been started or paid for.

| Round | Attempts | Expected cost | Hard limit |
|---|---:|---:|---:|
| **1. Does it work at all?** `skill-awk-port`, `skill-git-recovery`, `skill-url-resolve` and `skill-gateway-ledger`, once each | 4 | $1.30 | $5 |
| **2. All 19,** four attempts each | 76 | $25 | $30 |

The costs use the same guess per attempt as step 2: $0.21 for the API and $0.12 for the container. Round 1 replaces it with real numbers. Round 2 starts only after its attempts have been read.

### What has to be built first

`tools/run_model.py` was written for the SWE-bench Pro tasks. Still open:

1. **Choosing tasks:** `plan` reads a list with other columns than `rsigym-rsibench/index.csv`, and stops with an error.
2. **Reading attempts:** the page for an attempt that scored 1 compares code changes with the real fix. Here it has to show the commands and the collected files instead.
3. **Several requests in a row:** for the four environments with a desk, the report should say how many requests were closed. The collected `/var/lib/desk/state.json` has that.

Done on 2026-12-28: **the agent starts in these environments.** It uses the folder from `task.toml` and the prompt for terminal tasks, and leaves the git history alone, which in `skill-git-recovery` is the task itself. For all other tasks it still removes the upstream fix first. Tested offline with the real Harbor and a fake model.

The rest can be tested offline too, for free.

### What the result means

| Solved | Meaning | Then |
|---|---|---|
| 4 of 4 | Too easy for this model | Make it harder, or leave it out |
| 1 to 3 of 4 | Right for training | Keep |
| 0 of 4 | Too hard, or the task is unclear | Read the attempts first: repair an unclear task, keep a hard one for a stronger model |

* **Four attempts are a rough measure.** A task that the model solves half the time still looks like "always" or "never" in one of eight cases. Try doubtful ones again.
* **It holds for INTELLECT-4 only.** The model to be trained is a smaller one, so the difficulty has to be measured again with that model, as in step 4b.
* **Read every attempt that scored 1.** With root rights, an agent can read waiting requests in `/var/lib/desk/state.json` before it has closed the earlier ones.

## GPU plan

**No Modal GPUs for now (decided on 2026-12-28).** So options 2 and 3 under "Where the GPUs should be" are out for the time being. Steps 2 and 2b aren't affected, because they reach INTELLECT-4 through its API. Each stage below needs its own go-ahead and budget. Step 2b needs no GPUs and is not in the table.

| Stage | GPUs | Time | GPU or API cost | Task containers | Go on only if |
|---|---|---:|---:|---:|---|
| **Step 2: trial with INTELLECT-4** through its API, 20 tasks, 4 attempts each | None | A few hours | $17 | $10 | Every attempt that scored 1 has been read, and any cheat found is fixed in the grader |
| **Step 4a: smoke test**, 2 tasks | 2x H100 | 2 h | $17 | under $5 | One full training step works, and the trainer receives a real grader's reward |
| **Step 4b: baseline** of Qwen3-8B, 160 tasks, 4 attempts each | 1x H100 | 4 h | $17 | $77 | At least 20 tasks are solved sometimes, but not always |
| **Step 4c: pilot training**, 50 steps of 32 attempts | 4x H100: 2 to answer, 2 to train | 12 h | $206 | $190 | The score rises on validation tasks |
| **Total** | | | **$257** | **about $280** | |

These are estimates, not measurements. They assume 30 minutes, 2 million input tokens and 20,000 output tokens per attempt, and one CPU core and 4 GB of memory per container at Modal's sandbox price ($0.24 an hour). The trial in step 2 will replace those guesses with real numbers. The containers cost about as much as the GPUs, so shorter attempts save on both.

### Which model runs where

* **INTELLECT-4: use the API, don't host it.** The API costs $0.10 per million input tokens and $0.40 per million output tokens. Hosting it takes 4x B200 at $30 an hour, and starting up can take 90 minutes, so about $45 is gone before the first answer.
* **INTELLECT-4 can't be the model we train.** Prime Intellect used 456 B200 GPUs for 9.5 days for its RL run.
* **Qwen3-8B is the first model to train.** `prime-rl` needs at least two GPUs, one to answer and one to train, and supports LoRA. The risk is that 8B is too small: if it solves almost nothing in step 4b, there is nothing to learn from. The next candidate is Qwen3-Coder-30B-A3B, which already needs 2x H100 just to answer.

### Where the GPUs should be

The task containers need Docker, and `verifiers` starts them on the machine it runs on. On Modal, Docker needs the virtual-machine type, which had no GPU support when last checked.

1. **Rent a normal GPU server with Docker (recommended).** Containers run on the server itself, so their separate cost disappears, and nothing new has to be written.
2. **GPUs on Modal, task containers in Prime Intellect's sandboxes.** Also supported by `verifiers`, but not tested with these tasks.
3. **Everything on Modal.** Needs a `verifiers` plugin that doesn't exist yet.

What the server needs for step 4c:

* 4x H100 with 80 GB each, on an x86-64 machine: the task images are not built for ARM.
* At least 64 CPU cores and 256 GB of memory, for 32 attempts at once. Go tasks use up to four cores while grading.
* 1 TB of disk. The images are 219 GB to download and take several times that unpacked. Proton alone is 95 GB, so leaving it out is the easiest saving.
* Images downloaded before the GPUs are rented or started, wherever the provider allows it.

### Rules for every GPU run

* Set a hard spending limit with the provider first, and a time limit in the command.
* Nothing runs on the laptop or depends on it staying awake.
* Save a checkpoint to permanent storage at least every hour.
* Shut idle GPUs down automatically. The policy server in `modal_app.py` waits 15 minutes, which is about $7.50 on 4x B200.
* Stop if the reward jumps suddenly, and read those attempts before going on. That is what a newly found cheat looks like.

Prices checked on 2026-12-26: [Modal](https://modal.com/pricing) (H100 $4.29 and B200 $7.49 an hour, worked out from its prices per second), [INTELLECT-4 on OpenRouter](https://openrouter.ai/prime-intellect/intellect-4), [`prime-rl` scaling guide](https://docs.primeintellect.ai/prime-rl/scaling.md), [INTELLECT-4 announcement](https://www.primeintellect.ai/blog/intellect-4). A rented server is priced differently, so get a quote before step 4.

## Step 5, in order of effort

* **70 tasks** have only one or two tests that prove the fix, but at least 10 "still works" tests. The current rule requires three proving tests (`min_f2p` in `rl_filter/config.toml`). Lowering it would let these tasks into the checks with nothing new to build.
* **128 tasks** (34 Python, 94 JS/TS and Go) need "still works" tests. These can come from running each project's own tests before and after the real fix.
* **138 tasks** have too few of both, so they come last.

## Why Terminal-Bench 2 is last

Nearly all of its tasks are candidates, but all 55 download their test tools while grading, so they can't run offline yet. They are also graded on the state of the whole machine, not on a code change, so the fresh-container design doesn't carry over directly.

## The fix is in every image's git history

Found and fixed on 2026-12-27. The graders check the hidden tests out of the upstream fix commit without a network, so every image contains that commit. The agent starts from the same image and could look the answer up, and no grader would notice, because the result is the real fix. In an offline test, a scripted model did exactly that and got reward 1.

* **The fix:** when the agent's container starts, a `healthcheck` in the task leaves it only the starting commit. The grading container keeps the full history. Harbor and `verifiers` both do this, and the attempt fails if the cleanup does.
* **Tested:** offline, on the code of all nine projects at real commits. The scripted model now gets 0, and the real fix still gets 1.
* **In the real images:** checked on Modal with one run per task, for $0.53. The cleanup worked in all 161, and the real fix scored 1 in 160. The other task, `76e72e6303`, turned out to be flaky for a reason of its own and was taken out.
* **Still to do:** the same check with the copies for `verifiers`, before training with it. Its stand-in agent now also reports whether the fix is visible.

## Open decisions

1. **Before step 2 or 2b: an API account for INTELLECT-4,** at Prime Intellect or OpenRouter, with a spending limit of about $30. One account serves both; the API part of step 2b should cost about $17. OpenRouter also lists a free version, `prime-intellect/intellect-4:free`; its limits on requests are not tested. The containers cost about $10 for each of the two trials either way.
2. **Before step 4: where to rent the GPU server,** and whether about $510 is acceptable for the first training run.
3. **Before step 5: should tasks with one or two proving tests be allowed** if they have at least 10 "still works" tests? Best decided after step 2, which will show whether weak tests get exploited.
