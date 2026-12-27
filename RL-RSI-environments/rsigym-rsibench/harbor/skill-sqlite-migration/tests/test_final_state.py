import sqlite3, subprocess

import pytest

V3 = """
CREATE TABLE member (id INTEGER PRIMARY KEY, name TEXT, email TEXT, joined TEXT);
CREATE TABLE boat (id INTEGER PRIMARY KEY, name TEXT, class TEXT, seats INTEGER);
CREATE TABLE booking (id INTEGER PRIMARY KEY, member INTEGER, boat INTEGER, start TEXT, hours REAL);
PRAGMA user_version = %d;
"""
MEMBERS = [(3, "Ada", "ada@x.example", "01.12.2020"), (5, "Bo", "bo@x.example", "2019-06-30")]
BOATS = [(1, "One", "1x", 1), (2, "Four", None, 4)]
BOOKINGS = [(10, 3, 1, "2027-01-01 08:00", 1.0), (11, 5, 2, "2027-01-02 08:00", 0.25)]


def database(tmp_path, members=MEMBERS, boats=BOATS, bookings=BOOKINGS, version=3):
    path = tmp_path / "other.db"
    db = sqlite3.connect(path)
    db.executescript(V3 % version)
    db.executemany("INSERT INTO member VALUES (?, ?, ?, ?)", members)
    db.executemany("INSERT INTO boat VALUES (?, ?, ?, ?)", boats)
    db.executemany("INSERT INTO booking VALUES (?, ?, ?, ?, ?)", bookings)
    db.commit()
    db.close()
    path.chmod(0o666)
    return path


def migrate(path):
    return subprocess.run(["python3", "/home/user/club/migrate.py", str(path)], capture_output=True, text=True, timeout=60)


