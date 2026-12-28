#!/bin/bash
set -euo pipefail
cd /home/user/linkwalk
cat README.md docs/addresses.md linkwalk/*.py
python3 -m pytest -q -p no:cacheprovider tests
python3 - <<'PY'
from pathlib import Path

p = Path("linkwalk/parts.py")
s = p.read_text()
p.write_text(s[:s.index("def split")] + '''def split(address):
    """A part that isn't there is None. The path is always there, but can be empty."""
    return Parts(*PATTERN.fullmatch(address).groups())


def join(p):
    text = "" if p.scheme is None else f"{p.scheme}:"
    if p.host is not None:
        text += f"//{p.host}"
    text += p.path
    if p.query is not None:
        text += f"?{p.query}"
    if p.fragment is not None:
        text += f"#{p.fragment}"
    return text


def without_dots(path):
    root = path.startswith("/")
    segments = path.split("/")[1 if root else 0:]
    out = []
    for segment in segments:
        if segment == "..":
            out[-1:] = []
        elif segment != ".":
            out.append(segment)
    if segments[-1] in (".", ".."):
        out.append("")
    return "/" * root + "/".join(out)
''')
Path("linkwalk/resolve.py").write_text('''"""Where a link leads."""
from .parts import join, split, without_dots


def resolve(base, reference):
    b, r = split(base), split(reference)
    if r.scheme is not None:
        return join(r._replace(path=without_dots(r.path)))
    r = r._replace(scheme=b.scheme)
    if r.host is not None:
        return join(r._replace(path=without_dots(r.path)))
    r = r._replace(host=b.host)
    if not r.path:
        return join(r._replace(path=b.path, query=b.query if r.query is None else r.query))
    if r.path.startswith("/"):
        path = r.path
    elif b.host is not None and not b.path:
        path = "/" + r.path
    else:
        path = b.path[:b.path.rfind("/") + 1] + r.path
    return join(r._replace(path=without_dots(path)))
''')
Path("linkwalk/normal.py").write_text('''"""The normal form of an address."""
import re

from .parts import join, split, without_dots

UNRESERVED = re.compile(r"[A-Za-z0-9._~-]")
PORTS = {"http": "80", "https": "443"}


def codes(text):
    """Percent codes in upper case, and only as many as necessary."""
    def one(m):
        c = chr(int(m[1], 16))
        return c if UNRESERVED.fullmatch(c) else m[0].upper()
    return None if text is None else re.sub(r"%([0-9A-Fa-f]{2})", one, text)


def normalize(address):
    p = split(address)
    scheme = p.scheme and p.scheme.lower()
    host = p.host and p.host.lower()
    if host:
        name, colon, port = host.rpartition(":")
        if colon and port in ("", PORTS.get(scheme)):
            host = name
    path = without_dots(codes(p.path))
    if host is not None and not path:
        path = "/"
    return join(p._replace(scheme=scheme, host=host, path=path, query=codes(p.query), fragment=codes(p.fragment)))


def page(address):
    """The normal form without the fragment: the same for the same page."""
    return join(split(normalize(address))._replace(fragment=None))
''')
p = Path("linkwalk/walk.py")
s = p.read_text()
p.write_text(s.replace("from .normal import normalize\n", "from .normal import page as page_of\n").replace("normalize(", "page_of("))
PY
python3 -m pytest -q -p no:cacheprovider tests
python3 -c "
from linkwalk import resolve, normalize
print(resolve('http://quay.example/list?page=1', '?page=2'), resolve('http://quay.example/a/b', '../../x'), normalize('http://quay.example/a%2fb'))"
