"""The grader of terminal tasks that name their deliverables, and what is collected for it. Whole tasks: tools/skill_envs.py check."""
import io
import json
import subprocess
import tarfile
import tomllib

import pytest

from rsi_upstream.export import export_harbor, terminal_grade
from rsi_upstream.schema import Provenance, TaskBundle


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A place for the archive, and two deliverables as they were at the beginning."""
    monkeypatch.setattr(terminal_grade, "STATE", tmp_path / "state.tar")
    (tmp_path / "app/old").mkdir(parents=True)
    (tmp_path / "app/old/note.txt").write_text("original")
    (tmp_path / "report.json").write_text("original")
    (tmp_path / "secret.txt").write_text("not a deliverable")
    return tmp_path


def pack(box, *members):
    """members: (path under the box, content) or (path, kind of link, target)"""
    with tarfile.open(box / "state.tar", "w") as tar:
        for path, what, *target in members:
            m = tarfile.TarInfo(str(box / path)[1:])
            if target:
                m.type, m.linkname = what, target[0]
                tar.addfile(m)
            else:
                m.size, m.mode = len(what), 0o4755 if path.endswith(".sh") else 0o600
                tar.addfile(m, io.BytesIO(what))


def restore(box):
    return terminal_grade.restore([str(box / "app"), str(box / "report.json")])


def test_deliverables_replace_the_originals(box):
    pack(box, ("app/new/run.sh", b"run"), ("app/data.txt", b"data"))
    assert restore(box) == []
    assert sorted(p.relative_to(box).as_posix() for p in box.rglob("*") if p.is_file()) == ["app/data.txt", "app/new/run.sh", "secret.txt", "state.tar"]
    # Everybody may read them, nobody gets special rights, and what the agent deleted is gone.
    assert (box / "app/new/run.sh").stat().st_mode & 0o7777 == 0o755 and (box / "app/data.txt").stat().st_mode & 0o7777 == 0o644


def test_links_and_other_paths_stay_out(box):
    pack(box, ("app/link", tarfile.SYMTYPE, "/etc"), ("app/link/x", b"x"), ("report.json", tarfile.LNKTYPE, str(box / "secret.txt")[1:]), ("app/pipe", tarfile.FIFOTYPE, ""),
         ("secret.txt", b"changed"), ("app/../secret.txt", b"changed"), ("application/x", b"x"))
    left_out = restore(box)
    assert len(left_out) == 6 and (box / "secret.txt").read_text() == "not a deliverable"
    assert (box / "app/link/x").read_text() == "x" and not (box / "app/link").is_symlink()
    assert not (box / "report.json").exists() and not (box / "application").exists()


def test_too_much_is_refused(box, monkeypatch):
    monkeypatch.setattr(terminal_grade, "MAX_BYTES", 10)
    pack(box, ("app/a", b"123456"), ("app/b", b"123456"))
    with pytest.raises(ValueError):
        restore(box)


def test_only_the_named_files_are_collected(tmp_path):
    root = tmp_path / "container"
    for name in ("home/user/out", "logs", "etc"):
        (root / name).mkdir(parents=True)
    (root / "home/user/out/a b.txt").write_text("a")
    (root / "home/user/private.txt").write_text("p")
    names = [f"{root}/home/user/out", f"{root}/home/user/missing.json"]
    export_harbor([TaskBundle("t", "terminal", "Do it.", {"workdir": "/home/user", "setup": ["true"]}, {"final_test": "", "deliverables": names}, Provenance("test"), {"script": "true"})], tmp_path / "out")
    toml = tomllib.loads((tmp_path / "out/t/task.toml").read_text())
    assert toml["verifier"]["environment_mode"] == "separate" and json.loads((tmp_path / "out/t/tests/deliverables.json").read_text()) == names
    subprocess.run(["bash", "-c", toml["verifier"]["collect"][0]["command"].replace("/logs/", f"{root}/logs/")], check=True)
    with tarfile.open(root / "logs/artifacts/state.tar") as tar:
        assert [f"/{m.name.lstrip('./')}" for m in tar if m.isreg()] == [f"{root}/home/user/out/a b.txt"]
