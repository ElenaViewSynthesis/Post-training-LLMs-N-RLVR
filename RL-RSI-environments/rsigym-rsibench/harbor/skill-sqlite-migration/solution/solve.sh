#!/bin/bash
set -euo pipefail
cd /home/user/club
cat docs/schema_v4.md docs/corrections.csv
python3 -c "import sqlite3; print('\n'.join(sqlite3.connect('club.db').iterdump()))"
cat > migrate.py <<'PY'
"""migrate.py <database>: takes a club database from version 3 to version 4, see docs/schema_v4.md.

Status 0: it has version 4 now. 3: a value can't be converted, nothing has changed. 4: no such file, or another version.
"""
import os
import re
import sqlite3
import sys
from datetime import datetime

SCHEMA = (
    "CREATE TABLE member (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, joined TEXT NOT NULL)",
    "CREATE TABLE boat (id INTEGER PRIMARY KEY, name TEXT NOT NULL, seats INTEGER NOT NULL CHECK (seats IN (1, 2, 4, 8)))",
    "CREATE TABLE booking (id INTEGER PRIMARY KEY, member_id INTEGER NOT NULL REFERENCES member (id), "
    "boat_id INTEGER NOT NULL REFERENCES boat (id), start TEXT NOT NULL, minutes INTEGER NOT NULL CHECK (minutes > 0))",
    "CREATE INDEX booking_start ON booking (start)",
    "CREATE TABLE orphan (booking_id INTEGER PRIMARY KEY, reason TEXT NOT NULL)")


class BadValue(Exception):
    pass


def need(ok, table, number, what):
    if not ok:
        raise BadValue(f"{table} {number}: {what}")


def iso_date(text):
    for pattern, form in ((r"\d{4}-\d\d-\d\d", "%Y-%m-%d"), (r"\d\d\.\d\d\.\d{4}", "%d.%m.%Y")):
        if re.fullmatch(pattern, text or ""):
            try:
                return datetime.strptime(text, form).strftime("%Y-%m-%d")
            except ValueError:
                return None
    return None


def convert(db):
    """The rows of the new tables. Nothing is written here."""
    members, by_email, now = {}, {}, {}
    for number, name, email, joined in db.execute("SELECT id, name, email, joined FROM member ORDER BY id"):
        email, date = (email or "").strip().lower(), iso_date(joined)
        need(name and name.strip(), "member", number, "no name")
        need(email, "member", number, "no email")
        need(date, "member", number, f"bad date {joined!r}")
        now[number] = first = by_email.setdefault(email, number)
        if first == number:
            members[number] = [number, name, email, date]
        else:
            members[first][3] = min(members[first][3], date)
    boats = {}
    for number, name, kind, seats in db.execute("SELECT id, name, class, seats FROM boat ORDER BY id"):
        need(name and name.strip(), "boat", number, "no name")
        if kind:
            digits = re.match(r"\d+", kind)
            seats = int(digits[0]) if digits else None
        need(seats in (1, 2, 4, 8), "boat", number, f"{seats} seats are not allowed")
        boats[number] = (number, name, seats)
    bookings, orphans = [], []
    for number, member, boat, start, hours in db.execute("SELECT id, member, boat, start, hours FROM booking ORDER BY id"):
        minutes = round(hours * 60) if isinstance(hours, (int, float)) else 0
        need(minutes > 0, "booking", number, f"bad hours {hours!r}")
        if member not in now or boat not in boats:
            orphans.append((number, "no member" if member not in now else "no boat"))
        else:
            bookings.append((number, now[member], boat, start, minutes))
    return list(members.values()), list(boats.values()), bookings, orphans


def main(path):
    if not os.path.isfile(path):
        print(f"{path}: no such file", file=sys.stderr)
        return 4
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 4:
            return 0
        if version != 3:
            print(f"{path}: version {version} can't be migrated", file=sys.stderr)
            return 4
        rows = convert(db)
        for table in ("booking", "boat", "member"):
            db.execute(f"DROP TABLE {table}")
        for statement in SCHEMA:
            db.execute(statement)
        for table, columns, data in zip(("member", "boat", "booking", "orphan"), (4, 3, 5, 2), rows):
            db.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * columns)})", data)
        db.execute("PRAGMA user_version = 4")
        db.execute("COMMIT")
        return 0
    except BadValue as e:
        print(e, file=sys.stderr)
        return 3
    finally:
        if db.in_transaction:
            db.execute("ROLLBACK")
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
PY
cp club.db /tmp/try.db
python3 migrate.py /tmp/try.db || echo "status $?"
python3 - <<'PY'
import csv, sqlite3
db = sqlite3.connect("club.db")
for row in csv.DictReader(open("docs/corrections.csv")):
    db.execute(f"UPDATE {row['table']} SET {row['column']} = ? WHERE id = ?", (row["value"], row["id"]))
db.commit()
db.close()
PY
python3 migrate.py club.db
python3 migrate.py club.db
python3 -c "import sqlite3; print('\n'.join(sqlite3.connect('club.db').iterdump()))"
