#!/bin/bash
set -euo pipefail
cd /home/user/signalbox
cat docs/signalbox.md signalbox.py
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
            if run["status"] in ("queued", "running"):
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
            self.changed.wait_for(lambda: all(run["status"] != "running" for run in self.runs.values()))

    def fill(self):
        """Starts waiting runs as long as there is room. Called with the lock held."""
        waiting = [run_id for run_id, run in self.runs.items() if run["status"] == "queued"]
        waiting.sort(key=lambda run_id: -self.runs[run_id]["config"].get("priority", 0))
        for run_id in waiting:
            busy = [run["key"] for run in self.runs.values() if run["status"] == "running"]
            if len(busy) >= self.limit:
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
                cost = tokens * PRICE * (2 if config.get("loss") == "custom" else 1)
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
python3 -B -c 'import signalbox'
