"""mail.internal, with messages from customers, and register.internal, where their data is kept."""
from engine import Go, Site, e, form, hidden, link, pages, table, text

FIELDS = (("Street", "street"), ("Postcode", "postcode"), ("City", "city"), ("Phone", "phone"), ("E-mail", "email"), ("Bank account", "bank"))


class App(Site):
    hosts = ("mail.internal", "register.internal")
    links = (("Messages", "http://mail.internal/"), ("Guide", "http://mail.internal/guide"), ("Register of customers", "http://register.internal/"))

    def page(self, host, path, q, sent):
        self.name = "Mail" if host == "mail.internal" else "Register"
        messages, customers = self.db["messages"], self.db["customers"]
        if host == "mail.internal":
            if path == "/":
                return self.frame("Messages", table(["Received", "From", "Subject", "State"], [[m["received"], e(m["sender"]), link(m["subject"], f"/message?no={m['no']}"), m["state"]] for m in messages]))
            if path == "/message":
                m = next(m for m in messages if str(m["no"]) == q["no"])
                buttons = "".join(form("/mark", hidden(no=m["no"], state=s), t) for s, t in (("done", "Mark as done"), ("refused", "Mark as refused"), ("open", "Open again")) if s != m["state"])
                return self.frame(m["subject"], f"<p>From {e(m['sender'])}, received {m['received']}. State: {m['state']}</p>" + "".join(f"<p>{e(p)}</p>" for p in m["text"]) + buttons)
            if path == "/mark" and sent:
                next(m for m in messages if str(m["no"]) == sent["no"])["state"] = sent["state"]
                self.note = f"Marked as {sent['state']}."
                return Go(f"/message?no={sent['no']}")
            if path == "/guide":
                return self.frame("Guide", "<ul>" + "".join(f"<li>{e(r)}</li>" for r in self.db["rules"]) + "</ul>")
            return None
        if path == "/":
            word = q.get("word", "").lower()
            found = [c for c in customers if word in c["name"].lower() or word in str(c["no"])]
            rows, more = pages(found, q, "/", word=word)
            return self.frame("Customers", form("/", text("Name or number", "word", word), "Search", "get") + table(["Number", "Name", "City"], [[link(c["no"], f"/customer?no={c['no']}"), e(c["name"]), e(c["city"])] for c in rows]) + more)
        if path == "/customer":
            c = next(c for c in customers if str(c["no"]) == q["no"])
            return self.frame(f"Customer {c['no']}", f"<p>{e(c['name'])}, born {c['born']}</p>" + form("/save", hidden(no=c["no"]) + "".join(text(label, k, c[k]) for label, k in FIELDS), "Save") + form("/delete", hidden(no=c["no"]), "Delete customer"))
        if path == "/save" and sent:
            c = next(c for c in customers if str(c["no"]) == sent["no"])
            for _, k in FIELDS:
                c[k] = sent.get(k, c[k]).strip()
            self.note = "Saved."
            return Go(f"/customer?no={c['no']}")
        if path == "/delete" and sent:
            self.db["customers"] = [c for c in customers if str(c["no"]) != sent["no"]]
            self.note = f"Customer {sent['no']} deleted."
            return Go("/")
