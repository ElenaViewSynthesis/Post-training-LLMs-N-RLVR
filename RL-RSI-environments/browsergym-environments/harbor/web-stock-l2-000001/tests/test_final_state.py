import functools, json, subprocess

WANT = json.loads('[["S-2202", 9], ["S-2800", 35], ["S-2815", 1], ["S-3008", 5], ["S-3316", 36], ["S-3619", 12], ["S-3710", 1], ["S-3710", 51], ["S-5922", 1], ["S-6328", 5], ["S-6507", 37], ["S-6806", 40], ["S-7103", 6], ["S-9009", 35], ["S-9427", 12]]')
REST = json.loads('[{"minimum": 6, "name": "Brass bearing", "no": "S-2329", "pack": 10, "state": "active", "stock": 5, "supplier": "Nordenberg", "target": 40}, {"minimum": 21, "name": "Brass clamp", "no": "S-5917", "pack": 5, "state": "active", "stock": 21, "supplier": "Halvard & Co", "target": 40}, {"minimum": 5, "name": "Brass coupling", "no": "S-5933", "pack": 12, "state": "blocked", "stock": 0, "supplier": "Castell", "target": 17}, {"minimum": 17, "name": "Heavy dowel", "no": "S-3619", "pack": 6, "state": "active", "stock": 16, "supplier": "Nordenberg", "target": 59}, {"minimum": 21, "name": "Heavy latch", "no": "S-4630", "pack": 6, "state": "active", "stock": 21, "supplier": "Nordenberg", "target": 58}, {"minimum": 12, "name": "Heavy spring", "no": "S-2832", "pack": 10, "state": "active", "stock": 12, "supplier": "Nordenberg", "target": 35}, {"minimum": 13, "name": "Large latch", "no": "S-7223", "pack": 5, "state": "blocked", "stock": 13, "supplier": "Nordenberg", "target": 60}, {"minimum": 7, "name": "Long bolt", "no": "S-9126", "pack": 10, "state": "active", "stock": 8, "supplier": "Nordenberg", "target": 31}, {"minimum": 21, "name": "Long bracket", "no": "S-2815", "pack": 1, "state": "active", "stock": 14, "supplier": "Nordenberg", "target": 32}, {"minimum": 25, "name": "Long bushing", "no": "S-9805", "pack": 12, "state": "active", "stock": 39, "supplier": "Norden", "target": 50}, {"minimum": 14, "name": "Long clamp", "no": "S-6531", "pack": 1, "state": "active", "stock": 15, "supplier": "Nordenberg", "target": 42}, {"minimum": 12, "name": "Long dowel", "no": "S-3012", "pack": 1, "state": "active", "stock": 13, "supplier": "Nordenberg", "target": 53}, {"minimum": 18, "name": "Long spring", "no": "S-3710", "pack": 1, "state": "active", "stock": 11, "supplier": "Norden", "target": 63}, {"minimum": 30, "name": "Long valve", "no": "S-3008", "pack": 5, "state": "blocked", "stock": 30, "supplier": "Norden", "target": 44}, {"minimum": 28, "name": "Short gasket", "no": "S-4001", "pack": 12, "state": "active", "stock": 49, "supplier": "Norden", "target": 74}, {"minimum": 25, "name": "Short hinge", "no": "S-6328", "pack": 5, "state": "blocked", "stock": 24, "supplier": "Nordenberg", "target": 58}, {"minimum": 27, "name": "Short latch", "no": "S-2014", "pack": 12, "state": "active", "stock": 27, "supplier": "Castell", "target": 35}, {"minimum": 26, "name": "Short washer", "no": "S-9427", "pack": 12, "state": "active", "stock": 25, "supplier": "Castell", "target": 48}, {"minimum": 26, "name": "Small bushing", "no": "S-6507", "pack": 1, "state": "active", "stock": 26, "supplier": "Norden", "target": 63}, {"minimum": 13, "name": "Small coupling", "no": "S-7103", "pack": 6, "state": "blocked", "stock": 13, "supplier": "Norden", "target": 55}, {"minimum": 8, "name": "Small latch", "no": "S-6318", "pack": 5, "state": "blocked", "stock": 7, "supplier": "Nordenberg", "target": 33}, {"minimum": 27, "name": "Steel bearing", "no": "S-6313", "pack": 10, "state": "blocked", "stock": 28, "supplier": "Nordenberg", "target": 59}, {"minimum": 28, "name": "Steel clamp", "no": "S-3316", "pack": 12, "state": "active", "stock": 29, "supplier": "Nordenberg", "target": 39}, {"minimum": 29, "name": "Steel hinge", "no": "S-6511", "pack": 6, "state": "active", "stock": 29, "supplier": "Nordenberg", "target": 64}, {"minimum": 8, "name": "Steel valve", "no": "S-6806", "pack": 10, "state": "active", "stock": 7, "supplier": "Norden", "target": 42}, {"minimum": 28, "name": "Steel washer", "no": "S-2202", "pack": 1, "state": "active", "stock": 28, "supplier": "Norden", "target": 37}, {"minimum": 29, "name": "Zinc bracket", "no": "S-3124", "pack": 12, "state": "active", "stock": 30, "supplier": "Nordenberg", "target": 66}, {"minimum": 5, "name": "Zinc dowel", "no": "S-5922", "pack": 1, "state": "active", "stock": 25, "supplier": "Castell", "target": 49}, {"minimum": 5, "name": "Zinc flange", "no": "S-8821", "pack": 1, "state": "active", "stock": 6, "supplier": "Castell", "target": 40}, {"minimum": 28, "name": "Zinc gasket", "no": "S-9004", "pack": 5, "state": "active", "stock": 29, "supplier": "Norden", "target": 70}, {"minimum": 19, "name": "Zinc hinge", "no": "S-9009", "pack": 5, "state": "active", "stock": 18, "supplier": "Norden", "target": 50}, {"minimum": 5, "name": "Zinc latch", "no": "S-4820", "pack": 1, "state": "active", "stock": 6, "supplier": "Halvard & Co", "target": 35}, {"minimum": 18, "name": "Zinc spring", "no": "S-9125", "pack": 1, "state": "active", "stock": 48, "supplier": "Castell", "target": 61}, {"minimum": 28, "name": "Zinc washer", "no": "S-2800", "pack": 5, "state": "active", "stock": 28, "supplier": "Norden", "target": 63}]')


@functools.cache
def site():
    """What the site knows after the agent's actions, done again by this container's own browser."""
    p = subprocess.run(["python3", "-B", "/usr/local/lib/rsi_web/engine.py", "replay", "/var/lib/browse/actions.jsonl"], capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, (p.stdout + p.stderr)[-800:]
    return json.loads(p.stdout.splitlines()[-1])


def wanted(db):
    return sorted([o["item"], o["quantity"]] for o in db["orders"])


def rest(db):
    return db["items"]


def test_what_was_asked():
    assert wanted(site()) == WANT


def test_nothing_else_has_changed():
    assert rest(site()) == REST

