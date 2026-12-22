"""Core records shared by every stage: provenance, task bundles, trajectories."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator, Literal

Family = Literal["swe", "terminal", "rsi_meta"]
Split = Literal["train", "dev", "sealed"]


@dataclass
class Provenance:
    """Where a record came from. Required on everything that reaches export."""

    source: str                       # "swe-smith", "swe-gym", "swe-factory", "mutation", "terminal-axes", "forest", ...
    source_id: str | None = None      # upstream canonical id (instance_id, task_id, ...)
    upstream_license: str | None = None
    generator: dict[str, Any] = field(default_factory=dict)  # model, sampling, config hash, code version
    parents: list[str] = field(default_factory=list)         # ids this record was derived from
    notes: str = ""


@dataclass
class TaskBundle:
    """A verifiable task. `solution` is privileged and never shown to a policy."""

    task_id: str
    family: Family
    instruction: str
    environment: dict[str, Any]       # {"image": str|None, "dockerfile": str|None, "workdir": str, "setup": [cmd, ...]}
    verifier: dict[str, Any]          # swe: test_cmd/fail_to_pass/pass_to_pass; terminal: final_test/initial_test
    provenance: Provenance
    solution: dict[str, Any] | None = None   # swe: {"patch": gold_fix}; terminal: {"script": solve.sh}
    payload: dict[str, Any] = field(default_factory=dict)  # family extras: repo, base_commit, bug_patch, files_touched
    split: Split = "train"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TaskBundle":
        d = dict(d)
        d["provenance"] = Provenance(**d["provenance"])
        return cls(**d)

    def public_view(self) -> dict[str, Any]:
        """What a policy may see: no solution, no verifier internals."""
        return {"task_id": self.task_id, "family": self.family, "instruction": self.instruction,
                "workdir": self.environment.get("workdir")}


@dataclass
class Trajectory:
    """One rollout with real tool observations."""

    task_id: str
    family: Family
    action_format: str
    messages: list[dict[str, Any]]    # chat messages exactly as the policy saw / produced them
    model: str
    sampling: dict[str, Any] = field(default_factory=dict)
    steps: int = 0
    exit_reason: str = ""             # "submitted" | "step_limit" | "format_errors" | "error"
    final_patch: str | None = None    # swe: `git diff` of the agent's edits
    reward: float | None = None
    verified: bool = False
    verify_detail: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Trajectory":
        return cls(**d)


def stable_id(*parts: str, n: int = 10) -> str:
    h = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()
    return h[:n]


def write_jsonl(path: str | Path, rows: Iterable[Any]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w") as f:
        for r in rows:
            if hasattr(r, "to_dict"):
                r = r.to_dict()
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def append_jsonl(path: str | Path, row: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(row, "to_dict"):
        row = row.to_dict()
    with path.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path: str | Path) -> Iterator[dict[str, Any]]:
    with Path(path).open() as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


_PATH_KEYS = (("environment", "harbor_task_dir"), ("verifier", "harbor_task_dir"), ("verifier", "harbor_tests_dir"))


def resolve_task_paths(b: "TaskBundle", root: str | Path) -> "TaskBundle":
    """Releases store Harbor dirs relative to the release root (portable); make them absolute."""
    for sect, key in _PATH_KEYS:
        d = getattr(b, sect)
        v = d.get(key)
        if v and not Path(v).is_absolute():
            d[key] = str(Path(root) / v)
    return b


def load_tasks(path: str | Path, root: str | Path | None = None) -> list["TaskBundle"]:
    """Read a tasks JSONL; relative Harbor paths resolve against `root` (default: the file's directory)."""
    base = Path(root) if root is not None else Path(path).resolve().parent
    return [resolve_task_paths(TaskBundle.from_dict(r), base) for r in read_jsonl(path)]
