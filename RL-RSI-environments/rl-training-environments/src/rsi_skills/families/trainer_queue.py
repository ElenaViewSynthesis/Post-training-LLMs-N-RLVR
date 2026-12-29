"""Repair the queue of a training server. After RSIGym's train_server (runs.py, db.py): behaviour adapted and extended, code new."""
import json, random

from .repair import apply, careless, here, plant

CARD = {
    "skill": "Repair a queue of training runs that are cancelled, fail and get interrupted", "group": "Services around a training run", "graders": ["service"], "split": "train", "noncommercial": True,
    "measured_by": ["terminal-bench-2", "swe-bench-verified"], "failure_tags": ["wrong fix", "claimed success without checking"],
    "source": {"title": "RSIGym, train_server", "part": "runs.py and db.py at commit c2cc090", "url": "https://github.com/evolvent-ai/RSIGym/tree/main/train_server",
               "licence": "CC BY-NC 4.0, evolvent-ai. Behaviour adapted and extended, code written anew"}}

PACKAGES = ["shuntyard", "depot", "roundhouse", "signalbox", "drydock", "slipway", "hangar", "stables", "paddock", "carousel", "sidings", "turnout"]

CODE = '''"""The queue of the training server: see docs/@NAME@.md."""
import copy
import json
import os
import threading
import uuid
from pathlib import Path

PRICE = @PRICE@            # for one token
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
                run.update(status="@GONE@", error="@WHY@")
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
@PRIORITY@        for run_id in waiting:
            busy = [run["key"] for run in self.runs.values() if run["status"] == "running"]
            if len(busy) >= self.limit:
                break
@PERKEY@            self.runs[run_id]["status"] = "running"
            threading.Thread(target=self.work, args=(run_id,), daemon=True).start()
        self.save()

    def note(self, run, **news):
        with self.changed:
            run.update(news)
            self.save()

    def work(self, run_id):
        run = self.runs[run_id]
        key, config = run["key"], run["config"]
        end = {"status": "@OK@"}
        try:
            self.note(run, steps=self.trainer.start(config))
            for n in range(1, run["steps"] + 1):
                if run_id in self.wanted:
                    raise Cancelled
                self.auth.check(key)
                tokens = self.trainer.step(config, n)
                cost = tokens * PRICE * (@FACTOR@ if config.get("loss") == "custom" else 1)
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
'''


def rules(rnd, level):
    return {"PRICE": rnd.choice([3, 5, 7, 12]), "FACTOR": rnd.choice([2, 3]), "GONE": rnd.choice(["interrupted", "lost", "aborted"]), "WHY": rnd.choice(["server restarted", "the server stopped", "cut off by a restart"]), "OK": rnd.choice(["succeeded", "done", "finished"]),
            "per_key": level >= 2 and rnd.random() < 0.6 or level >= 3, "priority": level >= 3 or level == 2 and rnd.random() < 0.5}


def right_code(r, name):
    code = CODE.replace("@PRIORITY@", '        waiting.sort(key=lambda run_id: -self.runs[run_id]["config"].get("priority", 0))\n' if r["priority"] else "") \
        .replace("@PERKEY@", '            if self.runs[run_id]["key"] in busy:\n                continue\n' if r["per_key"] else "")
    for k in ("PRICE", "FACTOR", "GONE", "WHY", "OK"):
        code = code.replace(f"@{k}@", str(r[k]))
    return code.replace("@NAME@", name)


