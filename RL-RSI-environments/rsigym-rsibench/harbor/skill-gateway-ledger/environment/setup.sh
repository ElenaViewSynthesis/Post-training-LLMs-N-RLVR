mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/billing /var/lib/desk /var/lib/ledger
mkdir -p /home/user/billing/docs /home/user/billing/requests /var/lib/desk /var/lib/ledger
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
cat > /usr/local/bin/ledgerctl <<'PY'
#!/usr/bin/env python3
"""The ledger. Entries are never changed or removed, only added. Output is JSON."""
import argparse, json, sys, time
BILLS, ADDED, PAGE = "/var/lib/ledger/bills.json", "/var/lib/ledger/added.json", 200

ap = argparse.ArgumentParser(prog="ledgerctl", description=__doc__, epilog="exit codes: 0 ok, 2 wrong use, 70 the connection broke before the ledger answered: the entry may have been added or not, 75 the ledger is busy: nothing was added, try again")
sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("entries", help=f"the entries by number, {PAGE} at a time")
p.add_argument("--after", type=int, default=0, metavar="N", help="only entries with a higher number")
p = sub.add_parser("correct", help="add a correction")
p.add_argument("ref", help="the id of the request")
p.add_argument("key", help="the key that gets it")
p.add_argument("amount", type=int, help="in nano-dollars: 500 bills more, -500 gives back")
p.add_argument("reason", help="a few words")
a = ap.parse_args()


def fail(code, text):
    print(json.dumps({"error": text}), file=sys.stderr)
    sys.exit(code)


with open(BILLS) as f:
    bills = json.load(f)
with open(ADDED) as f:
    added = json.load(f)
if a.cmd == "entries":
    found = [e for e in bills + added["entries"] if e["number"] > a.after]
    print(json.dumps({"entries": found[:PAGE], "more": len(found) > PAGE}))
    sys.exit()
if a.amount == 0 or not a.reason.strip():
    fail(2, "an amount of 0 or an empty reason")
if a.key not in {e["key"] for e in bills}:
    fail(2, "unknown key")
if a.ref not in {e["ref"] for e in bills} and not a.ref.startswith("rq-202603"):
    fail(2, "unknown ref")
