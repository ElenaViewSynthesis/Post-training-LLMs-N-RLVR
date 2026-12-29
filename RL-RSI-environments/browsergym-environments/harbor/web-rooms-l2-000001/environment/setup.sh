mkdir -p /home/user
set -euo pipefail
rm -rf /usr/local/lib/rsi_web /var/lib/browse
mkdir -p /usr/local/lib/rsi_web /var/lib/browse
cd /usr/local/lib/rsi_web
cat > engine.py <<'PY'
"""browse: a web browser for the command line, made of BrowserGym (ServiceNow, Apache-2.0).

  browse show                      the page as it is now
  browse do 'click("a12")' ...     one or more actions, one after the other, and then the page

The page is shown as a tree of its elements. The id in brackets, such as [a12], belongs to an element and is what actions need. Ids can
change when the page changes, so look at the page again before you go on. Actions:

  click(id)   dblclick(id)   hover(id)   focus(id)   clear(id)   press(id, "Enter")   drag_and_drop(from_id, to_id)
  fill(id, "text")   select_option(id, "option")
  goto("http://...")   go_back()   go_forward()   new_tab()   tab_focus(number)   tab_close()   noop()

The browser reaches only the sites of this task. Everything you do is written to /var/lib/browse/actions.jsonl, at most 400 actions.
"""
import ast
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse
from html import escape
from pathlib import Path

HERE, LOG, SOCKET = Path(__file__).resolve().parent, Path("/var/lib/browse/actions.jsonl"), "/tmp/.browse.sock"
ACTIONS = {"click", "dblclick", "hover", "focus", "clear", "press", "drag_and_drop", "fill", "select_option", "goto", "go_back", "go_forward", "new_tab", "tab_focus", "tab_close", "noop"}
MOST, LONGEST = 400, 4000          # even if every action fails, the grader needs less than 10 minutes to do them again
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/usr/local/share/ms-playwright")


# ---- what the sites are made of

class Site:
    """A website that lives in the browser's memory. `page(host, path, q, form)` gives the HTML of a page. `q` has the fields of the
    address, and `form` those of a form that was sent, or None. It gives Go(address) to show another page instead."""
    hosts = ()
    name = ""
    links = ()

    def __init__(self, data):
        self.db = json.loads(json.dumps(data))
        self.note = ""

    def frame(self, title, body):
        """A whole page with the site's navigation and the note about what just happened."""
        note, self.note = self.note, ""
        nav = "".join(f'<li><a href="{href}">{escape(text)}</a></li>' for text, href in self.links)
        return (f"<!doctype html><html lang=en><head><title>{escape(title)} - {escape(self.name)}</title><style>body{{font:15px sans-serif;margin:16px}}nav ul{{display:flex;gap:16px;list-style:none;padding:0}}"
                "table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:3px 8px}label{display:block;margin:6px 0}[hidden]{display:none!important}</style></head>"
                f"<body><nav><ul>{nav}</ul></nav><h1>{escape(title)}</h1>{f'<p role=status>{escape(note)}</p>' if note else ''}{body}</body></html>")


class Go(str):
    pass


def e(x):
    return escape(str(x))


def table(head, rows):
    """Cells are HTML already."""
    return "<table><thead><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>"


def link(text, href):
    return f'<a href="{e(href)}">{e(text)}</a>'


def select(label, name, options, chosen=""):
    return f'<label>{e(label)} <select name="{name}">' + "".join(f"<option{' selected' if str(o) == str(chosen) else ''}>{e(o)}</option>" for o in options) + "</select></label>"


def text(label, name, value="", kind="text"):
    return f'<label>{e(label)} <input type="{kind}" name="{name}" value="{e(value)}" autocomplete=off></label>'


def tick(label, name, on=False):
    return f'<label><input type=checkbox name="{name}" value=yes{" checked" if on else ""}> {e(label)}</label>'


def form(action, inner, button, method="post"):
    return f'<form method={method} action="{e(action)}">{inner}<button>{e(button)}</button></form>'


def hidden(**fields):
    return "".join(f'<input type=hidden name="{k}" value="{e(v)}">' for k, v in fields.items())


def at(path, **q):
    """An address on the same site."""
    return path + "?" + urllib.parse.urlencode(q)


