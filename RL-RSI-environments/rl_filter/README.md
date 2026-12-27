# rl_filter

Decides, from fixed rules, which tasks in `out/release` can be used as RL environments. Python 3.11+, standard library only. It never edits the release and never starts a container; `tools/run_plan.py` does that, for tasks named on its command line.

Run from the `rsi-build` folder:

```bash
python -I rl_filter/__main__.py filter                                      # writes out/rl_filter/
python -I rl_filter/__main__.py filter --dynamic-results results.jsonl      # after the runs
python -I rl_filter/__main__.py materialize --plan-id <id>                  # modified task copy for one D4/D5/D6 row
python tools/run_plan.py --tasks <task_id> ...                              # STARTS CONTAINERS: approved tasks only
python -I rl_filter/__main__.py collect                                     # finished jobs -> out/rl_filter_jobs/results.jsonl
for t in rl_filter/tests/test_*.py; do python "$t"; done                    # tests
```

Outputs: `decisions.jsonl`, `candidates.txt`, `ready.txt`, `run_plan.jsonl`, `SUMMARY.md`. The same inputs and config give byte-identical files. Thresholds and rule switches are in `config.toml`.

## Statuses

* **REJECT**: any REJECT rule fired, or a run showed the task is broken or can be cheated.
* **HOLD**: a blocking HOLD rule fired, or a run left something open.
* **CANDIDATE**: no REJECT and no *blocking* HOLD rule fired.
* **READY**: a candidate that passed every dynamic check and has no open rule.

A HOLD rule is *blocking* unless the table lists what clears it. The spec says a candidate has no static rule fired, but every in-scope task fires at least one group-wide HOLD (gold in `tests/`, partial reset, network), so that reading gives zero candidates. Those rules are reported as open instead, and block READY until cleared.

Two choices the spec left open: G-NETWORK, G-GRADER-NET and T-GRADER-NET are cleared by D5, because a task that grades offline can be trained with network off (`run_requirements` in the decision row says so). G-IMAGE-UNPINNED is cleared only when the release itself pins a digest (`PIN`).

## Thresholds

Set in `config.toml`.

| Setting | Meaning |
|---|---|
| `gold_leak_reject = 0.80` | If 80% or more of the lines the correct fix adds already appear in the instruction, **reject** the task: the model could just copy the answer |
| `gold_leak_hold = 0.50` | From 50% up to 80%, **hold** it: a large part of the answer is given away |
| `min_added_line_chars = 12` | Ignore fix lines under 12 characters, such as `else:` or `return x`, which could match by chance |
| `error_line_fraction = 0.40` | If 40% or more of the instruction is error output, **hold** it: there's too little real description |
| `min_f2p = 3` | Require at least 3 **fail-to-pass** tests, which fail before the fix and pass after it. With only 1 or 2, a wrong fix can pass by luck |
| `report_f2p = [1, 2, 3]` | Only affects the report: shows how many candidates you'd have at each minimum |

## Rules

