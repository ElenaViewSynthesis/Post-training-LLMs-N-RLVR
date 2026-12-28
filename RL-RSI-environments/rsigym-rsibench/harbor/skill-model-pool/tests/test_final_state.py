import json, subprocess

import pytest

KIT = r'''
import asyncio, json, sys
sys.path.insert(0, "/home/user/poolside")
from pool import Pool

log, gates = [], {}


async def settle():
    """Lets everything run that can run."""
    for _ in range(60):
        await asyncio.sleep(0)


class Model:
    def __init__(self, ref):
        self.ref, self.users = ref, 0

    async def close(self):
        assert self.users == 0, f"{self.ref} is closed while in use"
        log.append(f"closing {self.ref}")
        if gate := gates.get(f"close {self.ref}"):
            await gate.wait()
        log.append(f"closed {self.ref}")
        if self.ref.startswith("bad"):
            raise OSError("can't close")


async def load(ref):
    log.append(f"loading {ref}")
    if gate := gates.get(ref):
        await gate.wait()
    if ref in failing:
        raise ValueError(f"no {ref}")
    log.append(f"loaded {ref}")
    return Model(ref)

failing = set()


class Caller:
    """Uses a model until it is told to stop."""

    def __init__(self, pool, ref):
        self.ref, self.stop, self.state = ref, asyncio.Event(), "waiting"
        self.task = asyncio.create_task(self.run(pool))

    async def run(self, pool):
        try:
            async with pool.use(self.ref) as model:
                assert model.ref == self.ref
                model.users += 1
                self.state = "using"
                try:
                    await self.stop.wait()
                finally:
                    model.users -= 1
            self.state = "done"
        except asyncio.CancelledError:
            self.state = "cancelled"
            raise
        except Exception as e:
            self.state = f"{type(e).__name__}: {e}" if isinstance(e, ValueError) else type(e).__name__


async def callers(pool, *refs):
    found = []
    for ref in refs:
        found.append(Caller(pool, ref))
        await settle()
    return found


async def end(*cs):
    for c in cs:
        c.stop.set()
        await settle()


def gate(*names):
    for n in names:
        gates[n] = asyncio.Event()


async def open_gate(name):
    gates[name].set()
    await settle()


def states(*cs):
    return [c.state for c in cs]


async def main():
    global out
@@BODY@@

out = []
asyncio.run(asyncio.wait_for(main(), 20))
print(json.dumps(out))
'''


def scene(body):
    code = KIT.replace("@@BODY@@", "\n".join("    " + l for l in body.strip("\n").split("\n")))
    p = subprocess.run(["python3", "-B", "-c", code], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-1200:]
    assert "never retrieved" not in p.stderr and "never awaited" not in p.stderr, p.stderr[-800:]
    return json.loads(p.stdout.splitlines()[-1])


def test_one_load_for_all():
    assert scene('''
gate("a")
pool = Pool(load, 2)
cs = [Caller(pool, "a") for _ in range(5)]
await settle()
out += [states(*cs), list(log)]
await open_gate("a")
out += [states(*cs), list(log)]
await end(*cs)
await end(*await callers(pool, "a"))
out += [states(*cs), log]''') == [["waiting"] * 5, ["loading a"], ["using"] * 5, ["loading a", "loaded a"], ["done"] * 5, ["loading a", "loaded a"]]


def test_failed_loads():
    assert scene('''
gate("a")
failing.add("a")
pool = Pool(load, 1)
cs = await callers(pool, "a", "a", "b")
out.append(states(*cs))
await open_gate("a")
out.append(states(*cs))
failing.clear()
await end(cs[2])
d, = await callers(pool, "a")
out += [states(d), log]''') == [["waiting"] * 3, ["ValueError: no a", "ValueError: no a", "using"], ["using"], ["loading a", "loading b", "loaded b", "closing b", "closed b", "loading a", "loaded a"]]


