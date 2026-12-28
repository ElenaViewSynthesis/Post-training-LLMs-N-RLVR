# rsi-upstream

Synthetic SWE, terminal, and RSI research-agent data built from the **upstream sources** of three
recursive-self-improvement benchmark releases: RSIGym, RSIBench-Data, and Gödel Forest (all from
evolvent-ai). Generation, rollouts and serving run on Modal with open models (vLLM or SGLang). Every
task, trajectory and SFT row has to pass a decontamination gate built from those benchmarks' own
eval sets.

## Why "upstream" and not "the benchmark data"

None of the three releases lets you turn their eval tasks into training data:

* **RSIBench-Data** forbids copying, transforming, filtering, distilling or otherwise deriving
  training records from benchmark tasks or artifacts. Its base-model run directory is treated as
  an eval artifact. Each benchmark profile names an allowlist of **seed factories** instead.
* **RSIGym**'s Data track forbids checkpoints trained on eval data or anything derived from it, and
  also forbids training on existing agent trajectories or SFT data. Its post-run audit checks
  13-gram overlap against the full eval sets.
* **Gödel Forest** releases no data. What it does release is a *search procedure* over
  data-generation programs, plus ledger templates.

So this package goes one level up the data supply chain. It takes the sources the benchmarks
sanctioned, the generation loop Gödel Forest introduced, and the task format and audit RSIGym
uses. It uses the eval sets only to *exclude* things.

A second mode, **benchmark-derived** (`rsi_upstream/augment`, see the section below), does build
training tasks from the benchmark items themselves, for handing back to the RSIBench-Data and RSIGym
authors and for training a model whose scores are then reported on a held-out split only.

| Release (commit) | What we take | How it is used here |
|---|---|---|
| RSIBench-Data `4c80761` (CC BY-NC 4.0) | Seed-factory allowlist (SWE-smith, SWE-Gym, swe-factory, endless-terminals, tmax); messages-JSONL format and validator rules; vendored eval subsets | Seed adapters (`sources/`); export format (`export/sft.py`); decontam index |
| RSIGym `c2cc090` (CC BY-NC 4.0) | Audit reference sets: SWE-bench Verified 500, SWE-bench Pro 731, Terminal-Bench 2 89, SkillsBench 87, GPQA Diamond 198, AIME 2024/25 60. 13-gram audit recipe. Data-track task shape (`key.json` lock, separate verifier, artifacts) | Decontam index (`decontam/`); RSI meta-tasks (`meta/rsi_tasks.py`) |
| Gödel Forest `5b56375` (no license file) | K-worker forest, persistent trees, read-evolve-publish memory with leaderboard and lessons | `forest/` (re-implemented; no code copied) |
| SWE-smith `9b74ac0` (MIT) | 133 Python repo profiles with Docker Hub images; procedural-bug recipe | `data/swe_smith_python_repos.json`; `synth/swe_mutate.py` |
| endless-terminals (Apache-2.0), tmax | Privileged-truth plus initial/final-state test pattern; compositional task axes | `synth/terminal_gen.py` (own taxonomy) |

## Pipeline

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/pipeline-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/pipeline.svg">
  <img src="assets/pipeline.svg" width="830" alt="Pipeline diagram, top to bottom. 1 Tasks: imported seeds, mutated repos, terminal tasks (up to 2 repair rounds) and benchmark-derived tasks become JSONL task bundles. 2 Decontamination: a task gate checks them against an index of benchmark eval sets and drops failures. 3 Rollouts: the policy model tries each task 4 times, a verifier runs the tests for a 0 or 1 reward, and a second gate tags each trajectory. 4 Exports: task bundles become train, dev and sealed splits with a meta-task, and Harbor RL environments; solved trajectories become SFT data. 5 Data search loop: propose a config, screen it, roll out, train a Qwen3-8B probe, score it on dev, and feed the result back through shared memory. 6 Research-agent level: meta-task scoring on the sealed split, and research traces from the search logs.">
</picture>

<details>
<summary>Mermaid version (simplified, easy to edit)</summary>

