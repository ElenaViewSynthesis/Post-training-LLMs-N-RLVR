mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/tideplan
mkdir -p /home/user/tideplan/{tideplan,docs,tests}
cd /home/user/tideplan
cat > README.md <<'MD'
# Tideplan

Times are `datetime` objects without a time zone. A step is a text such as `P1M` or `PT90M`.

- `add(time, step)`: the time one step later
- `series(start, step, count)`: the list of the first `count` times: `start`, one step after `start`, two steps after `start` and so on
- `count_until(start, step, end)`: how many times of the series are not later than `end`. The step has to go forward, otherwise it raises `ValueError`.

A text that is no step raises `ValueError`. A result outside of the years 1 to 9999 raises `OverflowError`. The rules are in docs/steps.md.
MD
cat > docs/steps.md <<'MD'
# Steps

A step is written as `P`, then a date part, a time part or both:

    P1Y2M10DT2H30M

- Date part: years `Y`, months `M`, days `D`, in this order. Each can be missing.
- Time part: `T`, then hours `H`, minutes `M`, seconds `S`, in this order. Each can be missing, but not all: `P1DT` is no step.
- Weeks stand alone: `P2W` is a step, `P2W1D` and `P1Y2W` are not.
- There has to be at least one number. `P` is no step.
- Numbers are ASCII digits and can have leading zeros. Only the seconds can have a fraction, with a point and one to six digits after it: `PT0.5S`.
- A minus in front, `-P1M`, turns the whole step around. There are no other signs, and letters are always in upper case.

## Adding a step

1. Add years and months. A year is 12 months. The day of the month stays the same.
2. If the new month doesn't have this day, take its last day.
3. Add weeks, days, hours, minutes and seconds. They have a fixed length.

A step with a minus works in the same order, only backwards: one month back from March 31, 2027 is February 28.

## Several steps

`n` steps are one step with every number multiplied by `n`, added to the start. They are not `n` additions, one after the other: two months after January 31 is March 31, although one month after it is February 28.
MD
cat > tideplan/__init__.py <<'PY'
from .plan import count_until, series
from .steps import add

__all__ = ["add", "count_until", "series"]
PY
cat > tideplan/steps.py <<'PY'
"""Steps such as P1M."""
import re
from datetime import timedelta

PATTERN = re.compile(r"(-)?P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)S)?)?")


def parse(text):
    """The length of a step."""
    m = PATTERN.match(text)
    if not m:
        raise ValueError(f"not a step: {text!r}")
    years, months, weeks, days, hours, seconds = (int(n or 0) for n in m.groups()[1:])
    length = timedelta(days=years * 365 + months * 30 + weeks * 7 + days, hours=hours, seconds=seconds)
    return -length if m[1] else length


def add(time, step):
    return time + parse(step)
PY
cat > tideplan/plan.py <<'PY'
"""Things that repeat."""
from datetime import timedelta

from .steps import add, parse


def series(start, step, count):
    times = [start]
    while len(times) < count:
        times.append(add(times[-1], step))
    return times


def count_until(start, step, end):
    length = parse(step)
    if length <= timedelta(0):
        raise ValueError(f"{step!r} doesn't go forward")
    return max(0, (end - start) // length + 1)
PY
cat > tests/test_tideplan.py <<'PY'
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tideplan import add, count_until, series  # noqa: E402

START = datetime(2027, 5, 3, 10, 0)


def test_add():
    assert add(START, "P1DT2H") == datetime(2027, 5, 4, 12, 0)
    assert add(START, "-P2W") == datetime(2027, 4, 19, 10, 0)
    with pytest.raises(ValueError):
        add(START, "1 day")


def test_series():
    assert series(START, "P1W", 3) == [datetime(2027, 5, d, 10, 0) for d in (3, 10, 17)]


def test_count_until():
    assert count_until(START, "PT6H", datetime(2027, 5, 4, 10, 0)) == 5
    assert count_until(START, "P1D", datetime(2027, 5, 1)) == 0
    with pytest.raises(ValueError):
        count_until(START, "-P1D", START)
PY
