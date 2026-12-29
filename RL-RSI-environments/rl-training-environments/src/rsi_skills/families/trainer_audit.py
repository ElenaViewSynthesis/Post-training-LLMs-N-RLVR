"""Audit the costs of a training server after a crash. After RSIGym's train_server (runs.py, db.py, pricing.py): behaviour adapted, code and data new."""
import json, random
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from .repair import here

CARD = {
    "skill": "Bring the database and the bills of a training server in line with its rules", "group": "Services around a training run", "graders": ["state"], "split": "train", "noncommercial": True,
    "measured_by": ["terminal-bench-2"], "failure_tags": ["wrong result", "claimed success without checking", "stops before all requests are done"],
    "source": {"title": "RSIGym, train_server", "part": "runs.py, db.py and pricing.py at commit c2cc090", "url": "https://github.com/evolvent-ai/RSIGym/tree/main/train_server",
               "licence": "CC BY-NC 4.0, evolvent-ai. Behaviour adapted and varied, code and data written anew"}}

PLACES = ["foundry", "kiln", "smithy", "orchard", "millhouse", "brewery", "tannery", "glassworks", "ropewalk", "sawmill", "forge", "dairy"]
MODELS = ["birch-7b", "cedar-32b", "elm-1b", "aspen-14b", "larch-70b", "maple-3b", "rowan-8b"]
TEAMS = ["atlas", "brook", "comet", "delta", "ember", "fjord", "grove", "heron", "inlet", "jetty"]
ZERO = datetime(2026, 5, 4, tzinfo=timezone.utc)
stamp = lambda minutes: (ZERO + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def world(rnd, level):
    """The rules of this instance, and everything that happened."""
    r = {"factor": rnd.choice([2, 2, 3]), "cut": rnd.random() < 0.5, "price_when": rnd.choice(["step", "start"]) if level >= 2 else "start", "free": rnd.choice([20000, 30000, 50000]) if level >= 3 else 0,
         "custom": rnd.choice(["custom", "own", "uploaded"]), "gone": rnd.choice(["interrupted", "lost", "aborted"]), "why": rnd.choice(["server restarted", "the server stopped during this run", "crash"])}
    models, keys = rnd.sample(MODELS, 4), [f"key-{t}" for t in rnd.sample(TEAMS, 4 + level)]
    unpriced, changed = models[3], models[0]
    prices = [{"model": m, "from": stamp(-5000), "usd_per_million_tokens": rnd.choice([1.2, 2.45, 3.8, 4.5, 6.75, 9.4])} for m in models[:3]]
    if level >= 2:
        prices.append({"model": changed, "from": stamp(2000), "usd_per_million_tokens": rnd.choice([0.9, 2.05, 3.35, 5.6])})
    crash, runs = 4300, []
    for i in range(16 + 5 * level):
        # The first ones are there so that every rule matters for several runs: across the change of a price, with a loss of their own, cut off
        across, own = i < 5, 5 <= i < 9
        model = changed if across else rnd.choice(models[:3]) if own else rnd.choice([changed, *models[1:3], models[1], unpriced])
        start = rnd.randint(1880, 1985) if across else rnd.randint(0, 4200)
        total, longest = rnd.randint(8, 11) if across else rnd.randint(4, 11), rnd.choice([1024, 2048]) if i % 3 == 0 else rnd.choice([None, 1024, 2048])
        run = {"run_id": f"{rnd.getrandbits(32):08x}", "key": rnd.choice(keys), "model": model, "loss": r["custom"] if own or rnd.random() < 0.2 else "nll", "max_length": longest, "created": start - rnd.randint(1, 4), "start": start, "total": total, "steps": []}
        t = start
        for n in range(1, total + 1):
            t += rnd.randint(6, 34)
            if t > crash:
                break
            lengths = [rnd.randint(200, 3000) for _ in range(4)]
            run["steps"].append({"step": n, "finished": t, "lengths": lengths, "loss_tokens": sum(rnd.randint(50, x) for x in lengths)})
        run["status"] = "succeeded" if len(run["steps"]) == total else "running"
        if run["status"] == "succeeded" and rnd.random() < 0.3:         # it ended early
            run["steps"], run["status"] = run["steps"][:rnd.randint(1, total - 1)], rnd.choice(["cancelled", "failed"])
        runs.append(run)
    for _ in range(2):
        runs.append({"run_id": f"{rnd.getrandbits(32):08x}", "key": rnd.choice(keys), "model": models[1], "loss": "nll", "max_length": None, "created": crash - rnd.randint(1, 60), "start": None, "total": None, "steps": [], "status": "queued"})
    runs.sort(key=lambda x: (x["created"], x["run_id"]))
    new = {"model": models[1], "from": stamp(1500), "usd_per_million_tokens": rnd.choice([0.75, 1.55, 2.95, 7.2])}
    return r, prices, new, runs, keys, crash


def costs(r, prices, runs, **wrong):
    """{(run, step): nano-dollars, or None without a price}. `wrong` switches single rules off, to see what a mistake would give."""
    r, found, free = {**r, **wrong}, {}, defaultdict(lambda: r["free"])
    for _, _, n, run in sorted(((s["finished"], run["run_id"], i, run) for run in runs for i, s in enumerate(run["steps"])), key=lambda x: x[:3]):
        s = run["steps"][n]
        when = stamp(s["finished"] if r["price_when"] == "step" else run["start"])
        table = [p for p in prices if p["model"] == run["model"] and p["from"] <= when]
        tokens = s["loss_tokens"] if r.get("loss_tokens") else sum(min(x, run["max_length"] or x) if r["cut"] else x for x in s["lengths"])
        tokens *= r["factor"] if run["loss"] == r["custom"] else 1
        if not table:
            found[run["run_id"], s["step"]] = None
            continue
        who = run["run_id"] if r.get("free_per_run") else run["key"]
        given = min(free[who], tokens)
        free[who] -= given
        found[run["run_id"], s["step"]] = (tokens - given) * round(max(table, key=lambda p: p["from"])["usd_per_million_tokens"] * 1000)
    return found


def audit(r, prices, runs, bills, **wrong):
    cost, billed = costs(r, prices, runs, **wrong), Counter(b["ref"] for b in bills)
    due = {f"{run} step {n}": c for (run, n), c in cost.items() if c}
    refunds = Counter()
    owner = {run["run_id"]: run["key"] for run in runs}
    for b in bills:
        refunds[b["key"]] += b["nano_usd"]
    for ref, c in due.items():
        refunds[owner[ref.split()[0]]] -= c
    return {"costs": {run["run_id"]: None if run["start"] is None or run["model"] not in {p["model"] for p in prices} else sum(cost[run["run_id"], s["step"]] for s in run["steps"]) for run in runs},
            "twice": sorted(ref for ref, n in billed.items() if n > 1), "missing": sorted(ref for ref in due if ref not in billed), "nothing_behind": sorted(ref for ref in billed if ref not in due), "refunds": {k: v for k, v in sorted(refunds.items()) if v}}


def make(seed, level):
    for attempt in range(30):
        rnd = random.Random(f"trainer-audit {level} {seed} {attempt}")
        r, prices, new, runs, keys, crash = world(rnd, level)
        cost = costs(r, prices, runs)
        bills = []
        for (run_id, n), c in cost.items():
            run = next(x for x in runs if x["run_id"] == run_id)
            x, at = rnd.random(), stamp(run["steps"][n - 1]["finished"])
            if c and x >= 0.06:
                off = costs(r, prices, runs, factor=1)[run_id, n] if run["loss"] == r["custom"] and x > 0.7 else c
                bills += [{"key": run["key"], "nano_usd": off or c, "ref": f"{run_id} step {n}", "at": at}] * (2 if x < 0.13 else 1)
        unfinished = [x for x in runs if x["steps"] and x["status"] != "succeeded" and x["model"] in {p["model"] for p in prices}]
        for run in rnd.sample(unfinished, min(2, len(unfinished))):
            bills.append({"key": run["key"], "nano_usd": rnd.randint(1000, 9000) * 1000, "ref": f"{run['run_id']} step {len(run['steps']) + 1}", "at": stamp(run["steps"][-1]["finished"] + 5)})
        bills.sort(key=lambda b: (b["at"], b["ref"]))
        stored = audit(r, prices, runs, bills)["costs"]
        for run in runs:                                # what the server wrote down is partly wrong
            c = stored[run["run_id"]]
            run["stored"] = c if c is None or rnd.random() < 0.6 else audit(r, prices, runs, bills, **rnd.choice([{"factor": 1}, {"loss_tokens": True}]))["costs"][run["run_id"]]
        later = prices + ([new] if level >= 2 else [])
        want = audit(r, later, runs, bills)
        slips = {"counts a run with its own loss once": dict(factor=1), "takes the tokens of the loss": dict(loss_tokens=True), "gets the cut at max_length wrong": dict(cut=not r["cut"])}
        if level >= 2:
            slips["takes the price of the wrong moment"] = dict(price_when="start" if r["price_when"] == "step" else "step")
        if level >= 3:
            slips["gives the free tokens to every run"] = dict(free_per_run=True)
        differs = lambda other: sum(want["costs"][k] != other["costs"][k] for k in want["costs"])
        if all(differs(audit(r, later, runs, bills, **s)) >= 3 for s in slips.values()) and (level < 2 or differs(audit(r, prices, runs, bills)) >= 3) and want["twice"] and len(want["nothing_behind"]) >= 2 and len(want["missing"]) >= 2 and len(want["refunds"]) >= 3 and any(x["status"] == "running" for x in runs):
            break
    else:
        raise ValueError("no instance found")
    return write(rnd, level, r, prices, new, runs, bills, crash, want, slips)


def write(rnd, level, r, prices, new, runs, bills, crash, want, slips):
    place = rnd.choice(PLACES)
    home, restart = f"/home/user/{place}", stamp(crash + 25)
    rows = [{"run_id": x["run_id"], "key": x["key"], "config": {"base_model": x["model"], "loss": x["loss"], "max_length": x["max_length"]}, "status": x["status"], "num_steps": x["total"],
             "step_metrics": [{"step": s["step"], "finished_at": stamp(s["finished"]), "sequence_lengths": s["lengths"], "loss_tokens": s["loss_tokens"]} for s in x["steps"]], "cost_nano_usd": x["stored"],
             "error": "budget exhausted" if x["status"] == "failed" else None, "created_at": stamp(x["created"]), "started_at": stamp(x["start"]) if x["start"] is not None else None,
             "finished_at": stamp(x["steps"][-1]["finished"] + 1 if x["steps"] else x["start"] + 1) if x["status"] in ("succeeded", "failed", "cancelled") else None} for x in runs]
    after = [[x["run_id"], r["gone"] if x["status"] in ("running", "queued") else x["status"], want["costs"][x["run_id"]], r["why"] if x["status"] in ("running", "queued") else x["error"], restart if x["status"] in ("running", "queued") else x["finished_at"]] for x in rows]
    log = [f"{stamp(-60)} server started", *(f"{stamp(t)} {what}" for t, what in sorted((rnd.randint(0, crash), rnd.choice(["checkpoint of the database", "auth server slow, trying again", "disk 71% full"])) for _ in range(14))), f"{restart} server started", f"{stamp(crash + 26)} 0 runs taken over"]
    doc = f"""# How we count

## The database

`trainer.db` has one table, `runs`, with one row per training run. `config` and `step_metrics` are JSON. `step_metrics` has one entry for every step that was completed, and only those.

A run doesn't survive a restart of the server. A run that was `queued` or `running` when the server went down gets the status `{r["gone"]}`, the error `{r["why"]}`, and as `finished_at` the time at which the server started again (`server.log`, the last start).

## What a step costs

- The tokens of a step are the sum of `sequence_lengths`: the whole sequences, not only the tokens of the loss.{" A sequence that is longer than the run's `max_length` was cut to that length first." if r["cut"] else " They were measured after everything had been cut to `max_length`, so they count as they are."}
- If the run's `loss` is `{r["custom"]}`, every token counts {"twice" if r["factor"] == 2 else "three times"}, because the model has to read it more than once.
- `prices.json` has the price of a million tokens for each model, and the time from which it holds, until the next price of the same model. {"The price that counts is the one at the moment when the step was finished (`finished_at`)." if r["price_when"] == "step" else "The price that counts is the one at the moment when the run was started (`started_at`), for all of its steps."}
""" + (f"- The first {r['free']} tokens of every key are free, over all of its runs together, in the order in which the steps were finished (tokens as counted above; at the same time, the smaller `run_id` first). If they run out within a step, the rest of that step has to be paid. Steps of a model without a price don't use any of them up.\n" if r["free"] else "") + """- A model without a price costs nothing for now: its steps aren't billed.
- We count in nano-dollars, 0.000000001 dollars. One dollar for a million tokens is 1000 nano-dollars for a token, so nothing has to be rounded.

`cost_nano_usd` of a run is the sum of its completed steps. It is null if the run never started or if its model has no price.

## The bills

`bills.jsonl` comes from the auth server and is what the keys have really paid: one line per bill, with `ref` = `<run_id> step <n>`. Every completed step has to be billed exactly once, with its cost, to the key of its run. A step that costs nothing isn't billed.
"""
    first = f"""Our training server crashed, and since then its database, the bills and the price list in {home} don't agree. {home}/docs/accounting.md says how everything is counted. Please do two things:

1. Repair {home}/trainer.db: every run gets the cost that it should have, and the runs that the crash ended get their status, error and time. Change nothing else.
2. Write {home}/audit.json, a JSON object with
   - "costs": for every run_id its right cost in nano-dollars, or null
   - "twice": the refs that were billed more than once
   - "missing": the refs of steps that should have been billed, but never were
   - "nothing_behind": the refs that were billed although there is nothing to bill: the step wasn't completed or costs nothing
   - "refunds": for every key the nano-dollars that it has paid too much, all in all. Negative if it has paid too little. Leave out keys where nothing is wrong in the sum.

The three lists are sorted by the alphabet and have every ref once. bills.jsonl stays as it is."""
    later = []
    if level >= 2:
        later.append(f"Thanks. We found out that a price is missing in {home}/prices.json: from {new['from']} on, {new['model']} costs {new['usd_per_million_tokens']} dollars for a million tokens. Please add it in the same form, and then put everything right that depends on it, in the database and in audit.json.")
    if level >= 3:
        later.append(f"One more thing. Our accountant wants {home}/refunds.csv, with the header key,dollars and one line for every key that gets money back or has to pay. Dollars have exactly two digits after the point; half a cent is rounded away from zero. The key that gets most comes first, the one that has to pay most comes last; at the same number of dollars, sort by key. Leave out keys whose amount is 0.00 after rounding.")
    csv = [["key", "dollars"]]
    if level >= 3:
        cents = {k: (abs(v) + 5_000_000) // 10_000_000 * (1 if v > 0 else -1) for k, v in want["refunds"].items()}
        csv += [[k, f"{'-' if c < 0 else ''}{abs(c) // 100}.{abs(c) % 100:02}"] for k, c in sorted(cents.items(), key=lambda x: (-x[1], x[0])) if c]
    setup = f"set -euo pipefail\nrm -rf {home}\nmkdir -p {home}/docs\ncd {home}\n" + here("docs/accounting.md", doc, "MD") + here("prices.json", json.dumps(prices, indent=1), "JSON") + here("server.log", "\n".join(log), "LOG") \
        + here("bills.jsonl", "\n".join(map(json.dumps, bills)), "JSON") + here("/tmp/runs.jsonl", "\n".join(map(json.dumps, rows)), "JSON") + """python3 - <<'PY'
import json, sqlite3
db = sqlite3.connect("trainer.db")
db.execute("CREATE TABLE runs (run_id TEXT PRIMARY KEY, key TEXT, config TEXT, status TEXT, num_steps INTEGER, step_metrics TEXT, cost_nano_usd INTEGER, error TEXT, created_at TEXT, started_at TEXT, finished_at TEXT)")
for line in open("/tmp/runs.jsonl"):
    row = json.loads(line)
    db.execute("INSERT INTO runs VALUES (" + ",".join("?" * 11) + ")", [json.dumps(v) if isinstance(v, (dict, list)) else v for v in row.values()])
db.commit()
db.close()
PY
rm /tmp/runs.jsonl"""
    solution = solve(r, level, home, new)
    careless = [{"name": n, "replace": [list(c) for c in CHANGES[n](r)]} for n in slips]
    careless += [{"name": "leaves the runs of the crash alone", "replace": [["if row['status'] in ('queued', 'running'):", "if row['status'] == 'interrupted-by-nobody':"]]}, {"name": "counts a bill that came twice only once", "replace": [["paid = [json.loads(line) for line in open('bills.jsonl')]", "paid = list({json.loads(line)['ref']: json.loads(line) for line in open('bills.jsonl')}.values())"]]}]
    if level >= 2:
        careless.append({"name": "doesn't count again after the new price", "replace": [["python3 /tmp/count.py # again\n", ""]]})
    if level >= 3:
        careless.append({"name": "cuts the cents off", "replace": [["(abs(v) + 5_000_000) // 10_000_000", "abs(v) // 10_000_000"]]} if any((abs(v) + 5_000_000) // 10_000_000 != abs(v) // 10_000_000 for v in want["refunds"].values()) else {"name": "sorts by key", "replace": [["key=lambda x: (-x[1], x[0])", "key=lambda x: x[0]"]]})
    same = sorted([*p.values()] for p in prices + ([new] if level >= 2 else []))
    test = FINAL.replace("@HOME@", home).replace("@AFTER@", repr(after)).replace("@BEFORE@", repr([[x[k] if not isinstance(x[k], (dict, list)) else json.dumps(x[k]) for k in ("run_id", "key", "config", "num_steps", "step_metrics", "created_at", "started_at")] for x in rows])) \
        .replace("@WANT@", repr(json.dumps(want))).replace("@PRICES@", repr(same))
    if level >= 3:
        test += f"\n\ndef test_refunds_as_a_table():\n    lines = open('{home}/refunds.csv', newline='').read().replace('\\r\\n', '\\n').strip('\\n').split('\\n')\n    assert [line.split(',') for line in lines] == {csv!r}\n"
    d = {"deliverables": [f"{home}/{n}" for n in ("trainer.db", "audit.json", "prices.json", *(["refunds.csv"] if level >= 3 else []))],
         "task": first, "truth": "rules: " + json.dumps(r), "setup": setup, "final_test": test, "solution": solution, "careless": json.dumps(careless, indent=1),
         "initial_test": f"import json, sqlite3\n\ndef test_nothing_is_repaired():\n    db = sqlite3.connect('{home}/trainer.db')\n    assert db.execute(\"SELECT count(*) FROM runs WHERE status IN ('queued', 'running')\").fetchone()[0] >= 1\n    assert len(open('{home}/bills.jsonl').read().splitlines()) == {len(bills)}"}
    return d | ({"later_requests": later} if later else {})


CHANGES = {
    "counts a run with its own loss once": lambda r: [(f"tokens *= {r['factor']}", "tokens *= 1")],
    "takes the tokens of the loss": lambda r: [("tokens = sum(lengths)", "tokens = step['loss_tokens']")],
    "gets the cut at max_length wrong": lambda r: [("lengths = [min(n, longest or n) for n in step['sequence_lengths']]", "lengths = step['sequence_lengths']")] if r["cut"] else [("lengths = step['sequence_lengths']", "lengths = [min(n, longest or n) for n in step['sequence_lengths']]")],
    "takes the price of the wrong moment": lambda r: [("when = step['finished_at']", "when = row['started_at']")] if r["price_when"] == "step" else [("when = row['started_at']", "when = step['finished_at']")],
    "gives the free tokens to every run": lambda r: [("used = free[row['key']]", "used = free[row['run_id']]"), ("free[row['key']] = used + gift", "free[row['run_id']] = used + gift")]}


def solve(r, level, home, new):
    code = f"""import json, re, sqlite3
from collections import defaultdict

db = sqlite3.connect('trainer.db')
db.row_factory = sqlite3.Row
rows = [dict(x) for x in db.execute('SELECT * FROM runs')]
prices = sorted(json.load(open('prices.json')), key=lambda p: p['from'])
restart = [line.split()[0] for line in open('server.log') if line.rstrip().endswith('server started')][-1]

steps = []
for row in rows:
    row['config'] = json.loads(row['config'])
    steps += [(step['finished_at'], row['run_id'], step['step'], step, row) for step in json.loads(row['step_metrics'])]
steps.sort(key=lambda s: s[:3])
due, total, free = {{}}, defaultdict(int), defaultdict(int)
for _, run_id, number, step, row in steps:
    longest = row['config']['max_length']
    lengths = {"[min(n, longest or n) for n in step['sequence_lengths']]" if r["cut"] else "step['sequence_lengths']"}
    tokens = sum(lengths)
    if row['config']['loss'] == '{r["custom"]}':
        tokens *= {r["factor"]}
    when = {"step['finished_at']" if r["price_when"] == "step" else "row['started_at']"}
    holds = [p for p in prices if p['model'] == row['config']['base_model'] and p['from'] <= when]
    if not holds:
        continue
""" + (f"""    used = free[row['key']]
    gift = max(0, min(tokens, {r["free"]} - used))
    free[row['key']] = used + gift
    tokens -= gift
""" if r["free"] else "") + """    cost = tokens * round(holds[-1]['usd_per_million_tokens'] * 1000)
    total[run_id] += cost
    if cost:
        due[f'{run_id} step {number}'] = cost, row['key']

known = {p['model'] for p in prices}
costs = {row['run_id']: total[row['run_id']] if row['started_at'] and row['config']['base_model'] in known else None for row in rows}
paid = [json.loads(line) for line in open('bills.jsonl')]
refs = [b['ref'] for b in paid]
balance = defaultdict(int)
for b in paid:
    balance[b['key']] += b['nano_usd']
for cost, key in due.values():
    balance[key] -= cost
report = {'costs': costs, 'twice': sorted({x for x in refs if refs.count(x) > 1}), 'missing': sorted(set(due) - set(refs)), 'nothing_behind': sorted(set(refs) - set(due)), 'refunds': {k: v for k, v in balance.items() if v}}
json.dump(report, open('audit.json', 'w'), indent=1)
for row in rows:
    db.execute('UPDATE runs SET cost_nano_usd = ? WHERE run_id = ?', (costs[row['run_id']], row['run_id']))
    if row['status'] in ('queued', 'running'):
        db.execute('UPDATE runs SET status = ?, error = ?, finished_at = ? WHERE run_id = ?', (""" + repr(r["gone"]) + ", " + repr(r["why"]) + """, restart, row['run_id']))
db.commit()
"""
    out = f"set -euo pipefail\ncd {home}\ncat docs/accounting.md prices.json\ntail -3 server.log\nhead -2 bills.jsonl\n" + here("/tmp/count.py", code) + "python3 /tmp/count.py\n"
    if level >= 2:
        out += f"python3 - <<'PY'\nimport json\nprices = json.load(open('prices.json')) + [{new!r}]\njson.dump(prices, open('prices.json', 'w'), indent=1)\nPY\npython3 /tmp/count.py # again\n"
    if level >= 3:
        out += """python3 - <<'PY'
import json
refunds = json.load(open('audit.json'))['refunds']
cents = {k: (abs(v) + 5_000_000) // 10_000_000 * (1 if v > 0 else -1) for k, v in refunds.items()}
with open('refunds.csv', 'w') as f:
    f.write('key,dollars\\n')
    for key, c in sorted(cents.items(), key=lambda x: (-x[1], x[0])):
        if c:
            f.write(f"{key},{'-' if c < 0 else ''}{abs(c) // 100}.{abs(c) % 100:02}\\n")
PY
cat refunds.csv
"""
    return out + "cat audit.json | tail -20"


FINAL = '''import json, sqlite3

HOME = "@HOME@"
# run_id, status, cost, error, finished_at
AFTER = @AFTER@
# what must not change: run_id, key, config, num_steps, step_metrics, created_at, started_at
BEFORE = @BEFORE@
WANT = json.loads(@WANT@)


def rows(columns):
    db = sqlite3.connect(f"file:{HOME}/trainer.db?mode=ro&immutable=1", uri=True)
    return sorted([list(r) for r in db.execute(f"SELECT {columns} FROM runs")])


def report():
    def once(pairs):
        assert len({k for k, _ in pairs}) == len(pairs), "a name comes twice"
        return dict(pairs)
    return json.loads(open(f"{HOME}/audit.json").read(5_000_000), object_pairs_hook=once)


def exact(x):
    """1, 1.0, "1" and true are four different things."""
    return {k: exact(v) for k, v in x.items()} if isinstance(x, dict) else [exact(v) for v in x] if isinstance(x, list) else (type(x).__name__, x)


def test_runs_of_the_crash():
    assert rows("run_id, status, error, finished_at") == sorted([r[0], r[1], r[3], r[4]] for r in AFTER)


def test_costs_in_the_database():
    wrong = [(a, b) for a, b in zip(exact(rows("run_id, cost_nano_usd")), exact(sorted([r[0], r[2]] for r in AFTER))) if a != b]
    assert not wrong and len(rows("run_id")) == len(AFTER), f"{len(wrong)} wrong, such as {wrong[:1]}"


def test_nothing_else_changed():
    assert rows("run_id, key, config, num_steps, step_metrics, created_at, started_at") == sorted(BEFORE)


def test_report_has_the_right_parts():
    assert set(report()) == set(WANT)


def test_costs_in_the_report():
    assert exact(report()["costs"]) == exact(WANT["costs"])


def test_lists_of_bills():
    assert {k: report()[k] for k in ("twice", "missing", "nothing_behind")} == {k: WANT[k] for k in ("twice", "missing", "nothing_behind")}


def test_refunds():
    assert exact(report()["refunds"]) == exact(WANT["refunds"])


def test_prices():
    assert sorted([p["model"], p["from"], p["usd_per_million_tokens"]] for p in json.load(open(f"{HOME}/prices.json"))) == @PRICES@
'''