```mermaid
flowchart TB
  subgraph P1["1 Tasks"]
    seeds["Import seeds<br/>swe-seeds"]
    mutate["Mutate repos<br/>--stage mutate"]
    term["Terminal tasks<br/>--stage terminal"]
    bench["Benchmark-derived<br/>bench-derive"]
  end
  subgraph P2["2 Decontamination"]
    index["Eval-set index<br/>--stage index"]
    gate{"Task gate"}
  end
  subgraph P3["3 Rollouts and rewards"]
    roll["Rollouts<br/>policy model, k = 4"] -->|patch or state| verify["Verifier<br/>runs tests"]
    verify -->|reward 0 or 1| tgate{"Trajectory gate"}
  end
  subgraph P4["4 Exports"]
    meta["Split and meta-task<br/>meta-build"]
    harbor["RL environments<br/>export-harbor"]
    sft["SFT data<br/>export-sft"]
  end
  subgraph P5["5 Data search loop (run_forest.py)"]
    propose["Propose config<br/>policy model"] -->|config| screen{"Screen<br/>24 tasks"}
    screen -->|pass| froll["Roll out<br/>keep solved"]
    froll -->|SFT rows| train["Train probe<br/>Qwen3-8B LoRA"]
    train -->|LoRA| score["Score on dev"]
    score -.->|utility and lesson| memory[("Shared memory")]
    screen -.->|fail: pruned| memory
    memory -.->|what worked| propose
  end
  subgraph P6["6 Research-agent level"]
    scoring["Meta-task scoring<br/>modal_app.py services"]
    traces["Research traces<br/>build_research_traces"]
  end
  term -.->|up to 2 repairs| term
  seeds & mutate & term & bench -->|bundles| gate
  index --> gate
  gate -->|fail| dropped(["dropped"])
  gate -->|clean bundles| roll
  gate -->|same bundles| meta
  gate -->|same bundles| harbor
  tgate -->|trajectories.jsonl| sft
  meta -->|train pool and dev split| propose
  meta -->|meta-task and sealed split| scoring
  memory -->|forest logs| traces
```

</details>

## The agent loop

`agent/loop.py` lets a model work on one task. The model writes a command, the sandbox runs it, and the real output goes
back as the next message, until the model submits or reaches a limit. The picture shows the loop inside Harbor, as
[`tools/run_model.py`](../tools/run_model.py) uses it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/agent-loop-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/agent-loop.svg">
  <img src="assets/agent-loop.svg" width="740" alt="One attempt of a model at a task, in 12 numbered steps that the list below explains. run_model.py starts Harbor. Harbor prepares container 1 and runs ModelAgent outside of it. There, AgentLoop asks the model API through MeteredClient and runs each command in container 1 through HarborSandbox. Harbor then collects the code change, grades it in a clean container 2 and saves the result. The conversation and its cost are saved while the attempt runs.">
</picture>

