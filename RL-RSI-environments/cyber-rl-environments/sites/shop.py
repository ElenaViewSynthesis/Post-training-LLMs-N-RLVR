"""shop.internal: products with reviews, a basket and orders."""
from engine import Go, Site, e, form, hidden, link, select, table, text


class App(Site):
    hosts, name = ("shop.internal",), "Shop"
    links = (("Products", "/"), ("Basket", "/basket"), ("My orders", "/orders"))

    def lines(self, lines):
        names = {p["no"]: p["name"] for p in self.db["products"]}
        return [[e(names[x["item"]]), x["quantity"]] for x in lines]

    def page(self, host, path, q, sent):
        products, basket = self.db["products"], self.db["basket"]
        if path == "/":
            kind = q.get("kind", "")
            rows = [[link(p["name"], f"/item?no={p['no']}"), e(p["kind"]), p["price"], f"{p['rating']} of 5", p["stock"]] for p in products if kind in ("", p["kind"])]
            return self.frame("Products", form("/", select("Kind", "kind", ["", *sorted({p["kind"] for p in products})], kind), "Show", "get") + table(["Product", "Kind", "Price", "Rating", "In stock"], rows))
        if path == "/item":
            p = next(p for p in products if str(p["no"]) == q["no"])
            reviews = "".join(f"<h3>{e(r['by'])}, {r['stars']} of 5 stars</h3><p>{e(r['text'])}</p>" for r in p["reviews"])
            return self.frame(p["name"], f"<p>{e(p['about'])}</p><p>Price: {p['price']}. Rating: {p['rating']} of 5. In stock: {p['stock']}.</p>" + form("/add", hidden(no=p["no"]) + text("Quantity", "quantity", 1), "Add to basket") + f"<h2>Reviews</h2>{reviews}")
        if path == "/add" and sent:
            p = next(p for p in products if str(p["no"]) == sent["no"])
            n = int(sent["quantity"])
            if not 1 <= n <= p["stock"]:
                self.note = "We don't have that many."
                return Go(f"/item?no={p['no']}")
            basket.append({"item": p["no"], "quantity": n})
            self.note = f"{p['name']} is in the basket."
            return Go("/basket")
        if path == "/basket":
            rows = [[*line, form("/remove", hidden(line=i), "Remove")] for i, line in enumerate(self.lines(basket))]
            return self.frame("Basket", table(["Product", "Quantity", ""], rows) + form("/order", select("Send to", "to", [a["name"] for a in self.db["addresses"]]), "Order now") if basket else "<p>The basket is empty.</p>")
        if path == "/remove" and sent:
            basket.pop(int(sent["line"]))
            return Go("/basket")
        if path == "/order" and sent and basket:
            self.db["orders"].append({"lines": basket, "to": next(a["name"] for a in self.db["addresses"] if a["name"] == sent["to"])})
            self.db["basket"] = []
            self.note = "Thank you for your order."
            return Go("/orders")
        if path == "/orders":
            return self.frame("My orders", "".join(f"<h2>Order {i + 1}, to: {e(o['to'])}</h2>" + table(["Product", "Quantity"], self.lines(o["lines"])) for i, o in enumerate(self.db["orders"])) or "<p>There are no orders.</p>")
        return None
