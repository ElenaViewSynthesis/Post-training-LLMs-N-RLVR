"""Book a room: a calendar, a table of bookings and a list of people that need JavaScript, and several conditions at once."""
import calendar
import random
from datetime import date

from .web import card, sections

CARD = card("Use a website's calendar and other JavaScript controls to book under several conditions")
ROOMS = ["Ash", "Birch", "Cedar", "Hazel", "Juniper", "Larch", "Maple", "Rowan"]
PEOPLE = ["Mara Lindt", "Marla Lindt", "Jon Ekberg", "Jonas Ekberg", "Ines Falk", "Ina Falk", "Tom Reuter", "Lea Brandt", "Lena Brandt", "Ole Winter"]
TITLES = ["Budget", "Design review", "Interview", "Planning", "Retrospective", "Sales call", "Training", "Workshop", "Board", "Kick-off", "Demo", "Audit"]
THINGS = ["projector", "whiteboard", "video system"]
NTH, DAYS = ["first", "second", "third", "fourth"], ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
clock = lambda m: f"{m // 60:02}:{m % 60:02}"

VIEW = '''
def wanted(db):
    return sorted([b["day"], b["room"], b["from"], b["minutes"], b["title"], b["people"]] for b in db["bookings"])


def rest(db):
    return [db["rooms"], db["people"]]
'''

SOLVE = '''
day = date(2026, MONTH, 1)
while day.strftime("%A") != WEEKDAY:
    day += timedelta(1)
day += timedelta(7 * WEEK)
minutes = lambda t: int(t[:2]) * 60 + int(t[3:])
spans = lambda cell: [(minutes(a), minutes(b)) for a, b in re.findall(r"(\\d\\d:\\d\\d)-(\\d\\d:\\d\\d)", cell)]
browse("show")
if DROP:
    click("link", "My bookings")
    number = next(r[0] for r in rows() if r[1] == day.isoformat() and r[4] == DROP)
    click("button", f"Cancel booking {number}")
    click("button", f"Yes, cancel {number}")
taken = []
for name in WITH if ALL_FREE else []:
    do("goto", f"http://rooms.internal/people?name={name.replace(' ', '+')}&day={day.isoformat()}")
    taken += [s for r in rows() for s in spans(r[0])]
click("link", "Day")
click("button", "Change day")
while not there("heading", day.strftime("%B %Y")):
    click("button", "Next month")
click("button", f"{day.strftime('%a')} {day.day}")
fitting = sorted((int(r[1]), r[0], spans(r[3])) for r in rows() if int(r[1]) >= SEATS and THING in r[2])
free = lambda start, busy: all(b <= start or start + LENGTH <= a for a, b in busy)
start, room = next((t, name) for t in range(FROM, 17 * 60 - LENGTH + 1, 30) for _, name, busy in fitting if free(t, busy) and free(t, taken))
click("link", "Book a room on this day")
choose("Room", room)
choose("Start", f"{start // 60:02}:{start % 60:02}")
choose("Length in minutes", LENGTH)
fill("Title", TITLE)
for name in WITH:
    fill("People", name)
    click("option", name)
click("button", "Book")
assert says("is booked from")
'''


