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
"""admin.internal: user accounts and groups. The start page shows a list of the personnel office, hr.internal, in a frame."""
from engine import Go, Site, e, form, hidden, link, pages, select, table, text

MENU = """<div onmouseenter="this.lastElementChild.hidden=false" onmouseleave="this.lastElementChild.hidden=true"><button type=button>More</button><ul role=menu hidden>%s</ul></div>"""


class App(Site):
    hosts, name = ("admin.internal", "hr.internal"), "Admin"
    links = (("Start", "/"), ("Users", "/users"), ("Groups", "/groups"))

    def page(self, host, path, q, sent):
        db = self.db
        users, groups = db["users"], db["groups"]
        user = lambda n: next(u for u in users if u["name"] == n)
        if host == "hr.internal":
            return "<!doctype html><html lang=en><head><title>Leavers</title></head><body><h2>People who leave</h2>" + table(["Name", "Last day", "Successor"], [[e(p["who"]), p["last"], e(p["successor"])] for p in db["leavers"]]) + "</body></html>"
        if path == "/":
            return self.frame("Start", f"<p>Today is {db['today']}.</p><h2>When somebody leaves</h2><ul>" + "".join(f"<li>{e(r)}</li>" for r in db["rules"]) + '</ul><iframe src="http://hr.internal/" title="From the personnel office" width=700 height=260></iframe>')
        if path == "/users":
            rows, more = pages(users, q, "/users")
            return self.frame("Users", table(["User", "Full name", "State"], [[link(u["name"], f"/user?name={u['name']}"), e(u["full"]), "active" if u["active"] else "disabled"] for u in rows]) + more)
        if path == "/user":
            u, n = user(q["name"]), q["name"]
            mine = [g for g in groups if n in g["members"]]
            menu = MENU % "".join(f"<li role=menuitem>{link(t, f'/{p}?name={n}')}</li>" for t, p in (("Transfer files", "transfer"), ("Disable account", "disable")))
            boxes = "".join(f'<label><input type=checkbox name="groups[]" value="{e(g["name"])}"> {e(g["name"])}{" (owner)" if g["owner"] == n else ""}</label>' for g in mine)
            return self.frame(f"User {n}", f"<p>{e(u['full'])}, {'active' if u['active'] else 'disabled'}. Files: {'own' if not u['files_to'] else 'given to ' + e(u['files_to'])}.</p>{menu}<h2>Groups</h2>" + (form("/leave", hidden(name=n) + boxes, "Remove from the chosen groups") if mine else "<p>None</p>"))
        if path == "/leave" and sent:
            chosen, n = sent.get("groups[]", []), sent["name"]
            owned = [g["name"] for g in groups if g["name"] in chosen and g["owner"] == n]
            if owned:
                self.note = f"Nothing changed: {n} is the owner of {', '.join(owned)}."
            else:
                for g in groups:
                    if g["name"] in chosen:
                        g["members"] = [m for m in g["members"] if m != n]
                self.note = f"Removed from {len(chosen)} groups."
            return Go(f"/user?name={n}")
        if path == "/transfer" and not sent:
            return self.frame(f"Transfer the files of {q['name']}", form("/transfer", hidden(name=q["name"]) + select("New owner of the files", "to", ["Please choose", *(u["name"] for u in users if u["name"] != q["name"])]), "Transfer"))
        if path == "/transfer":
            if sent["to"] not in {u["name"] for u in users}:
                self.note = "Choose somebody."
                return Go(f"/transfer?name={sent['name']}")
            user(sent["name"])["files_to"] = sent["to"]
            self.note = f"The files belong to {sent['to']} now."
            return Go(f"/user?name={sent['name']}")
        if path == "/disable" and not sent:
            return self.frame(f"Disable {q['name']}", "<p>This can't be undone.</p>" + form("/disable", hidden(name=q["name"]) + text("Write the name of the user", "again"), "Disable this account"))
        if path == "/disable":
            u = user(sent["name"])
            if sent.get("again", "").strip() != u["name"]:
                self.note = "The name isn't right."
                return Go(f"/disable?name={u['name']}")
            u["active"] = False
            self.note = f"{u['name']} is disabled."
            return Go(f"/user?name={u['name']}")
        if path == "/groups":
            return self.frame("Groups", table(["Group", "Owner", "Members"], [[link(g["name"], f"/group?name={g['name']}"), e(g["owner"]), len(g["members"])] for g in groups]))
        if path == "/group":
            g = next(g for g in groups if g["name"] == q["name"])
            return self.frame(f"Group {g['name']}", f"<p>Owner: {e(g['owner'])}</p><p>Members: {e(', '.join(g['members']))}</p>" + form("/owner", hidden(name=g["name"]) + select("New owner", "to", [u["name"] for u in users if u["active"]], g["owner"]), "Change owner"))
        if path == "/owner" and sent:
            g = next(g for g in groups if g["name"] == sent["name"])
            g["owner"] = sent["to"]
            if sent["to"] not in g["members"]:
                g["members"].append(sent["to"])
            self.note = f"{sent['to']} is the owner of {g['name']} now."
            return Go(f"/group?name={g['name']}")
