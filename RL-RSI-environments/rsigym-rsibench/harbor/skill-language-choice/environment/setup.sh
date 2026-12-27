mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/tidemark
mkdir -p /home/user/tidemark/{tidemark,tests,docs}
cd /home/user/tidemark
cat > README.md <<'MD'
# Tidemark

Serves small sites in several languages. Python 3, no dependencies.

```python
from tidemark import App, Catalog

catalog = Catalog({"en": {"hello": "Hello"}, "da": {"hello": "Hej"}}, default="en")
app = App(catalog, {"/": "hello"})
response = app.respond("/", {"Accept-Language": "da"})
response.status, response.headers["Content-Language"], response.body      # 200, "da", b"Hej"
```

- `Catalog(texts, default)`: the texts by language and key. The order of the languages is the order in which the site prefers them. A text that a language doesn't have comes from the default language.
- `App(catalog, pages)`: `pages` maps paths to keys. `respond(path, headers)` returns a `Response` with `status`, `headers` and `body` (bytes). The names of the request headers can be in upper or lower case.
- `Content-Language` is always the language that was chosen. How it is chosen: [docs/negotiation.md](docs/negotiation.md).
- Bodies of 200 bytes and more are compressed with gzip if the visitor's `Accept-Encoding` allows it. `gzip;q=0` means no, and so does a header without `gzip` or `*`.
MD
cat > CHANGELOG.md <<'MD'
# Changelog

## Unreleased

## 1.3.0

- Bodies of 200 bytes and more are compressed.

## 1.2.0

- Texts that a language doesn't have come from the default language.
MD
cat > docs/negotiation.md <<'MD'
# Which language a visitor gets

`Accept-Language` is a list of entries, separated by commas. An entry is a language and, if the visitor likes, a weight, as in `da, en-GB;q=0.8, *;q=0.1`. The weight is a number from 0 to 1 with at most three digits after the point. Without a weight it is 1. Spaces around commas, semicolons and entries don't matter. An entry with anything else as its weight is ignored, as if it weren't there.

1. The entries are tried one after the other. The highest weight comes first, and equal weights come in the order of the header.
2. If the site has the language of the entry, that is the answer. If not, the last part of the language is cut off, together with its hyphen, and the rest is tried, and so on. If the last part of the rest is a single letter or digit, it is cut off as well before the rest is tried. Only when nothing is left, it is the next entry's turn. So `zh-Hant-x-old` is tried as `zh-Hant-x-old`, `zh-Hant` and `zh`.
3. Upper and lower case don't matter. The answer is in the site's spelling.
4. A language with the weight 0 isn't wanted. It is never the answer to an entry, also not after something was cut off. This is only about exactly this language: `en;q=0` says nothing about `en-GB`.
5. `*` stands for all languages of the site that don't have an entry of their own. The answer is the first of them in the order of the site.
6. When no entry has an answer, or there is no header, the visitor gets the default language of the site, wanted or not.
MD
cat > tidemark/__init__.py <<'PY'
from .app import App, Response
from .catalog import Catalog

__all__ = ["App", "Catalog", "Response"]
__version__ = "1.3.0"
PY
cat > tidemark/catalog.py <<'PY'
"""The texts of a site."""


class Catalog:
    """texts: {language: {key: text}}, the languages in the order in which the site prefers them."""

    def __init__(self, texts, default):
        if default not in texts:
            raise ValueError(f"no texts in the default language {default!r}")
        self.texts = texts
        self.default = default

    @property
    def languages(self):
        return list(self.texts)

    def text(self, language, key):
        """The text in this language, or else in the default language."""
        texts = self.texts[language]
        return texts[key] if key in texts else self.texts[self.default][key]
PY
cat > tidemark/headers.py <<'PY'
"""Reading request headers."""


def get(headers, name):
    """The value of a header, whatever case its name is in, or None."""
    for key, value in (headers or {}).items():
        if key.lower() == name.lower():
            return value
    return None


