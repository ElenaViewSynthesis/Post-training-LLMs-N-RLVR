#!/bin/bash
set -euo pipefail
cd /home/user/tideplan
cat README.md docs/steps.md tideplan/*.py
python3 -m pytest -q -p no:cacheprovider tests
cat > tideplan/steps.py <<'PY'
"""Steps such as P1M."""
import re
from calendar import monthrange
from collections import namedtuple
from datetime import timedelta

N = "([0-9]+)"
PATTERN = re.compile(rf"(-)?P(?:{N}W|(?:{N}Y)?(?:{N}M)?(?:{N}D)?(?:T(?=[0-9])(?:{N}H)?(?:{N}M)?(?:{N}(?:\.([0-9]{{1,6}}))?S)?)?)")

# months, and microseconds for everything that has a fixed length: whole numbers, so that nothing is rounded
Step = namedtuple("Step", "months micros")


def parse(text):
    m = PATTERN.fullmatch(text)
    if not m or not any(m.groups()[1:]):
        raise ValueError(f"not a step: {text!r}")
    weeks, years, months, days, hours, minutes, seconds = (int(n or 0) for n in m.groups()[1:8])
    fixed = ((((weeks * 7 + days) * 24 + hours) * 60 + minutes) * 60 + seconds) * 10**6 + int((m[9] or "").ljust(6, "0"))
    sign = -1 if m[1] else 1
    return Step(sign * (years * 12 + months), sign * fixed)


def move(time, step, times=1):
    """The time after a number of steps: months first, then what has a fixed length."""
    year, month = divmod(time.year * 12 + time.month - 1 + step.months * times, 12)
    if not 1 <= year <= 9999:
        raise OverflowError("outside of the calendar")
    time = time.replace(year=year, month=month + 1, day=min(time.day, monthrange(year, month + 1)[1]))
    return time + timedelta(microseconds=step.micros * times)


def add(time, step):
    return move(time, parse(step))
PY
cat > tideplan/plan.py <<'PY'
"""Things that repeat."""
from .steps import move, parse


def series(start, step, count):
    step = parse(step)
    return [move(start, step, n) for n in range(count)]


def count_until(start, step, end):
    text, step = step, parse(step)
    if step.months <= 0 and step.micros <= 0:
        raise ValueError(f"{text!r} doesn't go forward")

    def reached(n):
        """Whether the time after n steps is not later than the end."""
        try:
            return move(start, step, n) <= end
        except OverflowError:
            return False
    if not reached(0):
        return 0
    low, high = 0, 1
    while reached(high):
        low, high = high, high * 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if reached(middle) else (low, middle)
    return low + 1
PY
python3 -m pytest -q -p no:cacheprovider tests
python3 -c "
from datetime import datetime
from tideplan import add, series
print(add(datetime(2027, 1, 31), 'P1M'), [str(t.date()) for t in series(datetime(2027, 1, 31), 'P1M', 4)], add(datetime(2027, 1, 31), 'PT90M'))"
