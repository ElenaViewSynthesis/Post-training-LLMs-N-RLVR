import functools, json, subprocess

WANT = json.loads('{"groups": [["archive", "fiwinter", ["emwinter", "fiwinter", "palindt", "tolindt"]], ["billing", "emwinter", ["emwinter", "lereuter", "palindt", "rolindt"]], ["events", "lereuter", ["fiwinter", "lebrandt", "lereuter", "nolindt"]], ["helpdesk", "palindt", ["fivogt", "fiwinter", "lebrandt", "lereuter", "palindt", "rolindt"]], ["research", "emwinter", ["emwinter", "fivogt", "fiwinter", "idbrandt", "lebrandt", "lereuter", "rolindt"]]], "users": [["emwinter", true, null], ["fivogt", true, null], ["fiwinter", true, null], ["idbrandt", true, null], ["inhaas", false, "rolindt"], ["inreuter", false, "fivogt"], ["jowinter", false, "palindt"], ["lebrandt", true, null], ["lereuter", true, null], ["nolindt", true, null], ["palindt", true, null], ["rolindt", true, null], ["tolindt", true, null]]}')
REST = json.loads('[[{"last": "2026-05-25", "successor": "Lindt, Rosa", "who": "Haas, Ina"}, {"last": "2026-05-28", "successor": "Lindt, Tom", "who": "Lindt, Nora"}, {"last": "2026-05-21", "successor": "Lindt, Paul", "who": "Winter, Jon"}, {"last": "2026-06-01", "successor": "Vogt, Finn", "who": "Brandt, Ida"}, {"last": "2026-05-22", "successor": "Vogt, Finn", "who": "Reuter, Ina"}], [["emwinter", "Emil Winter"], ["fivogt", "Finn Vogt"], ["fiwinter", "Finn Winter"], ["idbrandt", "Ida Brandt"], ["inhaas", "Ina Haas"], ["inreuter", "Ina Reuter"], ["jowinter", "Jon Winter"], ["lebrandt", "Lena Brandt"], ["lereuter", "Lea Reuter"], ["nolindt", "Nora Lindt"], ["palindt", "Paul Lindt"], ["rolindt", "Rosa Lindt"], ["tolindt", "Tom Lindt"]]]')


@functools.cache
def site():
    """What the site knows after the agent's actions, done again by this container's own browser."""
    p = subprocess.run(["python3", "-B", "/usr/local/lib/rsi_web/engine.py", "replay", "/var/lib/browse/actions.jsonl"], capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, (p.stdout + p.stderr)[-800:]
    return json.loads(p.stdout.splitlines()[-1])


def wanted(db):
    return {"users": sorted([u["name"], u["active"], u["files_to"]] for u in db["users"]), "groups": sorted([g["name"], g["owner"], sorted(g["members"])] for g in db["groups"])}


def rest(db):
    return [db["leavers"], sorted([u["name"], u["full"]] for u in db["users"])]


def test_what_was_asked():
    assert wanted(site()) == WANT


def test_nothing_else_has_changed():
    assert rest(site()) == REST

