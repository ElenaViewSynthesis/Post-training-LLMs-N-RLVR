"""File expense claims: find the receipts, apply the policy, fill in a form with three steps."""
import random

from .web import card, sections

CARD = card("Fill in a form with several steps on a website, by the rules of a policy page")
PEOPLE = [("Mara Lindt", "Marla Lindt"), ("Jon Ekberg", "Jonas Ekberg"), ("Ines Falk", "Ina Falk"), ("Tom Reuter", "Tomas Reuter"), ("Lea Brandt", "Lena Brandt")]
KINDS = {"Taxi": ("Local travel", (900, 6500)), "Train": ("Long journeys", (2500, 21000)), "Flight": ("Long journeys", (9000, 48000)), "Hotel": ("Stays", (7000, 32000)), "Dinner": ("Meals", (2000, 24000)), "Lunch": ("Meals", (900, 9000)), "Books": ("Office", (900, 9000)), "Printer ink": ("Office", (1500, 8000))}
OTHER_NAMES = {"Local travel": ["Local travel", "City trips"], "Long journeys": ["Long journeys", "Travel by rail and air"], "Stays": ["Stays", "Nights away"], "Meals": ["Meals", "Food and drink"], "Office": ["Office", "Supplies"]}
PROJECTS = ["Aurora", "Basalt", "Cobalt", "Dune", "Ember", "Fathom"]
MONTHS = ["January", "February", "March", "April", "May", "June"]
eur = lambda c: f"{c // 100}.{c % 100:02}"

VIEW = '''
def wanted(db):
    return sorted([c["receipt"], c["category"], c["amount"], c["project"], c["approval"]] for c in db["claims"])


def rest(db):
    return [db["receipts"], db["policy"]]
'''

SOLVE = '''
do("goto", "http://claims.internal/policy")
half_up, each_guest, small = says("half a cent is rounded up"), says("for each guest"), re.search(r"Amounts below (\\d+)\\.00 EUR", page)
never = re.search(r"Receipts of the kind (\\w[\\w ]*?) can't be claimed", page)[1]
table = [r for r in rows() if len(r) == 2]
kinds = {a: b for a, b in table if not re.fullmatch(r"[\\d.]+", b)}
limits = {a: round(float(b) * 100) for a, b in table if re.fullmatch(r"\\d+\\.\\d\\d", b)}
rates = {"EUR": 10000} | {a: round(float(b) * 10000) for a, b in table if re.fullmatch(r"\\d+\\.\\d{4}", b)}
click("link", "Claims")
have = {r[0] for r in rows()}
click("link", "Receipts")
mine = []
while True:
    mine += [r for r in rows() if r[2] == PERSON and r[1].startswith(MONTH) and r[0] not in have and r[3] != never]
    if not there("link", "Next"):
        break
    click("link", "Next")
for no, *_ in mine:
    do("goto", f"http://claims.internal/receipt?no={no}")
    facts = dict(r for r in rows() if len(r) == 2)
    number, currency = facts["Amount"].split()
    exact = round(float(number) * 100) * rates[currency]
    cents = (exact + 5000) // 10000 if half_up else exact // 10000
    if small and cents < int(small[1]) * 100:
        continue
    category = kinds[facts["Kind"]]
    limit = limits[category] * (int(facts.get("Guests", 1)) if each_guest else 1)
    click("link", "New claim")
    fill("Receipt number", no)
    click("button", "Continue")
    choose("Category", category)
    fill("Amount in EUR", f"{cents // 100}.{cents % 100:02}")
    fill("Project", facts["Project"])
    if cents > limit:
        click("checkbox", "Ask for approval")
    click("button", "Continue")
    click("button", "File claim")
    assert says(f"Claim for receipt {no} filed.")
'''


