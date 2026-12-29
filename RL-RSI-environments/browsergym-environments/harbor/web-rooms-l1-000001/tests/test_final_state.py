import functools, json, subprocess

WANT = json.loads('[["2026-04-14", "Cedar", 690, 60, "Sales call", ["Ines Falk", "Mara Lindt"]], ["2026-04-14", "Hazel", 630, 30, "Design review", ["Marla Lindt", "Tom Reuter"]], ["2026-04-14", "Juniper", 960, 30, "Kick-off", ["Jon Ekberg", "Ole Winter"]], ["2026-04-14", "Rowan", 870, 120, "Demo", ["Ina Falk", "Jonas Ekberg"]], ["2026-04-16", "Ash", 540, 90, "Meeting with the suppliers", ["Jonas Ekberg", "Lena Brandt"]], ["2026-04-16", "Ash", 660, 60, "Kick-off", ["Lena Brandt", "Ole Winter"]], ["2026-04-16", "Ash", 750, 60, "Audit", ["Jonas Ekberg", "Lea Brandt"]], ["2026-04-16", "Cedar", 570, 90, "Budget", ["Ina Falk", "Ole Winter"]], ["2026-04-16", "Cedar", 750, 60, "Interview", ["Ines Falk", "Mara Lindt"]], ["2026-04-16", "Hazel", 750, 90, "Sales call", ["Ina Falk", "Tom Reuter"]], ["2026-04-16", "Juniper", 660, 90, "Board", ["Ina Falk", "Ines Falk"]], ["2026-04-16", "Juniper", 750, 90, "Sales call", ["Jonas Ekberg", "Lena Brandt"]], ["2026-04-16", "Juniper", 840, 60, "Retrospective", ["Ina Falk", "Mara Lindt"]], ["2026-04-16", "Juniper", 960, 60, "Planning", ["Jonas Ekberg", "Ole Winter"]], ["2026-04-16", "Maple", 660, 120, "Interview", ["Ines Falk", "Lea Brandt"]], ["2026-04-16", "Maple", 840, 60, "Kick-off", ["Jon Ekberg", "Lena Brandt"]], ["2026-04-16", "Maple", 960, 30, "Kick-off", ["Ines Falk", "Jonas Ekberg"]], ["2026-04-16", "Rowan", 840, 60, "Interview", ["Mara Lindt", "Ole Winter"]], ["2026-04-19", "Ash", 600, 60, "Workshop", ["Lena Brandt", "Mara Lindt"]], ["2026-04-19", "Ash", 930, 60, "Retrospective", ["Ina Falk", "Ines Falk"]], ["2026-04-19", "Juniper", 840, 60, "Training", ["Ina Falk", "Marla Lindt"]], ["2026-04-19", "Rowan", 900, 60, "Planning", ["Ina Falk", "Ole Winter"]]]')
REST = json.loads('[[{"has": ["projector"], "name": "Rowan", "seats": 10}, {"has": ["video system"], "name": "Cedar", "seats": 6}, {"has": ["whiteboard"], "name": "Hazel", "seats": 20}, {"has": ["projector", "video system"], "name": "Juniper", "seats": 24}, {"has": ["projector", "video system"], "name": "Ash", "seats": 12}, {"has": ["video system", "whiteboard"], "name": "Maple", "seats": 16}], ["Ina Falk", "Ines Falk", "Jon Ekberg", "Jonas Ekberg", "Lea Brandt", "Lena Brandt", "Mara Lindt", "Marla Lindt", "Ole Winter", "Tom Reuter"]]')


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

