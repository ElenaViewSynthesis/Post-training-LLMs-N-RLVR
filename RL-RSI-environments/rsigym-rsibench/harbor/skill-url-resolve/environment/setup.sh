mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/linkwalk
mkdir -p /home/user/linkwalk/{linkwalk,docs,tests}
cd /home/user/linkwalk
cat > README.md <<'MD'
# Linkwalk

- `resolve(base, reference)`: the address that a reference leads to when it is on the page `base`
- `normalize(address)`: the same address in its normal form
- `walk(pages, start)`: `pages` maps addresses to the lists of the references on them. Returns the pages that can be reached from `start`, in the order in which they are found (breadth first), each once and in its normal form without a fragment. A page that isn't in `pages` is part of the result, but leads nowhere. Addresses in `pages` don't have to be in their normal form.

docs/addresses.md has the rules.
MD
cat > docs/addresses.md <<'MD'
# Addresses

An address has up to five parts:

    http://quay.example:8080/a/b?page=1#top
    scheme  host             path  query  fragment

The scheme is a letter followed by letters, digits, `+`, `-` or `.`, and ends with `:`. The host starts after `//` and goes to the next `/`, `?` or `#`. The query starts after the first `?`, the fragment after the first `#`. **A part that is empty is not the same as a part that isn't there:** `/a?` has an empty query, `/a` has none.

## Resolving a reference

The base always has a scheme. The first line that applies:

1. The reference has a scheme: take all its parts.
2. It has a host: take the scheme of the base and all other parts of the reference.
3. Its path is empty: take scheme, host and path of the base. Take the query of the reference, or that of the base if the reference has none.
4. Its path starts with `/`: take scheme and host of the base, and path and query of the reference.
5. Otherwise take scheme and host of the base and the query of the reference. The path is the path of the base up to its last `/`, followed by the path of the reference. If the base has a host and an empty path, it is `/` followed by the path of the reference.

The fragment always is that of the reference. In 1, 2, 4 and 5, dot segments are then removed from the path.

**Dot segments:** a segment `.` is dropped, a segment `..` is dropped together with the segment before it. At the beginning of the path there is nothing to drop, so `/../a` becomes `/a`. If the last segment is `.` or `..`, the path ends with `/`. Empty segments (`//`) are segments like any other.

## The normal form

- Scheme and host are in lower case.
- The port is dropped if it is empty, 80 with `http` or 443 with `https`.
- The hexadecimal digits of percent codes are in upper case. Percent codes of letters, digits, `-`, `.`, `_` and `~` are replaced by the character. All others stay as they are, because `%2F` and `/` are different things. This goes for path, query and fragment.
- After that, dot segments are removed.
- If there is a host and the path is empty, the path is `/`.

Two addresses are the same page if their normal forms are equal without the fragments.
MD
cat > linkwalk/__init__.py <<'PY'
from .normal import normalize
from .resolve import resolve
from .walk import walk

__all__ = ["normalize", "resolve", "walk"]
PY
cat > linkwalk/parts.py <<'PY'
"""Takes addresses apart and puts them together again."""
import re
from collections import namedtuple

Parts = namedtuple("Parts", "scheme host path query fragment")
PATTERN = re.compile(r"(?:([A-Za-z][A-Za-z0-9+.-]*):)?(?://([^/?#]*))?([^?#]*)(?:\?([^#]*))?(?:#(.*))?", re.S)


def split(address):
    return Parts(*(part or "" for part in PATTERN.fullmatch(address).groups()))


def join(p):
    text = f"{p.scheme}:" if p.scheme else ""
    if p.host:
        text += f"//{p.host}"
    text += p.path
    if p.query:
        text += f"?{p.query}"
    if p.fragment:
        text += f"#{p.fragment}"
    return text


def without_dots(path):
    out = []
    for segment in path.split("/"):
        if segment == ".." and len(out) > 1:
            out.pop()
        elif segment != ".":
            out.append(segment)
    return "/".join(out)
PY
cat > linkwalk/resolve.py <<'PY'
"""Where a link leads."""
from .parts import join, split, without_dots


def resolve(base, reference):
    b, r = split(base), split(reference)
    if r.scheme:
        return reference
    if r.host:
        return join(r._replace(scheme=b.scheme))
    if r.path.startswith("/"):
        path = r.path
    else:
        path = b.path[:b.path.rfind("/") + 1] + r.path
    return join(r._replace(scheme=b.scheme, host=b.host, path=without_dots(path)))
PY
cat > linkwalk/normal.py <<'PY'
"""The normal form of an address."""
import re

from .parts import join, split, without_dots


def decode(text):
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m[1], 16)), text)


def normalize(address):
    p = split(address)
    path = without_dots(decode(p.path)) or "/"
    return join(p._replace(scheme=p.scheme.lower(), host=p.host.lower(), path=path, query=decode(p.query)))
PY
cat > linkwalk/walk.py <<'PY'
"""Follows links."""
from .normal import normalize
from .resolve import resolve


def walk(pages, start):
    links = {normalize(address): references for address, references in pages.items()}
    found = [normalize(start)]
    for page in found:
        for reference in links.get(page, []):
            target = normalize(resolve(page, reference))
            if target not in found:
                found.append(target)
    return found
PY
cat > tests/test_linkwalk.py <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from linkwalk import normalize, resolve, walk  # noqa: E402

BASE = "http://quay.example/a/b"


def test_resolve():
    assert resolve(BASE, "c") == "http://quay.example/a/c"
    assert resolve(BASE, "../c?x=1#y") == "http://quay.example/c?x=1#y"
    assert resolve(BASE, "/c/./d") == "http://quay.example/c/d"
    assert resolve(BASE, "//pier.example/c") == "http://pier.example/c"
    assert resolve(BASE, "https://pier.example/") == "https://pier.example/"


def test_normalize():
    assert normalize("HTTP://Quay.Example/%7Ejo") == "http://quay.example/~jo"
    assert normalize("http://quay.example") == "http://quay.example/"


def test_walk():
    pages = {"http://quay.example": ["a", "b"], "http://quay.example/a": ["/", "c"], "http://quay.example/b": ["a"]}
    assert walk(pages, "http://quay.example/") == [f"http://quay.example/{p}" for p in ("", "a", "b", "c")]
PY