def make(seed, level):
    for attempt in range(80):
        rnd = random.Random(f"web-claims {level} {seed} {attempt}")
        r = {"half_up": rnd.random() < 0.5, "each_guest": level >= 3, "small": rnd.choice([10, 15, 20]) if level >= 2 else 0, "never": rnd.choice(["Fine", "Souvenir", "Parking ticket"]), "money": level >= 2}
        who, almost = rnd.sample(rnd.choice(PEOPLE), 2)
        others = [p for pair in rnd.sample([p for p in PEOPLE if who not in p], 2) for p in pair[:1]]
        naming = {k: rnd.choice(v) for k, v in OTHER_NAMES.items()}
        limits = {naming[c]: x * 100 for c, x in (("Local travel", rnd.choice([30, 40])), ("Long journeys", rnd.choice([120, 180])), ("Stays", rnd.choice([140, 170])), ("Meals", rnd.choice([25, 30, 35]) if r["each_guest"] else rnd.choice([60, 80])), ("Office", rnd.choice([40, 50])))}
        rates = {"CHF": rnd.randint(10100, 10900), "SEK": rnd.randint(850, 950), "GBP": rnd.randint(11300, 11990)} if r["money"] else {}
        month = rnd.randint(2, 5)
        receipts = []
        for i in range(17 + 3 * level):
            mine = i < 5 + 2 * level
            kind = r["never"] if i % 6 == 4 else rnd.choice(["Dinner", "Lunch"]) if mine and i < 2 else rnd.choice(sorted(KINDS))
            low, high = KINDS.get(kind, (None, (1500, 9000)))[1]
            currency = rnd.choice(["EUR", *rates, *rates]) if rates else "EUR"
            cents = rnd.randint(low, high)
            receipts.append({"no": f"R-{rnd.randint(100, 999)}{i:02}", "date": f"2026-{month if rnd.random() < 0.7 else rnd.choice([month - 1, month + 1]):02}-{rnd.randint(1, 28):02}", "person": who if mine else rnd.choice([almost, almost, *others]), "kind": kind,
                             "amount": round(cents * 10000 / rates[currency]) if currency in rates else cents, "currency": currency, "project": rnd.choice(PROJECTS), "guests": rnd.randint(2, 6) if kind in ("Dinner", "Lunch") else 0})
        receipts.sort(key=lambda x: (x["date"], x["no"]))
        at = f"2026-{month:02}"

        def right(r=r, person=(who,), dates=(at,), skip=True):
            result = []
            for x in receipts:
                if x["person"] not in person or x["date"][:7] not in dates or x["kind"] == r["never"] or skip and x["no"] in done:
                    continue
                exact = x["amount"] * rates.get(x["currency"], 10000)
                cents = exact // 10000 + (1 if r["half_up"] and exact % 10000 >= 5000 else 0)
                if cents < r["small"] * 100:
                    continue
                category = naming[KINDS[x["kind"]][0]]
                result.append([x["no"], category, cents, x["project"], cents > limits[category] * (x["guests"] or 1 if r["each_guest"] else 1)])
            return result
        done = set()
        everything = right(person=(who, almost, *others), dates=("2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"))
        old = rnd.sample([c for c in everything if c[0] in {x["no"] for x in receipts if x["person"] == who and x["date"].startswith(at)}] or [everything[0]], 1) + rnd.sample([c for c in everything if c[0] not in {x["no"] for x in receipts if x["person"] == who}], 2)
        done = {c[0] for c in old}
        new = right()
        want = sorted(old + new)
        slips = [("claims for somebody with a similar name", right(person=(almost,)) != new, [["PERSON", repr(almost)]]), ("never asks for approval", any(c[4] for c in new) and not all(c[4] for c in new), [["if cents > limit:", "if False:"]])]
        if r["money"]:
            slips += [("rounds the other way", right({**r, "half_up": not r["half_up"]}) != new, [["if half_up else exact // 10000", "if not half_up else exact // 10000"]]), ("claims small amounts too", right({**r, "small": 0}) != new, [["if small and cents", "if False and cents"]])]
        if r["each_guest"]:
            slips.append(("takes the limit for the whole table", right({**r, "each_guest": False}) != new, [["if each_guest else 1", "if False else 1"]]))
        if 1 + level <= len(new) <= 3 + level and all(ok for _, ok, _ in slips):
            break
    else:
        raise ValueError("no instance found")
    policy = {"rules": ["Every receipt gets a claim of its own, with the project from the receipt.", f"Receipts of the kind {r['never']} can't be claimed.",
                        *(["Other currencies are changed into EUR with the rates below; " + ("half a cent is rounded up." if r["half_up"] else "parts of a cent are cut off.")] if r["money"] else []),
                        *([f"Amounts below {r['small']}.00 EUR are not paid back, so there is no claim for them."] if r["small"] else []),
                        "If the amount in EUR is above the limit of its category, ask for approval. Exactly the limit is fine." + (" For meals, the limit is for each guest: with 3 guests, it is three times as high." if r["each_guest"] else "")],
              "categories": [[k, naming[c]] for k, (c, _) in KINDS.items()], "limits": [list(x) for x in limits.items()], "rates": [[k, f"{v / 10000:.4f}"] for k, v in rates.items()]}
    site = {"receipts": receipts, "claims": [dict(zip(("receipt", "category", "amount", "project", "approval"), c)) for c in old], "policy": policy}
    task = f"Please file the expense claims of {who} for {MONTHS[month - 1]} 2026 on http://claims.internal/. Every receipt of that month that has no claim yet and may be claimed needs one. The page Policy says how."
    solver = SOLVE.replace("PERSON", repr(who)).replace("MONTH", repr(at))
    return sections("claims", "http://claims.internal/", site, task, f"rules: {r}, person {who}", VIEW, want, [receipts, policy], solver, [{"name": n, "replace": [[a.replace("PERSON", repr(who)), b] for a, b in c]} for n, _, c in slips] + [{"name": "looks at the first page only", "replace": [['if not there("link", "Next"):', "if True:"]]}] * any(x["no"] in {c[0] for c in new} for x in receipts[8:]))