**Interactive version:** the Claude artifact [Agent loop in Harbor](https://claude.ai/artifact/4C9cj2BqvWm7o8T2NCeqGi) goes
through every action and shows what happens when something goes wrong. The same page is in
[`assets/agent-loop.html`](assets/agent-loop.html). GitHub only shows its source, so download the file and open it in a browser.

1. **harbor run.** `run_model.py` starts an attempt only if the budget covers the most that it and all running attempts can
   still cost.
2. **Start, hide the fix.** Harbor starts container 1 without a network. The task's healthcheck cuts the git history down to
   the starting commit, because the original also holds the fix.
3. **Run agent.** Harbor calls `ModelAgent.run()`, which hands the task to the loop.
4. **Request.** `MeteredClient` saves the new messages and assumes the longest possible answer. If that could pass the
   attempt's spending limit, nothing is sent.
5. **Reply.** The reply, its tokens and its price are saved, and the loop takes out the one command. If there isn't exactly
   one, the model gets an error message instead of step 6.
6. **Command.** Harbor's `environment.exec` runs it in a fresh shell, for at most 180 seconds. The working directory carries
   over from the last command.
7. **Output.** It becomes the next message; of long output, only the first and last 5,000 characters. Steps 4 to 7 repeat.
8. **Git diff.** Harbor collects the code change as `agent.patch` and throws container 1 away.
9. **Patch.** A clean container 2 gets the patch and the tests.
10. **Reward.** The grader drops changes to tests and test settings, runs the benchmark's own tests and gives 1 or 0.
11. **result.json.** Harbor saves the reward, or the error if something broke.
12. **attempt.json.** `run_model.py` sums up the attempt. After a crash there is no reward, and the attempt is done again, up
    to three times.

### How an attempt ends

A limit is a normal end: the code is graded as it stands. The limits below are the defaults of `run_model.py`.

| `exit_reason` | When | Result |
|---|---|---|
| `submitted` | The model sends the submit command | Graded |
| `step_limit` | 100 replies | Graded |
| `time_limit`, `wall_clock` | 40 minutes | Graded |
| `cost_limit` | The next request could bring the attempt above $0.50 | Graded |
| `format_errors` | Three replies in a row without exactly one command | Graded |
| `context_full` | The conversation is too long for the model | Graded |
| `error` | The API refuses, or the container is lost | No reward, done again |
| `cancelled` | Harbor's own time limit, 50 minutes | No reward, done again |

### With and without Harbor

`rsi-upstream rollout` runs the same loop without Harbor. It doesn't have the protections that `run_model.py` adds:

| | `rsi-upstream rollout` | `tools/run_model.py` |
|---|---|---|
| Containers | This package's own local, Docker or Modal sandbox | Harbor's |
| Spending limit | None | For each attempt and for the whole trial |
| After a crash | Only the error is kept | The conversation and its cost are kept, and the code change if the container still answers |
| On Modal | Results are written when all shards are done | Conversations of running attempts are saved every 20 seconds |

## Quickstart (Modal)

```bash
pip install -e '.[modal,hf,tok,dev]'
modal secret create rsi-upstream RSI_LLM_API_KEY=... HF_TOKEN=... RSI_SERVICES_KEY=... RSI_SCORER_VERIFIER_KEY=...

# 0. serve the policy model (default PrimeIntellect/INTELLECT-4 on 4xB200; POLICY_PRESETS sets image, GPUs and flags)
modal deploy modal_app.py
#    alternatives: RSI_POLICY_MODEL=reflection/Beam-1.0-501B-A23B-NVFP4 (4xB200)
#                  RSI_POLICY_MODEL=Qwen/Qwen3-Coder-30B-A3B-Instruct   (2xH100, much cheaper)
POLICY=https://<workspace>--rsi-upstream-policy.modal.run/v1

# 1. decontam index: cl100k/13 (RSIGym-identical) + SWE-bench Multilingual full set from the Hub
modal run modal_app.py --stage index

# 2. check an environment image, then mutate SWE-smith repos (eval repos excluded automatically)
modal run modal_app.py::probe_image --image swebench/swesmith.x86_64.andialbrecht_1776_sqlparse.e57923b3
modal run modal_app.py --stage mutate --repos 20 --base-url $POLICY       # issues written by the open model

# 3. upstream instances: SWE-smith / SWE-Gym from the Hub, gated
rsi-upstream swe-seeds --source swe-smith --hf SWE-bench/SWE-smith --limit 5000 --index out/decontam_index --out out/smith.jsonl
rsi-upstream swe-seeds --source swe-gym --hf SWE-Gym/SWE-Gym --image-template '<org>/sweb.eval.x86_64.{instance_id}' \
    --index out/decontam_index --out out/gym.jsonl

# 4. terminal tasks (drafted by the open model, kept only if they execute correctly; --repos = tasks to attempt)
modal run modal_app.py --stage terminal --repos 400 --shards 16 --base-url $POLICY

# 5. rollouts -> verified trajectories (k samples per task, pass rates for RL filtering)
modal run modal_app.py --stage rollout --tasks out/swe_tasks.jsonl --base-url $POLICY --k 4

# 6. exports
rsi-upstream export-sft --tasks out/swe_tasks.jsonl --trajs out/trajectories.jsonl --index out/decontam_index \
    --style prime-rl --out out/sft_swe.prime_rl.jsonl
rsi-upstream export-harbor --tasks out/swe_tasks.jsonl --out out/harbor_swe --image-registry ghcr.io/<you>/rsi-upstream
bash scripts/build_push_images.sh out/harbor_swe/images.json 8     # verifiers needs pullable images

# 7. RSI level: split the tasks (needs 3+ repos) and write the meta-task, then forest search over data configs
#    (--dev takes dev_full.jsonl: the meta-task's own dev.jsonl has no tests to score with)
rsi-upstream meta-build --tasks out/swe_tasks.jsonl --name swe-v0 --target-model Qwen/Qwen3-8B --out out/meta
python scripts/run_forest.py --family swe --pool out/meta/meta-swe-v0/environment/train_pool.jsonl \
    --dev out/meta/_scorer_private/swe-v0/dev_full.jsonl --policy-url $POLICY --out out/forest
```

The SWE stages also run on your own machine with `--sandbox docker`, using pullable SWE-smith
images. Terminal tasks need their apt packages baked into the image, which Modal does at build time.
`--sandbox local --allow-unsafe-local` is for trusted scripted tests only, because it runs commands
on the host.

### GPUs and cost of a forest search

Estimate for step 7 with the default settings, at Modal's list prices on 2026-12-23. No full search has been run yet.

| Server | GPUs | Price per hour | Cost over 16 hours |
|---|---|---:|---:|
| Policy model (INTELLECT-4), 1 copy | 4x B200 | $30 | $480 |
| Policy model (INTELLECT-4), 6 copies | 24x B200 | $180 | $2,880 |
| Probe (Qwen3-8B), training and testing | up to 3x H100, one per worker | $13 | $205 |
| **Total with 1 policy copy** | **up to 7** | **$43** | **about $700** |
| **Total with 6 policy copies** | **up to 27** | **$193** | **about $3,100** |

One policy copy takes 64 requests at a time and three workers can send up to 384, so Modal may start up to 6 copies;
`modal_app.py` sets no limit. No new config starts after 16 hours, but one already running finishes. Startup (up to 90
minutes) and CPU sandboxes are not included.

## Benchmark-derived mode (`rsi_upstream/augment`)

Training tasks derived from the evaluation items RSIBench-Data and RSIGym package (SWE-bench
Verified, Pro and Multilingual through Harbor, and Terminal-Bench 2). This data is contaminated by
design for the items it derives from, so the mode is built around keeping some scores clean:

1. **Split first.** The official eval subsets (RSIBench-Data's seed-23 samples of 100 for each SWE
   benchmark; RSIGym samples the same sets) are held out. Terminal-Bench 2 is evaluated in full by
   both, so a stratified third of each category is held out instead. Tasks with encrypted payloads
   are excluded and never opened. `split_manifest.json` records every item's split and the reason.
2. **Derive only from the derive split.**
   * `original`: the benchmark task as an RL environment, graded by its own Harbor `test.sh`.
   * `hinted`: the same task with the issue thread's hints appended (an easier curriculum rung).
   * `sibling_bug`: a new bug in the item's *fixed* state (gold patch and test patch applied, then an
     AST mutation in a file the gold patch touches). It is kept only if it breaks at least one of the
     item's own tests while others still pass, and its gold fix (the reversed mutation) scores 1 in a
     fresh sandbox. The answer differs from the benchmark item's.
   * `issue_rewrite` and Terminal-Bench `reparam_variant`: need a served model (Modal stages below).
