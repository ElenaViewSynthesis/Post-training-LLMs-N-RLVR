mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/larder
mkdir -p /home/user/larder/{larder,docs,tests}
cd /home/user/larder
cat > README.md <<'MD'
# Larder

`Cache(shared=False)` keeps answers for one user, `Cache(shared=True)` for many. Times are whole Unix seconds.

- `store(url, status, headers, now)`: an answer has arrived. Returns whether it was kept. If it isn't kept, an older answer for the address is forgotten.
- `get(url, now, headers=None)`: looks for an answer to a request with these headers. Returns `("hit", age)` if it can be used, `("stale", age)` if the server has to be asked first, and `("miss", None)` if there is none.

`headers` are dictionaries, and names of headers can be in upper or lower case. The rules are in docs/caching.md.
MD
cat > docs/caching.md <<'MD'
# When an answer is used again

`Cache-Control` is a list of directives, separated by commas: `max-age=60, private`. Names are in upper or lower case, spaces around directives don't matter, and a value can be in quotes: `max-age="60"`. Unknown directives are ignored. If a directive is there twice, the first one counts.

## What is kept

Answers with the status 200, 301 or 404, unless the answer has `no-store`. A shared cache doesn't keep answers with `private` either.

## How long an answer is fresh

Its lifetime in seconds is the first of these that is there:

1. in a shared cache: `s-maxage`
2. `max-age`
3. the header `Expires` minus the header `Date`, but not less than 0
4. a tenth of `Date` minus `Last-Modified`, rounded down, not less than 0 and not more than 86400
5. 0

A value of `s-maxage` or `max-age` that isn't made of digits only counts as 0. An `Expires` that isn't a date, `0` for example, means that the answer has expired: lifetime 0. If `Date` is missing or isn't a date, the time of arrival is used in its place. A `Last-Modified` that isn't a date is ignored.

## How old an answer is

When it arrives, its age is the header `Age` or the time of arrival minus `Date`, whichever is more, but not less than 0. An `Age` that isn't made of digits only counts as 0. After that it gets older with the clock.

## When it can be used

An answer is fresh while its lifetime is greater than its age. A fresh answer is a hit, any other is stale, with these exceptions:

- If the answer has `no-cache`, it is always stale.
- If the request has `no-cache`, it is stale.
- If the request has `max-age`, it is stale if its age is greater than this value. A value that isn't made of digits only counts as 0.
- If the request has `max-stale`, an answer that isn't fresh any more is a hit all the same. With a value, `max-stale=30`, only if its age isn't more than this number of seconds over its lifetime; a value that isn't made of digits only counts as 0. This doesn't help if the answer has `must-revalidate`, or in a shared cache `proxy-revalidate` or `s-maxage`.

The first three win over `max-stale`.
MD
cat > larder/__init__.py <<'PY'
from .cache import Cache

__all__ = ["Cache"]
PY
cat > larder/headers.py <<'PY'
"""Reading headers."""
from email.utils import parsedate_to_datetime


def get(headers, name):
    for key, value in (headers or {}).items():
        if key.lower() == name.lower():
            return value
    return None


def date(headers, name):
    """A date header in Unix seconds, or None."""
    value = get(headers, name)
    if value is None:
        return None
    try:
        return int(parsedate_to_datetime(value).timestamp())
    except (TypeError, ValueError, IndexError):
        return None


def directives(headers):
    """Cache-Control as {name: value}, with None for directives without a value."""
    found = {}
    for part in (get(headers, "Cache-Control") or "").split(","):
        name, _, value = part.strip().partition("=")
        found[name] = value or None
    return found
PY
cat > larder/cache.py <<'PY'
"""Keeps answers and says when they can be used."""
from . import headers as h

KEPT = (200, 301, 404)


class Cache:
    def __init__(self, shared=False):
        self.shared = shared
        self.answers = {}

    def store(self, url, status, headers, now):
        self.answers.pop(url, None)
        if status not in KEPT or "no-store" in h.directives(headers):
            return False
        self.answers[url] = (headers, now)
        return True

    def get(self, url, now, headers=None):
        if url not in self.answers:
            return "miss", None
        answer, arrived = self.answers[url]
        age = now - arrived
        if "no-cache" in h.directives(headers) or "no-cache" in h.directives(answer):
            return "stale", age
        return ("hit" if age <= self.lifetime(answer, arrived) else "stale"), age

    def lifetime(self, answer, arrived):
        rules = h.directives(answer)
        if "max-age" in rules:
            return int(rules["max-age"])
        expires = h.date(answer, "Expires")
        if expires is not None:
            return expires - arrived
        modified = h.date(answer, "Last-Modified")
        return (arrived - modified) // 10 if modified is not None else 60
PY
cat > tests/test_larder.py <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from larder import Cache  # noqa: E402


def test_max_age():
    c = Cache()
    assert c.store("/a", 200, {"cache-control": "max-age=60"}, 1000)
    assert c.get("/a", 1059) == ("hit", 59) and c.get("/a", 1061) == ("stale", 61)


def test_what_is_kept():
    c = Cache()
    assert not c.store("/a", 500, {}, 0) and not c.store("/a", 200, {"Cache-Control": "no-store"}, 0)
    assert c.get("/a", 0) == ("miss", None)
    assert c.store("/a", 404, {"Cache-Control": "max-age=9"}, 0) and not c.store("/a", 500, {}, 1)
    assert c.get("/a", 1) == ("miss", None)


def test_no_cache():
    c = Cache()
    c.store("/a", 200, {"Cache-Control": "max-age=60"}, 0)
    c.store("/b", 200, {"Cache-Control": "no-cache, max-age=60"}, 0)
    assert c.get("/a", 1, {"Cache-Control": "no-cache"}) == ("stale", 1) and c.get("/b", 1) == ("stale", 1)
PY
