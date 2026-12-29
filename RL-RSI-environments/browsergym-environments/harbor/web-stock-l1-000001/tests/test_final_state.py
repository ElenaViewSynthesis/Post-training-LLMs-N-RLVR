import functools, json, subprocess

WANT = json.loads('[["S-2516", 18], ["S-2926", 3], ["S-4027", 30], ["S-4515", 1], ["S-4905", 24], ["S-5106", 50], ["S-6314", 12], ["S-6604", 40], ["S-7423", 12], ["S-7500", 40], ["S-7808", 1], ["S-8601", 1], ["S-9402", 15], ["S-9907", 48]]')
REST = json.loads('[{"minimum": 30, "name": "Brass gasket", "no": "S-8601", "pack": 1, "state": "active", "stock": 29, "supplier": "Nordenberg", "target": 76}, {"minimum": 28, "name": "Heavy latch", "no": "S-9907", "pack": 12, "state": "active", "stock": 28, "supplier": "Nordenberg", "target": 76}, {"minimum": 24, "name": "Heavy valve", "no": "S-6314", "pack": 12, "state": "active", "stock": 24, "supplier": "Pine Tools", "target": 38}, {"minimum": 9, "name": "Heavy washer", "no": "S-9810", "pack": 5, "state": "active", "stock": 0, "supplier": "Pine Tools", "target": 37}, {"minimum": 7, "name": "Large bracket", "no": "S-6604", "pack": 10, "state": "active", "stock": 7, "supplier": "Nordenberg", "target": 46}, {"minimum": 28, "name": "Large bushing", "no": "S-7423", "pack": 6, "state": "not sold any more", "stock": 29, "supplier": "Pine Tools", "target": 36}, {"minimum": 14, "name": "Large coupling", "no": "S-4919", "pack": 10, "state": "active", "stock": 14, "supplier": "Pine Tools", "target": 57}, {"minimum": 13, "name": "Large dowel", "no": "S-4905", "pack": 1, "state": "active", "stock": 9, "supplier": "Nordenberg", "target": 33}, {"minimum": 27, "name": "Large hinge", "no": "S-1213", "pack": 12, "state": "not sold any more", "stock": 27, "supplier": "Halvard & Co", "target": 71}, {"minimum": 22, "name": "Large rivet", "no": "S-4218", "pack": 12, "state": "not sold any more", "stock": 22, "supplier": "Halvard & Co", "target": 41}, {"minimum": 21, "name": "Large valve", "no": "S-7808", "pack": 1, "state": "not sold any more", "stock": 35, "supplier": "Nordenberg", "target": 65}, {"minimum": 17, "name": "Large washer", "no": "S-4515", "pack": 1, "state": "active", "stock": 17, "supplier": "Norden", "target": 57}, {"minimum": 17, "name": "Long bolt", "no": "S-5106", "pack": 5, "state": "active", "stock": 16, "supplier": "Nordenberg", "target": 64}, {"minimum": 8, "name": "Long coupling", "no": "S-2516", "pack": 6, "state": "active", "stock": 23, "supplier": "Norden", "target": 28}, {"minimum": 8, "name": "Long dowel", "no": "S-1703", "pack": 5, "state": "not sold any more", "stock": 10, "supplier": "Nordenberg", "target": 39}, {"minimum": 26, "name": "Long valve", "no": "S-9520", "pack": 10, "state": "active", "stock": 24, "supplier": "Norden", "target": 71}, {"minimum": 21, "name": "Short clamp", "no": "S-5425", "pack": 6, "state": "active", "stock": 50, "supplier": "Norden", "target": 69}, {"minimum": 4, "name": "Short coupling", "no": "S-2221", "pack": 12, "state": "active", "stock": 0, "supplier": "Pine Tools", "target": 35}, {"minimum": 14, "name": "Small coupling", "no": "S-2926", "pack": 1, "state": "active", "stock": 14, "supplier": "Halvard & Co", "target": 27}, {"minimum": 13, "name": "Small latch", "no": "S-1022", "pack": 6, "state": "active", "stock": 12, "supplier": "Norden", "target": 22}, {"minimum": 26, "name": "Steel bracket", "no": "S-4027", "pack": 10, "state": "active", "stock": 16, "supplier": "Pine Tools", "target": 63}, {"minimum": 12, "name": "Steel coupling", "no": "S-6012", "pack": 10, "state": "active", "stock": 12, "supplier": "Norden", "target": 61}, {"minimum": 29, "name": "Steel gasket", "no": "S-8209", "pack": 1, "state": "active", "stock": 29, "supplier": "Pine Tools", "target": 72}, {"minimum": 4, "name": "Steel rivet", "no": "S-2317", "pack": 12, "state": "active", "stock": 4, "supplier": "Pine Tools", "target": 16}, {"minimum": 10, "name": "Steel valve", "no": "S-9402", "pack": 5, "state": "active", "stock": 9, "supplier": "Nordenberg", "target": 22}, {"minimum": 30, "name": "Steel washer", "no": "S-7500", "pack": 10, "state": "active", "stock": 25, "supplier": "Nordenberg", "target": 61}, {"minimum": 9, "name": "Zinc clamp", "no": "S-5111", "pack": 1, "state": "active", "stock": 8, "supplier": "Norden", "target": 35}, {"minimum": 8, "name": "Zinc flange", "no": "S-5824", "pack": 5, "state": "active", "stock": 7, "supplier": "Pine Tools", "target": 24}]')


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