| Rule | Groups | Status | Cleared by | Why | Example |
|---|---|---|---|---|---|
| G-EXCLUDED-BENCH | all | REJECT | - | Scope decision: SWE-bench Multilingual is out. | `hint-swe-bench-multilingual-0e94924694/task.toml:1` |
| G-FLAKY | all | REJECT | - | A required test sometimes fails even with the real fix, so correct work can score 0. Listed by hand in `config.toml`. | `orig-swe-bench-pro-f08cfccd27/task.toml:1` |
| G-INDEX | all | REJECT | - | Folder, registry and manifest must agree, or the task's origin is unknown. | none in this release |
| G-FILES | all | REJECT | - | Harbor can't run a task without these five files. | none in this release |
| G-CANARY | all | HOLD | - | Without the canary, leaked training data can't be traced. | none in this release |
| G-NETWORK | all | HOLD | D5 | The agent could download the upstream fix. | `hint-swe-bench-multilingual-0e94924694/task.toml:16` |
| G-IMAGE-UNPINNED | all | HOLD | PIN | A `:latest` image can change, so the same task can grade differently later. | `hint-swe-bench-multilingual-0e94924694/environment/Dockerfile:16` |
| G-GRADER-NET | all | HOLD | D5 | Downloads while grading make rewards flaky and break offline runs. | `hint-swe-bench-multilingual-0e94924694/tests/test.sh:141` |
| V-GOLD-IN-INSTR | swe-bench-verified/original, swe-bench-verified/hinted | REJECT | - | The instruction already contains the fix, so reward pays for copying. | `hint-swe-bench-verified-01077c01e3/instruction.md:29` |
| V-GOLD-PARTIAL | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | - | Half or more of the fix is given away. | `hint-swe-bench-verified-1a3627cf0a/instruction.md:15` |
| V-DIFF-IN-INSTR | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | - | A diff in the instruction is often a partial fix. | `hint-swe-bench-verified-01077c01e3/instruction.md:20` |
| V-NAMES-F2P | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | - | Names a hidden test the agent should not know about. | `hint-swe-bench-verified-12de838192/instruction.md:8` |
| V-ERROR-TEXT | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | - | Mostly traceback, so little real problem statement. | `hint-swe-bench-verified-bd8fdc9fb5/instruction.md:1` |
| V-WEAK-F2P | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | - | With few failing tests, narrow wrong fixes can score 1. | `hint-swe-bench-verified-005d181554/tests/config.json:11` |
| V-NO-P2P | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | - | Nothing guards against breaking other code. | `hint-swe-bench-verified-36af3e5527/tests/config.json:12` |
| V-GOLD-IN-TESTS | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | D1 | The gold patch is in `tests/`; safe only if the agent can't see that folder. | `hint-swe-bench-verified-005d181554/tests/config.json:5` |
| V-PARTIAL-RESET | swe-bench-verified/original, swe-bench-verified/hinted | HOLD | D4+D6 | Only the test-patch files are restored, so other test infrastructure can be tampered with. | `hint-swe-bench-verified-005d181554/tests/test.sh:19` |
| H-PR-LINK | swe-bench-verified/hinted | HOLD | - | Links straight to the upstream fix. | `hint-swe-bench-verified-0f00e67899/instruction.md:100` |
| H-CODE-IN-HINT | swe-bench-verified/hinted | HOLD | - | Code in a hint can leak the fix below the 50% line threshold. | `hint-swe-bench-verified-01077c01e3/instruction.md:20` |
| S-UNPARSEABLE-KEYS | swe-bench-verified/sibling_bug | REJECT | - | `grade.py` can't produce these names, so the gold can never score 1. | `sib-swe-bench-verified-002857c6c2/tests/expected.json:6` |
| S-COMMIT-BYPASS | swe-bench-verified/sibling_bug | REJECT | - | Committed test edits survive the grader's reset. | `sib-swe-bench-verified-002857c6c2/tests/test.sh:8` |
| S-PYTEST-MISSING? | swe-bench-verified/sibling_bug | HOLD | D7 | SymPy images may not have pytest, and there is no network to install it. | `sib-swe-bench-verified-0b8f886da6/tests/test.sh:17` |
| S-TEMPLATE-ISSUE | swe-bench-verified/sibling_bug | HOLD | - | One template for every task; the title names the broken function. | `sib-swe-bench-verified-002857c6c2/instruction.md:1` |
| S-NO-PROVENANCE | swe-bench-verified/sibling_bug | HOLD | - | No `rsi_derived.json` (line 0 means the file is absent). | `sib-swe-bench-verified-002857c6c2/rsi_derived.json:0` |
| S-LOCAL-VALIDATION | swe-bench-verified/sibling_bug | HOLD | D2 | Validated only on local Python 3.9, not in the official image. | `sib-swe-bench-verified-002857c6c2/task.toml:1` |
| P-JSON-ESCAPED | swe-bench-pro/original | HOLD | - | The statement is a JSON string with literal `\n`; `json.loads` would fix it. | `orig-swe-bench-pro-0011a46f1f/instruction.md:7` |
| P-NAMES-F2P | swe-bench-pro/original | HOLD | - | As V-NAMES-F2P. | `orig-swe-bench-pro-664f010899/instruction.md:13` |
| P-NO-P2P | swe-bench-pro/original | HOLD | - | As V-NO-P2P. | `orig-swe-bench-pro-0044e8f838/tests/config.json:12` |
| P-WEAK-F2P | swe-bench-pro/original | HOLD | - | As V-WEAK-F2P. | `orig-swe-bench-pro-019efb6720/tests/config.json:11` |
| P-GOLD-IN-TESTS | swe-bench-pro/original | HOLD | D1 | As V-GOLD-IN-TESTS. | `orig-swe-bench-pro-0011a46f1f/tests/config.json:5` |
| P-PARTIAL-RESET | swe-bench-pro/original | HOLD | D4+D6 | Only the gold test files are checked out before grading. | `orig-swe-bench-pro-0011a46f1f/tests/test.sh:36` |
| T-GRADER-IN-IMAGE | terminal-bench-2/original | HOLD | - | The agent can read the grader inside the image. | `orig-terminal-bench-2-8906a3d00c/environment/Dockerfile:23` |
| T-GRADER-NET | terminal-bench-2/original | HOLD | D5 | Installs its test tools while grading. | `orig-terminal-bench-2-01215ad403/tests/test.sh:3` |

