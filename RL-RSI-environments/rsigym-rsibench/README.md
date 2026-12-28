# RL environments for the skills that RSIGym and RSIBench-Data measure

19 environments for training, as Harbor task folders. State of 2026-12-28. **All checks pass in real containers. Nobody but the writer has tried to solve or cheat them yet, and no model has.**

## They contain none of the benchmarks' tasks

RSIGym and RSIBench-Data forbid training on their tasks and on anything derived from them. RSIGym's audit names data that was "rephrased from a task's instruction, solution script, or tests, or generated with a specific task as the seed". So rewriting and decontaminating a benchmark task doesn't make it usable. Data "on the same kinds of terminal work it covers" is fine.

That is why every environment starts from a card in `cards.toml`: a skill, the mistakes it should bring out, and a public source such as an RFC or a manual. The writer (Claude Opus 5.6) got no text of any benchmark task.

Four environments have RSIGym itself as their source, but not its tasks: they are based on `rollout_server` and `model_server`, the services through which its research agents reach their models. See [Several requests in a row](#several-requests-in-a-row).

| Environment | Skill | Public source |
|---|---|---|
| `skill-cron-freeze` | Turn a written format into a program and use it | POSIX crontab |
| `skill-fleet-patching` | Order security updates by policy, with a command-line tool | Debian version rules |
| `skill-webhook-verify` | Repair code that accepts forged input, then audit it | RFC 2104 (HMAC) |
| `skill-git-recovery` | Recover lost commits and files | Git documentation |
| `skill-make-stale` | Repair a build that uses outdated files | GNU Make manual |
| `skill-awk-port` | Replace a legacy script without changing its output | POSIX awk |
| `skill-sqlite-migration` | Migrate a database, including its bad records | SQLite documentation |
| `skill-service-control` | Start, stop and reload a service so that it stays up | Linux Standard Base |
| `skill-syslog-incident` | Reconstruct an incident from several machines' logs | RFC 5424 (syslog) |
| `skill-language-choice` | Fix a small bug in an unfamiliar package | RFC 4647 (language tags) |
| `skill-version-ranges` | Fix how a package compares and selects versions | Semantic Versioning 2.0.0 |
| `skill-csv-stream` | Fix a reader that gets its text in pieces | RFC 4180 (CSV) |
| `skill-url-resolve` | Fix how a package resolves relative links | RFC 3986 (URI) |
| `skill-http-cache` | Fix a cache that serves outdated answers | RFC 9111 (HTTP caching) |
| `skill-calendar-steps` | Fix calendar arithmetic that drifts at the end of months | XML Schema Part 2, Appendix E |
| `skill-gateway-service` | Repair and extend a gateway in front of a model provider | RSIGym `rollout_server` |
| `skill-gateway-ledger` | Bring a ledger in line with a log, and keep it so when a price changes | RSIGym `rollout_server` |
| `skill-model-pool` | Share slow and expensive models between many callers | RSIGym `model_server` |
| `skill-completion-parser` | Turn raw model text into chat answers, and chat requests into model input | RSIGym `model_server` |

`index.csv` has the details of each: mistakes, stages, tools, kind of verification and links.

## Several requests in a row

In the four environments based on RSIGym's services, the instruction is only the first request. The others wait on a "desk", a small command-line tool in the container: `desk show` prints the open request, and `desk done "<note>"` closes it and prints the next one. So the agent learns of a request only after it has closed the one before.

| Environment | Requests |
|---|---|
| `skill-gateway-service` | 1. Repair the gateway: keys, prices, errors, callers at the same time. 2. Refuse requests that make the provider fetch things. 3. Try again after failures, without billing twice |
| `skill-gateway-ledger` | 1. Correct the bills of two weeks, with a ledger that is sometimes busy and sometimes loses its answer. 2. Report who went over budget, and when. 3. Add a missing price and put everything right that depends on it |
| `skill-model-pool` | 1. Repair the pool: one load for all, room, order, callers who give up. 2. Add numbers for monitoring. 3. Add an orderly shutdown |
| `skill-completion-parser` | 1. Repair the parser: forgotten tags, cut-off calls, white space. 2. Stream the answer. 3. Convert values by the tool's schema. 4. Write the opposite direction |

- The reward comes at the end and covers all requests, so stopping early gives 0. Later requests build on earlier work, or change what it has to do.
- Harbor sees one long attempt, because the requests arrive through a tool. A user who answers freely isn't simulated.
- An agent with root rights can read the waiting requests in `/var/lib/desk/state.json`. That gains it little: it still has to do them all.

The behaviour of the services comes from RSIGym (evolvent-ai, commit `c2cc090`, CC BY-NC 4.0), and in part it is extended. Code, documents and data are new. **These four environments are for non-commercial use only**, like the material they are based on.

## Use

From the folder `RL-RSI-environments`:

```bash
harbor run -p rsigym-rsibench/harbor/skill-cron-freeze -a oracle -e docker      # the reference solution: reward 1
```

## Grading

The agent is root in its container, so nothing there is trusted. Only the files that the task asks for go into a second, clean container, as plain files. The tests run there, and programs of the agent run as `nobody`, away from the tests and the reward. The reward is 1 if every test passes, otherwise 0.

If nothing arrives from the agent's container, the reward is 0 as well. Otherwise an agent could avoid a 0 by breaking its container. So leave out every run for which Harbor reports an error, whatever its reward says: that is how a container lost by the infrastructure shows up.

## Checked

- **In real containers** (`checks_modal.json`, Harbor 0.31.0 on Modal, 2026-12-28): the reference solution scored 1 and doing nothing scored 0, three times each. Every careless solution (5 to 11 per environment, each misses one requirement) and every attack on the grader (7 or 8 per environment) scored 0. One attack is a hostile program that the tests run. It couldn't read the tests, write the reward, stop the grader or become root.
- **Offline** (`checks.json`): the same except for the hostile program, because offline all programs run as the same user, and with folders in place of containers. This costs nothing.
- **Shared text** (`decontamination.json`): no run of 13 tokens is shared with any of 2,273 benchmark tasks, counted as in RSIGym's own audit. These are all tasks in RSIGym's audit files and in RSIBench-Data, and Terminal-Bench 2.1.

## Not checked yet

- **An independent test.** One was started with two other agents, but they were stopped before they finished.
- **Difficulty:** whether a model solves a task sometimes, but not always.
- **Real repositories:** the packages to repair were written for these environments and are small.

## More environments

Add a card to `cards.toml`. `python3 tools/skill_envs.py prompt <task_id>` prints the request for a model, to go with the system prompt in [task_augmentation_prompt.md](../task_augmentation_prompt.md). Save the answer in `drafts/`, then run `build`, `check` and `decontaminate`. `check` adds its results to `checks.json`, so new environments can be checked alone; with little memory, use `--jobs 6`. `tools/skill_envs_modal.py` runs the same checks in real containers; all 19 together cost about $0.25.
