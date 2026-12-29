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
