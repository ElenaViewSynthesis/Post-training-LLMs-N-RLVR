"""Benchmark items from Harbor task dirs (laude-institute/harbor-datasets, laude-institute/terminal-bench-2)."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable

CANARY_RE = re.compile(r"canary GUID ([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})", re.I)
_FROM = re.compile(r"^\s*FROM\s+(\S+)", re.M)
_WORKDIR = re.compile(r"^\s*WORKDIR\s+(\S+)", re.M)
_TEXT_SUFFIXES = {".md", ".toml", ".sh", ".py", ".json", ".txt", ".yaml", ".yml", ""}


@dataclass
class BenchItem:
    benchmark: str                  # swe-bench-verified | swe-bench-pro | swe-bench-multilingual | terminal-bench-2
    item_id: str                    # SWE instance_id or Terminal-Bench task name
    task_dir: str
    instruction: str
    config: dict[str, Any]          # tests/config.json (SWE tasks); {} for Terminal-Bench
    image: str | None               # [environment].docker_image, else the Dockerfile's FROM image
    workdir: str
    canaries: list[str]
    encrypted: list[str]            # encrypted payloads (never opened)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.benchmark}:{self.item_id}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BenchItem":
        return cls(**d)


def json_list(v: Any) -> list[str]:
    """F2P/P2P arrive as JSON strings (SWE-bench), Python-repr strings (SWE-bench Pro) or lists."""
    if isinstance(v, list):
        return [str(x) for x in v]
    if not v:
        return []
    try:
        out = json.loads(v)
    except (json.JSONDecodeError, TypeError):
        import ast
        out = ast.literal_eval(v)
    return [str(x) for x in out]


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


def load_task(task_dir: str | Path, benchmark: str) -> BenchItem:
    d = Path(task_dir)
    toml = tomllib.loads(_read(d / "task.toml") or "")
    cfg: dict[str, Any] = {}
    if (d / "tests" / "config.json").is_file():
        cfg = json.loads(_read(d / "tests" / "config.json"))
    dockerfile = _read(d / "environment" / "Dockerfile")
    env = toml.get("environment", {})
    image = env.get("docker_image") or (m.group(1) if (m := _FROM.search(dockerfile)) else None)
    workdirs = _WORKDIR.findall(dockerfile)
    workdir = env.get("workdir") or (workdirs[-1] if workdirs else ("/testbed" if benchmark.startswith("swe") else "/app"))
    texts = [_read(p) for p in d.rglob("*") if p.is_file() and p.suffix in _TEXT_SUFFIXES and p.stat().st_size < 2_000_000]
    canaries = sorted({g.lower() for t in texts for g in CANARY_RE.findall(t)})
    encrypted = sorted(str(p.relative_to(d)) for p in d.rglob("*.enc"))
    meta = {k: v for k, v in (toml.get("metadata") or {}).items() if isinstance(v, (str, int, float, list))}
    if cfg:
        meta.update({k: cfg.get(k) for k in ("repo", "version", "repo_language", "difficulty") if cfg.get(k)})
    item_id = cfg.get("instance_id") or d.name
    return BenchItem(benchmark=benchmark, item_id=item_id, task_dir=str(d), instruction=_read(d / "instruction.md"),
                     config=cfg, image=image, workdir=workdir, canaries=canaries, encrypted=encrypted, meta=meta)


def load_dataset(root: str | Path, benchmark: str, names: Iterable[str] | None = None) -> list[BenchItem]:
    """All task dirs under `root` (one level), optionally restricted to registry task names."""
    allowed = set(names) if names is not None else None
    out = []
    for toml_path in sorted(Path(root).glob("*/task.toml")):
        if allowed is not None and toml_path.parent.name not in allowed:
            continue
        out.append(load_task(toml_path.parent, benchmark))
    return out


def registry_tasks(registry_json: str | Path, dataset: str, version: str | None = None) -> list[dict[str, Any]]:
    """Task entries of one dataset in Harbor's registry.json (laude-institute/harbor)."""
    for d in json.loads(Path(registry_json).read_text()):
        if d["name"] == dataset and (version is None or d.get("version") == version):
            return d["tasks"]
    raise KeyError(f"{dataset}@{version} not in {registry_json}")


def load_pinned(registry_json: str | Path, dataset: str, version: str | None, roots_by_commit: dict[str, str | Path],
                benchmark: str) -> list[BenchItem]:
    """Load each registry task from the checkout of the exact commit the registry pins it to."""
    items = []
    for t in registry_tasks(registry_json, dataset, version):
        root = roots_by_commit.get(t["git_commit_id"])
        if root is None:
            raise KeyError(f"no checkout for commit {t['git_commit_id']} (task {t['name']})")
        items.append(load_task(Path(root) / t["path"], benchmark))
    return items