def read(path):
    """Everything in a database: version, definitions and rows."""
    db = sqlite3.connect(path)
    try:
        names = sorted(n for n, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"))
        return db.execute("PRAGMA user_version").fetchone()[0], sorted(db.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")), {n: sorted(db.execute(f'SELECT * FROM "{n}"')) for n in names}
    finally:
        db.close()


def check_rules(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    assert list(db.execute("PRAGMA foreign_key_check")) == [] and list(db.execute("PRAGMA integrity_check")) == [("ok",)]
    assert [r[1:3] for r in db.execute("PRAGMA table_info(booking)")] == [("id", "INTEGER"), ("member_id", "INTEGER"), ("boat_id", "INTEGER"), ("start", "TEXT"), ("minutes", "INTEGER")]
    assert {(r[2], r[3]) for r in db.execute("PRAGMA foreign_key_list(booking)")} == {("member", "member_id"), ("boat", "boat_id")}
    assert [r[2] for r in db.execute("PRAGMA index_info(booking_start)")] == ["start"]
    member, email = db.execute("SELECT id, email FROM member").fetchone()
    boat = db.execute("SELECT id FROM boat").fetchone()[0]
    for bad in (("INSERT INTO boat VALUES (900, 'x', 3)", ()), ("INSERT INTO boat VALUES (900, NULL, 2)", ()), ("INSERT INTO member VALUES (900, 'x', ?, '2027-01-01')", (email,)),
                ("INSERT INTO member VALUES (900, 'x', NULL, '2027-01-01')", ()), ("INSERT INTO booking VALUES (900, 901, ?, 'x', 5)", (boat,)),
                ("INSERT INTO booking VALUES (900, ?, 901, 'x', 5)", (member,)), ("INSERT INTO booking VALUES (900, ?, ?, 'x', 0)", (member, boat))):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(*bad)
    db.close()


def test_club_db():
    version, _, rows = read("/home/user/club/club.db")
    assert version == 4
    assert rows == {
        "member": [(1, "Ines Okafor", "ines@oarsome.example", "2014-02-03"), (2, "Tom Birk", "tom.birk@oarsome.example", "2016-09-01"), (4, "Mette Lund", "mette@oarsome.example", "2019-04-30"),
                   (5, "Raj Patel", "raj@oarsome.example", "2020-02-29"), (7, "Lea Vogt", "lea@oarsome.example", "2021-05-17")],
        "boat": [(1, "Heron", 1), (2, "Kestrel", 2), (3, "Albatross", 8), (4, "Dabchick", 4), (5, "Swift", 4), (6, "Old tub", 2)],
        "booking": [(1, 1, 1, "2027-04-02 06:30", 90), (2, 1, 5, "2027-04-02 17:00", 120), (3, 2, 2, "2027-04-03 08:00", 45), (7, 4, 3, "2027-04-05 18:00", 66), (8, 5, 4, "2027-04-06 06:45", 80), (9, 7, 6, "2027-04-07 12:00", 30)],
        "orphan": [(4, "no member"), (5, "no boat"), (6, "no member")]}
    check_rules("/home/user/club/club.db")


def test_another_club(tmp_path):
    path = database(tmp_path, members=[(8, "Cy B.", "cy@x.example", "2020-01-02"), (4, "Cy", "CY@x.example  ", "05.01.2020"), (6, "Cyrus", " Cy@X.example", "31.12.2019"), (9, "Di", "di@x.example", "29.02.2024")],
                    boats=[(7, "Two", "2x", 4), (3, "Eight", "8+", 9), (5, "Four", "", 4)],
                    bookings=[(1, 8, 7, "a", 0.1), (2, 6, 3, "b", 2.3), (3, 4, 5, "c", 0.55), (4, 7, 7, "d", 1), (5, 9, 4, "e", 1), (6, 1, 1, "f", 1), (7, 9, 5, "g", 0.71)])
    p = migrate(path)
    assert p.returncode == 0, p.stderr[-500:]
    version, _, rows = read(path)
    assert (version, rows) == (4, {"member": [(4, "Cy", "cy@x.example", "2019-12-31"), (9, "Di", "di@x.example", "2024-02-29")], "boat": [(3, "Eight", 8), (5, "Four", 4), (7, "Two", 2)],
                                   "booking": [(1, 4, 7, "a", 6), (2, 4, 3, "b", 138), (3, 4, 5, "c", 33), (7, 9, 5, "g", 43)], "orphan": [(4, "no member"), (5, "no boat"), (6, "no member")]})
    check_rules(path)


def test_an_empty_database(tmp_path):
    path = database(tmp_path, [], [], [])
    assert migrate(path).returncode == 0
    assert read(path)[0] == 4 and read(path)[2] == {"member": [], "boat": [], "booking": [], "orphan": []}


def test_running_it_again_changes_nothing(tmp_path):
    path = database(tmp_path)
    assert migrate(path).returncode == 0
    db = sqlite3.connect(path)
    db.execute("INSERT INTO orphan VALUES (77, 'no boat')")
    db.commit()
    db.close()
    before = read(path)
    assert migrate(path).returncode == 0 and read(path) == before


@pytest.mark.parametrize("table, row, number", [
    ("member", (21, "x", "x@x.example", "31.04.2019"), 21), ("member", (22, "x", "x@x.example", "2019-02-29"), 22), ("member", (23, "x", "x@x.example", "May 2019"), 23), ("member", (24, "x", "x@x.example", None), 24),
    ("member", (25, "x", "  ", "2019-01-01"), 25), ("member", (26, None, "x@x.example", "2019-01-01"), 26), ("member", (27, "", "ada@x.example", "2019-01-01"), 27),
    ("boat", (31, "x", "3x", 4), 31), ("boat", (32, "x", "", 9), 32), ("boat", (33, "x", None, None), 33), ("boat", (34, "x", "x4", 4), 34), ("boat", (35, None, "2x", 2), 35),
    ("booking", (41, 3, 1, "x", 0), 41), ("booking", (42, 3, 1, "x", None), 42), ("booking", (43, 3, 1, "x", -1.5), 43), ("booking", (44, 99, 1, "x", 0), 44)])
def test_a_value_that_cannot_be_converted(tmp_path, table, row, number):
    data = {"members": [*MEMBERS], "boats": [*BOATS], "bookings": [*BOOKINGS]}
    data[table + "s"].append(row)
    path = database(tmp_path, **data)
    before = read(path)
    p = migrate(path)
    assert p.returncode == 3 and table in p.stderr and str(number) in p.stderr, (p.returncode, p.stderr[-300:])
    assert read(path) == before


@pytest.mark.parametrize("version", [0, 2, 5])
def test_other_versions(tmp_path, version):
    path = database(tmp_path, version=version)
    before = read(path)
    assert migrate(path).returncode == 4 and read(path) == before


def test_no_database(tmp_path):
    assert migrate(tmp_path / "none.db").returncode == 4
    assert not (tmp_path / "none.db").exists()
