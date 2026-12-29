import functools, json, subprocess

WANT = json.loads('{"groups": [["archive", "roreuter", ["idkrantz", "insommer", "lesommer", "roreuter"]], ["billing", "olreuter", ["jolindt", "levogt", "olreuter"]], ["helpdesk", "insommer", ["idkrantz", "insommer", "jobrandt", "levogt", "mavogt"]], ["payroll", "levogt", ["jobrandt", "levogt", "mawinter", "pavogt"]], ["research", "olreuter", ["jobrandt", "jolindt", "mavogt", "mawinter", "olreuter", "roreuter"]], ["webshop", "mavogt", ["idkrantz", "insommer", "jobrandt", "levogt", "mavogt", "olreuter"]]], "users": [["idkrantz", true, null], ["inbrandt", true, null], ["inreuter", false, "olreuter"], ["insommer", true, null], ["jobrandt", true, null], ["jolindt", true, null], ["lesommer", true, null], ["levogt", true, null], ["mareuter", false, "olreuter"], ["mavogt", true, null], ["mawinter", true, null], ["nobrandt", true, null], ["olreuter", true, null], ["pavogt", true, null], ["roreuter", true, null], ["rosommer", false, "idkrantz"]]}')
REST = json.loads('[[{"last": "2026-05-05", "successor": "Lindt, Jonas", "who": "Vogt, Paul"}, {"last": "2026-05-10", "successor": "Reuter, Rosa", "who": "Brandt, Ines"}, {"last": "2026-04-25", "successor": "Reuter, Ole", "who": "Reuter, Ines"}, {"last": "2026-05-02", "successor": "Reuter, Ole", "who": "Reuter, Marla"}, {"last": "2026-04-26", "successor": "Krantz, Ida", "who": "Sommer, Rosa"}, {"last": "2026-05-04", "successor": "Reuter, Rosa", "who": "Brandt, Nora"}], [["idkrantz", "Ida Krantz"], ["inbrandt", "Ines Brandt"], ["inreuter", "Ines Reuter"], ["insommer", "Ina Sommer"], ["jobrandt", "Jon Brandt"], ["jolindt", "Jonas Lindt"], ["lesommer", "Lena Sommer"], ["levogt", "Lea Vogt"], ["mareuter", "Marla Reuter"], ["mavogt", "Marla Vogt"], ["mawinter", "Marla Winter"], ["nobrandt", "Nora Brandt"], ["olreuter", "Ole Reuter"], ["pavogt", "Paul Vogt"], ["roreuter", "Rosa Reuter"], ["rosommer", "Rosa Sommer"]]]')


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