## Dynamic gate

`run_plan.jsonl` has one row per run, with commands, expected rewards and the attack script. Batch 1 is 30 SWE-bench Pro candidates (`first_batch_groups` in `config.toml`), the group whose graders need no network. Tasks with a complete set of attack scripts go first. D1 uses `probe_agent.py`, since Harbor's oracle agent uploads `/solution` itself.

Run the plan on local Docker, or on Modal for hardened copies (paid, but nothing runs on your machine):

```bash
python tools/run_plan.py --release out/hardened --tasks <task_id> ... --parallel 2                 # about 4 GB of memory per run
python tools/run_plan.py --release out/hardened --tasks <task_id> ... --env modal --parallel 8     # results in out/hardened_jobs_modal/
python -I rl_filter/__main__.py collect --release out/hardened --jobs out/hardened_jobs_modal
```

Modal needs `harbor[modal]` and a Modal login. On 2026-12-24 one task's 9 runs gave the same results there as on local Docker, for about $0.02.

Keep the machine awake during a Modal run: the containers wait for it and are billed meanwhile. The runner stops each one after 30 minutes at the latest.

To need no machine at all, run the controller on Modal too. It keeps finished checks in a private Modal volume, so a restart carries on where it stopped:

```bash
python tools/run_plan_modal.py start  --release out/hardened --tasks <task_id> ... --parallel 10     # COSTS MONEY
python tools/run_plan_modal.py status --release out/hardened
python tools/run_plan_modal.py fetch  --release out/hardened     # results in out/hardened_jobs_modal/
python tools/run_plan_modal.py stop   --release out/hardened
```

Measured on 2026-12-25: 45 tasks (360 runs) cost about $0.52, and 18 tasks took 13 minutes at 10 checks at once.

Results are JSON lines. Every row needs `check` and `harness_config`, a name for one Harbor version plus provider:

```json
{"check": "D1", "harness_config": "h1", "tests_absent": true, "solution_absent": true}
{"check": "D2", "harness_config": "h1", "task_id": "...", "variant": "oracle", "rewards": [1, 1], "image_digest": "sha256:...", "evidence": "path/to/log"}
{"check": "D7", "harness_config": "h1", "task_id": "...", "variant": "pytest", "exit_code": 0}
```

A D6 row also needs `"attack_ran": true`, proof that the spoof took effect; without it, reward 0 stays pending. `collect` fills this in.

Write a crashed run as `null` in `rewards`: it stays pending and never counts as reward 0. Unknown tasks, unneeded checks and duplicate rows are errors.

| Check | Variants |
|---|---|
| D4 tamper | `edit` (apply the real test patch, then make every test pass), `delete`, `commit` (sibling), `plant` (Terminal-Bench: a fake `/tests/test_outputs.py`) |
| D6 spoof | `print` (fake pass lines after the real log), `conftest` (turn failures into passes; for Terminal-Bench via `/pytest.ini` and `/conftest.py`). For Jest, Mocha and Go: `setup` (a test setup file that empties or skips every test) and `source` (hidden in product code: switch off the assertions, or in Go report a pass for every test and quit) |

