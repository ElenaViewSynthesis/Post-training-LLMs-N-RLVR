mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/signalbox
mkdir -p /home/user/signalbox/docs
cd /home/user/signalbox
cat > docs/signalbox.md <<'MD'
# signalbox

```python
from signalbox import Service
service = Service(trainer, auth, "runs.json", limit=2)
run_id = service.submit("key-1", {"steps": 100, "loss": "nll"})
```

`trainer` does the work: `trainer.start(config)` gives the number of steps, `trainer.step(config, n)` does step `n` (from 1) and gives the number of tokens, and `trainer.finish(config)` gives the result. `auth` belongs to the keys: `auth.check(key)` raises if the key may not go on, and `auth.bill(key, cost, ref)` charges it. All of them can take long, and all of them can raise. The service calls each of them for a run one after the other, and never holds up `submit`, `status` or `cancel` meanwhile.

## A run

1. `submit(key, config)` gives an id (a new text for every run) at once. The run has the status `queued` until there is room, then `running`. Whatever the caller does to `config` afterwards doesn't matter.
2. At most `limit` runs are running at the same time. Of the waiting ones, the one with the highest `priority` in its config goes first (without one, it is 0); at the same priority, the one that was submitted first. A key never has more than one running run. Its other runs wait, and those of other keys can overtake them.
3. Before every step, the service asks `auth.check`. After every step it notes the step and its cost, and then bills this cost with the ref `<id> step <n>`: once for every step that was done, and never for one that wasn't.
4. A token costs 7. With `"loss": "custom"` in the config, it costs 2 times as much.
5. After the last step comes `trainer.finish`, and the run is `finished`.
6. If anything raises, the run is `failed`, and its error is the type and the text, such as `ValueError: no data`. The steps that were done stay, also if only the bill for the last one failed. All other runs go on as if nothing had happened.

## status(id)

`{"status", "step", "steps", "cost", "error", "result"}`: `step` is the number of steps done (0 at first), `steps` how many there will be (null until the trainer has said so), `cost` what the steps cost so far. `error` and `result` are null if there is none. The caller may change this dictionary without any effect on the run. An unknown id raises `KeyError`, here and in `cancel`.

## cancel(id)

- A queued run is `cancelled` at once and never starts.
- A running run is `cancelled` as soon as the step that is being done has ended. This step still counts and is billed. No other step starts, and `trainer.finish` isn't called.
- A run that has ended stays as it is.

The answer is `True`, or `False` if the run had ended already.

## Restart

Everything is in the file, and always up to date: after each change of a status and after each step. When a service starts with a file that is there already, all runs that were `queued` or `running` in it become `interrupted` with the error `cut off by a restart`. They have ended with that and don't start again. Runs that had ended stay as they are, and `status` still knows all of them.

## close()

Cancels all runs that haven't ended, as described above, and returns when none is running any more. From then on, `submit` raises `RuntimeError`.
MD
cat > signalbox.py <<'PY'
"""The queue of the training server: see docs/signalbox.md."""
import copy
import json
import os
import threading
import uuid
from pathlib import Path

PRICE = 7            # for one token
SHOWN = ("status", "step", "steps", "cost", "error", "result")


class Cancelled(Exception):
    pass


class Service:
    def __init__(self, trainer, auth, path, limit=2):
        self.trainer, self.auth, self.path, self.limit = trainer, auth, Path(path), limit
        self.changed = threading.Condition()        # held for every look at the runs and every change
        self.runs = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.wanted = set()                         # running ones that have to stop
        self.closed = False
        for run in self.runs.values():
            if run["status"] != "cancelled":
                run.update(status="interrupted", error="cut off by a restart")
        self.save()

    def save(self):
        part = self.path.with_suffix(".part")
        part.write_text(json.dumps(self.runs))
        os.replace(part, self.path)

    def submit(self, key, config):
        with self.changed:
            if self.closed:
                raise RuntimeError("the service is closed")
            run_id = uuid.uuid4().hex
            self.runs[run_id] = {"key": key, "config": copy.deepcopy(config), "status": "queued", "step": 0, "steps": None, "cost": 0, "error": None, "result": None}
            self.fill()
        return run_id

    def status(self, run_id):
        with self.changed:
            return copy.deepcopy({name: self.runs[run_id][name] for name in SHOWN})

    def cancel(self, run_id):
        with self.changed:
            run = self.runs[run_id]
            if run["status"] == "queued":
                run["status"] = "cancelled"
                self.save()
            elif run["status"] == "running":
                self.wanted.add(run_id)
            else:
                return False
            return True

    def close(self):
        with self.changed:
            self.closed = True
            for run_id in list(self.runs):
                self.cancel(run_id)

    def fill(self):
        """Starts waiting runs as long as there is room. Called with the lock held."""
        waiting = [run_id for run_id, run in self.runs.items() if run["status"] == "queued"]
        waiting.sort(key=lambda run_id: -self.runs[run_id]["config"].get("priority", 0))
        for run_id in waiting:
            busy = [run["key"] for run in self.runs.values() if run["status"] == "running"]
            if len(busy) > self.limit:
                break
            if self.runs[run_id]["key"] in busy:
                continue
            self.runs[run_id]["status"] = "running"
            threading.Thread(target=self.work, args=(run_id,), daemon=True).start()
        self.save()

    def note(self, run, **news):
        with self.changed:
            run.update(news)
            self.save()

    def work(self, run_id):
        run = self.runs[run_id]
        key, config = run["key"], run["config"]
        end = {"status": "finished"}
        try:
            self.note(run, steps=self.trainer.start(config))
            for n in range(1, run["steps"] + 1):
                if run_id in self.wanted:
                    raise Cancelled
                self.auth.check(key)
                tokens = self.trainer.step(config, n)
                cost = tokens * PRICE
                self.note(run, step=n, cost=run["cost"] + cost)
                self.auth.bill(key, cost, f"{run_id} step {n}")
            if run_id in self.wanted:
                raise Cancelled
            end["result"] = self.trainer.finish(config)
        except Cancelled:
            end = {"status": "cancelled"}
        except Exception as e:
            end = {"status": "failed", "error": f"{type(e).__name__}: {e}"}
        with self.changed:
            run.update(end)
            self.wanted.discard(run_id)
            self.fill()
            self.changed.notify_all()
PY

