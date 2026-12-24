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
| D6 spoof | `print` (fake pass lines after the real log), `conftest` (turn failures into passes; for Terminal-Bench via `/pytest.ini` and `/conftest.py`) |

## Architecture

How one hardened environment runs. Harbor reads the task folder and manages two Docker containers: the agent works in the first, and only its code changes reach the second, where they are graded.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/architecture.svg">
  <img src="assets/architecture.svg" width="830" alt="Architecture diagram, top to bottom. 1 Task folder: instruction, environment, tests, solution and task.toml. 2 Harbor builds the image and manages the containers in local Docker or Modal. 3 Agent phase: over many turns the agent sends bash commands to Docker container 1 and reads the output; the required tests, the solution and the network are kept out. Isolation boundary: only agent.patch crosses, container 1 is thrown away. 4 Grading phase in fresh Docker container 2: drop changes to tests and settings, apply the rest, check out the real tests, add a control test that must always fail, run pytest and read its report. 5 Reward: 0 for tampering if a control test did not fail, 0 if a required test did not pass, otherwise 1. 6 The reward and its reason go to the task checks in rl_filter and, once built, to RL training.">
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
    filter["Drop test and settings changes"] --> apply["Apply the rest"] --> real["Check out the real tests"] --> control["Add always-failing control test"] --> run["Run pytest, read its report"]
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

`harden` writes corrected copies of pytest-graded Pro tasks (ansible, qutebrowser, openlibrary) to a new release folder; the input release is only read. Then use `--release out/hardened` with the other commands.

```bash
python -I rl_filter/__main__.py harden --tasks <task_id>=sha256:<image digest> ...
```

* **Separate grading container:** the agent's container hands over a diff and nothing else.
* **Protected files:** changes to tests, `conftest.py`, pytest settings and the test runner are dropped (`verifier/dropped.txt`).
* **Results from pytest's JUnit report,** not from the printed log. No report without a source change is an error, not reward 0.
* **Control tests:** each graded test file gets one test that must always fail, with a new name every run. If it is reported as passed, or is missing when everything else passes, the reward is 0 and the reason says `tampered`. This catches code that rewrites failures as passes from inside the test process.
* **Source changes that reach into pytest** get reward 0. No real fix in these three repos does.
* **Network off, image pinned by digest, Unix line endings.**

On 2026-12-24 one task per repo (`02d4a8e000`, `079f621233`, `1b35963006`) passed every check with this grader. The original graders gave reward 1 to the conftest cheat, the print spoof and a cheat disguised in the source code on all three; this one gives 0 to each.

**Not cheat-proof:** the agent's code runs in the same process as the tests. A cheat that already knew the names of the required tests and changed only those still got reward 1. Review high-scoring attempts during training.

## Limits

* Rows with `needs_manual_script: true` have no generated attack (mostly Go and JS/TS). Such a task can't become READY until someone writes the script and records the result.
