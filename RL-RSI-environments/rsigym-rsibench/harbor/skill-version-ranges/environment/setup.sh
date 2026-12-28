mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/berth
mkdir -p /home/user/berth/{berth,docs,tests}
cd /home/user/berth
cat > README.md <<'MD'
# Berth

- `compare(a, b)`: -1, 0 or 1, if version `a` is lower than, equal to or higher than `b`
- `satisfies(version, range)`: whether the version is in the range
- `best(versions, range)`: the highest version in the range as it was given, or `None`. Of several equal ones the first.

Text that is no version or no range raises `ValueError`. The rules are in docs/versions.md.
MD
cat > docs/versions.md <<'MD'
# Versions

A version is `MAJOR.MINOR.PATCH`, then maybe `-` and a prerelease, then maybe `+` and build data: `1.4.0-rc.2+linux.7`. The three numbers have no leading zeros. Prerelease and build data are one or more identifiers separated by dots, and an identifier is one or more ASCII letters, digits and hyphens. An identifier of the prerelease that has only digits has no leading zeros either.

## Order

1. MAJOR, MINOR and PATCH are compared as numbers, in this order.
2. A version with a prerelease is lower than the same version without one.
3. Two prereleases are compared identifier by identifier. Identifiers of digits only are compared as numbers, others as ASCII text, and digits only is lower than the others. If all identifiers of the shorter one are equal, the shorter one is lower.
4. Build data doesn't count.

# Ranges

A range is one or more alternatives separated by `||`; one of them has to fit. An alternative is one or more conditions separated by spaces; all of them have to fit. A condition is a full version with a sign directly in front of it:

- `=` or no sign: equal
- `<`, `<=`, `>`, `>=`
- `~1.4.2`: at least 1.4.2 and lower than 1.5.0
- `^1.4.2`: at least 1.4.2 and lower than the next version in which the first number that isn't 0 is higher. So `^1.4.2` ends before 2.0.0, `^0.4.2` before 0.5.0 and `^0.0.4` before 0.0.5. `^0.0.0` ends before 0.0.1.

A version with a prerelease only fits an alternative if one of its conditions names a prerelease of the same MAJOR.MINOR.PATCH. `>=1.4.0-rc.1` can give 1.4.0-rc.2, but not 1.5.0-rc.1, although that is higher.
MD
cat > berth/__init__.py <<'PY'
from .choose import best
from .ranges import satisfies
from .version import compare

__all__ = ["best", "compare", "satisfies"]
PY
cat > berth/version.py <<'PY'
"""Versions such as 1.4.0-rc.2+linux.7."""
import re

PATTERN = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([a-z0-9A-Z.-]+))?(?:\+([a-z0-9A-Z.-]+))?")


class Version:
    def __init__(self, text):
        m = PATTERN.fullmatch(text)
        if not m:
            raise ValueError(f"not a version: {text!r}")
        self.text = text
        self.core = tuple(int(n) for n in m.group(1, 2, 3))
        self.prerelease = m[4] or ""
        self.build = m[5] or ""

    @property
    def key(self):
        """Sorts versions from low to high."""
        return self.core, not self.prerelease, self.prerelease, self.build


def compare(a, b):
    a, b = Version(a).key, Version(b).key
    return (a > b) - (a < b)
PY
cat > berth/ranges.py <<'PY'
"""Ranges such as ">=1.4.0 <2.0.0 || ^3.1.0"."""
import re

from .version import Version

CONDITION = re.compile(r"(<=|>=|<|>|=|~|\^|)(\d.*)")


def upper(sign, core):
    """The first version that ~ or ^ leave out."""
    major, minor, _ = core
    return (major, minor + 1, 0) if sign == "~" else (major + 1, 0, 0)


def fits(version, sign, wanted):
    if sign in ("", "="):
        return version.key == wanted.key
    if sign == "<":
        return version.key < wanted.key
    if sign == "<=":
        return version.key <= wanted.key
    if sign == ">":
        return version.key > wanted.key
    if sign == ">=":
        return version.key >= wanted.key
    return version.key >= wanted.key and version.core < upper(sign, wanted.core)


def parse(text):
    """[[(sign, version), ...], ...]: the alternatives with their conditions."""
    alternatives = []
    for part in text.split("||"):
        conditions = []
        for word in part.split():
            m = CONDITION.fullmatch(word)
            if not m:
                raise ValueError(f"not a condition: {word!r}")
            conditions.append((m[1], Version(m[2])))
        if not conditions:
            raise ValueError(f"empty alternative in {text!r}")
        alternatives.append(conditions)
    return alternatives


def satisfies(version, text):
    version = Version(version)
    return any(all(fits(version, *c) for c in conditions) for conditions in parse(text))
PY
cat > berth/choose.py <<'PY'
"""Which version to install."""
from .ranges import satisfies
from .version import Version


def best(versions, text):
    found = [v for v in versions if satisfies(v, text)]
    return max(found, key=lambda v: Version(v).key, default=None)
PY
cat > tests/test_berth.py <<'PY'
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from berth import best, compare, satisfies  # noqa: E402


def test_compare():
    assert compare("1.10.0", "1.9.3") == 1 and compare("1.0.0-rc.1", "1.0.0") == -1 and compare("2.0.0", "2.0.0") == 0


def test_ranges():
    assert satisfies("1.9.0", "^1.4.2") and not satisfies("2.0.0", "^1.4.2")
    assert satisfies("1.4.9", "~1.4.2") and not satisfies("1.5.0", "~1.4.2")
    assert satisfies("3.0.0", ">=1.0.0 <2.0.0 || >=3.0.0")


def test_best():
    assert best(["1.2.0", "1.10.0", "1.9.0", "2.3.1"], "^1.0.0") == "1.10.0" and best(["1.5.2"], ">1.5.2") is None


@pytest.mark.parametrize("text", ["1.2", "v1.2.3", "", "1.2.3-"])
def test_no_version(text):
    with pytest.raises(ValueError):
        compare(text, "1.0.0")
PY
