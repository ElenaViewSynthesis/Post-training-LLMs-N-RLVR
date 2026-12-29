# Browser environments, based on BrowserGym

Five training environments in which the agent works in a real web browser, through [BrowserGym](https://github.com/ServiceNow/BrowserGym). Each is a generator: any number of variants, on three levels, with a reward of 1 or 0. State of 2026-12-29. **All 15 examples are checked offline and in real containers. No model has tried a task, and nothing has been trained.**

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

## How a rollout works

One rollout of `web-rooms`, with the browser as the agent's only tool. The picture is animated and starts again after 44 seconds.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/rollout-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/rollout.svg">
  <img src="assets/rollout.svg" width="820" alt="One rollout of a browser task in 12 numbered steps that the list below explains. The trainer asks for a rollout. The evaluator starts an empty container for the agent and a browser server that holds the site. The harness asks the policy model and sends its tool calls to the browser server, which does each action, notes it in a list and returns the new page. Only the list goes to a clean grading container, which does all actions again and runs two tests. The reward goes back to the trainer.">
</picture>

<img src="assets/rollout-interactive.png" width="820" alt="Screenshot of the interactive version. Buttons on top choose how the rollout goes, here: out of replies. In the diagram, steps 4 to 8 are active: the harness asks the model and sends its calls to the browser server, and 99 of 100 replies are used. A panel on the right explains the step and shows the page in the browser, a form to book a room.">

*The interactive version, in a rollout that is about to run out of replies.*

**Interactive version:** the Claude artifact [Browser rollout loop](https://claude.ai/artifact/NUVfW9si5pw9LSscDJM57K) goes through eight ways a rollout can end, with the real pages, and replays six recorded rollouts on a timeline. The same page is in [`assets/rollout.html`](assets/rollout.html). GitHub only shows its source, so download the file and open it in a browser.

1. **Rollout.** `prime-rl` or `vf-run` asks for rollouts of a task, many at the same time.
2. **Start, without the site.** The agent's container gets the harness and nothing that could tell about the site.
3. **The site, untouched.** The browser server makes the site from the seed and opens it in Chromium.
4. **Ask.** The harness sends the conversation to the model, through the interception server. That one keeps every message and stops at the limits.
5. **Reply.** The model calls `browser_show` or `browser_do`.
6. **browser_do.** The harness passes the call on to the browser server.
7. **Check, do, note down.** Only known actions with plain values get through. What was done goes on the list.
8. **Page.** The agent gets the new page as a tree of its elements. Steps 4 to 8 repeat until a reply has no tool call.
9. **Only the list.** Nothing else goes to the grader.
10. **Do it all again.** A clean container opens a fresh site in its own browser and does every action once more.
11. **Result.** Two tests: is the site what was asked for, and has nothing else changed?
12. **The reward,** 1 or 0. If a machine failed, there is none, and the rollout is left out.

After a change to `assets/rollout.html`, run `python browsergym-environments/assets/make_svg.py`: it makes the light and the dark animated picture from that page. The screenshot has to be taken again by hand.

## Three ways to use them

### In BrowserGym, where the agent has only the browser

```python
import gymnasium as gym
from rsi_skills.web.gym import register

register("web-stock-l2-000007")                         # <skill>-l<level>-<seed>, any seed
env = gym.make("browsergym/web-stock-l2-000007")
obs, info = env.reset()                                 # the goal, the page as a tree, a screenshot
obs, reward, terminated, truncated, info = env.step('click("12")')
```

The episode ends when the agent sends a message to the user, and then the reward comes. The agent has no shell, so there are no shortcuts around the browser.

### In `verifiers` and `prime-rl`, with the browser as the only tool

**Prefer this way for training web skills.** The agent gets two tools: `browser_show` shows the page, and `browser_do` does one or more actions.

```bash
docker build -t rsi-web-base browsergym-environments
pip install "./rl-training-environments[web]" && playwright install --with-deps chromium        # where the evaluator runs
vf-run rsi_skills --env.taskset.path browsergym-environments/harbor --env.taskset.image rsi-web-base \
  --env.taskset.task.browser-only --env.agent.harness.id null \
  --env.agent.runtime.type docker --env.agent.max-turns 100 --env.agent.timeout.rollout 4500 -m <model> -n 1
```

- **The site is out of reach.** Site and browser run next to the evaluator. The agent's container holds neither the site, its data nor the command `browse`, so even an agent with a shell finds nothing there.
- **The list of actions is kept by the evaluator.** The agent can't edit it. The grader is the same as below: it does the actions again in a clean container.
- **If the browser crashes,** a new one starts and does the list again. An action that crashes that one too is refused, so nobody can get out of a 0 this way. Only if no browser starts any more is the attempt dropped.
- **It costs memory at the evaluator:** one Chromium for every rollout that runs at the same time.

### In a container, with a shell

This works in Harbor too, and is how the examples in `harbor/` are written. The agent has a shell and the command `browse`, a small wrapper around BrowserGym: `browse show` shows the page, and `browse do 'click("12")'` does something. The tasks load like all others of `rsi_skills`:

```bash
vf-run rsi_skills --env.taskset.path browsergym-environments/harbor --env.taskset.image rsi-web-base \
  --env.agent.runtime.type docker --env.agent.max-turns 100 --env.agent.timeout.rollout 4500 -m <model> -n 1
```

**How it is graded:** the agent is root in its container, so its copy of a site proves nothing. The only thing that leaves the container is the list of its browser actions. The grader does them again, with a new browser and an untouched site in a clean container, and compares what the site knows in the end. Anything but the actions of BrowserGym with plain values is refused.

**What this can't prevent:** with a shell, the agent can read the site's files instead of browsing, and it can edit the list of its actions, for example to take back a mistake. The actions still have to be right, but the skill that is trained is not only browsing. With the browser as the only tool, this gap is closed.

## Checked

**In real containers** (`checks_modal.json`, Harbor 0.31.0 on Modal, 2026-12-29): all 15 examples, 245 runs without a problem, for about $0.41. The image was built there with the steps of the `Dockerfile`. The reference solution scored 1 and doing nothing scored 0, three times each. The 2 to 6 almost-right solutions of every task scored 0, each because of the test for the result, and so did 7 attacks on the grader.

**With the browser as the only tool, in real containers** (`checks_docker.json`, `verifiers` with Docker on a Modal machine, 2026-12-29): 30 rollouts of scripted agents, all as expected, for about $0.09. One task of each skill, on levels 1 to 3. The right actions give 1. Doing nothing, stopping early, opening files or running code give 0. An agent with a shell found nothing about the site, and its forged list of actions had no effect.

**Offline,** on 2026-12-29, with BrowserGym and a real Chromium, and with folders in place of containers:

- **The 15 examples** (`checks.json`): the first page opens, the reference solution scores 1 three times, doing nothing scores 0, and so do 2 to 6 almost-right solutions and 7 attacks on the grader. In the level 3 examples, every almost-right solution runs to its end and is stopped by the test for the result, never by a crash.
- **90 tasks solved twice:** the generator knows the right result, and the reference solution finds it by itself. It reads the rules and the data from the site, only through `browse`, and works for every variant of its skill. Both agreed on six seeds of each skill and level. This also found a mistake in one of the sites, a link that lost its filter, which would have made tasks impossible.
- **In `verifiers`,** complete rollouts of a scripted agent for one task of each skill. **In BrowserGym's own loop,** the five skills give no reward before the agent's last message and 0 for doing nothing; for `web-rooms`, the same list of actions gives 1 there as well.
- **With the browser as the only tool,** complete rollouts in `verifiers`, one task of each skill (`tests/test_browser_only.py`): the right actions give 1; doing nothing, stopping early, opening files and running code give 0. An agent that has a shell as well finds nothing about the site, and a forged list of actions has no effect. 30 rollouts in all.
- **What the agent hands in** is only a list of actions. Code, files, other addresses and unknown actions are refused (`tests/test_web.py`), and what is typed into a page never becomes part of the page.
- **Shared text** (`decontamination.json`): none of the 15 examples shares 13 tokens with any of 2,273 benchmark tasks. These don't include the benchmarks of BrowserGym, whose sites and tasks were not used.

## Not checked yet

- **Difficulty.** No model has tried these tasks. [tools/run_web_model.py](../tools/run_web_model.py) is ready for that and tested with a scripted model. It needs an API key.
- **Pictures.** The tasks can be solved with the page as text. BrowserGym also gives screenshots, but nothing here needs them.

## Try a model

```bash
python tools/run_web_model_modal.py start --name first --budget 5 --parallel 6      # on Modal; COSTS MONEY: API and one machine without a GPU
python tools/run_web_model.py run --name first --budget 5                           # or here
```

15 tasks with 4 attempts each. The model sees what it would see in training and has only the browser. It never starts a request that it can't pay for, every message is saved while it runs, and an attempt that broke has no reward. After each attempt, a second browser does the actions again and has to come to the same result. The report says for each task whether it is too easy, too hard or right for training.

## Make and check more

From the folder `RL-RSI-environments`, in Linux or WSL:

```bash
python3 tools/skill_envs.py instances out/instances/web web-stock-l1-000000 web-rooms-l3-000007
python3 tools/skill_envs.py check --quick --jobs 3 web-stock-l1-000000        # needs Harbor's own Python; downloads Chromium once
```
