import functools, json, subprocess

WANT = json.loads('{"groups": [["billing", "infalk", ["fihaas", "infalk", "lebrandt", "robrandt", "rosommer"]], ["events", "infalk", ["fihaas", "fikrantz", "infalk", "robrandt", "rosommer"]], ["helpdesk", "pakrantz", ["fihaas", "idreuter", "makrantz", "pafalk", "pakrantz", "rovogt", "tovogt"]], ["payroll", "fikrantz", ["fikrantz", "idreuter", "robrandt", "rovogt"]], ["press", "pakrantz", ["filindt", "infalk", "lebrandt", "pakrantz"]], ["research", "makrantz", ["filindt", "makrantz", "pafalk", "pakrantz", "rovogt"]], ["webshop", "idreuter", ["idreuter", "infalk", "lesommer", "robrandt", "rovogt"]]], "users": [["fihaas", true, null], ["fikrantz", true, null], ["filindt", true, null], ["idreuter", true, null], ["infalk", true, null], ["lebrandt", true, null], ["lesommer", true, null], ["makrantz", true, null], ["mareuter", false, "fikrantz"], ["mawinter", false, "fikrantz"], ["noreuter", false, "fikrantz"], ["pafalk", true, null], ["pakrantz", true, null], ["robrandt", true, null], ["roreuter", false, "filindt"], ["rosommer", true, null], ["rovogt", true, null], ["toreuter", false, "pakrantz"], ["tovogt", true, null]]}')
REST = json.loads('[[{"last": "2026-05-12", "successor": "Krantz, Paul", "who": "Reuter, Tom"}, {"last": "2026-05-09", "successor": "Lindt, Finn", "who": "Reuter, Rosa"}, {"last": "2026-05-21", "successor": "Krantz, Finn", "who": "Brandt, Rosa"}, {"last": "2026-05-11", "successor": "Reuter, Marla", "who": "Reuter, Nora"}, {"last": "2026-05-04", "successor": "Krantz, Finn", "who": "Reuter, Marla"}, {"last": "2026-05-12", "successor": "Krantz, Finn", "who": "Winter, Mara"}, {"last": "2026-05-20", "successor": "Krantz, Mara", "who": "Brandt, Lea"}], [["fihaas", "Finn Haas"], ["fikrantz", "Finn Krantz"], ["filindt", "Finn Lindt"], ["idreuter", "Ida Reuter"], ["infalk", "Ina Falk"], ["lebrandt", "Lea Brandt"], ["lesommer", "Lena Sommer"], ["makrantz", "Mara Krantz"], ["mareuter", "Marla Reuter"], ["mawinter", "Mara Winter"], ["noreuter", "Nora Reuter"], ["pafalk", "Paul Falk"], ["pakrantz", "Paul Krantz"], ["robrandt", "Rosa Brandt"], ["roreuter", "Rosa Reuter"], ["rosommer", "Rosa Sommer"], ["rovogt", "Rosa Vogt"], ["toreuter", "Tom Reuter"], ["tovogt", "Tom Vogt"]]]')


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

