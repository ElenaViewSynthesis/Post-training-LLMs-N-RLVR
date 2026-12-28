mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/ledgerline
mkdir -p /home/user/ledgerline/{ledgerline,docs,tests}
cd /home/user/ledgerline
cat > README.md <<'MD'
# Ledgerline

- `Reader(delimiter=",")`: `feed(piece)` takes the next piece of text and returns the list of the records that are complete now. `close()` says that there is no more, and returns what is left, a list of one record or none. A record is a list of strings.
- `write(records, delimiter=",")`: the text for a list of records
- `totals(pieces)`: reads pieces of a file whose first record is `account,cents,note` and returns the sum of the cents by account

The format is described in docs/format.md.
MD
cat > docs/format.md <<'MD'
# The format

1. A record ends with a line feed, or with a carriage return and a line feed. A carriage return without a line feed behind it is an ordinary character. The last record may lack its line end; a line end at the end of the file doesn't start another record.
2. Fields are separated by the delimiter. Spaces are part of the field.
3. A field that starts with a quote (`"`) is quoted: everything up to the closing quote belongs to it, delimiters and line ends too. Two quotes in a row stand for one quote.
4. After the closing quote comes a delimiter, the end of the record or the end of the file. Anything else is an error.
5. A quote in a field that doesn't start with one is an ordinary character.
6. An empty line is a record with one empty field.

## Reader

- It makes no difference where the input is cut, also between the two characters of a line end or between two quotes.
- `feed` returns a record as soon as its line end has arrived.
- Errors are a `ValueError` whose text contains `record N`, where the first record is number 1. This goes for rule 4 and for a file that ends inside of a quoted field. Records before the error that were complete within the same piece may be lost.

## Writer

- Every record ends with a carriage return and a line feed.
- A field is quoted if it contains the delimiter, a quote, a carriage return or a line feed, and only then.
MD
cat > ledgerline/__init__.py <<'PY'
from .reader import Reader
from .totals import totals
from .writer import write

__all__ = ["Reader", "totals", "write"]
PY
cat > ledgerline/reader.py <<'PY'
"""Reads records from text that arrives in pieces."""


class Reader:
    def __init__(self, delimiter=","):
        self.delimiter = delimiter
        self.rest = ""
        self.count = 0

    def feed(self, piece):
        lines = (self.rest + piece).split("\n")
        self.rest = lines.pop()
        return [self.record(line.rstrip("\r")) for line in lines]

    def close(self):
        rest, self.rest = self.rest, ""
        return [self.record(rest)] if rest else []

    def record(self, line):
        self.count += 1
        fields, field, quoted = [], "", False
        for c in line:
            if c == '"':
                quoted = not quoted
            elif c == self.delimiter and not quoted:
                fields.append(field)
                field = ""
            else:
                field += c
        if quoted:
            raise ValueError(f"record {self.count}: the quoted field doesn't end")
        return fields + [field]
PY
cat > ledgerline/writer.py <<'PY'
"""Writes records."""


def field(text, delimiter):
    if delimiter in text or '"' in text:
        return '"' + text.replace('"', '""') + '"'
    return text


def write(records, delimiter=","):
    return "".join(delimiter.join(field(f, delimiter) for f in r) + "\r\n" for r in records)
PY
cat > ledgerline/totals.py <<'PY'
"""Sums of a booking file."""
from .reader import Reader


def totals(pieces):
    reader, sums, header = Reader(), {}, None

    def add(records):
        nonlocal header
        for r in records:
            if header is None:
                header = r
                if header != ["account", "cents", "note"]:
                    raise ValueError(f"wrong columns: {header}")
            else:
                sums[r[0]] = sums.get(r[0], 0) + int(r[1])
    for piece in pieces:
        add(reader.feed(piece))
    add(reader.close())
    return sums
PY
cat > tests/test_ledgerline.py <<'PY'
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ledgerline import Reader, totals, write  # noqa: E402


def read(*pieces, **options):
    reader = Reader(**options)
    return [r for p in pieces for r in reader.feed(p)] + reader.close()


def test_read():
    assert read("a,b\r\n1,2\n") == [["a", "b"], ["1", "2"]]
    assert read("a;'b';\"c;d\"", delimiter=";") == [["a", "'b'", "c;d"]]
    assert read("a,", "b\nc") == [["a", "b"], ["c"]]
    assert read("a\n\nb\n") == [["a"], [""], ["b"]]


def test_unfinished_quote():
    with pytest.raises(ValueError, match="record 2"):
        read('a\n"b')


def test_write():
    assert write([["a", "b,c"], ['say "hi"', ""]]) == 'a,"b,c"\r\n"say ""hi""",\r\n'


def test_totals():
    assert totals(["account,cents,note\nrent,", "-500,\nfood,20,x\nrent,1,\n"]) == {"rent": -499, "food": 20}
PY