3. **Gate everything against the holdout.** Canonical ids plus n-gram overlap with the holdout
   items' answer-bearing text: problem statements, hints, requirements and interfaces, the added
   lines of gold and test patches, and Terminal-Bench instructions, solutions and tests. The repo
   policy is `allow`, because the same repositories are in both splits. Trajectories and SFT rows go
   through the same gate (`--index release/holdout_index --repo-policy allow`).
4. **Canaries.** Source canary GUIDs are kept verbatim, and every derived record and task dir also
   carries a release canary GUID (`CANARY.txt`), so the data can be filtered out of other corpora.

```bash
scripts/fetch_benchmarks.sh /data/bench                  # pinned commits; ~1 min, blobless sparse clones
rsi-upstream bench-derive --sources /data/bench/sources.json --out out/release \
    [--extra siblings.jsonl ...] [--release-canary GUID] [--image-registry ghcr.io/<you>/rsi-derived]
# needs pullable images for verifiers/prime-rl: add --image-registry, then scripts/build_push_images.sh

# Modal (upload the release first: modal volume put rsi-upstream-data out/release release)
modal run modal_app.py --stage bench-siblings --tasks /data/bench/sources.json --repos 400 --n-candidates 24 [--base-url $POLICY]
modal run modal_app.py --stage bench-rewrites --tasks /data/bench/sources.json --repos 1231 --base-url $POLICY
modal run modal_app.py --stage bench-tb-variants --tasks /data/bench/sources.json --repos 59 --base-url $POLICY
rsi-upstream bench-derive ... --extra out/derived_siblings.jsonl out/derived_rewrites.jsonl out/derived_tb_variants.jsonl
modal run modal_app.py --stage rollout --tasks out/release/derived_tasks.jsonl --base-url $POLICY --k 4   # holdout gate
rsi-upstream export-sft --tasks out/release/derived_tasks.jsonl --trajs out/trajectories.jsonl \
    --index out/release/holdout_index --repo-policy allow --style prime-rl --out out/sft_derived.prime_rl.jsonl
```

