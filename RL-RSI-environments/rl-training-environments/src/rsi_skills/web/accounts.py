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
