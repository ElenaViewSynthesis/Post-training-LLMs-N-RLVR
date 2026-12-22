"""SWE seeds: SWE-smith instances, SWE-bench-schema rows (SWE-Gym, swe-factory), and the repo catalogue."""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any, Iterator

from ..decontam.build_index import files_in_diff, norm_repo
from ..schema import Provenance, TaskBundle
from ..synth.swe_mutate import reverse_patch
from ..verify.swe import DEFAULT_TEST_CMD

SWE_SMITH_TEST_CMD = ("source /opt/miniconda3/bin/activate; conda activate testbed; "
                      "pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider")
_MIRROR = re.compile(r"^(?:swesmith/)?(?P<owner>[^/]+?)__(?P<repo>.+)\.(?P<commit>[0-9a-f]{7,40})$")


def swe_smith_catalog(exclude_repos: set[str] | None = None) -> list[dict[str, Any]]:
    """SWE-smith's 133 Python repo profiles (owner/repo@commit + Docker Hub image), minus eval repos."""
    data = json.loads(resources.files("rsi_upstream").joinpath("data/swe_smith_python_repos.json").read_text())
    ex = {r.lower() for r in (exclude_repos or set())}
    return [r for r in data["repos"] if r["full_name"].lower() not in ex]


def parse_swe_smith_repo(mirror_or_instance: str) -> dict[str, str] | None:
    """'swesmith/owner__repo.abcdef12' or an instance id 'owner__repo.abcdef12.<bug>__<hash>'."""
    s = mirror_or_instance
    if "/" not in s and s.count(".") >= 2:
        s = s.rsplit(".", 1)[0]          # instance id -> mirror key (same rule as swesmith registry)
    m = _MIRROR.match(s)
    if not m:
        return None
    return {"owner": m["owner"], "repo": m["repo"], "commit8": m["commit"],
            "full_name": f"{m['owner']}/{m['repo']}".lower(),
            "image": f"swebench/swesmith.x86_64.{m['owner']}_1776_{m['repo']}.{m['commit'][:8]}".lower()}


def load_hf_rows(name: str, split: str = "train") -> Iterator[dict[str, Any]]:
    from datasets import load_dataset  # optional dependency; run where the Hub is reachable

    for row in load_dataset(name, split=split):
        yield dict(row)


def load_jsonl_rows(path: str | Path) -> Iterator[dict[str, Any]]:
    with Path(path).open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def _as_list(v: Any) -> list[str]:
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            return [v] if v else []
    return list(v or [])


def bundle_from_swe_smith(row: dict[str, Any], *, test_cmd: str = SWE_SMITH_TEST_CMD) -> TaskBundle | None:
    """SWE-smith instance (HF SWE-bench/SWE-smith): `patch` *introduces* the bug on the mirror repo."""
    info = parse_swe_smith_repo(row.get("repo") or row["instance_id"])
    if info is None or not row.get("problem_statement"):
        return None   # instances without generated issue text are skipped (or write one with synth.swe_issue)
    patch = row["patch"]
    return TaskBundle(
        task_id=f"swesmith-{row['instance_id']}", family="swe", instruction=row["problem_statement"],
        environment={"image": row.get("image_name") or info["image"], "workdir": "/testbed", "setup": []},
        verifier={"test_cmd": test_cmd, "fail_to_pass": _as_list(row.get("FAIL_TO_PASS")),
                  "pass_to_pass": _as_list(row.get("PASS_TO_PASS")),
                  "test_files": sorted({t.split("::")[0] for t in _as_list(row.get("FAIL_TO_PASS"))})},
        solution={"patch": reverse_patch(patch)},   # gold fix = the bug patch reversed
        payload={"repo": info["full_name"], "base_commit": info["commit8"], "bug_patch": patch,
                 "files_touched": sorted(files_in_diff(patch))},
        provenance=Provenance(source="swe-smith", source_id=row["instance_id"], upstream_license="MIT",
                              notes="HF SWE-bench/SWE-smith"),
    )


def bundle_from_swebench_row(row: dict[str, Any], *, source: str, image_template: str | None = None,
                             test_cmd: str = DEFAULT_TEST_CMD, upstream_license: str | None = None,
                             workdir: str = "/testbed") -> TaskBundle:
    """SWE-bench-schema rows (SWE-Gym, swe-factory, ...): base_commit + gold `patch` + `test_patch`.

    As in SWE-bench, the agent works on base_commit without the new tests; the verifier applies
    `test_patch` after the agent's patch (agent edits to those files are discarded first).
    `image_template` formats with the row, e.g. "xingyaoww/sweb.eval.x86_64.{instance_id}".
    """
    repo = norm_repo(row.get("repo"))
    image = image_template.format(**{k: str(v).lower() if k == "instance_id" else v for k, v in row.items()}) \
        if image_template else row.get("image_name")
    test_files = sorted(files_in_diff(row.get("test_patch")))
    return TaskBundle(
        task_id=f"{source}-{row['instance_id']}", family="swe", instruction=row["problem_statement"],
        environment={"image": image, "workdir": workdir, "setup": []},
        verifier={"test_cmd": test_cmd, "fail_to_pass": _as_list(row.get("FAIL_TO_PASS")),
                  "pass_to_pass": _as_list(row.get("PASS_TO_PASS")), "test_files": test_files},
        solution={"patch": row.get("patch")},
        payload={"repo": repo, "base_commit": row.get("base_commit"), "bug_patch": None,
                 "eval_patch": row.get("test_patch"),
                 "files_touched": sorted(files_in_diff(row.get("patch")) | set(test_files))},
        provenance=Provenance(source=source, source_id=row["instance_id"], upstream_license=upstream_license),
    )