def test_callers_who_give_up():
    assert scene('''
gate("a", "b")
pool = Pool(load, 2)
cs = await callers(pool, "a", "a", "b")
cs[0].task.cancel()
cs[2].task.cancel()
await settle()
out.append(states(*cs))
await open_gate("a")
await open_gate("b")
out.append(states(*cs))
d, = await callers(pool, "b")
d.task.cancel()
await settle()
e, = await callers(pool, "b")
out += [states(d, e), log]''') == [["cancelled", "waiting", "cancelled"], ["cancelled", "using", "cancelled"], ["cancelled", "using"], ["loading a", "loading b", "loaded a", "loaded b"]]


def test_who_makes_room():
    assert scene('''
pool = Pool(load, 3)
a, b, c = await callers(pool, "a", "b", "c")
a2, = await callers(pool, "a")
await end(a, c, b)
await end(a2)
for ref in ("d", "e", "f"):
    await end(*await callers(pool, ref))
out.append([l for l in log if l.startswith("clos")])
log.clear()
await callers(pool, "e")
await callers(pool, "g", "h")
out.append(log)''') == [["closing c", "closed c", "closing b", "closed b", "closing a", "closed a"], ["closing d", "closed d", "loading g", "loaded g", "closing f", "closed f", "loading h", "loaded h"]]


def test_closing_takes_up_room():
    assert scene('''
gate("close a", "close bad")
pool = Pool(load, 2)
await end(*await callers(pool, "a", "bad"))
c, = await callers(pool, "c")
out += [states(c), log[-1]]
b, = await callers(pool, "bad")
out.append(states(b))
d, = await callers(pool, "a")
out.append([*states(d), log[-1]])
await end(b)
out.append([*states(d), log[-1]])
await open_gate("close bad")
out.append([*states(d), log[-1]])
await open_gate("close a")
out += [states(c, d), log[4:]]''') == [["waiting"], "closing a", ["using"], ["waiting", "closing a"], ["waiting", "closing bad"], ["using", "loaded a"], ["using", "using"],
                                       ["closing a", "closing bad", "closed bad", "loading a", "loaded a", "closed a", "loading c", "loaded c"]]


def test_waiting_for_room():
    assert scene('''
pool = Pool(load, 2)
a, b = await callers(pool, "a", "b")
c, d, e, c2 = await callers(pool, "c", "d", "e", "c")
a2, = await callers(pool, "a")
out.append(states(c, d, e, c2, a2))
d.task.cancel()
await end(a)
out.append(states(c, d, e, c2, a2))
await end(a2)
out.append(states(c, d, e, c2))
await end(c)
out.append(states(e, c2))
await end(c2)
out += [states(e), log]''') == [["waiting"] * 4 + ["using"], ["waiting", "cancelled", "waiting", "waiting", "using"], ["using", "cancelled", "waiting", "using"], ["waiting", "using"], ["using"],
                                ["loading a", "loaded a", "loading b", "loaded b", "closing a", "closed a", "loading c", "loaded c", "closing c", "closed c", "loading e", "loaded e"]]


def test_turns_in_order():
    assert scene('''
pool = Pool(load, 1)
a, b, c, d = await callers(pool, "a", "b", "c", "d")
out.append(states(a, b, c, d))
await end(a)
out.append(states(b, c, d))
await end(b)
out.append(states(c, d))
await end(c)
out.append(states(d))''') == [["using", "waiting", "waiting", "waiting"], ["using", "waiting", "waiting"], ["using", "waiting"], ["using"]]


def test_a_load_that_everybody_left_makes_room_only_when_it_is_done():
    assert scene('''
gate("a")
pool = Pool(load, 1)
a, b = await callers(pool, "a", "b")
a.task.cancel()
await settle()
out.append([*states(a, b), log[-1]])
await open_gate("a")
out += [states(a, b), log]''') == [["cancelled", "waiting", "loading a"], ["cancelled", "using"], ["loading a", "loaded a", "closing a", "closed a", "loading b", "loaded b"]]


def test_an_error_inside_a_use():
    assert scene('''
pool = Pool(load, 1)
try:
    async with pool.use("a"):
        raise KeyError("mine")
except KeyError as e:
    out.append(str(e))
await end(*await callers(pool, "b"))
out.append(log)''') == ["'mine'", ["loading a", "loaded a", "closing a", "closed a", "loading b", "loaded b"]]


