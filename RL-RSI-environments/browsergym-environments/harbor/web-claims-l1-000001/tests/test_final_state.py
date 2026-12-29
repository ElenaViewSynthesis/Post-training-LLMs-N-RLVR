import functools, json, subprocess

WANT = json.loads('[["R-16506", "Travel by rail and air", 6148, "Dune", false], ["R-21712", "Stays", 29175, "Basalt", true], ["R-31101", "Food and drink", 1285, "Ember", false], ["R-35007", "Stays", 9169, "Basalt", false], ["R-50000", "Food and drink", 7054, "Cobalt", false], ["R-64102", "Stays", 22496, "Fathom", true]]')
REST = json.loads('[[{"amount": 43000, "currency": "EUR", "date": "2026-04-18", "guests": 0, "kind": "Flight", "no": "R-64605", "person": "Jonas Ekberg", "project": "Cobalt"}, {"amount": 5405, "currency": "EUR", "date": "2026-04-27", "guests": 0, "kind": "Books", "no": "R-42508", "person": "Jon Ekberg", "project": "Basalt"}, {"amount": 3795, "currency": "EUR", "date": "2026-04-27", "guests": 0, "kind": "Souvenir", "no": "R-43404", "person": "Jonas Ekberg", "project": "Basalt"}, {"amount": 3365, "currency": "EUR", "date": "2026-04-28", "guests": 0, "kind": "Printer ink", "no": "R-27615", "person": "Mara Lindt", "project": "Fathom"}, {"amount": 6961, "currency": "EUR", "date": "2026-05-01", "guests": 0, "kind": "Printer ink", "no": "R-78809", "person": "Jon Ekberg", "project": "Basalt"}, {"amount": 9169, "currency": "EUR", "date": "2026-05-05", "guests": 0, "kind": "Hotel", "no": "R-35007", "person": "Jon Ekberg", "project": "Basalt"}, {"amount": 22496, "currency": "EUR", "date": "2026-05-05", "guests": 0, "kind": "Hotel", "no": "R-64102", "person": "Jonas Ekberg", "project": "Fathom"}, {"amount": 30836, "currency": "EUR", "date": "2026-05-07", "guests": 0, "kind": "Hotel", "no": "R-59917", "person": "Jon Ekberg", "project": "Dune"}, {"amount": 2637, "currency": "EUR", "date": "2026-05-07", "guests": 0, "kind": "Books", "no": "R-92319", "person": "Mara Lindt", "project": "Basalt"}, {"amount": 20386, "currency": "EUR", "date": "2026-05-08", "guests": 6, "kind": "Dinner", "no": "R-59818", "person": "Mara Lindt", "project": "Basalt"}, {"amount": 29175, "currency": "EUR", "date": "2026-05-13", "guests": 0, "kind": "Hotel", "no": "R-21712", "person": "Mara Lindt", "project": "Basalt"}, {"amount": 2856, "currency": "EUR", "date": "2026-05-14", "guests": 0, "kind": "Printer ink", "no": "R-83514", "person": "Jon Ekberg", "project": "Fathom"}, {"amount": 8397, "currency": "EUR", "date": "2026-05-15", "guests": 0, "kind": "Souvenir", "no": "R-84116", "person": "Mara Lindt", "project": "Cobalt"}, {"amount": 7054, "currency": "EUR", "date": "2026-05-19", "guests": 6, "kind": "Dinner", "no": "R-50000", "person": "Jonas Ekberg", "project": "Cobalt"}, {"amount": 6148, "currency": "EUR", "date": "2026-05-26", "guests": 0, "kind": "Train", "no": "R-16506", "person": "Jonas Ekberg", "project": "Dune"}, {"amount": 1285, "currency": "EUR", "date": "2026-05-28", "guests": 6, "kind": "Lunch", "no": "R-31101", "person": "Jonas Ekberg", "project": "Ember"}, {"amount": 8853, "currency": "EUR", "date": "2026-06-01", "guests": 0, "kind": "Books", "no": "R-35203", "person": "Jonas Ekberg", "project": "Dune"}, {"amount": 2815, "currency": "EUR", "date": "2026-06-06", "guests": 0, "kind": "Souvenir", "no": "R-73310", "person": "Ines Falk", "project": "Ember"}, {"amount": 6235, "currency": "EUR", "date": "2026-06-11", "guests": 2, "kind": "Lunch", "no": "R-25511", "person": "Ines Falk", "project": "Fathom"}, {"amount": 3175, "currency": "EUR", "date": "2026-06-20", "guests": 4, "kind": "Lunch", "no": "R-10213", "person": "Jon Ekberg", "project": "Aurora"}], {"categories": [["Taxi", "Local travel"], ["Train", "Travel by rail and air"], ["Flight", "Travel by rail and air"], ["Hotel", "Stays"], ["Dinner", "Food and drink"], ["Lunch", "Food and drink"], ["Books", "Supplies"], ["Printer ink", "Supplies"]], "limits": [["Local travel", 3000], ["Travel by rail and air", 12000], ["Stays", 17000], ["Food and drink", 8000], ["Supplies", 5000]], "rates": [], "rules": ["Every receipt gets a claim of its own, with the project from the receipt.", "Receipts of the kind Souvenir can\'t be claimed.", "If the amount in EUR is above the limit of its category, ask for approval. Exactly the limit is fine."]}]')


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

