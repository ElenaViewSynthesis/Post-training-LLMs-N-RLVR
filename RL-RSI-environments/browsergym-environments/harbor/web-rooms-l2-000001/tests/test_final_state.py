import functools, json, subprocess

WANT = json.loads('[["2026-06-11", "Ash", 600, 30, "Training", ["Lena Brandt", "Ole Winter"]], ["2026-06-11", "Ash", 630, 60, "Meeting with the suppliers", ["Ina Falk", "Lena Brandt", "Marla Lindt"]], ["2026-06-11", "Ash", 720, 30, "Retrospective", ["Jonas Ekberg", "Ole Winter"]], ["2026-06-11", "Ash", 870, 90, "Training", ["Jonas Ekberg", "Lea Brandt"]], ["2026-06-11", "Birch", 540, 30, "Demo", ["Jon Ekberg", "Jonas Ekberg"]], ["2026-06-11", "Birch", 570, 30, "Interview", ["Lena Brandt", "Marla Lindt"]], ["2026-06-11", "Birch", 660, 60, "Board", ["Jon Ekberg", "Mara Lindt"]], ["2026-06-11", "Cedar", 840, 30, "Training", ["Jonas Ekberg", "Lena Brandt"]], ["2026-06-11", "Cedar", 960, 60, "Interview", ["Jon Ekberg", "Mara Lindt"]], ["2026-06-11", "Hazel", 780, 90, "Planning", ["Ines Falk", "Jonas Ekberg"]], ["2026-06-11", "Larch", 690, 60, "Retrospective", ["Jon Ekberg", "Lena Brandt"]], ["2026-06-11", "Larch", 960, 30, "Board", ["Ina Falk", "Lena Brandt"]], ["2026-06-11", "Maple", 720, 90, "Kick-off", ["Ines Falk", "Marla Lindt"]], ["2026-06-11", "Maple", 840, 120, "Audit", ["Ina Falk", "Jonas Ekberg"]], ["2026-06-27", "Ash", 720, 120, "Demo", ["Jon Ekberg", "Lena Brandt"]], ["2026-06-27", "Ash", 960, 60, "Demo", ["Mara Lindt", "Ole Winter"]], ["2026-06-27", "Cedar", 540, 90, "Retrospective", ["Jon Ekberg", "Mara Lindt"]], ["2026-06-27", "Cedar", 660, 30, "Retrospective", ["Jon Ekberg", "Tom Reuter"]], ["2026-06-27", "Cedar", 720, 60, "Interview", ["Ina Falk", "Ole Winter"]], ["2026-06-27", "Cedar", 930, 60, "Interview", ["Lena Brandt", "Marla Lindt"]], ["2026-06-27", "Hazel", 570, 60, "Audit", ["Jonas Ekberg", "Ole Winter"]], ["2026-06-27", "Larch", 750, 90, "Board", ["Ines Falk", "Jonas Ekberg"]]]')
REST = json.loads('[[{"has": ["projector", "whiteboard"], "name": "Birch", "seats": 24}, {"has": ["projector", "video system"], "name": "Larch", "seats": 16}, {"has": ["projector"], "name": "Hazel", "seats": 10}, {"has": ["projector", "video system"], "name": "Maple", "seats": 8}, {"has": ["projector", "video system"], "name": "Cedar", "seats": 4}, {"has": ["video system"], "name": "Ash", "seats": 12}], ["Ina Falk", "Ines Falk", "Jon Ekberg", "Jonas Ekberg", "Lea Brandt", "Lena Brandt", "Mara Lindt", "Marla Lindt", "Ole Winter", "Tom Reuter"]]')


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

