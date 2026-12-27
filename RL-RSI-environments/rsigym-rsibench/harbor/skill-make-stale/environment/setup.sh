mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/gauge
mkdir -p /home/user/gauge/{include,src,tools,data,docs}
cd /home/user/gauge
echo 1.4.2 > VERSION
printf 'counts,milli\n0,0\n256,1250\n512,2600\n1024,5400\n' > data/points.csv
cat > include/units.h <<'C'
#ifndef UNITS_H
#define UNITS_H
/* Thousandths in one unit of the display. */
#define MILLI 1000
#endif
C
cat > include/calib.h <<'C'
#ifndef CALIB_H
#define CALIB_H
#include "units.h"
/* What the sensor shows without any load. */
#define OFFSET_COUNTS 4
#endif
C
cat > include/gauge.h <<'C'
#ifndef GAUGE_H
#define GAUGE_H
struct reading { int whole, milli; };
struct reading convert(int counts);
const char *version(void);
#endif
C
cat > src/main.c <<'C'
#include "gauge.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>

int main(int count, char **words)
{
    if (count != 2) {
        fputs("usage: gauge <counts> | --version\n", stderr);
        return 2;
    }
    if (strcmp(words[1], "--version") == 0) {
        puts(version());
        return 0;
    }
    struct reading r = convert(atoi(words[1]));
    printf("%d.%03d\n", r.whole, r.milli);
    return 0;
}
C
cat > src/convert.c <<'C'
#include "calib.h"
#include "gauge.h"
#include "table.inc"

/* Straight lines between the points of the table. */
struct reading convert(int counts)
{
    int last = sizeof TABLE / sizeof TABLE[0] - 1, i = 1, x = counts - OFFSET_COUNTS;
    while (i < last && x > TABLE[i].counts)
        i++;
    int run = TABLE[i].counts - TABLE[i - 1].counts, rise = TABLE[i].milli - TABLE[i - 1].milli;
    int milli = TABLE[i - 1].milli + (x - TABLE[i - 1].counts) * rise / run;
    struct reading r = { milli / MILLI, milli % MILLI };
    return r;
}
C
cat > src/version.c <<'C'
#include "gauge.h"

/* VERSION comes from the file VERSION, as a string. */
const char *version(void)
{
    return VERSION;
}
C
cat > tools/gen_table.py <<'PY'
"""gen_table.py <points.csv>: writes the table for src/convert.c to standard output."""
import csv
import sys

last = -1
print("static const struct { int counts, milli; } TABLE[] = {")
with open(sys.argv[1], newline="") as f:
    for row in csv.DictReader(f):
        counts, milli = int(row["counts"]), int(row["milli"])
        if counts <= last:
            sys.exit(f"{sys.argv[1]}: {counts} counts can't follow {last}")
        last = counts
        print(f"    {{{counts}, {milli}}},", flush=True)
print("};")
PY
cat > docs/BUILD.md <<'MD'
# What the build has to do

1. `make` builds the program `build/gauge`. Everything it creates is inside `build/`.
2. `build/table.inc` is what `tools/gen_table.py` makes of `data/points.csv`. When one of the two changes, the next `make` creates it again and rebuilds the objects that include it, and no others.
3. When a header in `include/` changes, the next `make` rebuilds exactly the objects that include it, directly or through another header. This also goes for headers that sources start to include later.
4. The text of `VERSION` is compiled into `version.o` as the macro `VERSION`. When the file changes, the next `make` rebuilds `version.o` and no other object.
5. When nothing has changed, `make` runs no command.
6. `make -j8` works in a fresh copy of the folder.
7. When the generator fails, `make` fails too, and there is no `build/table.inc` afterwards.
8. `make clean` removes `build/` and nothing else.
MD
cat > Makefile <<'MAKE'
CC = gcc
CFLAGS = -Wall -O1 -Iinclude -Ibuild -DVERSION='"$(shell cat VERSION)"'

all: table build/gauge

build/gauge: build/main.o build/convert.o build/version.o
	$(CC) -o $@ $^

build/%.o: src/%.c
	mkdir build
	$(CC) $(CFLAGS) -c -o $@ $<

table:
	python3 tools/gen_table.py data/points.csv > build/table.inc

clean:
	rm -rf build data
MAKE
