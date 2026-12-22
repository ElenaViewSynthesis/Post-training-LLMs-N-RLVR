"""Collect eval items from the benchmark releases and build a decontamination index."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

from ..textnorm import Shingler, strings_in

_DIFF_FILE = re.compile(r"^diff --git a/(\S+) b/(\S+)", re.M)
_SWEB_ID = re.compile(r"^(?P<owner>[\w.-]+?)__(?P<repo>[\w.-]+?)-(?P<num>\d+)$")
_ID_PREFIXES = ("swe-bench/", "terminal-bench/", "swebench_multilingual__", "harbor/")
MAX_TEXT_FILE = 2_000_000


@dataclass
class EvalItem:
    benchmark: str
    item_id: str
    keys: set[str] = field(default_factory=set)
    repo: str | None = None
    files: set[str] = field(default_factory=set)
    texts: list[str] = field(default_factory=list)


def norm_repo(repo: str | None) -> str | None:
    if not repo:
        return None
    repo = repo.strip().lower().removeprefix("https://github.com/").removesuffix(".git")
    return repo if "/" in repo else None


def _merge_id(item_id: str) -> str:
    s = str(item_id).strip().lower()
    for p in _ID_PREFIXES:
        s = s.removeprefix(p)
    return s


def files_in_diff(diff: str | None) -> set[str]:
    return {m.group(2) for m in _DIFF_FILE.finditer(diff or "")}


def canonical_keys(item_id: str | None, repo: str | None = None, base_commit: str | None = None,
                   task_name: str | None = None) -> set[str]:
    """Normalised identifiers under which the same item can reappear in another dataset."""
    keys: set[str] = set()
    if item_id:
        s = item_id.strip().lower()
        for p in _ID_PREFIXES:
            s = s.removeprefix(p)
        keys.add(f"id:{s}")
        core = s.removeprefix("instance_")
        m = _SWEB_ID.match(core)
        if m:
            keys.add(f"pr:{m['owner']}/{m['repo']}#{int(m['num'])}")
    r = norm_repo(repo)
    if r and base_commit:
        keys.add(f"commit:{r}@{base_commit.strip().lower()[:12]}")
    if task_name:
        t = task_name.strip().lower()
        for p in _ID_PREFIXES:
            t = t.removeprefix(p)
        keys.add(f"task:{t}")
    return keys


# --------------------------------------------------------------------------- collectors


def _rsigym_benchmark(path: Path, row: dict[str, Any]) -> str:
    where = str(path.parent.parent).lower()
    if "instance_id" in row:
        if "swe-pro" in where or "interface" in row or "repo_language" in row:
            return "swe-bench-pro"
        if "multilingual" in where:
            return "swe-bench-multilingual"
        return "swe-bench-verified"
    for key, name in (("terminal-bench", "terminal-bench-2"), ("skillsbench", "skillsbench"),
                      ("gpqa", "gpqa-diamond"), ("aime", "aime-2024-2025")):
        if key in where:
            return name
    return "rsigym-unknown"


def iter_rsigym_test_data(rsigym_root: str | Path) -> Iterator[EvalItem]:
    """RSIGym audit reference sets (rsi_task*/**/audit/test_data.json, deduplicated by content).

    At RSIGym@c2cc090 these are: SWE-bench Verified (500), SWE-bench Pro (731), Terminal-Bench 2.0
    (89), SkillsBench (87), GPQA Diamond (198) and AIME 2024/2025 (60), each with solutions/tests.
    """
    seen: set[str] = set()
    for path in sorted(Path(rsigym_root).glob("rsi_task*/**/audit/test_data.json")):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        for row in json.loads(raw):
            bench = _rsigym_benchmark(path, row)
            if "instance_id" in row:
                yield EvalItem(
                    benchmark=bench, item_id=row["instance_id"],
                    keys=canonical_keys(row["instance_id"], row.get("repo"), row.get("base_commit")),
                    repo=norm_repo(row.get("repo")),
                    files=files_in_diff(row.get("patch")) | files_in_diff(row.get("test_patch")),
                    texts=strings_in(row))
            elif "task_name" in row:
                name = str(row["task_name"])
                # Bare indices (GPQA "0", AIME "aime_60") are not meaningful across datasets: no key.
                named = bench in {"terminal-bench-2", "skillsbench"}
                yield EvalItem(benchmark=bench, item_id=name,
                               keys=canonical_keys(None, task_name=name) if named else set(),
                               texts=strings_in(row))


def _read_text(p: Path) -> str | None:
    try:
        if p.stat().st_size > MAX_TEXT_FILE:
            return None
        return p.read_text(errors="replace")
    except (OSError, UnicodeDecodeError):
        return None


def iter_harbor_task_dirs(root: str | Path, benchmark: str | None = None) -> Iterator[EvalItem]:
    """Any Harbor dataset directory (one task.toml per task). Reads instruction, solution and tests.

    Works for RSIBench-Data's vendored subsets (benchmarks/<bench>/datasets/<subset>/<task>/)
    and for datasets fetched with `harbor download <dataset> --export -o DIR`.
    """
    root = Path(root)
    manifests: dict[str, dict[str, Any]] = {}
    for man in root.rglob("selection_manifest.json"):
        for t in json.loads(man.read_text()).get("tasks", []):
            name = Path(str(t.get("path", ""))).name
            if name:
                manifests[name] = t
    for toml_path in sorted(root.rglob("task.toml")):
        tdir = toml_path.parent
        try:
            cfg = tomllib.loads(toml_path.read_text())
        except tomllib.TOMLDecodeError:
            cfg = {}
        bench = benchmark or _guess_benchmark(tdir)
        texts: list[str] = []
        files: set[str] = set()
        repo = base_commit = None
        item_id = manifests.get(tdir.name, {}).get("instance_id") or (cfg.get("task") or {}).get("name") or tdir.name
        for rel in ("instruction.md", "solution/solve.sh"):
            t = _read_text(tdir / rel)
            if t:
                texts.append(t)
        for p in sorted((tdir / "tests").rglob("*")) if (tdir / "tests").is_dir() else []:
            if not p.is_file():
                continue
            t = _read_text(p)
            if t is None:
                continue
            if p.name == "config.json":
                try:
                    c = json.loads(t)
                    repo = c.get("repo") or repo
                    base_commit = c.get("base_commit") or base_commit
                    item_id = c.get("instance_id") or item_id
                    files |= files_in_diff(c.get("patch")) | files_in_diff(c.get("test_patch"))
                    texts.extend(strings_in(c))
                    continue
                except json.JSONDecodeError:
                    pass
            texts.append(t)
        man = manifests.get(tdir.name, {})
        repo = repo or man.get("repo")
        keys = canonical_keys(item_id, repo, base_commit, task_name=man.get("task_name") or tdir.name)
        yield EvalItem(benchmark=bench, item_id=str(item_id), keys=keys, repo=norm_repo(repo),
                       files=files, texts=texts)


def _guess_benchmark(tdir: Path) -> str:
    parts = [p.lower() for p in tdir.parts]
    for key, name in (("swe_bench_verified", "swe-bench-verified"), ("swe_bench_multilingual", "swe-bench-multilingual"),
                      ("swe_bench_pro", "swe-bench-pro"), ("terminal_bench", "terminal-bench-2"),
                      ("gpqa", "gpqa-diamond"), ("aime", "aime")):
        if any(key in p for p in parts):
            return name
    return "harbor"


def iter_hf_swebench(dataset: str, split: str = "test", benchmark: str | None = None) -> Iterator[EvalItem]:
    """Full eval sets from the Hub (run where huggingface.co is reachable, e.g. on Modal).

    e.g. SWE-bench/SWE-bench_Verified, SWE-bench/SWE-bench_Multilingual, ScaleAI/SWE-bench_Pro.
    """
    from datasets import load_dataset  # optional dependency

    bench = benchmark or dataset.split("/")[-1].lower().replace("_", "-")
    for row in load_dataset(dataset, split=split):
        row = dict(row)
        yield EvalItem(benchmark=bench, item_id=row["instance_id"],
                       keys=canonical_keys(row["instance_id"], row.get("repo"), row.get("base_commit")),
                       repo=norm_repo(row.get("repo")),
                       files=files_in_diff(row.get("patch")) | files_in_diff(row.get("test_patch")),
                       texts=[s for k, v in row.items() if k in {"problem_statement", "hints_text", "patch", "test_patch"}
                              for s in strings_in(v)])


def collect_eval_items(rsigym_root: str | Path | None = None, rsibench_root: str | Path | None = None,
                       extra_harbor_dirs: Iterable[str | Path] = (), hf_sets: Iterable[str] = ()) -> list[EvalItem]:
    items: list[EvalItem] = []
    if rsigym_root:
        items += list(iter_rsigym_test_data(rsigym_root))
    if rsibench_root:
        items += list(iter_harbor_task_dirs(Path(rsibench_root) / "benchmarks"))
    for d in extra_harbor_dirs:
        items += list(iter_harbor_task_dirs(d))
    for name in hf_sets:
        items += list(iter_hf_swebench(name))
    return items


# --------------------------------------------------------------------------- index


@dataclass
class DecontamIndex:
    shingler: Shingler
    items: list[dict[str, Any]]               # [{benchmark, item_id, repo}]
    keys: dict[str, int]                      # canonical key -> item idx
    repos: dict[str, list[str]]               # repo -> benchmarks
    files: dict[str, list[str]]               # repo -> files touched by eval gold/test patches
    ngrams: dict[int, int]                    # n-gram hash -> owning item idx, or -1 if generic
    generic_min_items: int = 2
    sources: list[str] = field(default_factory=list)

    def stats(self) -> dict[str, Any]:
        by_bench: dict[str, int] = {}
        for it in self.items:
            by_bench[it["benchmark"]] = by_bench.get(it["benchmark"], 0) + 1
        return {"shingler": self.shingler.tag, "items": len(self.items), "by_benchmark": by_bench,
                "aliased_duplicates": sum(len(it.get("aliases", [])) for it in self.items),
                "keys": len(self.keys), "repos": len(self.repos),
                "files": sum(len(v) for v in self.files.values()),
                "ngrams": len(self.ngrams), "generic_ngrams": sum(1 for v in self.ngrams.values() if v < 0),
                "generic_min_items": self.generic_min_items, "sources": self.sources}

    def save(self, out_dir: str | Path) -> Path:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        meta = {"shingler": {"kind": self.shingler.kind, "n": self.shingler.n},
                "generic_min_items": self.generic_min_items, "sources": self.sources, "stats": self.stats()}
        (out / "meta.json").write_text(json.dumps(meta, indent=1))
        (out / "items.json").write_text(json.dumps(self.items))
        (out / "keys.json").write_text(json.dumps(self.keys))
        (out / "repos.json").write_text(json.dumps(self.repos, indent=1))
        (out / "files.json").write_text(json.dumps(self.files))
        hs = sorted(self.ngrams)
        array("Q", hs).tofile((out / "ngrams.u64").open("wb"))
        array("i", [self.ngrams[h] for h in hs]).tofile((out / "ngram_owner.i32").open("wb"))
        return out

    @classmethod
    def load(cls, path: str | Path) -> "DecontamIndex":
        p = Path(path)
        meta = json.loads((p / "meta.json").read_text())
        hs, owners = array("Q"), array("i")
        n = (p / "ngrams.u64").stat().st_size // 8
        with (p / "ngrams.u64").open("rb") as f:
            hs.fromfile(f, n)
        with (p / "ngram_owner.i32").open("rb") as f:
            owners.fromfile(f, n)
        return cls(shingler=Shingler(**meta["shingler"]), items=json.loads((p / "items.json").read_text()),
                   keys=json.loads((p / "keys.json").read_text()), repos=json.loads((p / "repos.json").read_text()),
                   files=json.loads((p / "files.json").read_text()), ngrams=dict(zip(hs, owners)),
                   generic_min_items=meta.get("generic_min_items", 2), sources=meta.get("sources", []))


def build_index(items: Iterable[EvalItem], shingler: Shingler, generic_min_items: int = 2,
                sources: Iterable[str] = ()) -> DecontamIndex:
    """Index eval items. An n-gram seen in >= generic_min_items distinct items is marked generic."""
    # Merge the same item arriving from two sources (e.g. RSIGym's full SWE-bench Verified set and
    # RSIBench-Data's 100-task subset) before hashing, so each item is shingled exactly once.
    merged: dict[tuple[str, str], EvalItem] = {}
    for it in items:
        k = (it.benchmark, _merge_id(it.item_id))
        if k in merged:
            m = merged[k]
            m.keys |= it.keys
            m.files |= it.files
            m.texts += it.texts
            m.repo = m.repo or it.repo
        else:
            merged[k] = EvalItem(it.benchmark, it.item_id, set(it.keys), it.repo, set(it.files), list(it.texts))

    raw = list(merged.values())
    del merged

    # Pass 1: postings. Most n-grams occur in one item (value: int); shared ones keep a short list.
    cap = max(generic_min_items, 4) + 4
    post: dict[int, Any] = {}
    for i, it in enumerate(raw):
        for h in shingler.hashes_many(it.texts):
            v = post.get(h)
            if v is None:
                post[h] = i
            elif isinstance(v, int):
                post[h] = [v, i]
            elif len(v) < cap:
                v.append(i)
        it.texts = []  # free memory as we go

    # Near-duplicates under different ids (GPQA "gpqa_000" in RSIBench-Data vs "86" in RSIGym; the
    # Harbor copy of a Terminal-Bench task vs RSIGym's): compare only *rare* n-grams (df <= 3), so
    # shared scaffolding (identical test.sh, answer-file boilerplate) cannot make distinct items
    # look like copies. Duplicates are folded together; otherwise their shared text would be
    # mistaken for generic scaffolding and masked.
    rare = [0] * len(raw)
    pair: dict[tuple[int, int], int] = {}
    for v in post.values():
        if isinstance(v, int):
            rare[v] += 1
        elif len(v) <= 3:
            for a in v:
                rare[a] += 1
            for x in range(len(v)):
                for y in range(x + 1, len(v)):
                    a, b = sorted((v[x], v[y]))
                    if raw[a].benchmark == raw[b].benchmark:
                        pair[(a, b)] = pair.get((a, b), 0) + 1
    parent = list(range(len(raw)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for (a, b), c in pair.items():
        # Both items must be mostly made of the shared rare text (a copy, possibly with a small
        # wrapper); two different items that merely share a test file or boilerplate stay apart.
        if c >= 0.5 * max(1, rare[a], rare[b]):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)

    rows: list[dict[str, Any]] = []
    row_of: dict[int, int] = {}
    keys: dict[str, int] = {}
    repos: dict[str, set[str]] = {}
    files: dict[str, set[str]] = {}
    for i, it in enumerate(raw):
        root = find(i)
        if root not in row_of:
            row_of[root] = len(rows)
            rows.append({"benchmark": raw[root].benchmark, "item_id": raw[root].item_id, "repo": raw[root].repo})
        idx = row_of[root]
        if root != i:
            rows[idx].setdefault("aliases", []).append(it.item_id)
        for key in it.keys:
            keys.setdefault(key, idx)
        if it.repo:
            rows[idx]["repo"] = rows[idx]["repo"] or it.repo
            repos.setdefault(it.repo, set()).add(it.benchmark)
            if it.files:
                files.setdefault(it.repo, set()).update(it.files)

    # Pass 2: owner per n-gram; generic when it spans >= generic_min_items distinct (deduplicated) items.
    ngrams: dict[int, int] = {}
    for h, v in post.items():
        if isinstance(v, int):
            ngrams[h] = row_of[find(v)]
            continue
        owners = {row_of[find(i)] for i in v}
        ngrams[h] = owners.pop() if len(owners) == 1 else (-1 if len(owners) >= generic_min_items or len(v) >= cap
                                                               else min(owners))
    del post
    return DecontamIndex(shingler=shingler, items=rows, keys=keys,
                         repos={r: sorted(b) for r, b in repos.items()},
                         files={r: sorted(f) for r, f in files.items()}, ngrams=ngrams,
                         generic_min_items=generic_min_items, sources=list(sources))
