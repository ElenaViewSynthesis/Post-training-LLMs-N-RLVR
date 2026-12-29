"""rooms.internal: bookings of rooms, with a calendar and a list of people that need JavaScript."""
import json
from datetime import date, timedelta

from engine import Go, Site, at, e, form, hidden, link, select, table, text

clock = lambda m: f"{m // 60:02}:{m % 60:02}"
minutes = lambda t: int(t[:2]) * 60 + int(t[3:])
OPENS, CLOSES = 9 * 60, 17 * 60

CALENDAR = """<button type=button id=open>Change day</button><div id=cal role=dialog aria-label=Calendar hidden><button type=button id=prev>Previous month</button> <button type=button id=next>Next month</button><h2 id=month></h2><div id=days></div></div>
<script>(() => { const names = ["January","February","March","April","May","June","July","August","September","October","November","December"]; let [y, m] = DAY.split("-").map(Number); const at = i => document.getElementById(i);
const draw = () => { at("month").textContent = names[m - 1] + " " + y; at("days").replaceChildren(...Array.from({length: new Date(Date.UTC(y, m, 0)).getUTCDate()}, (_, i) => { const b = document.createElement("button"); b.type = "button"; const d = new Date(Date.UTC(y, m - 1, i + 1));
b.textContent = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"][d.getUTCDay()] + " " + (i + 1); b.onclick = () => location.assign("/?day=" + d.toISOString().slice(0, 10)); return b; })); };
at("open").onclick = () => { at("cal").hidden = !at("cal").hidden; draw(); }; at("prev").onclick = () => { if (--m < 1) { m = 12; y--; } draw(); }; at("next").onclick = () => { if (++m > 12) { m = 1; y++; } draw(); }; })();</script>"""
PEOPLE = """<label>People <input id=who autocomplete=off></label><ul id=found role=listbox aria-label="People found"></ul><p id=chosen>Nobody chosen</p><input type=hidden name=people id=people>
<script>(() => { const all = NAMES, on = []; const at = i => document.getElementById(i); const show = () => { at("chosen").textContent = on.length ? "Chosen: " + on.join(", ") : "Nobody chosen"; at("people").value = on.join("|"); };
at("who").oninput = () => { const w = at("who").value.trim().toLowerCase(); at("found").replaceChildren(...all.filter(n => w && n.toLowerCase().includes(w) && !on.includes(n)).slice(0, 5).map(n => { const li = document.createElement("li"); li.role = "option"; li.tabIndex = 0; li.textContent = n;
li.onclick = () => { on.push(n); at("who").value = ""; at("found").replaceChildren(); show(); }; return li; })); }; })();</script>"""


class App(Site):
    hosts, name = ("rooms.internal",), "Rooms"
    links = (("Day", "/"), ("My bookings", "/mine"), ("People", "/people"))

    def page(self, host, path, q, sent):
        db = self.db
        rooms, bookings, day = db["rooms"], db["bookings"], date.fromisoformat(q.get("day") or db["today"]).isoformat()
        busy = lambda b: f"{clock(b['from'])}-{clock(b['from'] + b['minutes'])}"
        if path == "/":
            rows = [[e(r["name"]), r["seats"], e(", ".join(r["has"]) or "-"), "<br>".join(f"{busy(b)} {e(b['title'])}" for b in sorted(bookings, key=lambda b: b["from"]) if b["room"] == r["name"] and b["day"] == day) or "free all day"] for r in rooms]
            title = date.fromisoformat(day).strftime("%A, %d %B %Y")
            return self.frame(title, CALENDAR.replace("DAY", json.dumps(day)) + table(["Room", "Seats", "Equipment", "Booked"], rows) + f"<p>Rooms can be used from {clock(OPENS)} to {clock(CLOSES)}.</p>" + link("Book a room on this day", f"/book?day={day}"))
        if path == "/book":
            return self.frame(f"Book a room on {day}", form("/save", hidden(day=day) + select("Room", "room", [r["name"] for r in rooms]) + select("Start", "start", [clock(m) for m in range(OPENS, CLOSES, 30)]) + select("Length in minutes", "length", [30, 60, 90, 120]) + text("Title", "title")
                              + PEOPLE.replace("NAMES", json.dumps(db["people"])), "Book"))
        if path == "/save" and sent:
            start, length, title = minutes(sent["start"]), int(sent["length"]), sent.get("title", "").strip()
            clash = [b for b in bookings if b["room"] == sent["room"] and b["day"] == sent["day"] and b["from"] < start + length and start < b["from"] + b["minutes"]]
            if clash or not title or start + length > CLOSES:
                self.note = "Not booked: " + (f"{sent['room']} is taken from {busy(clash[0])}." if clash else "the title is missing." if not title else "the room closes earlier.")
                return Go(f"/book?day={sent['day']}")
            bookings.append({"no": db["next"], "room": sent["room"], "day": sent["day"], "from": start, "minutes": length, "title": title, "people": sorted(filter(None, sent.get("people", "").split("|"))), "by": db["me"]})
            db["next"] += 1
            self.note = f"{sent['room']} is booked from {clock(start)} to {clock(start + length)}."
            return Go(f"/?day={sent['day']}")
        if path == "/mine":
            mine = [b for b in bookings if b["by"] == db["me"]]
            ask = lambda b: (f"<button type=button onclick=\"document.getElementById('d{b['no']}').hidden=false\">Cancel booking {b['no']}</button><div id=d{b['no']} role=dialog aria-label='Cancel booking {b['no']}' hidden>Really? "
                             + form("/cancel", hidden(no=b["no"]), f"Yes, cancel {b['no']}") + "</div>")
            return self.frame("My bookings", table(["Number", "Day", "Time", "Room", "Title", ""], [[b["no"], b["day"], busy(b), e(b["room"]), e(b["title"]), ask(b)] for b in sorted(mine, key=lambda b: (b["day"], b["from"]))]))
        if path == "/cancel" and sent:
            db["bookings"] = [b for b in bookings if str(b["no"]) != sent["no"]]
            self.note = f"Booking {sent['no']} is cancelled."
            return Go("/mine")
        if path == "/people":
            names = "".join(f"<li>{link(n, at('/people', name=n, day=day))}</li>" for n in db["people"])
            if "name" not in q:
                return self.frame("People", f"<ul>{names}</ul>")
            taken = sorted((b for b in bookings if q["name"] in b["people"] and b["day"] == day), key=lambda b: b["from"])
            near = lambda n: link("Next day" if n > 0 else "Day before", at("/people", name=q["name"], day=(date.fromisoformat(day) + timedelta(n)).isoformat()))
            return self.frame(f"{q['name']} on {day}", (table(["Time", "Title"], [[busy(b), e(b["title"])] for b in taken]) if taken else "<p>Has time all day.</p>") + f"<p>{near(-1)} {near(1)}</p>")