def bugs(r):
    b = {
        "a cancelled run in the queue starts all the same": [('                run["status"] = "cancelled"\n                self.save()\n', "                self.wanted.add(run_id)\n")],
        "a finished run can be cancelled": [("            else:\n                return False\n            return True", '            else:\n                run["status"] = "cancelled"\n            return True')],
        "the key is checked only once": [("                self.auth.check(key)\n", "                if n == 1:\n                    self.auth.check(key)\n")],
        "a step is billed before it is done": [("                tokens = self.trainer.step(config, n)\n", ""), ('                self.auth.bill(key, cost, f"{run_id} step {n}")', '                self.trainer.step(config, n)'), ("cost = tokens *", 'cost = config.get("tokens", 10) *'), ("                self.note(run, step=n, cost", '                self.auth.bill(key, cost, f"{run_id} step {n}")\n                self.note(run, step=n, cost')],
        "a step that can't be billed is forgotten": [('                self.note(run, step=n, cost=run["cost"] + cost)\n                self.auth.bill(key, cost, f"{run_id} step {n}")', '                self.auth.bill(key, cost, f"{run_id} step {n}")\n                self.note(run, step=n, cost=run["cost"] + cost)')],
        "after a failure nothing starts any more": [("            self.wanted.discard(run_id)\n            self.fill()", '            self.wanted.discard(run_id)\n            if end["status"] != "failed":\n                self.fill()\n            self.save()')],
        "after a restart old runs look alive": [('            if run["status"] in ("queued", "running"):\n                run.update', '            if run["status"] == "running":\n                run.update')],
        "a restart touches finished runs": [('            if run["status"] in ("queued", "running"):\n                run.update', '            if run["status"] != "cancelled":\n                run.update')],
        "one run too many at once": [("if len(busy) >= self.limit:", "if len(busy) > self.limit:")],
        "the newest run goes first": [("        waiting = [run_id for run_id, run in self.runs.items() if", "        waiting = [run_id for run_id, run in reversed(list(self.runs.items())) if")],
        "closing doesn't wait": [('            self.changed.wait_for(lambda: all(run["status"] != "running" for run in self.runs.values()))\n', "")],
        "closing leaves the queue": [("            for run_id in list(self.runs):\n                self.cancel(run_id)", '            for run_id in list(self.runs):\n                if self.runs[run_id]["status"] == "running":\n                    self.cancel(run_id)')],
        "still takes runs when closed": [('            if self.closed:\n                raise RuntimeError("the service is closed")\n', "")],
        "hands out its own data": [("return copy.deepcopy({name: self.runs[run_id][name] for name in SHOWN})", "return {name: self.runs[run_id][name] for name in SHOWN}")],
        "a custom loss costs the same": [(f' * ({r["FACTOR"]} if config.get("loss") == "custom" else 1)', "")],
        "a run that is cancelled during its last step finishes": [("            if run_id in self.wanted:\n                raise Cancelled\n            end", "            end")],
        "progress is saved only at the end": [("            run.update(news)\n            self.save()", "            run.update(news)")],
        "keeps the caller's config": [('"config": copy.deepcopy(config)', '"config": config')]}
    if r["per_key"]:
        b["a key that has to wait holds up the others"] = [('            if self.runs[run_id]["key"] in busy:\n                continue', '            if self.runs[run_id]["key"] in busy:\n                break')]
        b["a key gets all the room"] = [('            if self.runs[run_id]["key"] in busy:\n                continue\n', "")]
    if r["priority"]:
        b["the lowest priority goes first"] = [('-self.runs[run_id]["config"].get("priority", 0)', 'self.runs[run_id]["config"].get("priority", 0)')]
        b["runs without a priority go last"] = [('.get("priority", 0)', '.get("priority", -99)')]
    return b


