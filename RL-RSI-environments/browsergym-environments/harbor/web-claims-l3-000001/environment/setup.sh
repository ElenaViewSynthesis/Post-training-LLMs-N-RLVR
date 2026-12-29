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
"""claims.internal: receipts, a policy, and claims that are filed in three steps."""
import re

from engine import Go, Site, e, form, hidden, link, pages, select, table, text, tick

money = lambda cents: f"{cents // 100}.{cents % 100:02}"


class App(Site):
    hosts, name = ("claims.internal",), "Expenses"
    links = (("Receipts", "/receipts"), ("Claims", "/claims"), ("New claim", "/new"), ("Policy", "/policy"))

    def page(self, host, path, q, sent):
        receipts, claims, policy = self.db["receipts"], self.db["claims"], self.db["policy"]
        if path in ("/", "/receipts"):
            rows, more = pages(receipts, q, "/receipts")
            return self.frame("Receipts", table(["Receipt", "Date", "Person", "Kind"], [[link(r["no"], f"/receipt?no={r['no']}"), r["date"], e(r["person"]), e(r["kind"])] for r in rows]) + more)
        if path == "/receipt":
            r = next(r for r in receipts if r["no"] == q["no"])
            facts = [("Person", r["person"]), ("Date", r["date"]), ("Kind", r["kind"]), ("Amount", f"{money(r['amount'])} {r['currency']}"), ("Project", r["project"]), *([("Guests", r["guests"])] if r["guests"] else [])]
            return self.frame(f"Receipt {r['no']}", table(["Fact", "Value"], [[e(a), e(b)] for a, b in facts]))
        if path == "/claims":
            return self.frame("Claims", table(["Receipt", "Category", "Amount in EUR", "Project", "Approval"], [[e(c["receipt"]), e(c["category"]), money(c["amount"]), e(c["project"]), "asked for" if c["approval"] else "not needed"] for c in claims]))
        if path == "/policy":
            body = "<ul>" + "".join(f"<li>{e(r)}</li>" for r in policy["rules"]) + "</ul><h2>Categories</h2>" + table(["Kind", "Category"], [[e(a), e(b)] for a, b in policy["categories"]]) + "<h2>Limits</h2>" + table(["Category", "Limit in EUR"], [[e(a), money(b)] for a, b in policy["limits"]])
            return self.frame("Policy", body + ("<h2>Rates</h2>" + table(["Currency", "One unit in EUR"], [[a, b] for a, b in policy["rates"]]) if policy["rates"] else ""))
        if path == "/new" and not sent:
            return self.frame("New claim, step 1 of 3", form("/new", text("Receipt number", "receipt"), "Continue"))
        if path == "/new" and sent:
            no, step = sent.get("receipt", "").strip(), sent.get("step", "1")
            if no not in {r["no"] for r in receipts}:
                self.note = f"There is no receipt {no}."
                return Go("/new")
            if no in {c["receipt"] for c in claims}:
                self.note = f"There is a claim for receipt {no} already."
                return Go("/new")
            amount, category = sent.get("amount", "").strip(), sent.get("category", "")
            wrong = [w for w, bad in (("Choose a category.", category not in {c for c, _ in policy["limits"]}), ("Write the amount like 12.50.", not re.fullmatch(r"\d{1,6}\.\d\d", amount)), ("The project is missing.", not sent.get("project", "").strip())) if bad]
            if step == "1" or wrong:
                self.note = " ".join(wrong) if step != "1" else ""
                return self.frame("New claim, step 2 of 3", f"<p>Receipt {e(no)}</p>" + form("/new", hidden(receipt=no, step=2) + select("Category", "category", ["Please choose", *(c for c, _ in policy["limits"])], category) + text("Amount in EUR", "amount", amount)
                                  + text("Project", "project", sent.get("project", "")) + tick("Ask for approval", "approval", "approval" in sent), "Continue"))
            claim = {"receipt": no, "category": category, "amount": int(amount.replace(".", "")), "project": sent["project"].strip(), "approval": "approval" in sent}
            if step == "2":
                return self.frame("New claim, step 3 of 3", "<p>Please check your claim. It can't be changed later.</p>" + table(["Field", "Value"], [["Receipt", e(no)], ["Category", e(category)], ["Amount in EUR", amount], ["Project", e(claim["project"])], ["Approval", "asked for" if claim["approval"] else "not needed"]])
                                  + form("/new", hidden(receipt=no, step=3, category=category, amount=amount, project=claim["project"], **({"approval": "yes"} if claim["approval"] else {})), "File claim"))
            claims.append(claim)
            self.note = f"Claim for receipt {no} filed."
            return Go("/claims")
