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
"""stock.internal: items of a warehouse in a long table with filters, and orders."""
from engine import Go, Site, e, form, hidden, link, pages, select, table, text


class App(Site):
    hosts, name = ("stock.internal",), "Stock"
    links = (("Items", "/items"), ("Orders", "/orders"), ("How we order", "/rules"))

    def page(self, host, path, q, sent):
        items, orders = self.db["items"], self.db["orders"]
        if path in ("/", "/items"):
            supplier, word = q.get("supplier", "All"), q.get("word", "")
            found = [i for i in items if supplier in ("All", i["supplier"]) and word.lower() in i["name"].lower()]
            rows, more = pages(found, q, "/items", supplier=supplier, word=word)
            body = form("/items", select("Supplier", "supplier", ["All", *sorted({i["supplier"] for i in items})], supplier) + text("Name contains", "word", word), "Filter", "get")
            return self.frame("Items", body + f"<p>{len(found)} items</p>" + table(["Number", "Name", "Supplier", "In stock"], [[link(i["no"], f"/item?no={i['no']}"), e(i["name"]), e(i["supplier"]), i["stock"]] for i in rows]) + more)
        if path == "/item":
            i = next(i for i in items if i["no"] == q["no"])
            facts = [("Name", i["name"]), ("Supplier", i["supplier"]), ("State", i["state"]), ("In stock", i["stock"]), ("Minimum", i["minimum"]), ("Target", i["target"]), ("Pack size", i["pack"])]
            mine = [o for o in orders if o["item"] == i["no"]]
            return self.frame(f"Item {i['no']}", table(["Fact", "Value"], [[e(a), e(b)] for a, b in facts]) + "<h2>Open orders</h2>" + (table(["Order", "Quantity"], [[o["no"], o["quantity"]] for o in mine]) if mine else "<p>None</p>")
                              + "<h2>New order</h2>" + form("/order", hidden(item=i["no"]) + text("Quantity", "quantity"), "Order"))
        if path == "/order" and sent:
            i, n = next(i for i in items if i["no"] == sent["item"]), sent.get("quantity", "").strip()
            if not n.isdigit() or int(n) < 1 or int(n) % i["pack"]:
                self.note = f"Not ordered: the quantity has to be a multiple of {i['pack']}."
            else:
                orders.append({"no": self.db["next"], "item": i["no"], "quantity": int(n)})
                self.note = f"Order {self.db['next']} placed: {n} of {i['no']}."
                self.db["next"] += 1
            return Go(f"/item?no={i['no']}")
        if path == "/orders":
            return self.frame("Orders", table(["Order", "Item", "Quantity", ""], [[o["no"], link(o["item"], f"/item?no={o['item']}"), o["quantity"], form("/cancel", hidden(no=o["no"]), f"Cancel order {o['no']}")] for o in orders]))
        if path == "/cancel" and sent:
            self.db["orders"] = [o for o in orders if str(o["no"]) != sent["no"]]
            self.note = f"Order {sent['no']} cancelled."
            return Go("/orders")
        if path == "/rules":
            return self.frame("How we order", "<ul>" + "".join(f"<li>{e(r)}</li>" for r in self.db["rules"]) + "</ul>")
