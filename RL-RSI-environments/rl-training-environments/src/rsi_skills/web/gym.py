"""The browser tasks for BrowserGym itself: no container, and the agent has only the browser.

  import gymnasium as gym
  from rsi_skills.web.gym import register
  register("web-stock-l1-000001")
  env = gym.make("browsergym/web-stock-l1-000001")
  obs, info = env.reset()              # obs["goal"], obs["axtree_object"], obs["screenshot"], ...
  obs, reward, terminated, truncated, info = env.step('click("12")')

An episode ends when the agent sends a message to the user, `send_msg_to_user("done")`. Then the reward is 1 or 0, as in the container.

`Session` is the same browser without gymnasium: it takes only the actions that the grader would accept, and keeps the list of them.
The tool server for `verifiers` and the trial with a model use it."""
import importlib
import json
import os
import sys
from pathlib import Path

CHROMIUM = "PLAYWRIGHT_BROWSERS_PATH"
said = CHROMIUM in os.environ
from . import engine  # noqa: E402

if not said and not Path(os.environ[CHROMIUM]).exists():
    del os.environ[CHROMIUM]                            # `engine` names the folder of our images. Elsewhere, it is where `playwright install` puts it
sys.modules["engine"] = engine                          # the sites import it by this name


def about(name):
    """What the generator says about the browser part of a task: the site, where to start, the goal and the right result."""
    from ..families import family, parse
    skill, level, seed = parse(name)
    return family(skill).make(seed, level)["browser"]


def site(b):
    return importlib.import_module(f"{__package__}.{b['app']}").App(b["site"])


def judge(b):
    """A function that says whether what a site knows is right, like the hidden tests."""
    view = {}
    exec(b["view"], view)  # noqa: S102 - our own code
    same = lambda got, want: json.dumps(got, sort_keys=True) == json.dumps(want, sort_keys=True)
    return lambda db: same(view["wanted"](db), b["want"]) and same(view["rest"](db), b["rest"])


def task_class(name):
    b = about(name)
    return lambda seed=None: engine.task_for(site(b), b["start"], b["goal"], judge(b))(seed or 0)        # every reset starts with an untouched site


class Page(engine.Browser):
    """The same browser as in a container, but the site comes from the generator and not from files."""

    def __init__(self, b):
        from browsergym.core.action.highlevel import HighLevelActionSet
        from browsergym.core.env import BrowserEnv
        from browsergym.utils.obs import flatten_axtree_to_str
        self.site, self.flatten = site(b), flatten_axtree_to_str
        self.env = BrowserEnv(engine.task_for(self.site, b["start"]), headless=True, pre_observation_delay=0.05, action_mapping=HighLevelActionSet(["bid", "nav", "tab"], multiaction=False).to_python_code)
        self.seen, _ = self.env.reset(seed=0)

    def close(self):
        try:
            self.env.close()
        except Exception:  # noqa: BLE001, S110 - it has crashed already
            pass


class Session:
    """A browser, and the list of what was done in it."""

    def __init__(self, b, done=()):
        self.b, self.done, self.page = b, list(done), None
        self.open()

    def open(self):
        """A new browser, in the state that the list of actions leads to."""
        if self.page:
            self.page.close()
        self.page = Page(self.b)
        for action in self.done:
            self.page.do(action)

    def show(self):
        return self.page.show()

    def state(self):
        return json.loads(json.dumps(self.page.site.db))

    def act(self, actions):
        """Does the actions, up to the first that fails. Gives what was wrong with it if it was refused; `show` says it if it failed."""
        for action in actions:
            try:
                action = engine.read(action)
                if len(self.done) >= engine.MOST:
                    raise ValueError(f"no more than {engine.MOST} actions")
                try:
                    self.page.do(action)
                except ValueError:
                    raise
                except Exception:  # noqa: BLE001 - the browser crashed. Was it the action? Then it crashes a new one too, and is refused.
                    self.open()
                    try:
                        self.page.do(action)
                    except ValueError:
                        raise
                    except Exception:  # noqa: BLE001
                        self.open()
                        raise ValueError(f"the browser can't do this: {action[:200]}") from None
            except ValueError as error:
                return str(error)
            self.done.append(action)
            if self.page.seen["last_action_error"]:
                break                                       # don't go on with ids that may be wrong now
        return ""


def register(*names):
    import gymnasium
    from browsergym.core.env import BrowserEnv
    for name in names:
        gymnasium.register(id=f"browsergym/{name}", entry_point=lambda name=name, **kw: BrowserEnv(task_class(name), **{"pre_observation_delay": 0.05, **kw}), max_episode_steps=None, disable_env_checker=True, order_enforce=False)
