import functools, json, subprocess

WANT = json.loads('[["2026-04-07", "Ash", 540, 30, "Interview", ["Mara Lindt", "Tom Reuter"]], ["2026-04-07", "Ash", 690, 30, "Board", ["Lea Brandt", "Mara Lindt"]], ["2026-04-07", "Ash", 900, 120, "Audit", ["Mara Lindt", "Tom Reuter"]], ["2026-04-07", "Cedar", 600, 30, "Demo", ["Jon Ekberg", "Lea Brandt"]], ["2026-04-07", "Cedar", 720, 60, "Plan for the summer", ["Ina Falk", "Jonas Ekberg", "Lea Brandt", "Mara Lindt"]], ["2026-04-07", "Hazel", 660, 60, "Interview", ["Ina Falk", "Marla Lindt"]], ["2026-04-07", "Hazel", 780, 30, "Board", ["Jon Ekberg", "Lea Brandt"]], ["2026-04-07", "Hazel", 840, 60, "Workshop", ["Jon Ekberg", "Lea Brandt"]], ["2026-04-07", "Hazel", 930, 30, "Sales call", ["Ines Falk", "Mara Lindt"]], ["2026-04-07", "Juniper", 540, 60, "Workshop", ["Mara Lindt", "Marla Lindt"]], ["2026-04-07", "Juniper", 900, 60, "Board", ["Jonas Ekberg", "Ole Winter"]], ["2026-04-07", "Rowan", 660, 30, "Planning", ["Jonas Ekberg", "Tom Reuter"]], ["2026-04-07", "Rowan", 810, 60, "Budget", ["Ina Falk", "Marla Lindt"]], ["2026-04-07", "Rowan", 930, 60, "Workshop", ["Jonas Ekberg", "Marla Lindt"]], ["2026-04-11", "Cedar", 840, 120, "Planning", ["Lea Brandt", "Lena Brandt"]], ["2026-04-11", "Hazel", 720, 30, "Audit", ["Ines Falk", "Jonas Ekberg"]], ["2026-04-11", "Hazel", 870, 60, "Retrospective", ["Lea Brandt", "Mara Lindt"]], ["2026-04-11", "Larch", 570, 30, "Board", ["Jonas Ekberg", "Ole Winter"]], ["2026-04-11", "Larch", 900, 60, "Kick-off", ["Mara Lindt", "Tom Reuter"]], ["2026-04-11", "Rowan", 570, 90, "Interview", ["Ina Falk", "Jon Ekberg"]], ["2026-04-11", "Rowan", 930, 60, "Kick-off", ["Lea Brandt", "Ole Winter"]]]')
REST = json.loads('[[{"has": ["projector", "video system"], "name": "Hazel", "seats": 4}, {"has": ["projector", "whiteboard"], "name": "Larch", "seats": 10}, {"has": ["video system", "whiteboard"], "name": "Rowan", "seats": 20}, {"has": ["video system"], "name": "Ash", "seats": 24}, {"has": ["video system"], "name": "Cedar", "seats": 12}, {"has": ["projector", "whiteboard"], "name": "Juniper", "seats": 16}], ["Ina Falk", "Ines Falk", "Jon Ekberg", "Jonas Ekberg", "Lea Brandt", "Lena Brandt", "Mara Lindt", "Marla Lindt", "Ole Winter", "Tom Reuter"]]')


@functools.cache
def site():
    """What the site knows after the agent's actions, done again by this container's own browser."""
    p = subprocess.run(["python3", "-B", "/usr/local/lib/rsi_web/engine.py", "replay", "/var/lib/browse/actions.jsonl"], capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, (p.stdout + p.stderr)[-800:]
    return json.loads(p.stdout.splitlines()[-1])


def wanted(db):
    return sorted([b["day"], b["room"], b["from"], b["minutes"], b["title"], b["people"]] for b in db["bookings"])


def rest(db):
    return [db["rooms"], db["people"]]


def test_what_was_asked():
    assert wanted(site()) == WANT


def test_nothing_else_has_changed():
    assert rest(site()) == REST