def test_turn_that_comes_while_giving_up():
    assert scene('''
pool = Pool(load, 1)
a, b, c = await callers(pool, "a", "b", "c")
a.stop.set()
await asyncio.sleep(0)
b.task.cancel()
await settle()
out.append(states(a, b, c))
await end(c)
d, = await callers(pool, "d")
out.append(states(c, d))''') == [["done", "cancelled", "using"], ["done", "using"]]


def test_stats():
    got = scene('''
gate("b", "close a")
pool = Pool(load, 2)
show = lambda: out.append(pool.stats())
show()
a, a2, b = await callers(pool, "a", "a", "b")
show()
c, d = await callers(pool, "c", "d")
show()
await end(a, a2)
show()
await open_gate("close a")
show()
failing.add("b")
await open_gate("b")
show()
await end(c)
failing.add("e")
e, = await callers(pool, "e")
show()
await end(d)
show()''')
    assert [", ".join(f"{k} {v!r}" for k, v in sorted(g.items())) for g in got] == [
                   "evictions 0, failures 0, in_use 0, loaded 0, loading 0, loads 0, waiting 0",
                   "evictions 0, failures 0, in_use 2, loaded 1, loading 1, loads 1, waiting 0",
                   "evictions 0, failures 0, in_use 2, loaded 1, loading 1, loads 1, waiting 2",
                   "evictions 1, failures 0, in_use 2, loaded 0, loading 2, loads 1, waiting 1",
                   "evictions 1, failures 0, in_use 2, loaded 1, loading 1, loads 2, waiting 1",
                   "evictions 1, failures 1, in_use 2, loaded 2, loading 0, loads 3, waiting 0",
                   "evictions 2, failures 2, in_use 1, loaded 1, loading 0, loads 3, waiting 0",
                   "evictions 2, failures 2, in_use 0, loaded 1, loading 0, loads 3, waiting 0"]


def test_orderly_end():
    got = scene('''
gate("b", "close c")
pool = Pool(load, 3)
await end(*await callers(pool, "bad", "c"))
a, b = await callers(pool, "bad", "b")
await end(*await callers(pool, "c"))
c, = await callers(pool, "c")
w, = await callers(pool, "w")
first, second = asyncio.create_task(pool.close()), asyncio.create_task(pool.close())
await settle()
out += [states(a, b, c, w), [first.done(), second.done()]]
late, = await callers(pool, "c")
out.append(states(late))
await end(c)
await end(a)
await open_gate("b")
out += [states(b), [first.done(), second.done()], [l for l in log if l.startswith("clos")]]
await end(b)
out += [sorted(l for l in log if l.startswith("closing")), [first.done(), second.done()]]
await open_gate("close c")
await first
await second
await pool.close()
out += [sorted(l for l in log if l.startswith("closed")), pool.stats()]''')
    assert got == [["using", "waiting", "using", "RuntimeError"], [False, False], ["RuntimeError"], ["using"], [False, False], [], ["closing b", "closing bad", "closing c"], [False, False], ["closed b", "closed bad", "closed c"],
                   {"loaded": 0, "loading": 0, "in_use": 0, "waiting": 0, "loads": 3, "failures": 0, "evictions": 0}]


def test_end_goes_on_without_its_caller():
    assert scene('''
gate("close b", "x")
pool = Pool(load, 2)
a, = await callers(pool, "a")
closing = asyncio.create_task(pool.close())
await settle()
closing.cancel()
await settle()
await end(a)
out.append(list(log))
empty = Pool(load, 1)
await empty.close()
x = Pool(load, 1)
y, = await callers(x, "x")
y.task.cancel()
closing = asyncio.create_task(x.close())
await settle()
out.append(closing.done())
await open_gate("x")
out += [closing.done(), log]''') == [["loading a", "loaded a", "closing a", "closed a"], False, True, ["loading a", "loaded a", "closing a", "closed a", "loading x", "loaded x", "closing x", "closed x"]]


def test_all_requests_are_closed():
    state = json.load(open("/var/lib/desk/state.json"))
    assert len(state["requests"]) == len(state["notes"]) == 3 and all(n.strip() for n in state["notes"])
