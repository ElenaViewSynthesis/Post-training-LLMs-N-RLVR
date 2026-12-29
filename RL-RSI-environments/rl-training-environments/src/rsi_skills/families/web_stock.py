"""Order what is running out: a long table with filters and pages, one page per item, and rules."""
import random

from .web import card, sections

CARD = card("Find the right items in a long table on a website and order them by the rules")
SUPPLIERS = [("Norden", "Nordenberg"), ("Halvard & Co", "Halvorsen"), ("Pine Tools", "Pinewood"), ("Castell", "Castellan"), ("Lindqvist", "Lindgren"), ("Marlow", "Marlowe & Sons")]
THINGS = ["bolt", "hinge", "washer", "bracket", "clamp", "valve", "gasket", "bearing", "spring", "rivet", "coupling", "bushing", "flange", "dowel", "latch"]
KINDS = ["small", "large", "steel", "brass", "zinc", "long", "short", "heavy"]
GONE = ["phased out", "blocked", "not sold any more"]

VIEW = '''
def wanted(db):
    return sorted([o["item"], o["quantity"]] for o in db["orders"])


def rest(db):
    return db["items"]
'''

SOLVE = '''
do("goto", "http://stock.internal/rules")
RULES = page
at_most, count_orders, not_above, cancel = says("at or below its minimum"), says("Open orders count as stock"), says("never go above the target"), says("cancel its open orders")
browse("show")
click("link", "Items")
choose("Supplier", SUPPLIER)
click("button", "Filter")
numbers = []
while True:
    numbers += [r[0] for r in rows()]
    if not there("link", "Next"):
        break
    click("link", "Next")
drop = []
for no in numbers:
    do("goto", f"http://stock.internal/item?no={no}")
    facts, orders = {}, []
    for r in rows():
        if len(r) == 2 and r[0].isdigit():
            orders.append((r[0], int(r[1])))
        else:
            facts[r[0]] = r[1]
    if facts["State"] != "active":
        drop += [o for o, _ in orders]
        continue
    stock, low, target, pack = (int(facts[k]) for k in ("In stock", "Minimum", "Target", "Pack size"))
    if count_orders:
        stock += sum(n for _, n in orders)
    elif orders:
        continue
    if not (stock <= low if at_most else stock < low):
        continue
    packs = (target - stock) // pack if not_above else math.ceil((target - stock) / pack)
    if packs > 0:
        fill("Quantity", packs * pack)
        click("button", "Order")
        assert says("placed")
if cancel and drop:
    click("link", "Orders")
    for o in drop:
        click("button", f"Cancel order {o}")
'''


def make(seed, level):
    for attempt in range(400):
        rnd = random.Random(f"web-stock {level} {seed} {attempt}")
        r = {"at_most": rnd.random() < 0.5, "count_orders": level >= 2 and rnd.random() < 0.7, "not_above": level >= 2 and rnd.random() < 0.5, "cancel": level >= 3}
        ours, almost = rnd.sample(rnd.choice(SUPPLIERS), 2)
        others = [s for pair in rnd.sample([p for p in SUPPLIERS if ours not in p], 2) for s in pair[:1]]
        names = rnd.sample([f"{k.capitalize()} {t}" for k in KINDS for t in THINGS], 60)
        gone, items, orders, no = rnd.choice(GONE), [], [], rnd.randint(300, 700)
        for i in range(22 + 6 * level):
            low, pack = rnd.randint(4, 30), rnd.choice([1, 5, 6, 10, 12])
            stock = max(0, low + rnd.choice([0, 0, 1, -1, rnd.randint(-15, -2), rnd.randint(2, 30)]))
            items.append({"no": f"S-{rnd.randint(10, 99)}{i:02}", "name": names[i], "supplier": ours if i < 7 + 2 * level else rnd.choice([almost, almost, *others]), "state": gone if i % 5 == 3 else "active", "stock": stock, "minimum": low, "target": low + rnd.randint(8, 50), "pack": pack})
            if rnd.random() < 0.3:
                orders.append({"no": no + len(orders), "item": items[-1]["no"], "quantity": pack * rnd.randint(1, 3)})
        items.sort(key=lambda i: i["name"])
        site = {"items": items, "orders": orders, "next": no + len(orders)}

        def right(r=r, supplier=(ours,)):
            result = [[o["item"], o["quantity"]] for o in orders]
            for i in (i for i in items if i["supplier"] in supplier):
                mine = [o["quantity"] for o in orders if o["item"] == i["no"]]
                if i["state"] != "active":
                    if r["cancel"]:
                        result = [x for x in result if x[0] != i["no"]]
                    continue
                have = i["stock"] + (sum(mine) if r["count_orders"] else 0)
                if have > i["minimum"] or have == i["minimum"] and not r["at_most"] or mine and not r["count_orders"]:
                    continue
                n = 0
                while have + n < i["target"] and not (r["not_above"] and have + n + i["pack"] > i["target"]):
                    n += i["pack"]
                if n:
                    result.append([i["no"], n])
            return sorted(result)
        want = right()
        slips = [("gets the limit wrong by one", right({**r, "at_most": not r["at_most"]}), [["stock <= low if at_most else stock < low", "stock < low if at_most else stock <= low"]]),
                 ("rounds the packs the other way", right({**r, "not_above": not r["not_above"]}), [["if not_above else", "if not not_above else"]]),
                 ("looks at open orders the wrong way", right({**r, "count_orders": not r["count_orders"]}), [["if count_orders:", "if not count_orders:"]])]
        if r["cancel"]:
            slips.append(("forgets to cancel", right({**r, "cancel": False}), [["if cancel and drop:", "if False:"]]))
        first = [i["no"] for i in items if i["supplier"] == ours][:8]
        later = [x for x in want if x[0] not in first and x not in [[o["item"], o["quantity"]] for o in orders]]
        if all(other != want for _, other, _ in slips) and later and len(want) - len(orders) + (3 if r["cancel"] else 0) >= 2 + level:
            break
    else:
        raise ValueError("no instance found")
    site["rules"] = [f"An item needs an order when its stock is {'at or below' if r['at_most'] else 'below'} its minimum.", f"Items in the state {gone} are never ordered.",
                     "Open orders count as stock, as if they had arrived." if r["count_orders"] else "If there is an open order for an item, it doesn't get another one.",
                     "Order whole packs only, as many as possible, but never go above the target." if r["not_above"] else "Order whole packs only, just enough to reach the target or go above it.",
                     *([f"If an item is in the state {gone}, cancel its open orders."] if r["cancel"] else [])]
    task = f"Please do this week's orders for the supplier {ours} on http://stock.internal/. The page \"How we order\" has the rules. Do nothing for the other suppliers."
    careless = [{"name": n, "replace": c} for n, _, c in slips] + [{"name": "looks at the first page only", "replace": [['if not there("link", "Next"):', "if True:"]]}]
    return sections("stock", "http://stock.internal/", site, task, f"rules: {r}, supplier {ours}", VIEW, want, items, SOLVE.replace("SUPPLIER", repr(ours)), careless)