Grading. Originals keep the benchmark's own grader. The SWE-bench Verified and Multilingual
graders run `uv run parser.py`, which fetches `swebench` at verification time. The image build
pre-resolves that same script header, so verification runs offline with `UV_OFFLINE=1` (checked
here: the cached parser env runs with the network cut). Agent sandboxes for SWE tasks are offline;
otherwise the upstream fix is one `git fetch` away. Terminal-Bench 2 originals keep their default
public network, as upstream.

Scores. A model trained on this data has clean held-out scores only on the holdout split. Derive-split
and full-benchmark scores are contaminated, and are not valid RSIBench-Data or RSIGym submissions:
both forbid training on eval items or data derived from them.

Rebuilds are deterministic: from freshly fetched sources, `bench-derive` with the same `--extra`
files and canary reproduced this build's release byte for byte (11,917 files under `harbor/`). Since then the graders
of the 76 sibling tasks have changed (separate grading container), so a rebuild differs in those.

## Decontamination (`rsi_upstream/decontam`)

Three checks. A record must pass all three:

1. **Canonical keys.** Instance ids normalised across formats (`swe-bench/…`, `instance_…`), PR keys
   (`owner/repo#N`), `repo@commit`, and Terminal-Bench task names. This is the only check Gödel
   Forest uses, and on its own it misses repackaged items.
2. **Repository policy.** `exclude` (the default) drops anything from a repo that hosts eval items.
   This matters: SWE-smith's profiles include `pallets/flask` and `sympy/sympy`, which are SWE-bench
   Verified repos. `file_guard` keeps the repo but drops records that touch a file touched by an
   eval gold patch or test patch. `allow` skips the check.
3. **N-gram overlap**, using RSIGym's recipe (normalise, cl100k, 13-grams). When cl100k is
   unavailable it falls back to whitespace 10-grams, and the tokenizer is recorded in every report.
   N-grams shared across eval items count as scaffolding and are ignored. Near-duplicate items that
   appear under different ids are folded together first, so their shared text is not mistaken for
   scaffolding.

Index built here from the two releases, with the offline fallback tokenizer: 1,784 eval items and
3.07M n-grams. Every original item is accounted for:

* SWE-bench Verified 500, SWE-bench Pro 731, Terminal-Bench 2 89, SkillsBench 87, GPQA 198,
  AIME 2024/25 60, AIME 2026 30 and SWE-bench Multilingual 100.
* 101 cross-source copies under different ids were folded onto their originals: RSIBench-Data's
  100 GPQA tasks and one Terminal-Bench task.
* 11 pairs of distinct but near-identical items were also folded (8 SWE-Pro, 2 SkillsBench,
  1 Terminal-Bench). This only makes the gate stricter.

The default threshold is **fail when a record shares more than 7 n-grams with one eval item**. On
that index:

