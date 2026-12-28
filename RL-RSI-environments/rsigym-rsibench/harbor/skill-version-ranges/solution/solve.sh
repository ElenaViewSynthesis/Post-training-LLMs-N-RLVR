#!/bin/bash
set -euo pipefail
cd /home/user/berth
cat README.md docs/versions.md berth/*.py
python3 -m pytest -q -p no:cacheprovider tests
python3 - <<'PY'
from pathlib import Path

p = Path("berth/version.py")
s = p.read_text()
start, end = s.index("PATTERN ="), s.index("def compare")
p.write_text(s[:start] + '''NUMBER = r"(0|[1-9][0-9]*)"
PATTERN = re.compile(rf"{NUMBER}\\.{NUMBER}\\.{NUMBER}(?:-([a-z0-9A-Z.-]+))?(?:\\+([a-z0-9A-Z.-]+))?")


def identifier(text):
    """Digits only is lower than anything else, and is compared as a number."""
    return (0, int(text), "") if text.isdigit() else (1, 0, text)


class Version:
    def __init__(self, text):
        m = PATTERN.fullmatch(text)
        if not m:
            raise ValueError(f"not a version: {text!r}")
        self.text = text
        self.core = tuple(int(n) for n in m.group(1, 2, 3))
        self.prerelease = m[4].split(".") if m[4] else []
        build = m[5].split(".") if m[5] else []
        if "" in self.prerelease + build or any(i.isdigit() and i != "0" and i[0] == "0" for i in self.prerelease):
            raise ValueError(f"not a version: {text!r}")

    @property
    def key(self):
        """Sorts versions from low to high. Build data doesn't count."""
        return self.core, not self.prerelease, [identifier(i) for i in self.prerelease]


''' + s[end:])

p = Path("berth/ranges.py")
s = p.read_text()
old = "    return (major, minor + 1, 0) if sign == \"~\" else (major + 1, 0, 0)\n"
new = '''    if sign == "~" or (major == 0 and minor > 0):
        return major, minor + 1, 0
    return (major + 1, 0, 0) if major else (0, 0, patch + 1)
'''
assert old in s
s = s.replace(old, new).replace("major, minor, _ = core", "major, minor, patch = core")
s = s[:s.index("def satisfies")] + '''def allowed(version, conditions):
    """A prerelease has to be asked for."""
    return not version.prerelease or any(w.prerelease and w.core == version.core for _, w in conditions)


def satisfies(version, text):
    version = Version(version)
    return any(allowed(version, conditions) and all(fits(version, *c) for c in conditions) for conditions in parse(text))
'''
p.write_text(s)
PY
python3 -m pytest -q -p no:cacheprovider tests
python3 -c "
from berth import best
print(best(['1.0.0-rc.9', '1.0.0-rc.10'], '^1.0.0-rc.1'), best(['0.4.3', '0.5.0'], '^0.4.2'), best(['1.8.1', '2.0.0-beta.1'], '^1.2.0'))"
