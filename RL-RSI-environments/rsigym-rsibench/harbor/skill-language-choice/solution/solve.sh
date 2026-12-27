#!/bin/bash
set -euo pipefail
cd /home/user/tidemark
cat README.md docs/negotiation.md CHANGELOG.md
cat tidemark/headers.py tidemark/languages.py tidemark/encodings.py
grep -rn weighted_list tidemark
python3 -m pytest -q -p no:cacheprovider tests
python3 - <<'PY'
from pathlib import Path

p = Path("tidemark/headers.py")
s = p.read_text()
s = s[:s.index("def weighted_list")] + '''WEIGHT = re.compile(r"0(\\.\\d{0,3})?|1(\\.0{0,3})?")


def weighted_list(value):
    """The entries of a header such as "a, b;q=0.5" as (name, weight): the highest weight first, equal weights in
    the order of the header. An entry whose weight isn't a number from 0 to 1 is left out."""
    entries = []
    for part in value.split(","):
        name, *parameters = [p.strip() for p in part.split(";")]
        weight = "1"
        for p in parameters:
            key, _, number = p.partition("=")
            if key.strip().lower() == "q":
                weight = number.strip()
        if name and WEIGHT.fullmatch(weight):
            entries.append((name, float(weight)))
    return sorted(entries, key=lambda e: -e[1])
'''
p.write_text(s.replace('"""Reading request headers."""\n', '"""Reading request headers."""\nimport re\n'))

p = Path("tidemark/encodings.py")
s = p.read_text()
p.write_text(s.replace("for name, _ in weighted_list(header)]", "for name, weight in weighted_list(header) if weight > 0]"))

p = Path("tidemark/languages.py")
s = p.read_text()
p.write_text(s[:s.index("def choose")] + '''def shorter(name):
    """The language without its last part, and without a single letter or digit that is last then. "" if nothing is left."""
    parts = name.split("-")[:-1]
    while parts and len(parts[-1]) == 1:
        parts.pop()
    return "-".join(parts)


def choose(header, available, default):
    """header: Accept-Language or None. available: the languages of the site in its order."""
    entries = [(name.lower(), weight) for name, weight in weighted_list(header or "")]
    named = {name for name, _ in entries}
    unwanted = {name for name, weight in entries if weight == 0}
    site = {language.lower(): language for language in available}
    for name, weight in entries:
        if weight == 0:
            continue
        if name == "*":
            for language in available:
                if language.lower() not in named:
                    return language
            continue
        while name:
            if name in site and name not in unwanted:
                return site[name]
            name = shorter(name)
    return default
''')

p = Path("CHANGELOG.md")
p.write_text(p.read_text().replace("## Unreleased\n", "## Unreleased\n\n- The language is chosen as docs/negotiation.md says: order, shortened languages, weight 0 and `*`.\n", 1))
PY
python3 -m pytest -q -p no:cacheprovider tests
python3 - <<'PY'
from tidemark.languages import choose
print(choose("pt-BR, en;q=0.5", ["en", "pt"], "en"), choose("de;q=0, *", ["de", "en"], "en"), choose("da, nb", ["nb", "da"], "nb"))
PY
