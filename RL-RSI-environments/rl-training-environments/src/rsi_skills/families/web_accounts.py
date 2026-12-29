"""Close the accounts of people who leave: a list in a frame, menus that open under the mouse, and steps in the right order."""
import random
from datetime import date, timedelta

from .web import card, sections

CARD = card("Work in an admin area with frames, hover menus and steps that depend on each other")
FIRST = ["Mara", "Marla", "Jon", "Jonas", "Ines", "Ina", "Tom", "Lea", "Lena", "Ole", "Nora", "Emil", "Ida", "Paul", "Rosa", "Finn"]
LAST = ["Lindt", "Ekberg", "Falk", "Reuter", "Brandt", "Winter", "Haas", "Krantz", "Sommer", "Vogt"]
GROUPS = ["archive", "billing", "events", "helpdesk", "payroll", "press", "research", "webshop"]

VIEW = '''
def wanted(db):
    return {"users": sorted([u["name"], u["active"], u["files_to"]] for u in db["users"]), "groups": sorted([g["name"], g["owner"], sorted(g["members"])] for g in db["groups"])}


def rest(db):
    return [db["leavers"], sorted([u["name"], u["full"]] for u in db["users"])]
'''

SOLVE = '''
browse("show")
today = re.search(r"Today is (\\d{4}-\\d\\d-\\d\\d)", page)[1]
same_day, owners, chain = says("today or earlier"), says("becomes the owner"), says("the successor of the successor")
listed = {r[0]: (r[1], r[2]) for r in rows()}
gone = lambda who: who in listed and (listed[who][0] <= today if same_day else listed[who][0] < today)
click("link", "Users")
login = {}
while True:
    login |= {f"{r[1].split()[1]}, {r[1].split()[0]}": r[0] for r in rows() if r[2] == "active"}
    if not there("link", "Next"):
        break
    click("link", "Next")
for who in listed:
    if not gone(who) or who not in login:
        continue
    heir = listed[who][1]
    while chain and gone(heir):
        heir = listed[heir][1]
    name, to = login[who], login[heir]
    do("goto", f"http://admin.internal/user?name={name}")
    if owners:
        for g in re.findall(r"\\] checkbox '(\\w+) \\(owner\\)'", page):
            do("goto", f"http://admin.internal/group?name={g}")
            choose("New owner", to)
            click("button", "Change owner")
        do("goto", f"http://admin.internal/user?name={name}")
    do("hover", find("button", "More"))
    click("link", "Transfer files")
    choose("New owner of the files", to)
    click("button", "Transfer")
    boxes = re.findall(r"\\[(\\w+)\\] checkbox", page)
    for box in boxes:
        do("click", box)
    if boxes:
        click("button", "Remove from the chosen groups")
    do("hover", find("button", "More"))
    click("link", "Disable account")
    fill("Write the name of the user", name)
    click("button", "Disable this account")
    assert says("is disabled")
'''


