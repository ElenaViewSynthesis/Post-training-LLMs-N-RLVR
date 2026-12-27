#!/bin/bash
set -euo pipefail
cd /home/user/ops
cat SCHEDULES.md
tail -n +1 crontabs/*.cron
mkdir -p bin
cat > bin/cronnext <<'PY'
#!/usr/bin/env python3
"""cronnext "<schedule>" "<YYYY-MM-DD HH:MM>" <count>: the next start times of a schedule. The format is in SCHEDULES.md."""
import sys
from datetime import datetime, timedelta

FORMAT = "%Y-%m-%d %H:%M"
SHORT = {"@hourly": "0 * * * *", "@daily": "0 0 * * *", "@weekly": "0 0 * * 0", "@monthly": "0 0 1 * *", "@yearly": "0 0 1 1 *"}
MONTHS = {name: i for i, name in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
WEEKDAYS = {name: i for i, name in enumerate("sun mon tue wed thu fri sat".split())}
FIELDS = (("minute", 0, 59, {}), ("hour", 0, 23, {}), ("day of the month", 1, 31, {}), ("month", 1, 12, MONTHS), ("day of the week", 0, 7, WEEKDAYS))


def values(text, field, low, high, names):
    def number(s):
        n = names.get(s.lower(), int(s) if s.isascii() and s.isdigit() else -1)
        if not low <= n <= high:
            raise ValueError(f"{field}: {s!r} is not allowed")
        return n
    found = set()
    for part in text.split(","):
        span, slash, step = part.partition("/")
        if slash and not (step.isascii() and step.isdigit() and int(step)):
            raise ValueError(f"{field}: bad step in {part!r}")
        if span == "*":
            first, last = low, high
        elif "-" in span:
            first, last = map(number, span.split("-", 1))
            if first > last:
                raise ValueError(f"{field}: {span!r} runs backwards")
        elif slash:
            raise ValueError(f"{field}: {part!r} has a step after a single number")
        else:
            first = last = number(span)
        found.update(range(first, last + 1, int(step) if slash else 1))
    return found


class Schedule:
    def __init__(self, text):
        fields = SHORT.get(text.strip(), text).split()
        if len(fields) != 5:
            raise ValueError("a schedule has five fields")
        self.minutes, self.hours, self.days, self.months, weekdays = (values(f, *limits) for f, limits in zip(fields, FIELDS))
        self.weekdays = {d % 7 for d in weekdays}
        self.either = fields[2] != "*" and fields[4] != "*"

    def on(self, day):
        by_date, by_weekday = day.day in self.days, day.isoweekday() % 7 in self.weekdays
        return day.month in self.months and (by_date or by_weekday if self.either else by_date and by_weekday)

    def starts(self, after, until):
        day = after.date()
        while day <= until.date():
            if self.on(day):
                for hour in sorted(self.hours):
                    for minute in sorted(self.minutes):
                        t = datetime(day.year, day.month, day.day, hour, minute)
                        if after < t <= until:
                            yield t
            day += timedelta(days=1)


if __name__ == "__main__":
    try:
        schedule, after, count = Schedule(sys.argv[1]), datetime.strptime(sys.argv[2], FORMAT), int(sys.argv[3])
    except (ValueError, IndexError) as e:
        print(f"cronnext: {e}", file=sys.stderr)
        sys.exit(2)
    for _, t in zip(range(count), schedule.starts(after, after + timedelta(days=3652))):
        print(t.strftime(FORMAT))
PY
chmod 755 bin/cronnext
python3 - <<'PY'
import importlib.machinery, importlib.util, json, re, sys
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("cronnext", "bin/cronnext")
cronnext = importlib.util.module_from_spec(importlib.util.spec_from_loader("cronnext", loader))
loader.exec_module(cronnext)
START, END = datetime(2027, 2, 26, 20, 0), datetime(2027, 3, 1, 6, 0)
report = {}
for path in sorted(Path("crontabs").glob("*.cron")):
    lines = path.read_text().splitlines()
    if lines[0].strip() == "# retired":
        continue
    jobs, paused = [], START
    for number, line in enumerate(lines, 1):
        begin, paused = max(START, paused), START
        if m := re.fullmatch(r"# paused until (.*)", line.strip()):
            paused = datetime.strptime(m[1], cronnext.FORMAT)
        elif line.strip() and not line.startswith("#") and not re.match(r"\w+=", line):
            words = line.split()
            schedule = cronnext.Schedule(words[0] if words[0].startswith("@") else " ".join(words[:5]))
            starts = list(schedule.starts(begin - timedelta(minutes=1), END))
            if starts:
                jobs.append({"line": number, "first": starts[0].strftime(cronnext.FORMAT), "starts": len(starts)})
    if jobs:
        report[path.stem] = jobs
Path("freeze.json").write_text(json.dumps(report, indent=1) + "\n")
PY
bin/cronnext "0 0 13 * 5" "2027-09-08 00:00" 3
cat freeze.json
