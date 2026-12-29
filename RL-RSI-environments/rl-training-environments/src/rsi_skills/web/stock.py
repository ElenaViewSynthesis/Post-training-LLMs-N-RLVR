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
