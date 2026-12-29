import json, subprocess

KIT = r"""
import json, shutil, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, "/home/user/signalbox")
from signalbox import Service

OK, GONE, WHY, PRICE, FACTOR = "finished", "interrupted", "cut off by a restart", 7, 2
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
    code = KIT.replace("@BODY@", "\n".join("    " + line for line in body.strip("\n").split("\n")))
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
        {"status": "running", "step": 0, "steps": 2, "cost": 0, "error": None, "result": None}, {"status": "running", "step": 1, "steps": 2, "cost": 10 * 7, "error": None, "result": None},
        {"status": "finished", "step": 2, "steps": 2, "cost": 20 * 7, "error": None, "result": {"weights": ["a"]}}, ["start a", "step a 1", "step a 2", "finish a"], [["k", 10 * 7, "run0 step 1"], ["k", 10 * 7, "run0 step 2"]]]


def test_a_custom_loss_costs_more():
    assert scene("""
s = service()
a, b = s.submit("k", {"name": "a", "loss": "custom", "steps": 3, "tokens": 7}), s.submit("j", {"name": "b", "loss": "nll", "steps": 1, "tokens": 7})
ended(s, a, b)
out += [s.status(a)["cost"], s.status(b)["cost"], sorted(b[1] for b in bills)]""") == [21 * 7 * 2, 7 * 7, sorted([7 * 7 * 2] * 3 + [7 * 7])]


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
out.append([line for line in log if line.startswith("start c") or line.startswith("start d")])""") == [["running", "running", "queued", "queued"], ["running", "finished", "running", "queued"], ["start c", "start d"]]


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
        True, ["cancelled"], True, {"status": "cancelled", "step": 1, "steps": 3, "cost": 10 * 7, "error": None, "result": None}, [["key-a", 10 * 7, "run0 step 1"]], False, False, ["cancelled", "cancelled"],
        False, True, "finished", ["start a", "step a 1"], "KeyError", "KeyError"]


def test_cancel_during_the_last_step():
    assert scene("""
s = service()
gate("a")
a = s.submit("k", {"name": "a", "steps": 1})
until(lambda: "step a 1" in log)
out.append(s.cancel(a))
let("a")
ended(s, a)
out += [s.status(a), len(bills), log[-1]]""") == [True, {"status": "cancelled", "step": 1, "steps": 1, "cost": 10 * 7, "error": None, "result": None}, 1, "step a 1"]


def test_a_key_that_may_not_go_on():
    assert scene("""
s = service()
gate("a")
a = s.submit("k", {"name": "a", "steps": 3})
until(lambda: "step a 1" in log)
Auth.denied.add("k")
let("a", 3)
ended(s, a)
out += [s.status(a), len(bills), log]""") == [{"status": "failed", "step": 1, "steps": 3, "cost": 10 * 7, "error": "Denied: budget exhausted", "result": None}, 1, ["start a", "step a 1"]]


def test_a_bill_that_fails():
    assert scene("""
s = service()
Auth.no_bills.add("k")
a = s.submit("k", {"name": "a", "steps": 3})
ended(s, a)
out += [s.status(a), log]""") == [{"status": "failed", "step": 1, "steps": 3, "cost": 10 * 7, "error": "ConnectionError: no answer", "result": None}, ["start a", "step a 1"]]


def test_failures_stay_where_they_are():
    assert scene("""
s = service(limit=1)
a, b, c, d = [s.submit(f"key-{n}", {"name": n, "steps": 3, "broken": x}) for n, x in (("a", "start"), ("b", 2), ("c", 1), ("d", None))]
ended(s, a, b, c, d)
out += [[s.status(i)[k] for k in ("status", "step", "steps", "cost", "error")] for i in (a, b, c, d)] + [refs(a, b, c, d)]""") == [
        ["failed", 0, None, 0, "ValueError: no data"], ["failed", 1, 3, 10 * 7, "ValueError: loss is nan"], ["failed", 0, 3, 0, "ValueError: loss is nan"], ["finished", 3, 3, 30 * 7, None],
        [["key-b", 10 * 7, "run1 step 1"], *(["key-d", 10 * 7, f"run3 step {n}"] for n in (1, 2, 3))]]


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
        ["finished", 1, 10 * 7, None], ["failed", 0, 0, "ValueError: loss is nan"], ["interrupted", 1, 10 * 7, "cut off by a restart"], ["interrupted", 0, 0, "cut off by a restart"], ["cancelled", 0, 0, None], False, False,
        ["finished"], ["finished", "failed", "interrupted", "interrupted", "cancelled", "finished"]]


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
out.append(s.status(a))""") == [{"status": "finished", "step": 2, "steps": 2, "cost": 20 * 7, "error": None, "result": {"weights": ["a"]}}]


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
ended(s, a, b, c)""") == [["running", "queued", "running"], ["finished", "running", "running"]]


def test_priority():
    assert scene("""
s = service(limit=1)
gate("a")
ids = [s.submit(f"key-{n}", {"name": n, "steps": 1} | ({} if p is None else {"priority": p})) for n, p in (("a", 0), ("b", -1), ("c", None), ("d", 5), ("e", 0), ("f", 5))]
until(lambda: "step a 1" in log)
let("a")
ended(s, *ids)
out.append([line[6:] for line in log if line.startswith("start")])""") == [["a", "d", "f", "c", "e", "b"]]

