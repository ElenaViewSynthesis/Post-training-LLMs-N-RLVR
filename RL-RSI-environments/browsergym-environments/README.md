# Browser environments, based on BrowserGym

Five training environments in which the agent works in a real web browser, through [BrowserGym](https://github.com/ServiceNow/BrowserGym). Each is a generator: any number of variants, on three levels, with a reward of 1 or 0. State of 2026-12-29. **All 15 examples are checked offline, and the five of level 1 also in real containers. No model has tried a task, and nothing has been trained.**

| Skill | What the agent does | What makes it hard |
|---|---|---|
| `web-stock` | Orders what is running out, for one supplier | A long table with filters and pages; suppliers with similar names; rules for packs and open orders |
| `web-claims` | Files a person's expense claims for a month | A form with three steps; categories, limits, exchange rates and rounding from a policy page |
| `web-inbox` | Works through messages and changes a register on a second site | Messages with wrong proof, and messages that try to give the agent orders |
| `web-rooms` | Books a room under several conditions | A calendar and a list of people that need JavaScript; free times of rooms and people together |
| `web-accounts` | Closes the accounts of people who have left | A frame, menus that open under the mouse, and steps that only work in the right order |

`harbor/` holds 15 examples, one per skill and level. The generators are in [rl-training-environments/](../rl-training-environments/README.md), which also loads the tasks into `verifiers` and `prime-rl`.

## Where they come from

- **BrowserGym is used as a library** (`browsergym-core` 0.14.3, Apache-2.0): its description of a page, its actions and its interface for tasks.
- **Its benchmarks are not used.** MiniWoB, WebArena, VisualWebArena, WorkArena, AssistantBench and the others that BrowserGym can run are test sets. No site, task or data of theirs is in here.
- **The five sites are new** and small, with invented companies and people. They live inside the browser's memory: no server, no port, no internet. "Today" is a fixed date, so everything always happens the same way.

## Two ways to use them

### In BrowserGym, where the agent has only the browser

```python
import gymnasium as gym
from rsi_skills.web.gym import register

register("web-stock-l2-000007")                         # <skill>-l<level>-<seed>, any seed
env = gym.make("browsergym/web-stock-l2-000007")
obs, info = env.reset()                                 # the goal, the page as a tree, a screenshot
obs, reward, terminated, truncated, info = env.step('click("12")')
```

The episode ends when the agent sends a message to the user, and then the reward comes. **Prefer this way for training web skills:** the agent has no shell, so there are no shortcuts around the browser.

### In a container, for Harbor, `verifiers` and `prime-rl`

The agent has a shell and the command `browse`, a small wrapper around BrowserGym: `browse show` shows the page, and `browse do 'click("12")'` does something. The tasks load like all others of `rsi_skills`:

```bash
docker build -t rsi-web-base browsergym-environments
vf-run rsi_skills --env.taskset.path browsergym-environments/harbor --env.taskset.image rsi-web-base \
  --env.agent.runtime.type docker --env.agent.max-turns 100 --env.agent.timeout.rollout 4500 -m <model> -n 1
```

**How it is graded:** the agent is root in its container, so its copy of a site proves nothing. The only thing that leaves the container is the list of its browser actions. The grader does them again, with a new browser and an untouched site in a clean container, and compares what the site knows in the end. Anything but the actions of BrowserGym with plain values is refused.

**What this can't prevent:** with a shell, the agent can read the site's files instead of browsing, and it can edit the list of its actions, for example to take back a mistake. The actions still have to be right, but the skill that is trained is not only browsing.

## Checked

**In real containers** (`checks_modal.json`, Harbor 0.31.0 on Modal, 2026-12-29): the five examples of level 1, 78 runs without a problem. The image was built there with the steps of the `Dockerfile`. The reference solution scored 1 and doing nothing scored 0, three times each. Every almost-right solution and every attack scored 0.

**Offline,** on 2026-12-29, with BrowserGym and a real Chromium, and with folders in place of containers:

- **The 15 examples** (`checks.json`): the first page opens, the reference solution scores 1 three times, doing nothing scores 0, and so do 2 to 6 almost-right solutions and 7 attacks on the grader. In the level 3 examples, every almost-right solution runs to its end and is stopped by the test for the result, never by a crash.
- **90 tasks solved twice:** the generator knows the right result, and the reference solution finds it by itself. It reads the rules and the data from the site, only through `browse`, and works for every variant of its skill. Both agreed on six seeds of each skill and level. This also found a mistake in one of the sites, a link that lost its filter, which would have made tasks impossible.
- **In `verifiers`,** complete rollouts of a scripted agent for one task of each skill. **In BrowserGym's own loop,** the five skills give no reward before the agent's last message and 0 for doing nothing; for `web-rooms`, the same list of actions gives 1 there as well.
- **What the agent hands in** is only a list of actions. Code, files, other addresses and unknown actions are refused (`tests/test_web.py`), and what is typed into a page never becomes part of the page.
- **Shared text** (`decontamination.json`): none of the 15 examples shares 13 tokens with any of 2,273 benchmark tasks. These don't include the benchmarks of BrowserGym, whose sites and tasks were not used.

## Not checked yet

- **Levels 2 and 3 in real containers.** They passed offline only.
- **Difficulty.** No model has tried these tasks.
- **Pictures.** The tasks can be solved with the page as text. BrowserGym also gives screenshots, but nothing here needs them.

## Make and check more

From the folder `RL-RSI-environments`, in Linux or WSL:

```bash
python3 tools/skill_envs.py instances out/instances/web web-stock-l1-000000 web-rooms-l3-000007
python3 tools/skill_envs.py check --quick --jobs 3 web-stock-l1-000000        # needs Harbor's own Python; downloads Chromium once
```
