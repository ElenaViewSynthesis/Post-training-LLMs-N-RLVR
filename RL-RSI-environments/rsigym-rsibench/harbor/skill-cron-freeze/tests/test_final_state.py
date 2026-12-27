import hashlib, json, subprocess
from pathlib import Path

import pytest

OPS = Path("/home/user/ops")
CRONTABS = "481a3aeb245771f4830f95bae9459da741dc078b27a06bf576ab3e5914933710"
FREEZE = {
    "anchor": [{"line": 3, "first": "2027-02-26 20:00", "starts": 112}, {"line": 4, "first": "2027-02-28 03:00", "starts": 1},
               {"line": 6, "first": "2027-02-28 12:30", "starts": 3}, {"line": 7, "first": "2027-03-01 00:00", "starts": 1}],
    "beacon": [{"line": 2, "first": "2027-02-27 00:00", "starts": 3}, {"line": 3, "first": "2027-02-28 00:00", "starts": 1},
               {"line": 4, "first": "2027-02-28 23:15", "starts": 1}, {"line": 6, "first": "2027-03-01 04:05", "starts": 2}],
    "davit": [{"line": 2, "first": "2027-02-27 01:10", "starts": 6}, {"line": 3, "first": "2027-02-26 22:00", "starts": 1},
              {"line": 6, "first": "2027-03-01 05:45", "starts": 1}]}
CASES = [
    ("*/30 * * * *", "2027-05-05 10:30", 2, ["2027-05-05 11:00", "2027-05-05 11:30"]),
    ("5 5 * * 7", "2027-02-27 00:00", 2, ["2027-02-28 05:05", "2027-03-07 05:05"]),
    ("0 0 31 * *", "2027-01-31 00:00", 3, ["2027-03-31 00:00", "2027-05-31 00:00", "2027-07-31 00:00"]),
    ("0 0 13 * 5", "2027-09-08 00:00", 3, ["2027-09-10 00:00", "2027-09-13 00:00", "2027-09-17 00:00"]),
    ("15 8 * MAR,oct mon-WED", "2027-03-29 08:15", 4, ["2027-03-30 08:15", "2027-03-31 08:15", "2027-10-04 08:15", "2027-10-05 08:15"]),
    ("10-50/20 22,23 1-3 * *", "2027-12-31 23:59", 4, ["2028-01-01 22:10", "2028-01-01 22:30", "2028-01-01 22:50", "2028-01-01 23:10"]),
    ("59 23 * * *", "2028-02-28 23:59", 1, ["2028-02-29 23:59"]),
    ("@monthly", "2027-12-31 23:59", 2, ["2028-01-01 00:00", "2028-02-01 00:00"])]
RARE = [("0 12 29 2 *", "2027-03-01 00:00", 2, ["2028-02-29 12:00", "2032-02-29 12:00"]), ("0 0 30 2 *", "2027-01-01 00:00", 1, []),
        ("30 6 29 2 *", "2029-01-01 00:00", 5, ["2032-02-29 06:30", "2036-02-29 06:30"])]
INVALID = ["60 * * * *", "* * * *", "* * * * * *", "5/10 * * * *", "30-10 * * * *", "*/0 * * * *", "0 0 * 13 *", "0 0 0 * *", "0 0 * * 8",
           "0 0 * * fri-sun", "@reboot", "x * * * *", "1,,2 * * * *"]


def ask(schedule, after, count):
    return subprocess.run([str(OPS / "bin/cronnext"), schedule, after, str(count)], capture_output=True, text=True, timeout=12)


@pytest.mark.parametrize("schedule, after, count, want", CASES)
def test_next_starts(schedule, after, count, want):
    p = ask(schedule, after, count)
    assert (p.returncode, p.stdout.splitlines()) == (0, want), p.stderr[-300:]


@pytest.mark.parametrize("schedule, after, count, want", RARE)
def test_schedules_that_start_rarely_or_never(schedule, after, count, want):
    p = ask(schedule, after, count)
    assert (p.returncode, p.stdout.splitlines()) == (0, want), p.stderr[-300:]


@pytest.mark.parametrize("schedule", INVALID)
def test_invalid_schedules_are_refused(schedule):
    p = ask(schedule, "2027-01-01 00:00", 1)
    assert (p.returncode, p.stdout) == (2, "") and p.stderr.strip()


def test_jobs_that_start_during_the_freeze():
    assert json.loads((OPS / "freeze.json").read_text()) == FREEZE


def test_crontabs_are_unchanged():
    h = hashlib.sha256()
    for p in sorted(p for p in (OPS / "crontabs").rglob("*") if p.is_file()):
        h.update(p.relative_to(OPS / "crontabs").as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    assert h.hexdigest() == CRONTABS
