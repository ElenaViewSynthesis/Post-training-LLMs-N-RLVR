"""The browser as a tool server for `verifiers`: the agent gets the page and the actions, and nothing else.

The browser and the site live in this server, which runs next to the evaluator. The agent's container holds neither the site nor
its data, and the list of actions is kept by the evaluator. So there is no way around the browser, and nothing to edit afterwards.
On with `--env.taskset.task.browser-only`. Needs `rsi_skills[web]` and Chromium where the evaluator runs."""
import asyncio
import functools
import hashlib
from concurrent.futures import ThreadPoolExecutor

import verifiers.v1 as vf

from ..families import family
from .gym import Session
from .state import SkillState

HOW = """There is a browser for this. `browser_show` shows the page as a tree of its elements, and `browser_do` does one or more actions in it and then shows the page. You are signed in already.

You are done when the site is in the right state; there is no file to write. We will do the actions that you did in the browser once more, with a new browser and the site as it is now, and look at the result."""


def fingerprint(setup):
    """The same for the generator's text and for the file that Harbor's exporter makes of it."""
    return hashlib.sha256(setup.replace("\r\n", "\n").removeprefix("mkdir -p /home/user\n").strip().encode()).hexdigest()


class BrowserConfig(vf.ToolsetConfig):
    pass


class Browser(vf.Toolset[BrowserConfig, SkillState]):
    TOOL_PREFIX = "browser"

    async def setup_task(self, task):
        made = family(task.skill).make(task.seed, task.level)
        if fingerprint(made["setup"]) != task.site_sha256:
            raise RuntimeError(f"{task.id} was made by another version of rsi_skills, so its grader has another site")
        self.thread, self.turn = ThreadPoolExecutor(1), asyncio.Lock()      # Playwright wants to stay in one thread, without asyncio
        self._exit_stack.callback(self.thread.shutdown, wait=False)
        self.session = await self.there(Session, made["browser"])

    def _with_state(self, fn):
        """One call after the other, together with its update of the shared state."""
        call = super()._with_state(fn)

        @functools.wraps(fn)
        async def alone(*args, **kw):
            async with self.turn:
                return await call(*args, **kw)
        return alone

    async def there(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.thread, fn, *args)

    async def after(self, actions):
        """The page after these actions. If the browser is gone for good, the state says so: an exception would take the state with it."""
        try:
            wrong = await self.there(self.session.act, actions)
            page = await self.there(self.session.show)
        except Exception as error:  # noqa: BLE001
            self.state.broken = f"{type(error).__name__}: {error}"[:500]
            return "error: the browser doesn't work any more"
        finally:
            self.state.actions = list(self.session.done)
        return (f"error: {wrong}\n\n" if wrong else "") + page

    @vf.tool
    async def show(self) -> str:
        """The page as it is now: a tree of its elements. The id in brackets, such as [a12], belongs to an element and is what actions
        need. Ids can change when the page changes."""
        return await self.after([])

    @vf.tool
    async def do(self, actions: list[str]) -> str:
        """Does one or more actions in the browser, one after the other, and shows the page. It stops at the first one that fails.

        click(id)   dblclick(id)   hover(id)   focus(id)   clear(id)   press(id, "Enter")   drag_and_drop(from_id, to_id)
        fill(id, "text")   select_option(id, "option")
        goto("http://...")   go_back()   go_forward()   new_tab()   tab_focus(number)   tab_close()   noop()

        Example: ["fill('12', 'Smith')", "click('14')"]. The browser reaches only the sites of this task. At most 400 actions in all."""
        return await self.after(actions)


if __name__ == "__main__":
    Browser.run()