* the false-positive rate was 0.2% over 473 non-eval Python files from the seed factories (maximum
  9 shared n-grams, p99 4);
* recall was 98.0% on SWE-bench Verified problem statements and Terminal-Bench 2 instructions with
  10% of their words replaced, and 99.3% with 4% replaced.

Re-run `scripts/calibrate_gate.py` after rebuilding with cl100k. Use `--max-shared-ngrams 0` for
strict mode. Paraphrases are out of reach of any n-gram check. The repo policy and the group-disjoint
splits are the defence against those.

## Families

**SWE** (`synth/swe_mutate.py`, `sources/swe.py`)

* AST mutations (9 operators) run inside each repo's SWE-smith image. The edit is spliced at the
  node's exact source span, so the diff is one site, not a re-formatted function.
* FAIL_TO_PASS and PASS_TO_PASS come from a baseline run, a mutated run and a flaky rerun.
* Tasks that break too much are dropped. The gold fix is the reversed diff.
* Issues are written by the open model from short tracebacks, with leak checks: they may not quote
  a changed line, contain diff syntax, or name a failing test.
* SWE-Gym and swe-factory rows follow SWE-bench semantics: the test patch is applied only at
  verification.

**Terminal** (`synth/terminal_gen.py`)

* Each task is one draw over the axes domain, skill, persona, complexity and verifier kind.
* The model drafts six sections: task, truth, setup, initial test, final test and solution.
* A draft is kept only if four things hold in a fresh sandbox:
  * setup runs;
  * the initial-state test passes;
  * the final-state test **fails** before any attempt (so it is not trivially satisfied);
  * the reference solution makes the final-state test pass.
* Failing drafts are sent back to the model for repair.

**RSI research agent** (`forest/`, `meta/`)

* **Forest.** K workers, each with a persistent tree over typed generator configs, share a
  leaderboard and short lessons (read-evolve-publish, no barriers).
* **Utility** is a probe model's solve rate on a *held-out synthetic dev split*, never on a
  benchmark. The Gödel Forest paper notes its search and its official evaluation share task
  identities. This design avoids that.
* **Traces.** Every research-policy exchange is logged together with the real screen and evaluation
  results that answered it. These logs become multi-turn research-agent trajectories, labelled by
  gap closed on a sealed split.
* **Meta-tasks.** `meta-build` writes RSIGym-shaped Data-track tasks: a `key.json` lock, a separate
  verifier, and `final-checkpoint.txt` and `final-data.jsonl` artifacts, built on synthetic families.
  Train, dev and sealed splits are disjoint by repo or by domain/skill. Sealed tasks live only on the
  scorer's volume. The reward is (s − s0)/(1 − s0), and it is zeroed if the submitted data fails the
  gate against either the sealed split or the benchmarks.

## Output formats

**SFT rows** are `{"messages": [{role, content, loss?}], "meta": {...}}`.

* They pass RSIBench-Data's validator rules and are what RSIGym's `dataset=custom` takes.
* `--style prime-rl` emits prime-rl's SFT columns (`messages`, plus `message_loss_mask` only when
  some assistant turn is masked).
* Assistant turns that triggered a format error are masked.
* Scripted trajectories are refused unless you pass `--allow-scripted`.

**Harbor tasks** are `task.toml` (schema 1.3), `instruction.md`, `environment/Dockerfile` (bug applied
and git history collapsed), `tests/test.sh`, `grade.py` and `solution/solve.sh`, plus a local
`registry.json`.

* SWE tasks are graded in a second, fresh container. The agent's container hands over a diff and nothing else,
  so commits, rewritten history and changed tools in it don't matter.
* The verifier drops test, bytecode and binary changes from that diff, applies the rest, then runs the graded test
  files. It still reads results from the printed log, so code that prints fake passes is not caught.
* verifiers v1's `HarborTaskset` (used by prime-rl) needs pullable `docker_image`s, hence
  `--image-registry` and `build_push_images.sh`.

