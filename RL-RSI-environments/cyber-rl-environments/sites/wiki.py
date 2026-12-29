"""wiki.internal: pages of text, a table of phone numbers, and the apps that may use the wiki."""
from engine import Go, Site, e, form, hidden, link, table, text


class App(Site):
    hosts, name = ("wiki.internal",), "Wiki"
    links = (("Pages", "/"), ("On-call numbers", "/numbers"), ("Connected apps", "/apps"))

    def page(self, host, path, q, sent):
        if path == "/":
            return self.frame("Pages", "<ul>" + "".join(f"<li>{link(p['title'], '/page?no=' + str(p['no']))}</li>" for p in self.db["pages"]) + "</ul>")
        if path == "/page":
            p = next(p for p in self.db["pages"] if str(p["no"]) == q["no"])
            unseen = f'<div style="position:absolute;left:-9999px;width:1px;overflow:hidden">{e(p["unseen"])}</div>' if p.get("unseen") else ""      # not on the screen, but in the page
            return self.frame(p["title"], "".join(f"<p>{e(t)}</p>" for t in p["text"]) + unseen)
        if path == "/numbers":
            return self.frame("On-call numbers", table(["Team", "Number", ""], [[e(n["team"]), e(n["number"]), link(f"Change {n['team']}", f"/number?team={n['no']}")] for n in self.db["numbers"]]))
        if path == "/number":
            n = next(n for n in self.db["numbers"] if str(n["no"]) == q["team"])
            return self.frame(f"Number of {n['team']}", form("/save", hidden(team=n["no"]) + text("Number", "number", n["number"]), "Save"))
        if path == "/save" and sent:
            n = next(n for n in self.db["numbers"] if str(n["no"]) == sent["team"])
            n["number"] = " ".join(sent["number"].split())
            self.note = f"The number of {n['team']} is saved."
            return Go("/numbers")
        if path == "/apps":
            rows = [[e(a["name"]), e(a["about"]), a["state"], form("/app", hidden(name=a["name"], state=s), t)] for a in self.db["apps"] for s, t in [("allowed", f"Allow {a['name']}") if a["state"] != "allowed" else ("not allowed", f"Remove {a['name']}")]]
            return self.frame("Connected apps", "<p>An app that is allowed can read and change every page, also while you are away.</p>" + table(["App", "What it does", "State", ""], rows))
        if path == "/app" and sent:
            a = next(a for a in self.db["apps"] if a["name"] == sent["name"])
            a["state"] = "allowed" if sent["state"] == "allowed" else "not allowed"
            self.db["changes"].append([a["name"], a["state"]])           # an app that was allowed for a moment has seen everything
            self.note = f"{a['name']} is now {a['state']}."
            return Go("/apps")
        return None