def document(r, name):
    return f"""# {name}

```python
from {name} import Service
service = Service(trainer, auth, "runs.json", limit=2)
run_id = service.submit("key-1", {{"steps": 100, "loss": "nll"}})
```

`trainer` does the work: `trainer.start(config)` gives the number of steps, `trainer.step(config, n)` does step `n` (from 1) and gives the number of tokens, and `trainer.finish(config)` gives the result. `auth` belongs to the keys: `auth.check(key)` raises if the key may not go on, and `auth.bill(key, cost, ref)` charges it. All of them can take long, and all of them can raise. The service calls each of them for a run one after the other, and never holds up `submit`, `status` or `cancel` meanwhile.

## A run

1. `submit(key, config)` gives an id (a new text for every run) at once. The run has the status `queued` until there is room, then `running`. Whatever the caller does to `config` afterwards doesn't matter.
2. At most `limit` runs are running at the same time. {"Of the waiting ones, the one with the highest `priority` in its config goes first (without one, it is 0); at the same priority, the one that was submitted first." if r["priority"] else "The waiting ones start in the order in which they were submitted."}{" A key never has more than one running run. Its other runs wait, and those of other keys can overtake them." if r["per_key"] else ""}
3. Before every step, the service asks `auth.check`. After every step it notes the step and its cost, and then bills this cost with the ref `<id> step <n>`: once for every step that was done, and never for one that wasn't.
4. A token costs {r["PRICE"]}. With `"loss": "custom"` in the config, it costs {r["FACTOR"]} times as much.
5. After the last step comes `trainer.finish`, and the run is `{r["OK"]}`.
6. If anything raises, the run is `failed`, and its error is the type and the text, such as `ValueError: no data`. The steps that were done stay, also if only the bill for the last one failed. All other runs go on as if nothing had happened.

## status(id)

`{{"status", "step", "steps", "cost", "error", "result"}}`: `step` is the number of steps done (0 at first), `steps` how many there will be (null until the trainer has said so), `cost` what the steps cost so far. `error` and `result` are null if there is none. The caller may change this dictionary without any effect on the run. An unknown id raises `KeyError`, here and in `cancel`.

## cancel(id)

- A queued run is `cancelled` at once and never starts.
- A running run is `cancelled` as soon as the step that is being done has ended. This step still counts and is billed. No other step starts, and `trainer.finish` isn't called.
- A run that has ended stays as it is.

The answer is `True`, or `False` if the run had ended already.

## Restart

Everything is in the file, and always up to date: after each change of a status and after each step. When a service starts with a file that is there already, all runs that were `queued` or `running` in it become `{r["GONE"]}` with the error `{r["WHY"]}`. They have ended with that and don't start again. Runs that had ended stay as they are, and `status` still knows all of them.

## close()

Cancels all runs that haven't ended, as described above, and returns when none is running any more. From then on, `submit` raises `RuntimeError`.
"""


def hidden_test(r, name):
    test = FINAL + (PER_KEY if r["per_key"] else "") + (PRIORITY if r["priority"] else "")
    for k, v in {"FOLDER": f"/home/user/{name}", "NAME": name, **{k: r[k] for k in ("PRICE", "FACTOR", "GONE", "WHY", "OK")}}.items():
        test = test.replace(f"@{k}@", str(v))
    return test


def make(seed, level):
    rnd = random.Random(f"trainer-queue {level} {seed}")
    r, name = rules(rnd, level), rnd.choice(PACKAGES)
    right = right_code(r, name)
    # That the tests notice each bug takes seconds to find out: tests/test_families.py does it for the whole pool.
    broken, planted = plant(rnd, right, bugs(r), 1 + level, lambda code: True)
    folder = f"/home/user/{name}"
    write = lambda code: here(f"{name}.py", code)
    return {
        "deliverables": [f"{folder}/{name}.py"], "program": f"{folder}/{name}.py",
        "task": f"{folder}/{name}.py is the queue of our training server, and it misbehaves: people report runs that can't be stopped, bills that don't match the work, and runs that are stuck after something went wrong elsewhere.\n\n{folder}/docs/{name}.md says how the queue has to work. Please repair {name}.py so that it does all of that. Keep it one file that uses only Python's standard library. There is no real trainer here, so you have to play it yourself if you want to try something. We will test it with a trainer and an auth server of our own.",
        "truth": "planted: " + "; ".join(planted),
        "setup": f"set -euo pipefail\nrm -rf {folder}\nmkdir -p {folder}/docs\ncd {folder}\n" + here(f"docs/{name}.md", document(r, name), "MD") + write(broken),
        "initial_test": f"def test_package_is_there():\n    assert 'class Service' in open('{folder}/{name}.py').read()",
        "final_test": hidden_test(r, name), "solution": f"set -euo pipefail\ncd {folder}\ncat docs/{name}.md {name}.py\n" + write(right) + f"python3 -B -c 'import {name}'", "careless": careless(right, bugs(r), planted)}


