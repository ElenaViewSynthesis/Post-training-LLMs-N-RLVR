"""The browser tasks for BrowserGym itself: no container, and the agent has only the browser.

  import gymnasium as gym
  from rsi_skills.web.gym import register
  register("web-stock-l1-000001")
  env = gym.make("browsergym/web-stock-l1-000001")
  obs, info = env.reset()              # obs["goal"], obs["axtree_object"], obs["screenshot"], ...
  obs, reward, terminated, truncated, info = env.step('click("12")')

An episode ends when the agent sends a message to the user, `send_msg_to_user("done")`. Then the reward is 1 or 0, as in the container."""
import importlib
import json
import sys


def task_class(name):
    from ..families import family, parse
    from . import engine
    sys.modules["engine"] = engine                      # the sites import it by this name
    skill, level, seed = parse(name)
    b = family(skill).make(seed, level)["browser"]
    app, view = importlib.import_module(f"{__package__}.{b['app']}").App, {}
    exec(b["view"], view)  # noqa: S102 - our own code
    same = lambda got, want: json.dumps(got, sort_keys=True) == json.dumps(want, sort_keys=True)

    def new_task(seed=None):                            # every reset starts with an untouched site
        judge = lambda db: same(view["wanted"](db), b["want"]) and same(view["rest"](db), b["rest"])
        return engine.task_for(app(b["site"]), b["start"], b["goal"], judge)(seed or 0)
    return new_task


def register(*names):
    import gymnasium
    from browsergym.core.env import BrowserEnv
    for name in names:
        gymnasium.register(id=f"browsergym/{name}", entry_point=lambda name=name, **kw: BrowserEnv(task_class(name), **{"pre_observation_delay": 0.05, **kw}), max_episode_steps=None, disable_env_checker=True, order_enforce=False)