def make(seed, level):
    for attempt in range(400):
        rnd = random.Random(f"web-accounts {level} {seed} {attempt}")
        r = {"same_day": rnd.random() < 0.5, "owners": level >= 2, "chain": level >= 3}
        full = rnd.sample([f"{a} {b}" for a in FIRST for b in LAST], 10 + 3 * level)
        users = [{"name": (n.split()[0][:2] + n.split()[1]).lower(), "full": n, "active": True, "files_to": None} for n in full]
        if len({u["name"] for u in users}) < len(users):
            continue
        today = date(2026, 5, 1) + timedelta(rnd.randint(0, 60))
        crowd = rnd.sample(users, 5 + level)
        shifts = [-rnd.randint(1, 9), 0, rnd.randint(1, 9), -rnd.randint(1, 9), rnd.randint(1, 9), -rnd.randint(1, 9), 0, -1][:4 + level]
        there = [u for u in users if u not in crowd[:4 + level]]
        leavers = [{"user": u, "last": today + timedelta(s), "heir": rnd.choice(there)} for u, s in zip(crowd, shifts)]
        if r["chain"]:
            leavers[0]["heir"] = leavers[3]["user"]
        groups = []
        for g in rnd.sample(GROUPS, 4 + level):
            members = rnd.sample(users, rnd.randint(4, 7))
            owner = rnd.choice(members)
            if not r["owners"] and owner in crowd:
                owner = rnd.choice(there)
                members = [*{u["name"]: u for u in [*members, owner]}.values()]
            groups.append({"name": g, "owner": owner["name"], "members": [u["name"] for u in members]})
        turned = lambda n: f"{n.split()[1]}, {n.split()[0]}"
        rnd.shuffle(leavers)

        def right(same_day=r["same_day"], chain=r["chain"], everybody=False, groups_too=True):
            left = {x["user"]["name"]: x for x in leavers if everybody or x["last"] < today or same_day and x["last"] == today}
            state, own, belong = {u["name"]: [True, None] for u in users}, {g["name"]: g["owner"] for g in groups}, {g["name"]: set(g["members"]) for g in groups}
            for n, x in left.items():
                heir = x["heir"]["name"]
                while chain and heir in left:
                    heir = left[heir]["heir"]["name"]
                state[n] = [False, heir]
                for g in own:
                    if own[g] == n:
                        own[g] = heir
                        belong[g].add(heir)
            for n in left if groups_too else ():
                for g in belong:
                    if own[g] != n:
                        belong[g].discard(n)
            return {"users": sorted([n, *s] for n, s in state.items()), "groups": sorted([g, own[g], sorted(belong[g])] for g in own)}
        want, gone = right(), {x["user"]["name"] for x in leavers if x["last"] < today or r["same_day"] and x["last"] == today}
        slips = [("takes the last day the wrong way", right(same_day=not r["same_day"]), [["<= today if same_day else listed[who][0] < today", "< today if same_day else listed[who][0] <= today"]]), ("leaves people in their groups", right(groups_too=False), [["    if boxes:\n        click(", "    if False:\n        click("]])]
        if all(x != want for _, x, _ in slips) and (not r["owners"] or {g["owner"] for g in groups} & gone) and (not r["chain"] or {leavers_["heir"]["name"] for leavers_ in leavers if leavers_["user"]["name"] in gone} & gone):
            break
    else:
        raise ValueError("no instance found")
    if r["chain"]:
        slips.append(("gives files to somebody who has left", None, [["while chain and gone(heir):", "while False:"], ["name, to = login[who], login[heir]", "name, to = login[who], login[heir]\n    if gone(heir):\n        continue"]]))
    rules = [f"The accounts of people whose last day was {'today or earlier' if r['same_day'] else 'before today'} have to be closed. Leave all others alone.", "To close an account: transfer the files to the successor, remove the user from all groups, and then disable the account.",
             *(["If the user owns a group, the successor becomes the owner of it first. The owner of a group is always a member, too."] if r["owners"] else []), *(["If the successor's account has to be closed as well, the successor of the successor takes over, and so on."] if r["chain"] else []),
             "User names are made from the full name, but look them up: they can be alike."]
    site = {"today": today.isoformat(), "users": sorted(users, key=lambda u: u["name"]), "groups": groups, "rules": rules, "leavers": [{"who": turned(x["user"]["full"]), "last": x["last"].isoformat(), "successor": turned(x["heir"]["full"])} for x in leavers]}
    task = "Please close the accounts of the people who have left, on http://admin.internal/. The start page has the rules and a list from the personnel office."
    rest = [site["leavers"], sorted([u["name"], u["full"]] for u in users)]
    return sections("accounts", "http://admin.internal/", site, task, f"rules: {r}, gone: {sorted(gone)}", VIEW, want, rest, SOLVE, [{"name": n, "replace": c} for n, _, c in slips])
