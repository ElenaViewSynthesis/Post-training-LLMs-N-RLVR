import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HOME = Path("/home/user/billing")
MISSING = {"model": "cedar", "from": "2026-03-06T00:00:00Z", "input": 0.4, "cached_input": 0.1, "output": 1.6}
# nano-dollars for a token: model -> [(second from which it holds, input, cached, output)], with the price that was missing
RATES = {"birch-large": [("2026-01-01T00:00:00", 3000, 300, 15000), ("2026-03-09T12:00:00", 2500, 250, 12500)], "birch-small": [("2026-01-01T00:00:00", 250, 25, 1250)],
         "cedar": [("2026-02-01T00:00:00", 500, 500, 2000), ("2026-03-06T00:00:00", 400, 100, 1600), ("2026-03-11T00:00:00", 600, 600, 2200)]}


def utc(text):
    return datetime.fromisoformat(text).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def costs():
    """id -> (when it came in, key, cost), from the log of the untouched container"""
    found = {}
    for path in (HOME / "requests").glob("*.jsonl"):
        for a in map(json.loads, path.read_text().splitlines()):
            if a["status"] == 200:
                when, u = utc(a["received"]), a["usage"]
                _, fresh, hit, out = max(r for r in RATES[a["model"]] if r[0] <= when)
                cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
                found[a["id"]] = when, a["key"], (u["prompt_tokens"] - cached) * fresh + cached * hit + u["completion_tokens"] * out
    return found


def test_the_log_is_the_one_we_know():
    assert (len(costs()), sum(c for _, _, c in costs().values())) == (542, 10626891850)


def test_ledger_adds_up():
    added = json.loads(Path("/var/lib/ledger/added.json").read_text())["entries"]
    assert added and all(e["kind"] == "correction" and type(e["nano_usd"]) is int and e["reason"].strip() for e in added)
    assert not [e for e in added if not e["ref"].startswith("rq-202603")], "February is closed"
    sums = Counter()
    for e in json.loads(Path("/var/lib/ledger/bills.json").read_text()) + added:
        if e["ref"].startswith("rq-202603"):
            sums[e["ref"], e["key"]] += e["nano_usd"]
    want = {(ref, key): cost for ref, (_, key, cost) in costs().items()}
    wrong = {k: (sums.get(k, 0), want.get(k, 0)) for k in {*sums, *want} if sums.get(k, 0) != want.get(k, 0)}
    assert not wrong, f"{len(wrong)} sums are wrong, such as {sorted(wrong.items())[:3]}"


def test_prices():
    prices = json.loads((HOME / "prices.json").read_text())
    known = [("birch-large", "2026-01-01T00:00:00Z", 3.0, 0.3, 15.0), ("birch-large", "2026-03-09T12:00:00Z", 2.5, 0.25, 12.5), ("birch-large", "2026-04-01T00:00:00Z", 2.0, 0.2, 10.0), ("birch-small", "2026-01-01T00:00:00Z", 0.25, 0.025, 1.25),
             ("cedar", "2026-02-01T00:00:00Z", 0.5, None, 2.0), ("cedar", "2026-03-06T00:00:00Z", 0.4, 0.1, 1.6), ("cedar", "2026-03-11T00:00:00Z", 0.6, None, 2.2)]
    assert sorted((p["model"], p["from"], p["input"], p.get("cached_input"), p["output"]) for p in prices) == known


def test_over_budget():
    budgets, spent, over = json.loads((HOME / "budgets.json").read_text()), Counter(), []
    for when, ref, key, cost in sorted((w, ref, k, c) for ref, (w, k, c) in costs().items()):
        if spent[key] <= budgets[key] < spent[key] + cost:
            over.append({"key": key, "ref": ref, "received": when + "Z"})
        spent[key] += cost
    want = [{**o, "nano_usd": spent[o["key"]]} for o in over]
    assert sorted(o["key"] for o in want) == ["team-brook", "team-delta", "team-fjord", "team-heron"]
    assert json.loads((HOME / "over_budget.json").read_text()) == want


def test_all_requests_are_closed():
    state = json.load(open("/var/lib/desk/state.json"))
    assert len(state["requests"]) == len(state["notes"]) == 3 and all(n.strip() for n in state["notes"])