def weighted_list(value):
    """The entries of a header such as "a, b;q=0.5" as (name, weight), the best first."""
    entries = []
    for part in value.split(","):
        name, *parameters = [p.strip() for p in part.split(";")]
        weight = 1.0
        for p in parameters:
            key, _, number = p.partition("=")
            if key.strip().lower() == "q":
                try:
                    weight = float(number)
                except ValueError:
                    weight = 0.0
        if name and weight > 0:
            entries.append((name, weight))
    return sorted(entries, key=lambda e: (e[1], e[0]), reverse=True)
PY
cat > tidemark/languages.py <<'PY'
"""Which language a visitor gets, see docs/negotiation.md."""
from .headers import weighted_list


def choose(header, available, default):
    """header: Accept-Language or None. available: the languages of the site in its order."""
    if not header:
        return default
    site = {language.lower(): language for language in available}
    wanted = [name.lower() for name, _ in weighted_list(header)]
    for name in wanted:
        if name in site:
            return site[name]
    for name in wanted:
        if name == "*":
            return available[0]
        short = name.split("-")[0]
        if short in site:
            return site[short]
    return default
PY
cat > tidemark/encodings.py <<'PY'
"""Whether a body is compressed."""
from .headers import weighted_list

SMALLEST = 200


def choose(header, size):
    """"gzip" or None."""
    if size < SMALLEST or not header:
        return None
    names = [name.lower() for name, _ in weighted_list(header)]
    return "gzip" if "gzip" in names or "*" in names else None
PY
cat > tidemark/app.py <<'PY'
"""Answers requests."""
import gzip
from collections import namedtuple

from . import encodings, languages
from .headers import get

Response = namedtuple("Response", "status headers body")


class App:
    def __init__(self, catalog, pages):
        self.catalog = catalog
        self.pages = pages

    def respond(self, path, headers=None):
        language = languages.choose(get(headers, "Accept-Language"), self.catalog.languages, self.catalog.default)
        answer = {"Content-Type": "text/plain; charset=utf-8", "Content-Language": language, "Vary": "Accept-Language, Accept-Encoding"}
        if path not in self.pages:
            return Response(404, answer, b"")
        body = self.catalog.text(language, self.pages[path]).encode()
        encoding = encodings.choose(get(headers, "Accept-Encoding"), len(body))
        if encoding == "gzip":
            answer["Content-Encoding"] = "gzip"
            body = gzip.compress(body, mtime=0)
        return Response(200, answer, body)
PY
cat > tests/test_tidemark.py <<'PY'
import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tidemark import App, Catalog  # noqa: E402

TEXTS = {"en": {"hello": "Hello", "long": "word " * 60}, "da": {"hello": "Hej"}, "pt": {"hello": "Olá"}}


@pytest.fixture
def app():
    return App(Catalog(TEXTS, "en"), {"/": "hello", "/long": "long"})


def language(app, header):
    return app.respond("/", {"Accept-Language": header}).headers["Content-Language"]


def test_language_of_the_visitor(app):
    assert app.respond("/", {"accept-language": "da"})[::2] == (200, "Hej".encode())
    assert language(app, "da;q=0.3, pt;q=0.7") == "pt"
    assert language(app, "PT") == "pt"
    assert language(app, "da-DK") == "da"


def test_default_language(app):
    assert app.respond("/").headers["Content-Language"] == "en"
    assert language(app, "fi, sv;q=0.5") == "en"


def test_missing_text_comes_from_the_default_language(app):
    r = app.respond("/long", {"Accept-Language": "da"})
    assert r.headers["Content-Language"] == "da" and r.body.startswith(b"word ")


def test_unknown_page(app):
    assert app.respond("/nowhere").status == 404


@pytest.mark.parametrize("header, compressed", [("gzip", True), ("br, gzip;q=0.5", True), ("*", True), ("gzip;q=0", False), ("br", False), (None, False)])
def test_compression(app, header, compressed):
    r = app.respond("/long", {"Accept-Encoding": header} if header else {})
    assert (r.headers.get("Content-Encoding") == "gzip") == compressed
    assert (gzip.decompress(r.body) if compressed else r.body) == ("word " * 60).encode()


def test_small_bodies_are_not_compressed(app):
    assert "Content-Encoding" not in app.respond("/", {"Accept-Encoding": "gzip"}).headers
PY