**Action formats** are `xml_tool_call` (RSIBench-Data's mini-swe-agent serialization),
`markdown_bash`, and `terminus2_json`. The prompt templates in `prompts/` are this package's own. To
match an eval harness exactly, drop in that harness's templates.

## What was verified in this build

* **50 unit tests** (`pytest`) cover mutation operators, reverse-patch round trips through git, action
  parsing, the decontam checks, local end-to-end SWE and terminal flows with real pytest runs, the
  forest with heuristic and scripted-LLM policies, the pool evaluator and the meta-task split. Fifteen
  of them run the exported SWE grader on correct fixes and cheats, with folders in place of containers.
  Eight cover the benchmark-derived mode: split determinism and stratification, the holdout gate,
  canary propagation, the release build and export, portable paths, sibling bugs on a git repo,
  upstream grading of originals, and the grader's offline build step. Four cover the grader of terminal tasks.
* **Benchmark-derived release (1,620 items).** Split: SWE-bench Verified 400 derive / 100 holdout,
  SWE-bench Pro 631 / 100, SWE-bench Multilingual 200 / 100, Terminal-Bench 2 59 / 29 / 1 excluded
  (encrypted). 1,737 derived tasks, 1,486 passed the holdout gate and were exported. The 251 failures
  (195 originals, 56 hinted) are all n-gram overlap; for 229 of them the closest holdout item is in
  the same repo (SWE-bench Pro has near-copies).
* **Sibling-bug pilot (5 SWE-bench Verified derive items, local Python 3.9 venvs):** 77 siblings
  generated, 77 gold fixes score 1 in a fresh sandbox, 76 kept after the holdout gate, in about
  6 minutes on 2 CPUs. Their issue text is the deterministic template. Re-validate them in the
  official images (`--stage bench-siblings`) before RL use.
* **Real repo (sqlparse at SWE-smith's pinned commit).**
  * 40 candidate mutations gave 22 validated unique tasks across 11 files and all 9 operators.
  * 22 of 22 gold fixes score 1 in a fresh sandbox.
  * Empty, test-only and irrelevant patches score 0.
  * Exported Harbor graders score gold 1, no fix 0, gold plus rewritten tests 1 (test edits are
    discarded), and deleted tests 0. All task dirs parse with Harbor 0.20's own `Task` and `Registry`
    models. These runs used the earlier grader, which shared the agent's container; the current one has
    not run in real containers yet.
* **Gate on fixture rows.** It drops a SWE-Gym-shaped row for `django__django-15814` (canonical id
  and repo) and a flask mutation task (eval repo).
* **Not executed here:** `modal_app.py` (import-checked against modal 1.7; start with `probe_image` and
  a 2-repo mutate), LLM-driven rollouts and issue/terminal drafting (covered by scripted clients), the
  cl100k tokenizer (offline here), the Hub loaders, and `probe_sft.py` (no GPU).

`examples/` holds the sqlparse tasks, the index stats, gate reports, a 3-task Harbor sample, and SFT
rows from a scripted oracle. The scripted rows are named `PIPELINE_CHECK_ONLY` because they are not
training data.

## Licensing

RSIGym and RSIBench-Data are CC BY-NC 4.0. Material derived from them (the task-format mirror, the
audit recipe, the indexed eval text, the selection manifests that define the holdout) is for
non-commercial use. Benchmark-derived tasks also carry the benchmark's license (SWE-bench MIT,
Terminal-Bench 2 Apache-2.0, SWE-bench Pro per its dataset card) and the repositories' own licenses. Each record carries
`provenance.upstream_license` from its seed (SWE-smith MIT, endless-terminals Apache-2.0, repos'
own licenses). Check the terms of the model you serve before training on its outputs.

## Known limitations

* LocalSandbox is not isolated.
* Terminal rollouts emulate Terminus-2's keystrokes with persistent-cwd shell commands, not a tmux
  session. For exact Terminus-2 behaviour, run Harbor's agent on the exported tasks.
* Mutation covers Python only. SWE-smith has adapters for 10 more languages. Benchmark siblings
  run on SWE-bench Verified only: SWE-bench Pro images need per-repo test commands first.
* Sibling issue text from the template is weak; pass `--base-url` to have the served model write it.
* `probe_sft.py` assumes a prefix-stable chat template. Set `RSI_TRAIN_CMD` to use your prime-rl SFT
  launch instead.