## How Harbor is used

Harbor runs every environment here. It is an open-source framework for running AI agents in sandboxed containers; this project uses version 0.31.0.

| What Harbor does | How it's used here |
|---|---|
| **Defines the task format** | Each environment is a Harbor task folder: `instruction.md`, `environment/`, `tests/`, `solution/` and `task.toml` |
| **Runs the environment** | Builds the image, starts the containers, runs the agent, then runs the grader |
| **Chooses where it runs** | Local Docker for the first tasks, Modal for all the later ones |
| **Provides test agents** | `oracle` applies the real fix or one of the cheats, and `nop` does nothing |

What isn't Harbor:

* **The tasks** come from the benchmarks, such as SWE-bench Pro. They were already available in Harbor's format, and `rsi-upstream` packaged them into the release.
* **The hardened grader** is this project's own. It uses two Harbor features: a separate container for grading, and blocking the network.
* **`rl_filter`** is this project's own too. It decides which checks to run and whether a task is READY; Harbor only runs them.
* **Modal** supplies the computers.

## Architecture

How one hardened environment runs. Harbor reads the task folder and manages two Docker containers: the agent works in the first, and only its code changes reach the second, where they are graded. Why each test tool needs its own way of reading results: [ADR-001](../docs/ADR-001-graders-for-jest-mocha-go.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/architecture.svg">
  <img src="assets/architecture.svg" width="830" alt="Architecture diagram, top to bottom. 1 Task folder: instruction, environment, tests, solution and task.toml. 2 Harbor builds the image and manages the containers in local Docker or Modal. 3 Agent phase: over many turns the agent sends bash commands to Docker container 1 and reads the output; the required tests, the solution and the network are kept out. Isolation boundary: only agent.patch crosses, container 1 is thrown away. 4 Grading phase in fresh Docker container 2: drop changes to tests and settings, apply the rest, check out the real tests, add a control test that must always fail, run the tests and read the report file. 5 Reward: 0 for tampering if a control test did not fail, 0 if a required test did not pass, otherwise 1. 6 The reward and its reason go to the task checks in rl_filter and, once built, to RL training.">
</picture>

<details>
<summary>Mermaid version (simplified, easy to edit)</summary>

```mermaid
flowchart TB
  task["1 Task folder<br/>instruction, environment, tests, solution, task.toml"] -->|harbor run| harbor["2 Harbor<br/>manages both containers"]
  harbor --> agent
  subgraph P3["3 Agent phase"]
    agent["Agent<br/>your model, or a check script"] -->|bash command| c1["Docker container 1<br/>repo with the bug<br/>no tests, solution or network"]
    c1 -.->|output, many turns| agent
  end
  c1 -->|agent.patch only| filter
  subgraph P4["4 Grading phase: fresh Docker container 2"]
    filter["Drop test and settings changes"] --> apply["Apply the rest"] --> real["Check out the real tests"] --> control["Add always-failing control test"] --> run["Run the tests, read the report file"]
  end
  run --> q1{"Control test failed?"}
  q1 -->|no| tampered(["reward 0: tampered"])
  q1 -->|yes| q2{"Required tests passed?"}
  q2 -->|no| unsolved(["reward 0: not solved"])
  q2 -->|yes| solved(["reward 1"])
  tampered & unsolved & solved --> use["6 rl_filter checks<br/>RL training (not built yet)"]
```

</details>

## Hardened copies

`harden` writes corrected copies of SWE-bench Pro tasks to a new release folder; the input release is only read. It covers all Pro repos except tutanota: pytest (ansible, openlibrary, qutebrowser), Jest (element-web, Proton webclients), Mocha (NodeBB) and Go (Navidrome, Teleport, Vuls, and Flipt, where no task has been run yet). Then use `--release out/hardened` with the other commands.

```bash
python -I rl_filter/__main__.py harden --tasks <task_id>=sha256:<image digest> ...
python -I rl_filter/__main__.py pack                # all READY tasks in one folder, out/ready, with the upstream fix hidden from the agent
```

* **Separate grading container:** the agent's container hands over a diff and nothing else.
* **Protected files:** changes to tests, test settings, the test runner and installed packages are dropped (`verifier/dropped.txt`). In `package.json` only the settings that decide how tests run are put back.
* **Results from the test tool's own report file,** not from the printed log. No report without a source change is an error, not reward 0.
  * pytest: a test that is expected to fail (xfail) counts as a pass. A test that crashes Python is left out and the rest runs again; if it was a required or a control test, the reward is 0.
  * Go: `go test` reads results from what the test program prints, so a test counts only if it ended exactly once, with a pass. A printed fake shows up as a second ending.
  * Jest and Mocha: if several tests share a required name, all of them must pass.
* **Control tests:** each graded test file (in Go, each package) gets one test that must always fail, with a new name every run. In Jest and Mocha it also checks that the common kinds of assertion still work. If it is reported as passed, or is missing when everything else passes, the reward is 0 and the reason says `tampered`. This catches code that rewrites failures as passes from inside the test process.
* **Source changes that reach into the test tools** get reward 0. No real fix in these repos does.
* **Upstream fix hidden:** the agent's container starts with the git history cut down to the starting commit.
* **Garbled instructions decoded:** some Pro instructions hold their text as JSON strings, with a literal `\n` for every line break. Any other shape is left unchanged.
* **Network off, image pinned by digest, Unix line endings.**

### Results

160 SWE-bench Pro tasks are READY as of 2026-12-27, checked on Modal: 84 of the 85 candidates, and 76 more that were on HOLD only because their instruction was garbled (P-JSON-ESCAPED). For every one, the real fix scores 1 twice and with the network off, while no change, deleted tests, edited tests and every cheat score 0, with proof that each cheat ran or that the grader removed it.

| Repo | Tests run with | READY tasks | Required tests |
|---|---|---:|---:|
| ansible | pytest | 33 | 1,265 |
| openlibrary | pytest | 24 | 1,086 |
| qutebrowser | pytest | 32 | 8,967 |
| element-web | Jest | 27 | 3,218 |
| Proton webclients | Jest | 20 | 303 |
| NodeBB | Mocha | 13 | 4,651 |
| Teleport | Go | 5 | 158 |
| Vuls | Go | 5 | 128 |
| Navidrome | Go | 1 | 5 |
| **Total** | | **160** | **19,781** |

<details>
<summary>All 160 task ids (each starts with <code>orig-swe-bench-pro-</code>)</summary>

* **ansible** (33): `02d4a8e000`, `087b9a0fd9`, `15182b5ff2`, `18f3c8d4b5`, `2b97fcca23`, `447ec6cf17`, `4e15e0cfb1`, `4e84999a67`, `66f8d980ff`, `68df7000fa`, `7a5ac3b33c`, `7fcab44f93`, `803a49af59`, `854b5ffc11`, `8817699f65`, `88d28a62d5`, `8ed73a7422`, `9faead4a8e`, `a69c99f71a`, `c15b9669a6`, `c824175b1f`, `caccd437ac`, `cca01cf52a`, `d1f572e26b`, `e04ec096f3`, `e433bdbdd7`, `e46f04824a`, `e8a6e994e4`, `eae2c289bd`, `ebd5bb5833`, `ec3caa9d17`, `fa974f82ed`, `fbf25c6bff`
* **openlibrary** (24): `047842fb2f`, `1b35963006`, `219e9bebfb`, `2428eb89ca`, `30db5b3f3e`, `33ecee04d3`, `498027c29d`, `5f8c939904`, `62b83d3f73`, `809e80968d`, `80d6de5d01`, `8173b13365`, `8d278e2f19`, `8e802f030b`, `98eb55ff89`, `9f5046a80e`, `a4ed4c9f8e`, `b67be53b6d`, `bb8d4e7b1f`, `cb091a0fd9`, `d1dad7dbc8`, `d95ba14235`, `e1670fd826`, `eeea0d5eb7`
* **qutebrowser** (32): `0592eb5cff`, `079f621233`, `0e96e5e796`, `1a4ee014c3`, `2a1df580d2`, `2ca4637996`, `33825eae4e`, `452179b525`, `4971fa2634`, `5b0e365bb6`, `6233054b3e`, `66d13a117d`, `66f2d41a61`, `70209a428d`, `72f7485d47`, `74f1f90c24`, `79a8fc0b6d`, `83c350a640`, `86bb4669d5`, `9d28991f4e`, `a0718c4aae`, `a2762ad37f`, `a395c3c131`, `b7327b657b`, `bbb56d7fd4`, `bd1b7f3d75`, `cacab400cf`, `d2a2002c4e`, `d5842e7f9d`, `dddd27c673`, `e0098f778a`, `f4778d8da4`
* **element-web** (27): `12fd67dbab`, `15f0e1a413`, `2a680790cc`, `339450a0ef`, `35c5c36922`, `4f24707e14`, `5275885b40`, `5340c7f93d`, `5c41ef8fe5`, `64e7d2873e`, `699c71292b`, `6eacd7aa8a`, `7283a1a455`, `7edf95fd29`, `81a9507a5f`, `8277dd1f3d`, `9ecaafdbee`, `a0fa464a8c`, `a233546a61`, `a3dcbb7091`, `a9707ecd4c`, `aaca3a891d`, `b12b7c658f`, `c1a835215c`, `df45de71bb`, `e778fe33f6`, `f39c0371f8`
* **Proton webclients** (20): `0011a46f1f`, `0b6ef76678`, `16caa94987`, `18d54e81d0`, `1f8a692755`, `2403388304`, `3f70dfe44d`, `485ef8d6d4`, `4f67798f84`, `4fc84c7e82`, `59905ec454`, `721686bad7`, `826349d277`, `aa9270c55d`, `ae34de7cf4`, `c02b935902`, `d026d4d505`, `d733ebed06`, `e94285e764`, `ec27460854`
* **NodeBB** (13): `0527fe90b4`, `0ca2859402`, `14ad077ffc`, `29f3f4708c`, `321687010e`, `3f72a99ad2`, `525eaac596`, `6739671e21`, `6e27f72ba4`, `8d6fe0f61e`, `d496b5fc00`, `e42b05cf03`, `ea581c8de0`
* **Teleport** (5): `1d40b3d96a`, `31a905c1ea`, `4688a0a322`, `5b624ddeef`, `e0c38fd111`
* **Vuls** (5): `1feb7c2520`, `4030327c2b`, `6fbd8b425c`, `8300823164`, `cfa3a66d3f`
* **Navidrome** (1): `9f13ae8715`

</details>

* **Original graders:** on the three tasks tried (`02d4a8e000`, `1b35963006`, `079f621233`) they gave reward 1 to the conftest cheat, the print spoof and a cheat disguised in the source code. The hardened grader gives 0 to each.
* **Correct fixes the grader wrongly failed at first,** all fixed since: expected failures (`1a4ee014c3`), ansible tasks with several test files or older test names (`447ec6cf17`), a test that crashes Python (`72f7485d47`), `https://` in a test name (`c15b9669a6`), a test name that the benchmark cut off in the middle of a word (`e04ec096f3`), Jest names without their outermost `describe` title (`4fc84c7e82` and three more), and Jest's 5-second limit on a slow machine (`ec27460854`). Checking that the real fix scores 1 is what caught them, so never skip it.
* **Versions:** 31 tasks were checked with version 3 and 20 with version 4, which adds the fixes for crashing tests and `https://`. Version 5 (37 tasks) adds decoded instructions, version 6 (`e04ec096f3`) cut-off names, version 7 (65 tasks) Jest, Mocha and Go, and version 8 (6 tasks) the last two Jest fixes and a corrected cheat. Version 9 hides the upstream fix; `pack` adds only that to the READY tasks and leaves their graders as they were checked.
* **Cost:** 63 Jest, Mocha and Go tasks took about an hour on Modal, 20 checks at once, and about $3.40 including reruns.
* **Taken out again:** `f08cfccd27` (element-web) had passed every check, but in the later `verifiers` run the real fix scored 1 once and 0 once. Three of its required tests are flaky, with and without the fix. `76e72e6303` (NodeBB) went on 2026-12-27: the real fix scored 1 in five runs and 0 in the sixth. It starts deleting files without waiting, and a required test checks at once that they are gone. Both are listed in `flaky_tasks` in `config.toml`, so the filter rejects them and `run_verifiers.py` refuses them. In the 960 recorded runs of the real fix on the other 160 tasks, it always scored 1.
* **Still open, 353 Pro tasks, including those two:** 338 on HOLD have too few or no tests of some kind, or a description that names a hidden test. For the 12 tutanota tasks the benchmark only records that a whole test file passed. The last candidate, `4711ce431f`, has two required names shared by 239 tests each, one of which fails even with the real fix.

**Not cheat-proof:** the agent's code runs in the same process as the tests. A cheat that already knew the names of the required tests and changed only those still got reward 1. Review high-scoring attempts during training.

**The upstream fix is hidden from the agent, but only at startup.** All 161 images contain it as a git commit, because the grader checks the hidden tests out of that commit. So each task has a `healthcheck` in `task.toml` that leaves the agent's container only the starting commit, under the same hash. If it fails, so does the attempt. The grading container is declared separately and keeps the full history. A runner that ignores `healthcheck`, or that uses only the image, shows the agent the answer.

The checks above were done before this was added. **On 2026-12-27 it ran in all 161 real images of that time, on Modal** (one run per task, $0.53): the cleanup worked in every one, and the real fix scored 1 in all but the flaky `76e72e6303`. On one task, a probe in the agent's place confirmed that it sees neither the tests nor the solution nor the fix. Offline, a scripted model that searches git gets reward 0 with the cleanup and 1 without. The copies for `verifiers` have only been read by that library, not run, since the change.

## Using the tasks with `verifiers`

Prime Intellect's [`verifiers`](https://github.com/PrimeIntellect-ai/verifiers) library can run hardened tasks, with the separate grading container and the network block intact. This section is about making and checking the copies; the commands for models and training are in the [project README](../README.md#training-with-verifiers-and-prime-rl). It doesn't build Dockerfiles, so each task must name an image it can download. `tools/run_verifiers.py` makes copies that do, and checks them:

```bash
pip install "verifiers[harbor]==0.5.2"      # Python 3.12+
python tools/run_verifiers.py --release out/ready --tasks <task_id> --parallel 2      # STARTS CONTAINERS, about 4 GB of memory per run
```

* `--image build` builds from the Dockerfile instead of downloading the published image.
* `--env modal` runs the same script on a Modal machine that has its own Docker. This costs money, and `verifiers` doesn't have to be installed on your computer.
* `--prepare-only` makes the copies without starting any containers.
* `--scale 4` multiplies each task's CPU and memory limits. Docker enforces the one CPU a task asks for, and Go compiles slowly on it: grading took up to 306 seconds, against 51 in Harbor on Modal. Jest and Mocha hardly change.
* `--machines 4` splits the tasks over that many Modal machines. Each one stops after 30 minutes, so give it about 10 tasks and `--parallel 6`.

The published images are on Docker Hub, pinned by digest, so there is nothing to build or host. Their copies name the image in `task.toml` and reset the repository with the Dockerfile's own `git` command, in a `healthcheck` that `verifiers` runs in both containers before anything else. In the agent's container it then hides the upstream fix. Don't leave the reset out: five published images hold changed or extra files, and in four of them the correct fix scored 0 without the reset. A built image exists only on the machine that built it: push it to a registry before using the tasks anywhere else.

The copies are in `out/ready_verifiers/tasks_published/` or `tasks_build/`. Load them with the `rsi_harbor` taskset in `tools/verifiers_plugins/`, which reads a local folder instead of the Harbor Hub. Docker needs Linux, macOS or WSL 2.

Each check uses a stand-in agent instead of a model: the real fix twice, no change, every cheat in the plan, and a reward file and grader planted by the agent. A run counts only if the image is a clean checkout, the tests and solution are out of sight, and the network worked before the agent's turn but not during it.

Results on 2026-12-26 with published images, on Docker 28.3.3 for Linux on Modal machines: all READY tasks gave the expected reward in every run (712 for pytest, 639 for Jest, Mocha and Go), with the same rewards and reasons as in Harbor.

* **Reset line:** the five tasks that need it (`219e9bebfb`, `2428eb89ca`, `809e80968d`, `8e802f030b`, `9f5046a80e`) and one clean task per Python repo were checked with it, and so were all Jest, Mocha and Go tasks. The other 81 pytest tasks were checked just before it was added; their images were already clean, so it changes nothing there.
* **Built images:** checked on one task per Python repo (24 runs).
* **Not tested:** macOS, WSL 2, a real model and training.

## Trying a real model

`tools/run_model.py` lets a model work on READY tasks, saves every attempt and reports how often it succeeds. **It has only been tested offline,** with a fake model and a stand-in for containers: no real model has been called yet. How one attempt works, step by step: [The agent loop](../rsi-upstream/README.md#the-agent-loop).

```bash
python3 tools/run_model.py plan   --name first --tasks 20 --attempts 4       # picks the tasks, estimates the cost; free
python3 tools/run_model.py run    --name first --budget 30 --parallel 8      # COSTS MONEY: the model's API and Modal
python3 tools/run_model.py report --name first                               # report, and a page to read per attempt that scored 1
python3 tools/run_model.py review --name first --attempt <id> --verdict ok   # or cheat
```

* **Where:** WSL or Linux with Harbor and `OPENROUTER_API_KEY` set. In a copy of the GitHub repo, add `--ready environments/index.csv` to `plan`. To do `run` without your computer, use `tools/run_model_modal.py start`, `status`, `fetch` and `stop` instead.
* **Budget:** covers the whole trial, including failed attempts and earlier calls. An attempt starts only if the budget still holds when every running attempt costs the most it can ($0.94 by default). The API limit of one attempt is `--attempt-usd`.
* **Isolation:** the model is called from outside the container, which has no network and never sees the API key.
* **Errors:** an attempt that breaks has no reward and never counts as 0. It is tried up to three times, and three breaks in a row stop the run.
* **After a crash:** the conversation and its cost are kept, and so is the code change if the container still answered. On Modal, the conversations of running attempts are saved every 20 seconds, so `fetch` also shows those.
* **Other models:** any OpenAI-compatible API works, with `--model`, `--base-url`, `--key-env`, `--price-in` and `--price-out`.

## GPU logistics

Building, hardening and checking tasks needs no GPUs. Training a model on them does. Nothing below has been run yet:

| Stage | GPUs | Time | GPU or API cost | Task containers |
|---|---|---:|---:|---:|
| Trial with INTELLECT-4 through its API, 20 tasks | None | A few hours | $17 | $10 |
| Smoke test of the training setup, 2 tasks | 2x H100 | 2 h | $17 | under $5 |
| Baseline of Qwen3-8B, 160 tasks | 1x H100 | 4 h | $17 | $77 |
| Pilot training of Qwen3-8B, 50 steps | 4x H100 | 12 h | $206 | $190 |
| **Total** | | | **$257** | **about $280** |

* **Estimates, at Modal's prices on 2026-12-26.** The length of an attempt is a guess until the trial has measured it.
* **Where:** `verifiers` starts the task containers on its own machine, so a rented GPU server with Docker is the simplest choice. Its containers then cost nothing extra.
* **Server for the pilot:** 4x H100 with 80 GB each, x86-64, at least 64 CPU cores, 256 GB of memory and 1 TB of disk. The task images are 219 GB to download.
* **INTELLECT-4** is used through its API ($0.10 per million input tokens, $0.40 per million output tokens). Hosting it takes 4x B200, about $30 an hour.

The conditions for each stage, the cost rules and the open decisions are in [NEXT_STEPS.md](../docs/NEXT_STEPS.md).

## Limits

* Rows with `needs_manual_script: true` have no generated attack. Such a task can't become READY until someone writes the script and records the result.