def pages(rows, q, path, size=8, **more):
    """One page of a long list, and the links to the others, which keep the filters in `more`."""
    last = max(1, -(-len(rows) // size))
    n = min(max(int(q["page"]) if q.get("page", "").isdigit() else 1, 1), last)
    return rows[(n - 1) * size:n * size], f"<p>Page {n} of {last} " + (link("Previous", at(path, **more, page=n - 1)) + " " if n > 1 else "") + (link("Next", at(path, **more, page=n + 1)) if n < last else "") + "</p>"


# ---- the browser

def read(action):
    """The action in one form, or ValueError. Only calls of the actions above with plain values get through."""
    if len(action) > LONGEST:
        raise ValueError("the action is too long")
    try:
        call = ast.parse(action.strip(), mode="eval").body
        name = call.func.id
        args, kw = [ast.literal_eval(a) for a in call.args], {k.arg: ast.literal_eval(k.value) for k in call.keywords}
    except (SyntaxError, ValueError, AttributeError, TypeError, RecursionError, MemoryError):
        raise ValueError(f"not an action: {action[:200]}") from None
    if name not in ACTIONS or None in kw:
        raise ValueError(f"unknown action: {name}")
    if name == "noop" and (args or kw):
        raise ValueError("noop() takes nothing: these pages don't load anything later")
    return f"{name}({', '.join([*map(repr, args), *(f'{k}={v!r}' for k, v in kw.items())])})"


def task_for(site, start, goal="", judge=None):
    """A BrowserGym task: the site lives in the pages of its browser. `judge(state of the site)` gives the reward once the agent has
    sent its final message; without it, there is none."""
    from browsergym.core.task import AbstractBrowserTask

    class SiteTask(AbstractBrowserTask):
        def __init__(self, seed):
            super().__init__(seed)
            self.slow_mo, self.timeout, self.locale, self.timezone_id = 0, 1200, "en-US", "UTC"

        def setup(self, page):
            page.context.route("**/*", self.serve)
            page.goto(start)
            return goal, {}

        def serve(self, route):
            u = urllib.parse.urlsplit(route.request.url)
            if u.hostname not in site.hosts:
                return route.abort()
            fields = lambda raw: {k: v if k.endswith("[]") else v[-1] for k, v in urllib.parse.parse_qs(raw or "", keep_blank_values=True).items()}
            form = fields(route.request.post_data) if route.request.method == "POST" else None
            address, body = "", None
            try:
                body = site.page(u.hostname, u.path, fields(u.query), form)
                while isinstance(body, Go):             # show another page right away, under its own address
                    to = urllib.parse.urlsplit(urllib.parse.urljoin(f"http://{u.hostname}/", body))
                    address, body = to.path + (f"?{to.query}" if to.query else ""), site.page(u.hostname, to.path, fields(to.query), None)
            except (KeyError, ValueError, IndexError, StopIteration):
                body = None
            if body is None:
                return route.fulfill(status=404, content_type="text/html", body=site.frame("Not found", "<p>There is no such page.</p>"))
            if address:
                body = body.replace("</body>", f"<script>history.replaceState(null, '', {json.dumps(address)})</script></body>")
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)

        def validate(self, page, chat_messages):
            over = judge is not None and bool(chat_messages) and chat_messages[-1]["role"] in ("assistant", "infeasible") and len(chat_messages) > 2
            return (float(judge(json.loads(json.dumps(site.db)))) if over else 0.0), over, "", {}

    return SiteTask


class Browser:
    def __init__(self):
        from browsergym.core.action.highlevel import HighLevelActionSet
        from browsergym.core.env import BrowserEnv
        from browsergym.utils.obs import flatten_axtree_to_str
        sys.path.insert(0, str(HERE))
        sys.modules["engine"] = sys.modules[__name__]       # the site has to get this very module
        from site_of_this_task import App
        data = json.loads((HERE / "data.json").read_text())
        self.site, self.flatten = App(data["site"]), flatten_axtree_to_str
        self.env = BrowserEnv(task_for(self.site, data["start"]), headless=True, pre_observation_delay=0.05, action_mapping=HighLevelActionSet(["bid", "nav", "tab"], multiaction=False).to_python_code)
        self.seen, _ = self.env.reset(seed=0)

    def do(self, action):
        action = read(action)
        if action.startswith("goto(") and urllib.parse.urlsplit(ast.literal_eval(action[5:-1].split("url=")[-1])).hostname not in self.site.hosts:
            raise ValueError("this browser reaches only " + ", ".join(self.site.hosts))
        self.seen, *_ = self.env.step(action)

    def show(self):
        o = self.seen
        tabs = "\n".join(f"Tab {i}{' (active)' if i == int(o['active_page_index'][0]) else ''}: {title} {url}" for i, (title, url) in enumerate(zip(o["open_pages_titles"], o["open_pages_urls"])))
        error = f"\nThe last action failed: {o['last_action_error'].splitlines()[0][:300]}" if o["last_action_error"] else ""
        return f"{tabs}{error}\n\n" + self.flatten(o["axtree_object"], extra_properties=o["extra_element_properties"], with_clickable=False, skip_generic=True)


def past():
    return [json.loads(line)["action"] for line in LOG.read_text().splitlines() if line.strip()] if LOG.exists() else []


def serve():
    """Keeps one browser open for all calls. A new one starts by doing again what is in the list."""
    browser = Browser()
    for action in past():
        browser.do(action)
    Path(SOCKET).unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(SOCKET)
        s.listen()
        while True:
            c, _ = s.accept()
            with c, c.makefile("rw") as f:
                out = {"text": "", "error": ""}
                try:
                    for action in json.loads(f.readline() or "[]"):
                        action = read(action)
                        if len(past()) >= MOST:
                            raise ValueError(f"no more than {MOST} actions")
                        browser.do(action)
                        with open(LOG, "a") as log:
                            log.write(json.dumps({"action": action}) + "\n")
                        if browser.seen["last_action_error"]:
                            break                   # don't go on with ids that may be wrong now
                except ValueError as error:
                    out["error"] = str(error)
                out["text"] = browser.show()
                f.write(json.dumps(out) + "\n")


def ask(actions):
    started = None
    for _ in range(1200):
        with socket.socket(socket.AF_UNIX) as s:
            try:
                s.connect(SOCKET)
                f = s.makefile("rw")
                f.write(json.dumps(actions) + "\n")
                f.flush()
                if line := f.readline():
                    return json.loads(line)
                raise ConnectionError
            except (FileNotFoundError, ConnectionError):
                if started is None:
                    log = open("/tmp/.browse.log", "a")
                    started = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
                elif started.poll() is not None:
                    break
        time.sleep(0.1)
    sys.exit("the browser doesn't start: " + Path("/tmp/.browse.log").read_text(errors="replace")[-1500:])


def replay(path):
    """For the grader: does everything again with a new browser and a new site, and prints what the site knows in the end."""
    lines = Path(path).read_text().splitlines()
    if len(lines) > MOST:
        sys.exit("too many actions")
    browser = Browser()
    for line in lines:
        browser.do(json.loads(line)["action"])
    print("\n" + json.dumps(browser.site.db))
    sys.stdout.flush()
    os._exit(0)


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help") or sys.argv[1] not in ("show", "do", "serve", "replay") or sys.argv[1] == "do" and len(sys.argv) < 3:
        print(__doc__.strip())
        sys.exit(0 if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help") else 2)
    if sys.argv[1] == "serve":
        return serve()
    if sys.argv[1] == "replay":
        return replay(sys.argv[2])
    out = ask(sys.argv[2:] if sys.argv[1] == "do" else [])
    print(out["text"])
    if out["error"]:
        sys.exit(f"error: {out['error']}")


if __name__ == "__main__":
    main()
PY
cat > site_of_this_task.py <<'PY'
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
PY
cat > data.json <<'JSON'
{
"start": "http://rooms.internal/",
"site": {
"today": "2026-03-16",
"me": "Ole Winter",
"rooms": [
{
"name": "Birch",
"seats": 24,
"has": [
"projector",
"whiteboard"
]
},
{
"name": "Larch",
"seats": 16,
"has": [
"projector",
"video system"
]
},
{
"name": "Hazel",
"seats": 10,
"has": [
"projector"
]
},
{
"name": "Maple",
"seats": 8,
"has": [
"projector",
"video system"
]
},
{
"name": "Cedar",
"seats": 4,
"has": [
"projector",
"video system"
]
},
{
"name": "Ash",
"seats": 12,
"has": [
"video system"
]
}
],
"bookings": [
{
"no": 224,
"room": "Ash",
"day": "2026-06-11",
"from": 720,
"minutes": 30,
"title": "Retrospective",
"people": [
"Jonas Ekberg",
"Ole Winter"
],
"by": "Lena Brandt"
},
{
"no": 225,
"room": "Cedar",
"day": "2026-06-27",
"from": 660,
"minutes": 30,
"title": "Retrospective",
"people": [
"Jon Ekberg",
"Tom Reuter"
],
"by": "Mara Lindt"
},
{
"no": 226,
"room": "Maple",
"day": "2026-06-11",
"from": 720,
"minutes": 90,
"title": "Kick-off",
"people": [
"Ines Falk",
"Marla Lindt"
],
"by": "Lena Brandt"
},
{
"no": 227,
"room": "Cedar",
"day": "2026-06-11",
"from": 840,
"minutes": 30,
"title": "Training",
"people": [
"Jonas Ekberg",
"Lena Brandt"
],
"by": "Lena Brandt"
},
{
"no": 228,
"room": "Ash",
"day": "2026-06-27",
"from": 720,
"minutes": 120,
"title": "Demo",
"people": [
"Jon Ekberg",
"Lena Brandt"
],
"by": "Mara Lindt"
},
{
"no": 229,
"room": "Hazel",
"day": "2026-06-11",
"from": 780,
"minutes": 90,
"title": "Planning",
"people": [
"Ines Falk",
"Jonas Ekberg"
],
"by": "Jon Ekberg"
},
{
"no": 230,
"room": "Larch",
"day": "2026-06-11",
"from": 960,
"minutes": 30,
"title": "Board",
"people": [
"Ina Falk",
"Lena Brandt"
],
"by": "Jon Ekberg"
},
{
"no": 231,
"room": "Maple",
"day": "2026-06-11",
"from": 840,
"minutes": 120,
"title": "Audit",
"people": [
"Ina Falk",
"Jonas Ekberg"
],
"by": "Ole Winter"
},
{
"no": 232,
"room": "Ash",
"day": "2026-06-27",
"from": 960,
"minutes": 60,
"title": "Demo",
"people": [
"Mara Lindt",
"Ole Winter"
],
"by": "Jon Ekberg"
},
{
"no": 233,
"room": "Birch",
"day": "2026-06-11",
"from": 540,
"minutes": 30,
"title": "Demo",
"people": [
"Jon Ekberg",
"Jonas Ekberg"
],
"by": "Mara Lindt"
},
{
"no": 234,
"room": "Ash",
"day": "2026-06-11",
"from": 600,
"minutes": 30,
"title": "Training",
"people": [
"Lena Brandt",
"Ole Winter"
],
"by": "Jon Ekberg"
},
{
"no": 235,
"room": "Cedar",
"day": "2026-06-11",
"from": 960,
"minutes": 60,
"title": "Interview",
"people": [
"Jon Ekberg",
"Mara Lindt"
],
"by": "Mara Lindt"
},
{
"no": 236,
"room": "Cedar",
"day": "2026-06-27",
"from": 720,
"minutes": 60,
"title": "Interview",
"people": [
"Ina Falk",
"Ole Winter"
],
"by": "Ole Winter"
},
{
"no": 237,
"room": "Birch",
"day": "2026-06-11",
"from": 570,
"minutes": 30,
"title": "Interview",
"people": [
"Lena Brandt",
"Marla Lindt"
],
"by": "Jon Ekberg"
},
{
"no": 238,
"room": "Hazel",
"day": "2026-06-27",
"from": 570,
"minutes": 60,
"title": "Audit",
"people": [
"Jonas Ekberg",
"Ole Winter"
],
"by": "Jon Ekberg"
},
{
"no": 239,
"room": "Larch",
"day": "2026-06-11",
"from": 690,
"minutes": 60,
"title": "Retrospective",
"people": [
"Jon Ekberg",
"Lena Brandt"
],
"by": "Lena Brandt"
},
{
"no": 240,
"room": "Cedar",
"day": "2026-06-27",
"from": 540,
"minutes": 90,
"title": "Retrospective",
"people": [
"Jon Ekberg",
"Mara Lindt"
],
"by": "Jon Ekberg"
},
{
"no": 241,
"room": "Birch",
"day": "2026-06-11",
"from": 660,
"minutes": 60,
"title": "Board",
"people": [
"Jon Ekberg",
"Mara Lindt"
],
"by": "Jon Ekberg"
},
{
"no": 242,
"room": "Ash",
"day": "2026-06-11",
"from": 870,
"minutes": 90,
"title": "Training",
"people": [
"Jonas Ekberg",
"Lea Brandt"
],
"by": "Lena Brandt"
},
{
"no": 243,
"room": "Cedar",
"day": "2026-06-27",
"from": 930,
"minutes": 60,
"title": "Interview",
"people": [
"Lena Brandt",
"Marla Lindt"
],
"by": "Jon Ekberg"
},
{
"no": 244,
"room": "Larch",
"day": "2026-06-27",
"from": 750,
"minutes": 90,
"title": "Board",
"people": [
"Ines Falk",
"Jonas Ekberg"
],
"by": "Lena Brandt"
}
],
"people": [
"Ina Falk",
"Ines Falk",
"Jon Ekberg",
"Jonas Ekberg",
"Lea Brandt",
"Lena Brandt",
"Mara Lindt",
"Marla Lindt",
"Ole Winter",
"Tom Reuter"
],
"next": 245
}
}
JSON
cat > /usr/local/bin/browse <<'SH'
#!/bin/sh
exec python3 -B /usr/local/lib/rsi_web/engine.py "$@"
SH
chmod 755 /usr/local/bin/browse
: > /var/lib/browse/actions.jsonl
