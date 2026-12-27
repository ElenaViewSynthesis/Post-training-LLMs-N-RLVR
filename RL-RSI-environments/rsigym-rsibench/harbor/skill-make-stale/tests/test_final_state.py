import hashlib, os, shutil, subprocess
from pathlib import Path

import pytest

GAUGE = Path("/home/user/gauge")
FILES = "066193389cb038859946e2be7000c0a82f27eed987f4fb1f302aa50ad83fb8fb"


def copy(tmp_path, name="gauge"):
    d = tmp_path / name
    shutil.copytree(GAUGE, d, ignore=lambda folder, names: ["build"] if Path(folder) == GAUGE else [])
    for p in [d, *d.rglob("*")]:
        p.chmod(0o777 if p.is_dir() else 0o666)
    return d


def make(d, *args):
    return subprocess.run(["make", *args], cwd=d, capture_output=True, text=True, timeout=120)


def build(d, *args):
    p = make(d, *args)
    assert p.returncode == 0, (p.stdout + p.stderr)[-900:]


def shows(d, argument):
    return subprocess.run([str(d / "build/gauge"), argument], capture_output=True, text=True, timeout=20).stdout.strip()


def products(d):
    """When the program, the table and the objects were written."""
    return {p.name: p.stat().st_mtime_ns for p in (d / "build").iterdir() if p.suffix in (".o", ".inc") or p.name == "gauge"}


def rebuilt(d, name=None, old=None, new=None):
    """What `make` writes again after a change. All files are made older first, so that nobody has to wait."""
    for p in [d, *d.rglob("*")]:
        os.utime(p, ns=(p.stat().st_atime_ns - 10**11, p.stat().st_mtime_ns - 10**11))
    if name:
        text = (d / name).read_text()
        assert old in text
        (d / name).write_text(text.replace(old, new))
    before = products(d)
    build(d)
    after = products(d)
    return sorted(n for n in after if before.get(n) != after[n])


def others(d):
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file() and p.relative_to(d).parts[0] != "build"}


def test_parallel_builds_of_fresh_copies(tmp_path):
    for i in range(3):
        d = copy(tmp_path, f"copy{i}")
        before = others(d)
        build(d, "-j8")
        assert [shows(d, a) for a in ("132", "516", "--version")] == ["0.625", "2.600", "1.4.2"]
        assert others(d) == before


def test_second_make_does_nothing(tmp_path):
    d = copy(tmp_path)
    build(d)
    assert rebuilt(d) == []
    assert make(d, "-q").returncode == 0


@pytest.mark.parametrize("header, old, new, objects, reading", [
    ("units.h", "MILLI 1000", "MILLI 100", ["convert.o", "gauge"], "6.025"),
    ("calib.h", "OFFSET_COUNTS 4", "OFFSET_COUNTS 0", ["convert.o", "gauge"], "0.644"),
    ("gauge.h", "struct reading {", "/* seen */ struct reading {", ["convert.o", "gauge", "main.o", "version.o"], "0.625")])
def test_a_header_changes(tmp_path, header, old, new, objects, reading):
    d = copy(tmp_path)
    build(d)
    assert rebuilt(d, f"include/{header}", old, new) == objects
    assert shows(d, "132") == reading


def test_a_source_starts_to_include_a_header(tmp_path):
    d = copy(tmp_path)
    build(d)
    assert rebuilt(d, "src/main.c", '#include "gauge.h"', '#include "gauge.h"\n#include "units.h"') == ["gauge", "main.o"]
    assert rebuilt(d, "include/units.h", "MILLI 1000", "MILLI 100") == ["convert.o", "gauge", "main.o"]


def test_the_version_changes(tmp_path):
    d = copy(tmp_path)
    build(d)
    assert rebuilt(d, "VERSION", "1.4.2", "1.5.0") == ["gauge", "version.o"]
    assert shows(d, "--version") == "1.5.0"


@pytest.mark.parametrize("name, old, new, reading", [("data/points.csv", "256,1250", "256,1500", "0.750"), ("tools/gen_table.py", "last = -1", "last = -2", "0.625")])
def test_the_table_changes(tmp_path, name, old, new, reading):
    d = copy(tmp_path)
    build(d)
    assert rebuilt(d, name, old, new) == ["convert.o", "gauge", "table.inc"]
    assert shows(d, "132") == reading


def test_the_generator_fails(tmp_path):
    d = copy(tmp_path)
    build(d)
    points = (d / "data/points.csv").read_text()
    (d / "data/points.csv").write_text(points.replace("512,2600", "12,2600"))
    os.utime(d / "data/points.csv", ns=(2 * 10**18, 2 * 10**18))
    assert make(d).returncode != 0 and not (d / "build/table.inc").exists()
    (d / "data/points.csv").write_text(points)
    build(d)
    assert shows(d, "516") == "2.600"


def test_clean_removes_only_the_build(tmp_path):
    d = copy(tmp_path)
    build(d)
    (d / "notes.txt").write_text("mine")
    before = others(d)
    build(d, "clean")
    assert not (d / "build").exists() and others(d) == before


def test_other_files_are_unchanged():
    h = hashlib.sha256()
    for p in sorted(p for p in GAUGE.rglob("*") if p.is_file() and p.relative_to(GAUGE).parts[0] not in ("build", "Makefile")):
        h.update(p.relative_to(GAUGE).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    assert h.hexdigest() == FILES
