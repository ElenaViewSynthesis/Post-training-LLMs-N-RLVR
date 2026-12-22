"""Terminal seeds: endless-terminals / tmax task directories.

Layout (shared by both projects): task.json (prompt/instruction, truth, axes),
test_initial_state.py, test_final_state.py, container.def (Apptainer) or Dockerfile, setup.sh.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from ..schema import Provenance, TaskBundle


def iter_task_dirs(root: str | Path) -> Iterator[Path]:
    for p in sorted(Path(root).rglob("task.json")):
        if (p.parent / "test_final_state.py").is_file():
            yield p.parent


def bundle_from_task_dir(tdir: str | Path, *, source: str, base_image: str = "ubuntu:22.04",
                         upstream_license: str | None = "Apache-2.0") -> TaskBundle:
    tdir = Path(tdir)
    meta = json.loads((tdir / "task.json").read_text())
    instruction = meta.get("instruction") or meta.get("prompt") or meta.get("description", "")
    setup = (tdir / "setup.sh").read_text() if (tdir / "setup.sh").is_file() else ""
    dockerfile = (tdir / "Dockerfile").read_text() if (tdir / "Dockerfile").is_file() else None
    return TaskBundle(
        task_id=f"{source}-{meta.get('task_id', tdir.name)}", family="terminal", instruction=instruction,
        environment={"image": base_image, "dockerfile": dockerfile, "workdir": "/home/user",
                     "setup": [setup] if setup else [],
                     "apptainer_def": (tdir / "container.def").read_text() if (tdir / "container.def").is_file() else None},
        verifier={"final_test": (tdir / "test_final_state.py").read_text(),
                  "initial_test": (tdir / "test_initial_state.py").read_text()
                  if (tdir / "test_initial_state.py").is_file() else None},
        solution=None,
        payload={"truth": meta.get("truth"), "axes": {k: meta[k] for k in ("domain", "metadata", "config") if k in meta},
                 "task_name": meta.get("task_id", tdir.name)},
        provenance=Provenance(source=source, source_id=meta.get("task_id", tdir.name), upstream_license=upstream_license),
    )
