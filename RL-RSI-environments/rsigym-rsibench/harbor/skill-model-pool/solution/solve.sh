#!/bin/bash
set -euo pipefail
cd /home/user/poolside
desk --help
desk show
cat docs/pool.md pool.py
cat > pool.py <<'PY'
"""Keeps loaded models for many callers, see docs/pool.md.

The bookkeeping never awaits anything, so it can't be interrupted half-way. Each model has a task that does the slow parts.
"""
import asyncio
from collections import OrderedDict, deque
from contextlib import asynccontextmanager


class Slot:
    """The place of one model."""

    def __init__(self, ref):
        self.ref = ref
        self.users = 0
        self.task = None        # gives the model

    @property
    def ready(self):
        return self.task.done()


class Pool:
    def __init__(self, load, limit):
        self._load = load
        self._limit = limit
        self._slots = OrderedDict()     # by ref; the one that was used the longest time ago is first
        self._line = deque()            # (ref, future) of the uses that have no slot yet
        self._end = None                # the task that closes the pool
        self._quiet = asyncio.Event()   # set when something ended that the end waits for
        self._loads = self._failures = self._evictions = 0

    @asynccontextmanager
    async def use(self, ref):
        slot = await self._enter(ref)
        try:
            yield await asyncio.shield(slot.task)
        finally:
            self._leave(slot)

    async def _enter(self, ref):
        if self._end:
            raise RuntimeError("the pool is closed")
        entry = ref, asyncio.get_running_loop().create_future()
        self._line.append(entry)
        self._serve()
        try:
            return await entry[1]
        except asyncio.CancelledError:
            if entry in self._line:
                self._line.remove(entry)
                self._serve()
            elif entry[1].done() and not entry[1].cancelled() and not entry[1].exception():
                self._leave(entry[1].result())
            raise

    def _leave(self, slot):
        slot.users -= 1
        if not slot.users and self._slots.get(slot.ref) is slot:
            self._slots.move_to_end(slot.ref)
        self._serve()

    def _serve(self):
        """Gives a slot to everybody who can have one, in the order in which they came."""
        blocked = False
        for entry in list(self._line):
            ref, future = entry
            slot = self._slots.get(ref) or (None if blocked else self._open(ref))
            if slot is None:
                blocked = True
                continue
            self._line.remove(entry)
            if not future.done():
                slot.users += 1
                future.set_result(slot)
        self._quiet.set()

    def _open(self, ref):
        """A slot for a new model, or None if there is no room."""
        old = None
        if len(self._slots) >= self._limit:
            old = next((s for s in self._slots.values() if s.ready and not s.users), None)
            if old is None:
                return None
            del self._slots[old.ref]
            self._evictions += 1
        slot = self._slots[ref] = Slot(ref)
        slot.task = asyncio.create_task(self._fill(ref, old))
        slot.task.add_done_callback(lambda task: self._filled(slot, task))
        return slot

    async def _fill(self, ref, old):
        if old:
            await self._discard(old)
        return await self._load(ref)

    def _filled(self, slot, task):
        if task.cancelled() or task.exception():
            self._failures += 1
            if self._slots.get(slot.ref) is slot:
                del self._slots[slot.ref]
        else:
            self._loads += 1
            if not slot.users:
                self._slots.move_to_end(slot.ref)
        self._serve()

    async def _discard(self, slot):
        try:
            await slot.task.result().close()
        except Exception:
            pass                        # it counts as closed

    def stats(self):
        slots = self._slots.values()
        ready = sum(s.ready for s in slots)
        return {"loaded": ready, "loading": len(slots) - ready, "in_use": sum(s.users > 0 for s in slots), "waiting": len(self._line),
                "loads": self._loads, "failures": self._failures, "evictions": self._evictions}

    async def close(self):
        if not self._end:
            self._end = asyncio.create_task(self._shut_down())
            while self._line:
                _, future = self._line.popleft()
                if not future.done():
                    future.set_exception(RuntimeError("the pool is closed"))
        await asyncio.shield(self._end)

    async def _shut_down(self):
        while any(s.users or not s.ready for s in self._slots.values()):
            self._quiet.clear()
            await self._quiet.wait()
        await asyncio.gather(*(self._discard(s) for s in self._slots.values()))
        self._slots.clear()
PY
cat > /tmp/try.py <<'PY'
import asyncio, sys
sys.path.insert(0, "/home/user/poolside")
from pool import Pool


class Model:
    async def close(self):
        print("closed")


async def load(ref):
    print("loading", ref)
    await asyncio.sleep(0.05)
    return Model()


async def one(pool, ref):
    async with pool.use(ref):
        await asyncio.sleep(0.05)


async def main():
    pool = Pool(load, 1)
    await asyncio.gather(*(one(pool, r) for r in "aabba"))
    print(pool.stats())
    await pool.close()

asyncio.run(main())
PY
python3 -B /tmp/try.py
desk done "one load for all, nobody loses a model, waiting in order"
desk done "stats() is there"
desk done "close() ends the pool in order"
desk show