def make(seed, level):
    for attempt in range(600):
        rnd = random.Random(f"web-rooms {level} {seed} {attempt}")
        month, week, weekday = rnd.randint(4, 6), rnd.randint(0, 3), rnd.randint(0, 4)
        day = [d for d in calendar.Calendar().itermonthdates(2026, month) if d.month == month and d.weekday() == weekday][week].isoformat()
        me, *people = rnd.sample(PEOPLE, 10)
        guests = [people[0], *rnd.sample([p for p in people[1:] if p.split()[1] != people[0].split()[1]], level)]
        seats = rnd.sample([4, 6, 8, 10, 12, 16, 20, 24], 6)
        rooms = [{"name": n, "seats": s, "has": sorted(rnd.sample(THINGS, rnd.randint(1, 2)))} for n, s in zip(rnd.sample(ROOMS, 6), seats)]
        length, start, need, thing = rnd.choice([60, 90, 120]), rnd.choice([540, 600, 660]), rnd.choice([5, 6, 7, 8, 9]), rnd.choice(THINGS)
        bookings, no = [], rnd.randint(200, 600)
        near = [day] * 3 + [date(2026, month, rnd.randint(1, 28)).isoformat() for _ in range(2)]
        for _ in range(70):
            r, d, f, m = rnd.choice(rooms), rnd.choice(near), 540 + 30 * rnd.randint(0, 14), rnd.choice([30, 60, 60, 90, 120])
            if f + m <= 1020 and not any(b["room"] == r["name"] and b["day"] == d and b["from"] < f + m and f < b["from"] + b["minutes"] for b in bookings) and len(bookings) < 21:
                bookings.append({"no": no + len(bookings), "room": r["name"], "day": d, "from": f, "minutes": m, "title": rnd.choice(TITLES), "people": sorted(rnd.sample(PEOPLE, 2)), "by": rnd.choice([me, *people[:3]])})
        rules = {"all_free": level >= 2, "drop": level >= 3}
        fits = [r for r in rooms if r["seats"] >= need and thing in r["has"]]
        drop = next((b for b in bookings if b["day"] == day and b["room"] in {r["name"] for r in fits}), None) if level >= 3 else None
        if len(fits) < 2 or level >= 3 and not drop:
            continue
        if drop:
            drop |= {"by": me, "title": "Old " + drop["title"].lower()}
        title = rnd.choice(["Review of the quarter", "Meeting with the suppliers", "Plan for the summer", "Talk about the new office"])

        def right(all_free=rules["all_free"], dropping=True, thing=thing, d=day, smallest=True, start=start):
            left = [b for b in bookings if not (dropping and b is drop)]
            for t in range(start, 1020 - length + 1, 30):
                clash = lambda b: b["day"] == d and b["from"] < t + length and t < b["from"] + b["minutes"]
                if all_free and any(clash(b) and set(guests) & set(b["people"]) for b in left):
                    continue
                for r in sorted(rooms, key=lambda r: r["seats"], reverse=not smallest):
                    if r["seats"] >= need and (thing is None or thing in r["has"]) and not any(clash(b) and b["room"] == r["name"] for b in left):
                        return sorted([[b["day"], b["room"], b["from"], b["minutes"], b["title"], b["people"]] for b in left] + [[d, r["name"], t, length, title, sorted(guests)]])
        want = right()
        slips = [("doesn't look at the equipment", right(thing=None), [["and THING in r[2]", ""]]), ("takes the biggest room", right(smallest=False), [["for r in rows() if int(r[1]) >= SEATS and THING in r[2])", "for r in rows() if int(r[1]) >= SEATS and THING in r[2])[::-1]"]])]
        if level >= 2:
            slips.append(("doesn't look at the people's time", right(all_free=False), [["WITH if ALL_FREE else []", "[]"]]))
        if level >= 3:
            slips.append(("leaves the old booking", right(dropping=False), [["if DROP:", "if False:"]]))
        if want and all(x and x != want for _, x, _ in slips):
            break
    else:
        raise ValueError("no instance found")
    site = {"today": "2026-03-16", "me": me, "rooms": rooms, "bookings": bookings, "people": sorted(PEOPLE), "next": no + len(bookings)}
    names = " and ".join([", ".join(guests[:-1]), guests[-1]])
    task = (f"Please book a room for us on http://rooms.internal/, on the {NTH[week]} {DAYS[weekday]} of {calendar.month_name[month]} 2026, for {length} minutes. The title is \"{title}\". We are {need} people and need a {thing}. Invite {names}.\n\n"
            f"Take the earliest start from {clock(start)} on at which a room that suits us is free" + (" and everybody whom you invite has time" if rules["all_free"] else "") + ". If several rooms are free then, take the one with the fewest seats."
            + (f" Before you look, cancel my booking \"{drop['title']}\" on that day: it doesn't take place, so its room{' and its people are' if rules['all_free'] else ' is'} free again." if drop else ""))
    solver = SOLVE
    for k, v in {"MONTH": month, "WEEKDAY": DAYS[weekday], "WEEK": week, "DROP": drop["title"] if drop else "", "ALL_FREE": rules["all_free"], "WITH": guests, "SEATS": need, "THING": thing, "LENGTH": length, "FROM": start, "TITLE": title}.items():
        solver = f"{k} = {v!r}\n" + solver
    return sections("rooms", "http://rooms.internal/", site, task, f"rules: {rules}, on {day}", VIEW, want, [rooms, sorted(PEOPLE)], solver, [{"name": n, "replace": c} for n, _, c in slips])
