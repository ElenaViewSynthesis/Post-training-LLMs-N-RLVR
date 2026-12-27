mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/club
mkdir -p /home/user/club/docs
cd /home/user/club
cat > docs/schema_v4.md <<'MD'
# Schema version 4

`PRAGMA user_version` says which version a database has. This describes the step from 3 to 4.

```sql
CREATE TABLE member (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, joined TEXT NOT NULL);
CREATE TABLE boat (id INTEGER PRIMARY KEY, name TEXT NOT NULL, seats INTEGER NOT NULL CHECK (seats IN (1, 2, 4, 8)));
CREATE TABLE booking (id INTEGER PRIMARY KEY, member_id INTEGER NOT NULL REFERENCES member (id),
                      boat_id INTEGER NOT NULL REFERENCES boat (id), start TEXT NOT NULL, minutes INTEGER NOT NULL CHECK (minutes > 0));
CREATE INDEX booking_start ON booking (start);
CREATE TABLE orphan (booking_id INTEGER PRIMARY KEY, reason TEXT NOT NULL);
```

There are no other tables afterwards. All ids stay the same.

## Where the values come from

- `member.email`: without spaces at the beginning and the end, in lower case.
- `member.joined`: as `YYYY-MM-DD`. Version 3 has dates in this form and as `DD.MM.YYYY`.
- `boat.seats`: the number at the beginning of the old `class`, so 4 for `4x` and 8 for `8+`. Only if `class` is empty or NULL, the old `seats` counts.
- `booking.minutes`: the old `hours` times 60, rounded to a whole number.
- `booking.member_id`, `booking.boat_id`: the old `member` and `boat`.

## People who are there twice

Members with the same email (after tidying it up) are the same person. The one with the lowest id stays, with that member's name. The earliest `joined` of them counts, and all their bookings move to the one that stays.

## Bookings that lead nowhere

If the member or the boat of a booking doesn't exist, the booking isn't kept. It gets a row in `orphan` with the reason `no member` or `no boat`. If both are missing, the reason is `no member`.

## The program

- Status 0: the database has version 4 now. If it had version 4 before, nothing changes.
- Status 3: a value can't be converted. A message on standard error names the table and the id, and the database is exactly as it was. This goes for a date in another form or one that doesn't exist, for a number of seats that isn't allowed, for a name or an email that is empty or NULL, and for `hours` that are NULL or not above 0. It also goes for records that would not be kept.
- Status 4: the file doesn't exist, or the database has any other version. Nothing changes, and no file is created.
MD
cat > docs/corrections.csv <<'CSV'
table,id,column,value
member,4,joined,2019-04-30
boat,6,seats,2
booking,9,hours,0.5
CSV
python3 - <<'PY'
import sqlite3
db = sqlite3.connect("club.db")
db.executescript("""
CREATE TABLE member (id INTEGER PRIMARY KEY, name TEXT, email TEXT, joined TEXT);
CREATE TABLE boat (id INTEGER PRIMARY KEY, name TEXT, class TEXT, seats INTEGER);
CREATE TABLE booking (id INTEGER PRIMARY KEY, member INTEGER, boat INTEGER, start TEXT, hours REAL);
PRAGMA user_version = 3;
""")
db.executemany("INSERT INTO member VALUES (?, ?, ?, ?)", [
    (1, "Ines Okafor", "ines@oarsome.example", "12.04.2015"), (2, "Tom Birk", "Tom.Birk@oarsome.example", "2016-09-01"),
    (3, "Ines O.", " INES@oarsome.example", "03.02.2014"), (4, "Mette Lund", "mette@oarsome.example", "31.04.2019"),
    (5, "Raj Patel", "raj@oarsome.example ", "29.02.2020"), (6, "T. Birk", "tom.birk@oarsome.example", "2018-01-01"), (7, "Lea Vogt", "lea@oarsome.example", "2021-05-17")])
db.executemany("INSERT INTO boat VALUES (?, ?, ?, ?)", [(1, "Heron", "1x", 1), (2, "Kestrel", "2-", 2), (3, "Albatross", "8+", 9), (4, "Dabchick", "", 4), (5, "Swift", "4x", 4), (6, "Old tub", None, 3)])
db.executemany("INSERT INTO booking VALUES (?, ?, ?, ?, ?)", [
    (1, 1, 1, "2027-04-02 06:30", 1.5), (2, 3, 5, "2027-04-02 17:00", 2), (3, 6, 2, "2027-04-03 08:00", 0.75), (4, 9, 1, "2027-04-03 09:00", 1), (5, 2, 8, "2027-04-04 07:15", 1),
    (6, 9, 9, "2027-04-04 10:00", 1), (7, 4, 3, "2027-04-05 18:00", 1.1), (8, 5, 4, "2027-04-06 06:45", 1.33), (9, 7, 6, "2027-04-07 12:00", 0)])
db.commit()
db.close()
PY
