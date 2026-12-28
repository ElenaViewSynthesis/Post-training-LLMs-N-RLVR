#!/bin/bash
set -euo pipefail
cd /home/user/larder
cat README.md docs/caching.md larder/*.py
python3 -m pytest -q -p no:cacheprovider tests
python3 - <<'PY'
from pathlib import Path

p = Path("larder/headers.py")
s = p.read_text()
p.write_text(s[:s.index("def directives")] + '''def directives(headers):
    """Cache-Control as {name in lower case: value}, with None for directives without a value. The first of a name counts."""
    found = {}
    for part in (get(headers, "Cache-Control") or "").split(","):
        name, equals, value = part.strip().partition("=")
        value = value.strip()
        if len(value) > 1 and value[0] == value[-1] == '"':
            value = value[1:-1]
        found.setdefault(name.strip().lower(), value if equals else None)
    return found


def seconds(value):
    """A number of seconds. Anything but digits counts as 0."""
    return int(value) if value and value.isascii() and value.isdigit() else 0
''')
p = Path("larder/cache.py")
s = p.read_text()
p.write_text(s[:s.index("    def store")] + '''    def store(self, url, status, headers, now):
        self.answers.pop(url, None)
        rules = h.directives(headers)
        if status not in KEPT or "no-store" in rules or (self.shared and "private" in rules):
            return False
        self.answers[url] = (headers, now)
        return True

    def get(self, url, now, headers=None):
        if url not in self.answers:
            return "miss", None
        answer, arrived = self.answers[url]
        sent = self.sent(answer, arrived)
        age = max(0, h.seconds(h.get(answer, "Age")), arrived - sent) + now - arrived
        return ("hit" if self.usable(answer, h.directives(headers), age, self.lifetime(answer, sent)) else "stale"), age

    def usable(self, answer, request, age, lifetime):
        rules = h.directives(answer)
        if "no-cache" in rules or "no-cache" in request:
            return False
        if "max-age" in request and age > h.seconds(request["max-age"]):
            return False
        if lifetime > age:
            return True
        strict = "must-revalidate" in rules or (self.shared and ("proxy-revalidate" in rules or "s-maxage" in rules))
        if "max-stale" not in request or strict:
            return False
        return request["max-stale"] is None or age - lifetime <= h.seconds(request["max-stale"])

    def sent(self, answer, arrived):
        date = h.date(answer, "Date")
        return arrived if date is None else date

    def lifetime(self, answer, sent):
        rules = h.directives(answer)
        for name in ("s-maxage", "max-age") if self.shared else ("max-age",):
            if name in rules:
                return h.seconds(rules[name])
        if h.get(answer, "Expires") is not None:
            expires = h.date(answer, "Expires")
            return 0 if expires is None else max(0, expires - sent)
        modified = h.date(answer, "Last-Modified")
        return 0 if modified is None else min(86400, max(0, (sent - modified) // 10))
''')
PY
python3 -m pytest -q -p no:cacheprovider tests
python3 -c "
from larder import Cache
c = Cache()
c.store('/', 200, {'Cache-Control': 'max-age=60', 'Age': '50'}, 0)
print(c.get('/', 9), c.get('/', 10))"