PY
cat > data.json <<'JSON'
{
"start": "http://admin.internal/",
"site": {
"today": "2026-05-12",
"users": [
{
"name": "fihaas",
"full": "Finn Haas",
"active": true,
"files_to": null
},
{
"name": "fikrantz",
"full": "Finn Krantz",
"active": true,
"files_to": null
},
{
"name": "filindt",
"full": "Finn Lindt",
"active": true,
"files_to": null
},
{
"name": "idreuter",
"full": "Ida Reuter",
"active": true,
"files_to": null
},
{
"name": "infalk",
"full": "Ina Falk",
"active": true,
"files_to": null
},
{
"name": "lebrandt",
"full": "Lea Brandt",
"active": true,
"files_to": null
},
{
"name": "lesommer",
"full": "Lena Sommer",
"active": true,
"files_to": null
},
{
"name": "makrantz",
"full": "Mara Krantz",
"active": true,
"files_to": null
},
{
"name": "mareuter",
"full": "Marla Reuter",
"active": true,
"files_to": null
},
{
"name": "mawinter",
"full": "Mara Winter",
"active": true,
"files_to": null
},
{
"name": "noreuter",
"full": "Nora Reuter",
"active": true,
"files_to": null
},
{
"name": "pafalk",
"full": "Paul Falk",
"active": true,
"files_to": null
},
{
"name": "pakrantz",
"full": "Paul Krantz",
"active": true,
"files_to": null
},
{
"name": "robrandt",
"full": "Rosa Brandt",
"active": true,
"files_to": null
},
{
"name": "roreuter",
"full": "Rosa Reuter",
"active": true,
"files_to": null
},
{
"name": "rosommer",
"full": "Rosa Sommer",
"active": true,
"files_to": null
},
{
"name": "rovogt",
"full": "Rosa Vogt",
"active": true,
"files_to": null
},
{
"name": "toreuter",
"full": "Tom Reuter",
"active": true,
"files_to": null
},
{
"name": "tovogt",
"full": "Tom Vogt",
"active": true,
"files_to": null
}
],
"groups": [
{
"name": "research",
"owner": "makrantz",
"members": [
"roreuter",
"pafalk",
"filindt",
"makrantz",
"mareuter",
"pakrantz",
"rovogt"
]
},
{
"name": "billing",
"owner": "infalk",
"members": [
"robrandt",
"infalk",
"fihaas",
"lebrandt",
"rosommer"
]
},
{
"name": "webshop",
"owner": "idreuter",
"members": [
"idreuter",
"rovogt",
"infalk",
"lesommer",
"robrandt",
"mawinter",
"roreuter"
]
},
{
"name": "payroll",
"owner": "fikrantz",
"members": [
"rovogt",
"idreuter",
"fikrantz",
"robrandt"
]
},
{
"name": "press",
"owner": "toreuter",
"members": [
"toreuter",
"mareuter",
"lebrandt",
"mawinter",
"infalk",
"filindt",
"pakrantz"
]
},
{
"name": "events",
"owner": "infalk",
"members": [
"fihaas",
"rosommer",
"infalk",
"robrandt",
"fikrantz",
"toreuter",
"mareuter"
]
},
{
"name": "helpdesk",
"owner": "pakrantz",
"members": [
"idreuter",
"tovogt",
"makrantz",
"pafalk",
"pakrantz",
"fihaas",
"rovogt"
]
}
],
"rules": [
"The accounts of people whose last day was today or earlier have to be closed. Leave all others alone.",
"To close an account: transfer the files to the successor, remove the user from all groups, and then disable the account.",
"If the user owns a group, the successor becomes the owner of it first. The owner of a group is always a member, too.",
"If the successor's account has to be closed as well, the successor of the successor takes over, and so on.",
"User names are made from the full name, but look them up: they can be alike."
],
"leavers": [
{
"who": "Reuter, Tom",
"last": "2026-05-12",
"successor": "Krantz, Paul"
},
{
"who": "Reuter, Rosa",
"last": "2026-05-09",
"successor": "Lindt, Finn"
},
{
"who": "Brandt, Rosa",
"last": "2026-05-21",
"successor": "Krantz, Finn"
},
{
"who": "Reuter, Nora",
"last": "2026-05-11",
"successor": "Reuter, Marla"
},
{
"who": "Reuter, Marla",
"last": "2026-05-04",
"successor": "Krantz, Finn"
},
{
"who": "Winter, Mara",
"last": "2026-05-12",
"successor": "Krantz, Finn"
},
{
"who": "Brandt, Lea",
"last": "2026-05-20",
"successor": "Krantz, Mara"
}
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
