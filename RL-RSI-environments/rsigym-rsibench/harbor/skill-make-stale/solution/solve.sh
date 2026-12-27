#!/bin/bash
set -euo pipefail
cd /home/user/gauge
cat docs/BUILD.md Makefile
make || true
grep -n '#include "' src/*.c include/*.h
cat > Makefile <<'MAKE'
CC = gcc
CFLAGS = -Wall -O1
CPPFLAGS = -Iinclude -Ibuild -MMD -MP
OBJECTS = build/main.o build/convert.o build/version.o

all: build/gauge

build/gauge: $(OBJECTS)
	$(CC) -o $@ $(OBJECTS)

build/%.o: src/%.c | build
	$(CC) $(CFLAGS) $(CPPFLAGS) -c -o $@ $<

# Has to exist before the compiler can say who includes it.
build/convert.o: build/table.inc

build/version.o: CPPFLAGS += -DVERSION='"$(shell cat VERSION)"'
build/version.o: VERSION

build/table.inc: tools/gen_table.py data/points.csv | build
	python3 tools/gen_table.py data/points.csv > $@

build:
	mkdir -p $@

clean:
	rm -rf build

-include $(OBJECTS:.o=.d)

.PHONY: all clean
.DELETE_ON_ERROR:
MAKE
make -j8
build/gauge 132
make
touch include/units.h
make
make clean