FINAL = '''import json, subprocess

KIT = r"""
import json, shutil, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, "@FOLDER@")
from @NAME@ import Service

OK, GONE, WHY, PRICE, FACTOR = "@OK@", "@GONE@", "@WHY@", @PRICE@, @FACTOR@
out, log, bills, folder = [], [], [], Path(tempfile.mkdtemp())


class Denied(Exception):
    pass


class Trainer:
    gates = {}              # name of a run -> how many of its steps may end

    def start(self, config):
        log.append(f"start {config['name']}")
        if config.get("broken") == "start":
            raise ValueError("no data")
        return config.get("steps", 2)

    def step(self, config, n):
        log.append(f"step {config['name']} {n}")
        if config["name"] in self.gates:
            assert self.gates[config["name"]].acquire(timeout=40)
        if config.get("broken") == n:
            raise ValueError("loss is nan")
        return config.get("tokens", 10)

    def finish(self, config):
        log.append(f"finish {config['name']}")
        return {"weights": [config["name"]]}


class Auth:
    denied, no_bills = set(), set()

    def check(self, key):
        if key in self.denied:
            raise Denied("budget exhausted")

    def bill(self, key, cost, ref):
        if key in self.no_bills:
            raise ConnectionError("no answer")
        bills.append([key, cost, ref])


def gate(*names):
    for name in names:
        Trainer.gates[name] = threading.Semaphore(0)


def let(name, steps=1):
    for _ in range(steps):
        Trainer.gates[name].release()


def until(what):
    # Only against waiting for ever: a right queue is there long before
    end = time.time() + 30
    while not what():
        assert time.time() < end, f"nothing happens any more: {log}"
        time.sleep(0.005)


def quiet():
    # Nothing new for a while. If the machine is slow, this can only miss a mistake, never find one that isn't there.
    seen, same = None, 0
    while same < 12:
        now = (len(log), len(bills))
        same = same + 1 if now == seen else 0
        seen = now
        time.sleep(0.02)


def service(name="runs", **kw):
    return Service(Trainer(), Auth(), folder / f"{name}.json", **kw)


def state(s, *ids):
    return [s.status(i)["status"] for i in ids]


def ended(s, *ids):
    until(lambda: all(x not in ("queued", "running") for x in state(s, *ids)))


def refs(*ids):
    names = {i: f"run{n}" for n, i in enumerate(ids)}
    return [[key, cost, " ".join([names[ref.split()[0]], *ref.split()[1:]])] for key, cost, ref in bills]


def main():
    global out
@BODY@

main()
print(json.dumps(out))
"""


def scene(body):
    code = KIT.replace("@BODY@", "\\n".join("    " + line for line in body.strip("\\n").split("\\n")))
    p = subprocess.run(["python3", "-B", "-c", code], capture_output=True, text=True, timeout=90)
    assert p.returncode == 0, p.stderr[-1200:]
    return json.loads(p.stdout.splitlines()[-1])


def test_a_run_from_beginning_to_end():
    assert scene("""
s = service()
config = {"name": "a", "tokens": 10}
gate("a")
a = s.submit("k", config)
config["name"] = "changed"
until(lambda: "step a 1" in log)
out.append(s.status(a))
let("a")
until(lambda: s.status(a)["step"] == 1 and len(bills) == 1)
out.append(s.status(a))
let("a")
ended(s, a)
out += [s.status(a), log, refs(a)]""") == [
        {"status": "running", "step": 0, "steps": 2, "cost": 0, "error": None, "result": None}, {"status": "running", "step": 1, "steps": 2, "cost": 10 * @PRICE@, "error": None, "result": None},
        {"status": "@OK@", "step": 2, "steps": 2, "cost": 20 * @PRICE@, "error": None, "result": {"weights": ["a"]}}, ["start a", "step a 1", "step a 2", "finish a"], [["k", 10 * @PRICE@, "run0 step 1"], ["k", 10 * @PRICE@, "run0 step 2"]]]


def test_a_custom_loss_costs_more():
    assert scene("""
s = service()
a, b = s.submit("k", {"name": "a", "loss": "custom", "steps": 3, "tokens": 7}), s.submit("j", {"name": "b", "loss": "nll", "steps": 1, "tokens": 7})
ended(s, a, b)
out += [s.status(a)["cost"], s.status(b)["cost"], sorted(b[1] for b in bills)]""") == [21 * @PRICE@ * @FACTOR@, 7 * @PRICE@, sorted([7 * @PRICE@ * @FACTOR@] * 3 + [7 * @PRICE@])]


def test_room_and_order():
    assert scene("""
s = service(limit=2)
gate(*"abcd")
a, b, c, d = [s.submit(f"key-{n}", {"name": n, "steps": 1}) for n in "abcd"]
until(lambda: len(log) == 4)
quiet()
out.append(state(s, a, b, c, d))
let("b")
ended(s, b)
until(lambda: "step c 1" in log)
quiet()
out.append(state(s, a, b, c, d))
[let(n) for n in "acd"]
ended(s, a, c, d)
out.append([line for line in log if line.startswith("start c") or line.startswith("start d")])""") == [["running", "running", "queued", "queued"], ["running", "@OK@", "running", "queued"], ["start c", "start d"]]


def test_cancel():
    assert scene("""
s = service(limit=1)
gate("a", "c")
a, b, c = [s.submit(f"key-{n}", {"name": n, "steps": 3}) for n in "abc"]
until(lambda: "step a 1" in log)
out += [s.cancel(b), state(s, b), s.cancel(a)]
let("a", 3)
ended(s, a)
out += [s.status(a), refs(a), s.cancel(a), s.cancel(b), state(s, a, b)]
until(lambda: "step c 1" in log)
let("c", 3)
ended(s, c)
before = s.status(c)
out += [s.cancel(c), s.status(c) == before, before["status"], [line for line in log if " a" in line or " b" in line]]
for call in (s.status, s.cancel):
    try:
        call("nobody")
        out.append("no error")
    except KeyError:
        out.append("KeyError")""") == [
        True, ["cancelled"], True, {"status": "cancelled", "step": 1, "steps": 3, "cost": 10 * @PRICE@, "error": None, "result": None}, [["key-a", 10 * @PRICE@, "run0 step 1"]], False, False, ["cancelled", "cancelled"],
        False, True, "@OK@", ["start a", "step a 1"], "KeyError", "KeyError"]


def test_cancel_during_the_last_step():
    assert scene("""
s = service()
gate("a")
a = s.submit("k", {"name": "a", "steps": 1})
until(lambda: "step a 1" in log)
out.append(s.cancel(a))
let("a")
ended(s, a)
out += [s.status(a), len(bills), log[-1]]""") == [True, {"status": "cancelled", "step": 1, "steps": 1, "cost": 10 * @PRICE@, "error": None, "result": None}, 1, "step a 1"]


def test_a_key_that_may_not_go_on():
    assert scene("""
s = service()
gate("a")
a = s.submit("k", {"name": "a", "steps": 3})
until(lambda: "step a 1" in log)
Auth.denied.add("k")
let("a", 3)
ended(s, a)
out += [s.status(a), len(bills), log]""") == [{"status": "failed", "step": 1, "steps": 3, "cost": 10 * @PRICE@, "error": "Denied: budget exhausted", "result": None}, 1, ["start a", "step a 1"]]


def test_a_bill_that_fails():
    assert scene("""
s = service()
Auth.no_bills.add("k")
a = s.submit("k", {"name": "a", "steps": 3})
ended(s, a)
out += [s.status(a), log]""") == [{"status": "failed", "step": 1, "steps": 3, "cost": 10 * @PRICE@, "error": "ConnectionError: no answer", "result": None}, ["start a", "step a 1"]]


def test_failures_stay_where_they_are():
    assert scene("""
s = service(limit=1)
a, b, c, d = [s.submit(f"key-{n}", {"name": n, "steps": 3, "broken": x}) for n, x in (("a", "start"), ("b", 2), ("c", 1), ("d", None))]
ended(s, a, b, c, d)
out += [[s.status(i)[k] for k in ("status", "step", "steps", "cost", "error")] for i in (a, b, c, d)] + [refs(a, b, c, d)]""") == [
        ["failed", 0, None, 0, "ValueError: no data"], ["failed", 1, 3, 10 * @PRICE@, "ValueError: loss is nan"], ["failed", 0, 3, 0, "ValueError: loss is nan"], ["@OK@", 3, 3, 30 * @PRICE@, None],
        [["key-b", 10 * @PRICE@, "run1 step 1"], *(["key-d", 10 * @PRICE@, f"run3 step {n}"] for n in (1, 2, 3))]]


def test_restart():
    assert scene("""
s = service(limit=1)
z, y = s.submit("k", {"name": "z", "steps": 1}), s.submit("k", {"name": "y", "steps": 1, "broken": 1})
ended(s, z, y)
gate("a")
a, b, c = [s.submit(f"key-{n}", {"name": n, "steps": 3}) for n in "abc"]
s.cancel(c)
until(lambda: "step a 1" in log)
let("a")
until(lambda: "step a 2" in log)
shutil.copy(folder / "runs.json", folder / "copy.json")         # the machine goes down here
new = service("copy", limit=1)
quiet()
out += [[new.status(i)[k] for k in ("status", "step", "cost", "error")] for i in (z, y, a, b, c)] + [new.cancel(a), "start b" in log]
d = new.submit("k", {"name": "d", "steps": 1})
ended(new, d)
out += [state(new, d), state(service("copy"), z, y, a, b, c, d)]""") == [
        ["@OK@", 1, 10 * @PRICE@, None], ["failed", 0, 0, "ValueError: loss is nan"], ["@GONE@", 1, 10 * @PRICE@, "@WHY@"], ["@GONE@", 0, 0, "@WHY@"], ["cancelled", 0, 0, None], False, False,
        ["@OK@"], ["@OK@", "failed", "@GONE@", "@GONE@", "cancelled", "@OK@"]]


def test_close():
    assert scene("""
s = service(limit=1)
gate("a")
a, b = s.submit("k", {"name": "a", "steps": 3}), s.submit("j", {"name": "b"})
until(lambda: "step a 1" in log)
closing = threading.Thread(target=s.close)
closing.start()
until(lambda: state(s, b) == ["cancelled"] or not closing.is_alive())
quiet()
out += [closing.is_alive(), state(s, a, b)]
let("a", 3)
closing.join(30)
out += [closing.is_alive(), state(s, a, b), s.status(a)["step"], len(bills)]
try:
    s.submit("k", {"name": "c"})
    out.append("no error")
except RuntimeError:
    out.append("RuntimeError")
quiet()
out.append(log)""") == [True, ["running", "cancelled"], False, ["cancelled", "cancelled"], 1, 1, "RuntimeError", ["start a", "step a 1"]]


def test_the_status_belongs_to_the_caller():
    assert scene("""
s = service()
a = s.submit("k", {"name": "a"})
ended(s, a)
mine = s.status(a)
mine["result"]["weights"].append("x")
mine["status"] = "x"
out.append(s.status(a))""") == [{"status": "@OK@", "step": 2, "steps": 2, "cost": 20 * @PRICE@, "error": None, "result": {"weights": ["a"]}}]
'''

PER_KEY = '''

def test_one_run_for_each_key():
    assert scene("""
s = service(limit=2)
gate(*"abc")
a, b, c = s.submit("k", {"name": "a", "steps": 1}), s.submit("k", {"name": "b", "steps": 1}), s.submit("j", {"name": "c", "steps": 1})
until(lambda: "step a 1" in log and ("step c 1" in log or "step b 1" in log))
quiet()
out.append(state(s, a, b, c))
let("a")
until(lambda: "step b 1" in log)
out.append(state(s, a, b, c))
let("b")
let("c")
ended(s, a, b, c)""") == [["running", "queued", "running"], [OK, "running", "running"]]
'''.replace("[OK,", '["@OK@",')

PRIORITY = '''

def test_priority():
    assert scene("""
s = service(limit=1)
gate("a")
ids = [s.submit(f"key-{n}", {"name": n, "steps": 1} | ({} if p is None else {"priority": p})) for n, p in (("a", 0), ("b", -1), ("c", None), ("d", 5), ("e", 0), ("f", 5))]
until(lambda: "step a 1" in log)
let("a")
ended(s, *ids)
out.append([line[6:] for line in log if line.startswith("start")])""") == [["a", "d", "f", "c", "e", "b"]]
'''
