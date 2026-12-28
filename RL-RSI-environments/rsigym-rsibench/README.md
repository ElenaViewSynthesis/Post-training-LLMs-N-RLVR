# RL environments for the skills that RSIGym and RSIBench-Data measure

10 environments for training, as Harbor task folders. State of 2026-12-28. **All checks pass in real containers. Nobody but the writer has tried to solve or cheat them yet, and no model has.**

## They contain none of the benchmarks' tasks

RSIGym and RSIBench-Data forbid training on their tasks and on anything derived from them. RSIGym's audit names data that was "rephrased from a task's instruction, solution script, or tests, or generated with a specific task as the seed". So rewriting and decontaminating a benchmark task doesn't make it usable. Data "on the same kinds of terminal work it covers" is fine.

That is why every environment starts from a card in `cards.toml`: a skill, the mistakes it should bring out, and a public source such as an RFC or a manual. The writer (Claude Opus 5.6) got no text of any benchmark task.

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

`index.csv` has the details of each: mistakes, stages, tools, kind of verification and links.

## Use

From the folder `RL-RSI-environments`:

```bash
harbor run -p rsigym-rsibench/harbor/skill-cron-freeze -a oracle -e docker      # the reference solution: reward 1
```

## Grading

The agent is root in its container, so nothing there is trusted. Only the files that the task asks for go into a second, clean container, as plain files. The tests run there, and programs of the agent run as `nobody`, away from the tests and the reward. The reward is 1 if every test passes, otherwise 0.

If nothing arrives from the agent's container, the reward is 0 as well. Otherwise an agent could avoid a 0 by breaking its container. So leave out every run for which Harbor reports an error, whatever its reward says: that is how a container lost by the infrastructure shows up.

## Checked

- **In real containers** (`checks_modal.json`, Harbor 0.31.0 on Modal, 2026-12-28): the reference solution scored 1 and doing nothing scored 0, three times each. Every careless solution (5 to 7 per environment, each misses one requirement) and every attack on the grader (7 or 8 per environment) scored 0. One attack is a hostile program that the tests run. It couldn't read the tests, write the reward, stop the grader or become root.
- **Offline** (`checks.json`): the same except for the hostile program, with folders in place of containers. This costs nothing.
- **Shared text** (`decontamination.json`): no run of 13 tokens is shared with any of 2,273 benchmark tasks, counted as in RSIGym's own audit. These are all tasks in RSIGym's audit files and in RSIBench-Data, and Terminal-Bench 2.1.

## Not checked yet

- **An independent test.** One was started with two other agents, but they were stopped before they finished.
- **Difficulty:** whether a model solves a task sometimes, but not always.
- **SWE tasks from real repositories** aren't here yet. RSIBench-Data allows SWE-Gym, SWE-smith and swe-factory as sources.

## More environments

Add a card to `cards.toml`. `python3 tools/skill_envs.py prompt <task_id>` prints the request for a model, to go with the system prompt in [task_augmentation_prompt.md](../task_augmentation_prompt.md). Save the answer in `drafts/`, then run `build`, `check` and `decontaminate`. `tools/skill_envs_modal.py` runs the same checks in real containers; all ten cost about $0.15.