PY
cat > data.json <<'JSON'
{
"start": "http://stock.internal/",
"site": {
"items": [
{
"no": "S-2329",
"name": "Brass bearing",
"supplier": "Nordenberg",
"state": "active",
"stock": 5,
"minimum": 6,
"target": 40,
"pack": 10
},
{
"no": "S-5917",
"name": "Brass clamp",
"supplier": "Halvard & Co",
"state": "active",
"stock": 21,
"minimum": 21,
"target": 40,
"pack": 5
},
{
"no": "S-5933",
"name": "Brass coupling",
"supplier": "Castell",
"state": "blocked",
"stock": 0,
"minimum": 5,
"target": 17,
"pack": 12
},
{
"no": "S-3619",
"name": "Heavy dowel",
"supplier": "Nordenberg",
"state": "active",
"stock": 16,
"minimum": 17,
"target": 59,
"pack": 6
},
{
"no": "S-4630",
"name": "Heavy latch",
"supplier": "Nordenberg",
"state": "active",
"stock": 21,
"minimum": 21,
"target": 58,
"pack": 6
},
{
"no": "S-2832",
"name": "Heavy spring",
"supplier": "Nordenberg",
"state": "active",
"stock": 12,
"minimum": 12,
"target": 35,
"pack": 10
},
{
"no": "S-7223",
"name": "Large latch",
"supplier": "Nordenberg",
"state": "blocked",
"stock": 13,
"minimum": 13,
"target": 60,
"pack": 5
},
{
"no": "S-9126",
"name": "Long bolt",
"supplier": "Nordenberg",
"state": "active",
"stock": 8,
"minimum": 7,
"target": 31,
"pack": 10
},
{
"no": "S-2815",
"name": "Long bracket",
"supplier": "Nordenberg",
"state": "active",
"stock": 14,
"minimum": 21,
"target": 32,
"pack": 1
},
{
"no": "S-9805",
"name": "Long bushing",
"supplier": "Norden",
"state": "active",
"stock": 39,
"minimum": 25,
"target": 50,
"pack": 12
},
{
"no": "S-6531",
"name": "Long clamp",
"supplier": "Nordenberg",
"state": "active",
"stock": 15,
"minimum": 14,
"target": 42,
"pack": 1
},
{
"no": "S-3012",
"name": "Long dowel",
"supplier": "Nordenberg",
"state": "active",
"stock": 13,
"minimum": 12,
"target": 53,
"pack": 1
},
{
"no": "S-3710",
"name": "Long spring",
"supplier": "Norden",
"state": "active",
"stock": 11,
"minimum": 18,
"target": 63,
"pack": 1
},
{
"no": "S-3008",
"name": "Long valve",
"supplier": "Norden",
"state": "blocked",
"stock": 30,
"minimum": 30,
"target": 44,
"pack": 5
},
{
"no": "S-4001",
"name": "Short gasket",
"supplier": "Norden",
"state": "active",
"stock": 49,
"minimum": 28,
"target": 74,
"pack": 12
},
{
"no": "S-6328",
"name": "Short hinge",
"supplier": "Nordenberg",
"state": "blocked",
"stock": 24,
"minimum": 25,
"target": 58,
"pack": 5
},
{
"no": "S-2014",
"name": "Short latch",
"supplier": "Castell",
"state": "active",
"stock": 27,
"minimum": 27,
"target": 35,
"pack": 12
},
{
"no": "S-9427",
"name": "Short washer",
"supplier": "Castell",
"state": "active",
"stock": 25,
"minimum": 26,
"target": 48,
"pack": 12
},
{
"no": "S-6507",
"name": "Small bushing",
"supplier": "Norden",
"state": "active",
"stock": 26,
"minimum": 26,
"target": 63,
"pack": 1
},
{
"no": "S-7103",
"name": "Small coupling",
"supplier": "Norden",
"state": "blocked",
"stock": 13,
"minimum": 13,
"target": 55,
"pack": 6
},
{
"no": "S-6318",
"name": "Small latch",
"supplier": "Nordenberg",
"state": "blocked",
"stock": 7,
"minimum": 8,
"target": 33,
"pack": 5
},
{
"no": "S-6313",
"name": "Steel bearing",
"supplier": "Nordenberg",
"state": "blocked",
"stock": 28,
"minimum": 27,
"target": 59,
"pack": 10
},
{
"no": "S-3316",
"name": "Steel clamp",
"supplier": "Nordenberg",
"state": "active",
"stock": 29,
"minimum": 28,
"target": 39,
"pack": 12
},
{
"no": "S-6511",
"name": "Steel hinge",
"supplier": "Nordenberg",
"state": "active",
"stock": 29,
"minimum": 29,
"target": 64,
"pack": 6
},
{
"no": "S-6806",
"name": "Steel valve",
"supplier": "Norden",
"state": "active",
"stock": 7,
"minimum": 8,
"target": 42,
"pack": 10
},
{
"no": "S-2202",
"name": "Steel washer",
"supplier": "Norden",
"state": "active",
"stock": 28,
"minimum": 28,
"target": 37,
"pack": 1
},
{
"no": "S-3124",
"name": "Zinc bracket",
"supplier": "Nordenberg",
"state": "active",
"stock": 30,
"minimum": 29,
"target": 66,
"pack": 12
},
{
"no": "S-5922",
"name": "Zinc dowel",
"supplier": "Castell",
"state": "active",
"stock": 25,
"minimum": 5,
"target": 49,
"pack": 1
},
{
"no": "S-8821",
"name": "Zinc flange",
"supplier": "Castell",
"state": "active",
"stock": 6,
"minimum": 5,
"target": 40,
"pack": 1
},
{
"no": "S-9004",
"name": "Zinc gasket",
"supplier": "Norden",
"state": "active",
"stock": 29,
"minimum": 28,
"target": 70,
"pack": 5
},
{
"no": "S-9009",
"name": "Zinc hinge",
"supplier": "Norden",
"state": "active",
"stock": 18,
"minimum": 19,
"target": 50,
"pack": 5
},
{
"no": "S-4820",
"name": "Zinc latch",
"supplier": "Halvard & Co",
"state": "active",
"stock": 6,
"minimum": 5,
"target": 35,
"pack": 1
},
{
"no": "S-9125",
"name": "Zinc spring",
"supplier": "Castell",
"state": "active",
"stock": 48,
"minimum": 18,
"target": 61,
"pack": 1
},
{
"no": "S-2800",
"name": "Zinc washer",
"supplier": "Norden",
"state": "active",
"stock": 28,
"minimum": 28,
"target": 63,
"pack": 5
}
],
"orders": [
{
"no": 403,
"item": "S-7103",
"quantity": 6
},
{
"no": 404,
"item": "S-3008",
"quantity": 5
},
{
"no": 405,
"item": "S-3710",
"quantity": 1
},
{
"no": 406,
"item": "S-2815",
"quantity": 1
},
{
"no": 407,
"item": "S-3316",
"quantity": 36
},
{
"no": 408,
"item": "S-3619",
"quantity": 12
},
{
"no": 409,
"item": "S-5922",
"quantity": 1
},
{
"no": 410,
"item": "S-9427",
"quantity": 12
},
{
"no": 411,
"item": "S-6328",
"quantity": 5
}
],
"next": 412,
"rules": [
"An item needs an order when its stock is at or below its minimum.",
"Items in the state blocked are never ordered.",
"Open orders count as stock, as if they had arrived.",
"Order whole packs only, just enough to reach the target or go above it."
]
}
}
JSON
cat > /usr/local/bin/browse <<'SH'
#!/bin/sh
exec python3 -B /usr/local/lib/rsi_web/engine.py "$@"
SH
chmod 755 /usr/local/bin/browse
: > /var/lib/browse/actions.jsonl