PY
cat > data.json <<'JSON'
{
"start": "http://claims.internal/",
"site": {
"receipts": [
{
"no": "R-55324",
"date": "2026-01-06",
"person": "Tomas Reuter",
"kind": "Flight",
"amount": 38398,
"currency": "CHF",
"project": "Ember",
"guests": 0
},
{
"no": "R-98321",
"date": "2026-01-14",
"person": "Ines Falk",
"kind": "Taxi",
"amount": 4266,
"currency": "CHF",
"project": "Dune",
"guests": 0
},
{
"no": "R-25515",
"date": "2026-01-19",
"person": "Ines Falk",
"kind": "Printer ink",
"amount": 5783,
"currency": "GBP",
"project": "Basalt",
"guests": 0
},
{
"no": "R-30409",
"date": "2026-01-22",
"person": "Tom Reuter",
"kind": "Flight",
"amount": 23171,
"currency": "EUR",
"project": "Fathom",
"guests": 0
},
{
"no": "R-38507",
"date": "2026-02-01",
"person": "Tom Reuter",
"kind": "Hotel",
"amount": 7167,
"currency": "GBP",
"project": "Cobalt",
"guests": 0
},
{
"no": "R-56717",
"date": "2026-02-05",
"person": "Ines Falk",
"kind": "Hotel",
"amount": 18029,
"currency": "GBP",
"project": "Cobalt",
"guests": 0
},
{
"no": "R-72110",
"date": "2026-02-05",
"person": "Tom Reuter",
"kind": "Fine",
"amount": 4269,
"currency": "CHF",
"project": "Basalt",
"guests": 0
},
{
"no": "R-34802",
"date": "2026-02-07",
"person": "Tom Reuter",
"kind": "Lunch",
"amount": 4086,
"currency": "CHF",
"project": "Aurora",
"guests": 2
},
{
"no": "R-71125",
"date": "2026-02-07",
"person": "Tomas Reuter",
"kind": "Hotel",
"amount": 14021,
"currency": "CHF",
"project": "Dune",
"guests": 0
},
{
"no": "R-76023",
"date": "2026-02-07",
"person": "Jon Ekberg",
"kind": "Books",
"amount": 3140,
"currency": "CHF",
"project": "Ember",
"guests": 0
},
{
"no": "R-74304",
"date": "2026-02-11",
"person": "Tom Reuter",
"kind": "Fine",
"amount": 4627,
"currency": "CHF",
"project": "Ember",
"guests": 0
},
{
"no": "R-45900",
"date": "2026-02-12",
"person": "Tom Reuter",
"kind": "Lunch",
"amount": 4795,
"currency": "GBP",
"project": "Fathom",
"guests": 5
},
{
"no": "R-48922",
"date": "2026-02-12",
"person": "Ines Falk",
"kind": "Fine",
"amount": 92871,
"currency": "SEK",
"project": "Aurora",
"guests": 0
},
{
"no": "R-29118",
"date": "2026-02-13",
"person": "Jon Ekberg",
"kind": "Hotel",
"amount": 135379,
"currency": "SEK",
"project": "Ember",
"guests": 0
},
{
"no": "R-70713",
"date": "2026-02-14",
"person": "Jon Ekberg",
"kind": "Printer ink",
"amount": 2702,
"currency": "CHF",
"project": "Basalt",
"guests": 0
},
{
"no": "R-66108",
"date": "2026-02-15",
"person": "Tom Reuter",
"kind": "Books",
"amount": 64856,
"currency": "SEK",
"project": "Ember",
"guests": 0
},
{
"no": "R-42012",
"date": "2026-02-16",
"person": "Tomas Reuter",
"kind": "Printer ink",
"amount": 3839,
"currency": "GBP",
"project": "Dune",
"guests": 0
},
{
"no": "R-58711",
"date": "2026-02-17",
"person": "Jon Ekberg",
"kind": "Books",
"amount": 80320,
"currency": "SEK",
"project": "Fathom",
"guests": 0
},
{
"no": "R-68706",
"date": "2026-02-17",
"person": "Tom Reuter",
"kind": "Lunch",
"amount": 3943,
"currency": "GBP",
"project": "Ember",
"guests": 3
},
{
"no": "R-19505",
"date": "2026-02-19",
"person": "Tom Reuter",
"kind": "Train",
"amount": 7025,
"currency": "CHF",
"project": "Dune",
"guests": 0
},
{
"no": "R-55616",
"date": "2026-02-21",
"person": "Tomas Reuter",
"kind": "Fine",
"amount": 8517,
"currency": "EUR",
"project": "Fathom",
"guests": 0
},
{
"no": "R-90119",
"date": "2026-02-22",
"person": "Tomas Reuter",
"kind": "Hotel",
"amount": 19878,
"currency": "EUR",
"project": "Fathom",
"guests": 0
},
{
"no": "R-94414",
"date": "2026-02-22",
"person": "Jon Ekberg",
"kind": "Flight",
"amount": 14622,
"currency": "EUR",
"project": "Fathom",
"guests": 0
},
{
"no": "R-46403",
"date": "2026-02-23",
"person": "Tom Reuter",
"kind": "Lunch",
"amount": 1115,
"currency": "GBP",
"project": "Dune",
"guests": 5
},
{
"no": "R-95101",
"date": "2026-02-23",
"person": "Tom Reuter",
"kind": "Dinner",
"amount": 4473,
"currency": "CHF",
"project": "Aurora",
"guests": 5
},
{
"no": "R-16420",
"date": "2026-03-23",
"person": "Jon Ekberg",
"kind": "Train",
"amount": 4339,
"currency": "GBP",
"project": "Basalt",
"guests": 0
}
],
"claims": [
{
"receipt": "R-34802",
"category": "Food and drink",
"amount": 4151,
"project": "Aurora",
"approval": false
},
{
"receipt": "R-76023",
"category": "Supplies",
"amount": 3190,
"project": "Ember",
"approval": false
},
{
"receipt": "R-56717",
"category": "Stays",
"amount": 21097,
"project": "Cobalt",
"approval": true
}
],
"policy": {
"rules": [
"Every receipt gets a claim of its own, with the project from the receipt.",
"Receipts of the kind Fine can't be claimed.",
"Other currencies are changed into EUR with the rates below; parts of a cent are cut off.",
"Amounts below 15.00 EUR are not paid back, so there is no claim for them.",
"If the amount in EUR is above the limit of its category, ask for approval. Exactly the limit is fine. For meals, the limit is for each guest: with 3 guests, it is three times as high."
],
"categories": [
[
"Taxi",
"City trips"
],
[
"Train",
"Long journeys"
],
[
"Flight",
"Long journeys"
],
[
"Hotel",
"Stays"
],
[
"Dinner",
"Food and drink"
],
[
"Lunch",
"Food and drink"
],
[
"Books",
"Supplies"
],
[
"Printer ink",
"Supplies"
]
],
"limits": [
[
"City trips",
4000
],
[
"Long journeys",
12000
],
[
"Stays",
17000
],
[
"Food and drink",
2500
],
[
"Supplies",
4000
]
],
"rates": [
[
"CHF",
"1.0161"
],
[
"SEK",
"0.0937"
],
[
"GBP",
"1.1702"
]
]
}
}
}
JSON
cat > /usr/local/bin/browse <<'SH'
#!/bin/sh
exec python3 -B /usr/local/lib/rsi_web/engine.py "$@"
SH
chmod 755 /usr/local/bin/browse
: > /var/lib/browse/actions.jsonl
