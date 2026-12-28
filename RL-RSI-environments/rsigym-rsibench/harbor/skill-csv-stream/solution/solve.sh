#!/bin/bash
set -euo pipefail
cd /home/user/ledgerline
cat README.md docs/format.md ledgerline/*.py
python3 -m pytest -q -p no:cacheprovider tests
cat > ledgerline/reader.py <<'PY'
"""Reads records from text that arrives in pieces."""

START, PLAIN, QUOTED, CLOSED = "start of a field", "plain field", "quoted field", "after a closing quote"


class Reader:
    """Looks at one character after the other, so it makes no difference where the text is cut."""

    def __init__(self, delimiter=","):
        self.delimiter = delimiter
        self.state = START
        self.fields = []
        self.field = []
        self.held = False           # a carriage return: a line end if a line feed follows
        self.count = 0

    def feed(self, piece):
        done = []
        for c in piece:
            if self.held:
                self.held = False
                if c != "\n":
                    self.add("\r")
            if self.state == QUOTED:
                if c == '"':
                    self.state = CLOSED
                else:
                    self.field.append(c)
            elif c == '"' and self.state == START:
                self.state = QUOTED
            elif c == '"' and self.state == CLOSED:
                self.field.append(c)
                self.state = QUOTED
            elif c == "\r":
                self.held = True
            elif c == "\n":
                done.append(self.end())
            elif c == self.delimiter:
                self.next_field()
            else:
                self.add(c)
        return done

    def close(self):
        if self.held:
            self.held = False
            self.add("\r")
        if self.state == QUOTED:
            self.fail("the quoted field doesn't end")
        return [self.end()] if self.fields or self.state != START else []

    def add(self, c):
        if self.state == CLOSED:
            self.fail(f"{c!r} after a closing quote")
        self.state = PLAIN
        self.field.append(c)

    def next_field(self):
        self.fields.append("".join(self.field))
        self.field = []
        self.state = START

    def end(self):
        self.next_field()
        fields, self.fields = self.fields, []
        self.count += 1
        return fields

    def fail(self, what):
        raise ValueError(f"record {self.count + 1}: {what}")
PY
sed -i "s/    if delimiter in text or '\"' in text:/    if any(c in text for c in (delimiter, '\"', \"\\\\r\", \"\\\\n\")):/" ledgerline/writer.py
grep -n "if any" ledgerline/writer.py
python3 -m pytest -q -p no:cacheprovider tests
python3 -c "
from ledgerline import Reader, write
r = Reader()
for p in ('a,\"b\"', '\"c\"\r', '\n'): print(r.feed(p))
print(r.close(), repr(write([['a\rb', 'c\nd']])))"