n = added["calls"] = added["calls"] + 1
busy, lost = n % 9 == 4, n % 13 == 6
entry = {"number": len(bills) + len(added["entries"]) + 1, "kind": "correction", "ref": a.ref, "key": a.key, "nano_usd": a.amount, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "reason": a.reason}
if not busy and not (lost and n // 13 % 2):
    added["entries"].append(entry)
with open(ADDED, "w") as f:
    json.dump(added, f)
if busy:
    fail(75, "the ledger is busy, nothing was added")
if lost:
    fail(70, "the connection broke before the ledger answered")
print(json.dumps(entry))
PY
chmod 755 /usr/local/bin/ledgerctl
cd /home/user/billing
cat > docs/billing.md <<'MD'
# What a request costs, and where it is billed

## The log

`requests/<day>.jsonl` has one line for every attempt of the gateway to get an answer, in the file of the day (UTC) on which the attempt ended.

| Field | |
|---|---|
| `id` | the request. All attempts of one request have the same `id` |
| `received` | when the caller's request came in; the same in all its attempts |
| `ended` | when this attempt ended |
| `key` | who asked |
| `model` | name of the model as in `prices.json` |
| `status` | 200 if the caller got the answer. 499 means that the caller had hung up before |
| `usage` | tokens, or null. `prompt_tokens` includes the cached ones, `prompt_tokens_details.cached_tokens` says how many these are (missing or null: none) |

The gateways in Europe and America write their own local time, with its offset. After a restart, a gateway may write lines again that are there already, also into the file of the next day. Such a line is not another attempt.

## The cost

- Only an attempt with status 200 costs something. A request has at most one.
- Cached prompt tokens cost `cached_input`, the other prompt tokens `input`, and completion tokens `output`. Without `cached_input`, cached tokens cost as much as the others.
- `prices.json` has the prices in dollars for a million tokens. A price holds from the moment `from`, including that second, until the next price of the same model.
- The price that counts is the one that held when the request came in (`received`), however long the answer took.
- We count in whole nano-dollars, 0.000000001 dollars. One dollar for a million tokens is 1000 nano-dollars for a token, so nothing ever has to be rounded.

## The ledger

A bill has the `id` of the request as its `ref`, the `key`, and the amount `nano_usd`. Entries can't be changed or removed. What is wrong is put right with a correction: another entry with the same `ref`, whose amount is added. What counts is the sum of all entries with the same `ref` and `key`.

The day in an `id` is the one on which the request came in (UTC). February is closed: entries for its requests stay as they are.

## Budgets

`budgets.json` says how much each key may spend on the requests of March, in nano-dollars. A key is over its budget as soon as its requests cost more than that together, in the order in which they came in. Exactly as much isn't over.
MD
python3 - <<'PY'
import json, random
from datetime import datetime, timedelta, timezone
rnd = random.Random(314159).random
pick = lambda seq: seq[int(rnd() * len(seq))]
between = lambda a, b: a + int(rnd() * (b - a + 1))
UTC = timezone.utc
at = lambda *a: datetime(2026, 3, *a, tzinfo=UTC)
z = lambda t: t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

prices = [
    {"model": "birch-large", "from": "2026-01-01T00:00:00Z", "input": 3.0, "cached_input": 0.3, "output": 15.0},
    {"model": "birch-large", "from": "2026-03-09T12:00:00Z", "input": 2.5, "cached_input": 0.25, "output": 12.5},
    {"model": "birch-large", "from": "2026-04-01T00:00:00Z", "input": 2.0, "cached_input": 0.2, "output": 10.0},
    {"model": "birch-small", "from": "2026-01-01T00:00:00Z", "input": 0.25, "cached_input": 0.025, "output": 1.25},
    {"model": "cedar", "from": "2026-02-01T00:00:00Z", "input": 0.5, "output": 2.0},
    {"model": "cedar", "from": "2026-03-11T00:00:00Z", "input": 0.6, "output": 2.2}]
json.dump(prices, open("prices.json", "w"), indent=1)
CEDAR = {"model": "cedar", "from": "2026-03-06T00:00:00Z", "input": 0.4, "cached_input": 0.1, "output": 1.6}
PRICE_CHANGE, KEPT_UNTIL, CACHE_BUG = at(9, 12), at(9, 20), (at(4, 9), at(5, 15))


def nano(table, r, when, cached_right=True):
    p = [x for x in table if x["model"] == r["model"] and datetime.fromisoformat(x["from"]) <= when][-1]
    n = r["prompt"] * round(p["input"] * 1000) + r["completion"] * round(p["output"] * 1000)
    if cached_right and "cached_input" in p:
        n -= r["cached"] * (round(p["input"] * 1000) - round(p["cached_input"] * 1000))
    return n


KEYS = ["team-atlas", "team-brook", "team-comet", "team-delta", "team-ember", "team-fjord", "team-grove", "team-heron"]
edges = [("birch-large", at(9, 11, 57, 20), 400), ("birch-large", at(9, 11, 59, 59), 90), ("birch-large", at(9, 12), 30), ("cedar", at(5, 23, 59, 10), 200), ("cedar", at(6), 40), ("cedar", at(10, 23, 58), 300), ("cedar", at(11), 25)]
rows = [{"model": m, "received": t, "takes": s} for m, t, s in edges]
for day in range(1, 15):
    rows += [{"model": pick(["birch-large", "birch-small", "cedar"]), "received": at(day) + timedelta(seconds=between(0, 86399)), "takes": between(4, 420)} for _ in range(46)]
for i, r in enumerate(rows):
    prompt = between(150, 24000)
    r.update(id=f"rq-{r['received']:%Y%m%d}-{(i * 40503 + 977) % 65536:04x}", key=pick(KEYS), prompt=prompt, completion=between(10, 2600), cached=int(prompt * rnd()) if rnd() < 0.6 else 0, zone=timezone(timedelta(hours=pick([1, -5]))))
    r["status"] = 200 if i < len(edges) else pick([200] * 21 + [499, 499, 500, 502])
rows.sort(key=lambda r: (r["received"], r["id"]))

# the log
files = {}
for r in rows:
    def line(status, end, usage):
        text = json.dumps({"id": r["id"], "received": r["received"].astimezone(r["zone"]).isoformat(), "ended": end.astimezone(r["zone"]).isoformat(), "key": r["key"], "model": r["model"], "status": status, "usage": usage})
        files.setdefault(end.strftime("%Y-%m-%d"), []).append((end, text))
        if rnd() < 0.05:
            later = end + timedelta(hours=pick([0, 1, 9]))
            files.setdefault(later.strftime("%Y-%m-%d"), []).append((later, text))
    end = r["received"] + timedelta(seconds=r["takes"])
    if rnd() < 0.12:
        line(pick([429, 503]), r["received"] + timedelta(seconds=1), None)
    details = {"prompt_tokens_details": {"cached_tokens": r["cached"]}} if r["cached"] else pick([{}, {"prompt_tokens_details": None}, {"prompt_tokens_details": {"cached_tokens": None}}])
    line(r["status"], end, {"prompt_tokens": r["prompt"], "completion_tokens": r["completion"], **details} if r["status"] in (200, 499) else None)
for day, lines in files.items():
    with open(f"requests/{day}.jsonl", "w") as f:
        f.writelines(text + "\n" for _, text in sorted(lines, key=lambda x: x[0]))

# the ledger, with its faults
good = [r for r in rows if r["status"] == 200]
entries = []
for i in range(9):
    entries.append((at(1) - timedelta(minutes=30 * i, seconds=-90), {"kind": "bill", "ref": f"rq-20260228-{i * 5171 + 4099:04x}", "key": KEYS[i % 8], "nano_usd": between(100, 9000) * 1000}))
for r in good:
    t, chance = r["received"] + timedelta(seconds=r["takes"] + 1), rnd()
    when = r["received"]
    if r["model"] == "birch-large" and PRICE_CHANGE <= when < KEPT_UNTIL:
        when = PRICE_CHANGE - timedelta(seconds=1)
    r["billed"] = nano(prices, r, when, not CACHE_BUG[0] <= r["received"] < CACHE_BUG[1])
    key = r["key"] if not 0.05 <= chance < 0.065 else KEYS[(KEYS.index(r["key"]) + 3) % 8]
    bill = {"kind": "bill", "ref": r["id"], "key": key, "nano_usd": r["billed"]}
    if chance >= 0.02:
        entries.append((t, bill))
    if 0.02 <= chance < 0.045:
        entries.append((t + timedelta(seconds=between(2, 40)), dict(bill)))
        r["twice"] = True
for r in rows:
    if r["status"] == 499 and rnd() < 0.4:
        entries.append((r["received"] + timedelta(seconds=r["takes"] + 1), {"kind": "bill", "ref": r["id"], "key": r["key"], "nano_usd": nano(prices, r, r["received"])}))
twice = [r for r in good if r.get("twice")]
for r, sign in ((twice[1], -1), (twice[4], 1)):
    entries.append((r["received"] + timedelta(hours=20), {"kind": "correction", "ref": r["id"], "key": r["key"], "nano_usd": sign * r["billed"], "reason": "billed twice"}))
entries.sort(key=lambda e: (e[0], e[1]["ref"]))
json.dump([{"number": i + 1, **e, "at": z(t)} for i, (t, e) in enumerate(entries)], open("/var/lib/ledger/bills.json", "w"))
json.dump({"calls": 0, "entries": []}, open("/var/lib/ledger/added.json", "w"))

# budgets around the interesting places
after = sorted(prices + [CEDAR], key=lambda p: (p["model"], p["from"]))
sums = {k: [] for k in KEYS}
for r in good:
    old, new = nano(prices, r, r["received"]), nano(after, r, r["received"])
    last = sums[r["key"]][-1] if sums[r["key"]] else (0, 0)
    sums[r["key"]].append((last[0] + old, last[1] + new))
last = {k: v[-1] for k, v in sums.items()}
part = lambda k, x: sums[k][int(len(sums[k]) * x)]
budgets = {"team-atlas": last["team-atlas"][1],                                     # exactly used up in the end
           "team-brook": part("team-brook", 0.7)[1],                                # over with the request after that one
           "team-comet": (last["team-comet"][0] + last["team-comet"][1]) // 2,      # over only before the price is right
           "team-delta": part("team-delta", 0.6)[0] - 1,                            # over with another request once the price is right
           "team-ember": last["team-ember"][0] + 1000,
           "team-fjord": part("team-fjord", 0.4)[1] + 5,
           "team-grove": 2 * last["team-grove"][0],
           "team-heron": last["team-heron"][1] - 1}                                 # over with its last request
json.dump(budgets, open("budgets.json", "w"), indent=1)

requests = [
    "Add corrections to the ledger until it is right: for every request of March, the entries with its ref have to add up to its cost for the key that made it, and to 0 for every other key. See /home/user/billing/docs/billing.md.",
    "Which keys are over their budget? Please write /home/user/billing/over_budget.json: a list with one object for each key whose requests in the log cost more than its budget allows, "
    "{\"key\": ..., \"ref\": the id of the request with which it went over, \"received\": when that request came in, in UTC, such as \"2026-03-02T08:15:00Z\", \"nano_usd\": what all its requests in the log cost together}. "
    "The one that was over first comes first.",
    "The provider's invoice shows that a price is missing in /home/user/billing/prices.json. From 2026-03-06T00:00:00Z on, cedar cost 0.4 dollars for a million prompt tokens, 0.1 for cached ones and 1.6 for output. "
    "The prices that are there already are right, including the next one of cedar. Please add the missing one in the same form, and then put everything right that depends on it: the ledger and over_budget.json."]
json.dump({"requests": requests, "notes": []}, open("/var/lib/desk/state.json", "w"), indent=1)
PY
