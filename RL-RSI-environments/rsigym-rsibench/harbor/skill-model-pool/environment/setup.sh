mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/poolside /var/lib/desk
mkdir -p /home/user/poolside/docs /var/lib/desk
cat > /usr/local/bin/desk <<'PY'
#!/usr/bin/env python3
"""The team's requests, one after the other. Output is JSON."""
import argparse, json, sys
STATE = "/var/lib/desk/state.json"

ap = argparse.ArgumentParser(prog="desk", description=__doc__, epilog="exit codes: 0 ok, 2 wrong use, 3 no request is open")
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("show", help="all requests that have arrived so far; at most one of them is open")
p = sub.add_parser("done", help="close the open request; prints the next one, if there is one. A closed request stays closed")
p.add_argument("note", help="what you did, in a few words")
a = ap.parse_args()
with open(STATE) as f:
    state = json.load(f)
n = len(state["notes"])
if a.cmd == "done":
    if n == len(state["requests"]):
        print(json.dumps({"error": "no request is open"}), file=sys.stderr)
        sys.exit(3)
    if not a.note.strip():
        print(json.dumps({"error": "the note is empty"}), file=sys.stderr)
        sys.exit(2)
    state["notes"].append(a.note)
    n += 1
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
    print(json.dumps({"closed": n, "next": state["requests"][n] if n < len(state["requests"]) else None}, indent=1, ensure_ascii=False))
else:
    print(json.dumps([{"number": i + 1, "status": "closed" if i < n else "open", "text": t} for i, t in enumerate(state["requests"][:n + 1])], indent=1, ensure_ascii=False))
PY
chmod 755 /usr/local/bin/desk
python3 - <<'PY'
import json
requests = [
    "Repair /home/user/poolside/pool.py so that it does everything that /home/user/poolside/docs/pool.md says.",
    "Monitoring needs numbers. Please add pool.stats(), an ordinary method (not async) that returns a dictionary with these whole numbers: "
    "\"loaded\" (models in the pool that are ready), \"loading\" (models in the pool that aren't ready yet), \"in_use\" (models in the pool with at least one use, ready or not), \"waiting\" (uses that wait for room), "
    "and, counted since the pool was made, \"loads\" (loads that succeeded), \"failures\" (loads that failed) and \"evictions\" (models that had to make room). It must not change anything.",
    "We want to shut the server down in an orderly way. Please add `await pool.close()`. From the moment it is called, pool.use() raises RuntimeError when it is entered, and uses that wait for room get a RuntimeError too. "
    "Uses that have their place already go on as if nothing had happened, also if their model is still loading. When the last of them has ended and no load is running any more, all models are closed. "
    "close() returns after that. If closing a model fails, the others are closed all the same, and close() doesn't raise. Calling it a second time, even while the first call is still waiting, does no harm: it also returns when everything is closed, and no model is closed twice. "
    "If a caller of close() is cancelled, the shutdown goes on. Afterwards stats() shows 0 for loaded, loading, in_use and waiting. Models that are closed this way are no evictions."]
json.dump({"requests": requests, "notes": []}, open("/var/lib/desk/state.json", "w"), indent=1)
PY
cd /home/user/poolside
cat > docs/pool.md <<'MD'
# The pool

```python
pool = Pool(load, limit=4)
async with pool.use("birch-large") as model:
    ...
```

`load(ref)` is a coroutine function that takes a while and returns a model, or raises. A model has a coroutine method `close()`, which also takes a while. `limit` is the number of models that memory has room for, at least 1.

## Loading

1. A model is loaded when it is used for the first time, and then stays in the pool.
2. While it is loading, other uses of the same model wait for the same load. There is never a second one.
3. If the load fails, everybody who waits for it gets its exception, and the model isn't in the pool any more. The next use tries again.
4. A caller can be cancelled at any time. That doesn't disturb the load or anybody else. If all callers of a load have given up, it still goes on, and the model stays in the pool.

## Room

5. Loading and loaded models take up room, and there are never more than `limit` of them. A model that is being closed takes up room until its `close()` has returned.
6. If a model is needed that isn't in the pool, and there is no room, the pool closes a model that is ready and that nobody uses: the one whose last use ended the longest time ago. (A model that was loaded, but never used because everybody gave up, counts from the end of its loading.) The new load starts when `close()` has returned. If `close()` raises, the model counts as closed all the same.
7. If all models are in use or loading, the use waits until one of them can make room. Uses that wait get their turn in the order in which they came. A use that waits doesn't hold up others whose model is in the pool.
8. A model in use is never closed. Using a model that is ready never waits for anything.
MD
cat > pool.py <<'PY'
"""Keeps loaded models for many callers, see docs/pool.md."""
from collections import OrderedDict
from contextlib import asynccontextmanager


class Pool:
    def __init__(self, load, limit):
        self._load = load
        self._limit = limit
        self._models = OrderedDict()

    @asynccontextmanager
    async def use(self, ref):
        if ref not in self._models:
            while len(self._models) >= self._limit:
                _, old = self._models.popitem(last=False)
                await old.close()
            self._models[ref] = await self._load(ref)
        self._models.move_to_end(ref)
        yield self._models[ref]
PY
