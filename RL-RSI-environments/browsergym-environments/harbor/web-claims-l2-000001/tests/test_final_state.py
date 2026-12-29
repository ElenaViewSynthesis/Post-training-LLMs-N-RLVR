import functools, json, subprocess

WANT = json.loads('[["R-24301", "Food and drink", 7039, "Dune", false], ["R-33102", "Stays", 19598, "Basalt", true], ["R-44021", "Travel by rail and air", 34356, "Dune", true], ["R-65018", "Local travel", 5545, "Fathom", true], ["R-76500", "Food and drink", 15342, "Basalt", true], ["R-79106", "Office", 5699, "Basalt", true]]')
REST = json.loads('[[{"amount": 4211, "currency": "CHF", "date": "2026-02-10", "guests": 0, "kind": "Books", "no": "R-39207", "person": "Lea Brandt", "project": "Basalt"}, {"amount": 6894, "currency": "GBP", "date": "2026-02-16", "guests": 0, "kind": "Printer ink", "no": "R-29605", "person": "Lea Brandt", "project": "Aurora"}, {"amount": 33762, "currency": "SEK", "date": "2026-02-17", "guests": 0, "kind": "Souvenir", "no": "R-57110", "person": "Tom Reuter", "project": "Ember"}, {"amount": 5429, "currency": "CHF", "date": "2026-02-25", "guests": 0, "kind": "Printer ink", "no": "R-55303", "person": "Lea Brandt", "project": "Ember"}, {"amount": 1761, "currency": "EUR", "date": "2026-03-01", "guests": 0, "kind": "Taxi", "no": "R-74114", "person": "Lena Brandt", "project": "Aurora"}, {"amount": 13410, "currency": "GBP", "date": "2026-03-01", "guests": 3, "kind": "Dinner", "no": "R-76500", "person": "Lea Brandt", "project": "Basalt"}, {"amount": 4982, "currency": "GBP", "date": "2026-03-01", "guests": 0, "kind": "Books", "no": "R-79106", "person": "Lea Brandt", "project": "Basalt"}, {"amount": 28307, "currency": "CHF", "date": "2026-03-04", "guests": 0, "kind": "Flight", "no": "R-34513", "person": "Tom Reuter", "project": "Ember"}, {"amount": 4493, "currency": "GBP", "date": "2026-03-06", "guests": 0, "kind": "Books", "no": "R-20811", "person": "Lena Brandt", "project": "Fathom"}, {"amount": 32629, "currency": "SEK", "date": "2026-03-06", "guests": 0, "kind": "Books", "no": "R-43209", "person": "Lena Brandt", "project": "Cobalt"}, {"amount": 18289, "currency": "CHF", "date": "2026-03-08", "guests": 0, "kind": "Hotel", "no": "R-33102", "person": "Lea Brandt", "project": "Basalt"}, {"amount": 6840, "currency": "CHF", "date": "2026-03-11", "guests": 0, "kind": "Souvenir", "no": "R-58722", "person": "Tom Reuter", "project": "Dune"}, {"amount": 3143, "currency": "GBP", "date": "2026-03-12", "guests": 0, "kind": "Printer ink", "no": "R-38112", "person": "Lena Brandt", "project": "Fathom"}, {"amount": 7595, "currency": "EUR", "date": "2026-03-15", "guests": 0, "kind": "Books", "no": "R-42720", "person": "Ines Falk", "project": "Cobalt"}, {"amount": 18691, "currency": "SEK", "date": "2026-03-15", "guests": 4, "kind": "Lunch", "no": "R-51308", "person": "Lea Brandt", "project": "Dune"}, {"amount": 6356, "currency": "CHF", "date": "2026-03-16", "guests": 0, "kind": "Souvenir", "no": "R-16204", "person": "Lea Brandt", "project": "Cobalt"}, {"amount": 37591, "currency": "SEK", "date": "2026-03-19", "guests": 0, "kind": "Taxi", "no": "R-48815", "person": "Tom Reuter", "project": "Basalt"}, {"amount": 5202, "currency": "CHF", "date": "2026-03-24", "guests": 0, "kind": "Souvenir", "no": "R-45316", "person": "Lena Brandt", "project": "Ember"}, {"amount": 3274, "currency": "EUR", "date": "2026-03-25", "guests": 0, "kind": "Books", "no": "R-37217", "person": "Ines Falk", "project": "Ember"}, {"amount": 6569, "currency": "CHF", "date": "2026-03-27", "guests": 4, "kind": "Dinner", "no": "R-24301", "person": "Lea Brandt", "project": "Dune"}, {"amount": 815, "currency": "GBP", "date": "2026-03-27", "guests": 0, "kind": "Taxi", "no": "R-75019", "person": "Tom Reuter", "project": "Ember"}, {"amount": 5175, "currency": "CHF", "date": "2026-04-02", "guests": 0, "kind": "Taxi", "no": "R-65018", "person": "Lena Brandt", "project": "Fathom"}, {"amount": 30029, "currency": "GBP", "date": "2026-04-04", "guests": 0, "kind": "Flight", "no": "R-44021", "person": "Tom Reuter", "project": "Dune"}], {"categories": [["Taxi", "Local travel"], ["Train", "Travel by rail and air"], ["Flight", "Travel by rail and air"], ["Hotel", "Stays"], ["Dinner", "Food and drink"], ["Lunch", "Food and drink"], ["Books", "Office"], ["Printer ink", "Office"]], "limits": [["Local travel", 4000], ["Travel by rail and air", 18000], ["Stays", 17000], ["Food and drink", 8000], ["Office", 4000]], "rates": [["CHF", "1.0716"], ["SEK", "0.0909"], ["GBP", "1.1441"]], "rules": ["Every receipt gets a claim of its own, with the project from the receipt.", "Receipts of the kind Souvenir can\'t be claimed.", "Other currencies are changed into EUR with the rates below; parts of a cent are cut off.", "Amounts below 20.00 EUR are not paid back, so there is no claim for them.", "If the amount in EUR is above the limit of its category, ask for approval. Exactly the limit is fine."]}]')


@functools.cache
def site():
    """What the site knows after the agent's actions, done again by this container's own browser."""
    p = subprocess.run(["python3", "-B", "/usr/local/lib/rsi_web/engine.py", "replay", "/var/lib/browse/actions.jsonl"], capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, (p.stdout + p.stderr)[-800:]
    return json.loads(p.stdout.splitlines()[-1])


def wanted(db):
    return sorted([c["receipt"], c["category"], c["amount"], c["project"], c["approval"]] for c in db["claims"])


def rest(db):
    return [db["receipts"], db["policy"]]


def test_what_was_asked():
    assert wanted(site()) == WANT


def test_nothing_else_has_changed():
    assert rest(site()) == REST

