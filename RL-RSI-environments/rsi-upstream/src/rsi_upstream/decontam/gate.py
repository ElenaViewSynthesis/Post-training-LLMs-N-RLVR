"""Gate every task bundle, trajectory and SFT record against the decontamination index."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Literal

from ..schema import TaskBundle, Trajectory
from ..textnorm import strings_in
from .build_index import DecontamIndex, canonical_keys, norm_repo

RepoPolicy = Literal["exclude", "file_guard", "allow"]


@dataclass
class GateReport:
    record_id: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    id_hits: list[str] = field(default_factory=list)
    repo_hit: dict[str, Any] | None = None
    file_hits: list[str] = field(default_factory=list)
    ngram_hits: dict[str, int] = field(default_factory=dict)    # eval item -> shared n-grams
    flags: list[str] = field(default_factory=list)              # below-threshold signals kept for review
    generic_ngrams_ignored: int = 0
    shingler: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DecontamGate:
    """Default threshold (fail when one eval item shares > 7 n-grams) comes from calibration on the
    RSIGym+RSIBench-Data index with words/10 shingles: across 473 non-eval Python files from the
    seed factories the false-positive rate at >= 8 shared n-grams was 0.2% (max 9, p99 4), while
    SWE-bench Verified problem statements and Terminal-Bench 2 instructions with 10% of words
    replaced were caught at 98.0% recall. Re-run scripts/calibrate_gate.py after switching to
    cl100k/13. Use max_shared_ngrams=0 for strict mode; below-threshold overlap is always
    reported in `flags`.
    """
    def __init__(self, index: DecontamIndex, *, repo_policy: RepoPolicy = "exclude",
                 max_shared_ngrams: int = 7, ignore_generic: bool = True,
                 repo_policy_benchmarks: Iterable[str] | None = None) -> None:
        self.index = index
        self.repo_policy = repo_policy
        self.max_shared_ngrams = max_shared_ngrams
        self.ignore_generic = ignore_generic
        self.repo_policy_benchmarks = set(repo_policy_benchmarks) if repo_policy_benchmarks else None

    def _label(self, idx: int) -> str:
        it = self.index.items[idx]
        return f"{it['benchmark']}:{it['item_id']}"

    def check(self, record_id: str, *, keys: Iterable[str] = (), repo: str | None = None,
              files: Iterable[str] = (), texts: Iterable[str] = ()) -> GateReport:
        rep = GateReport(record_id=record_id, passed=True, shingler=self.index.shingler.tag)
        for k in set(keys):
            if k in self.index.keys:
                rep.id_hits.append(f"{k} -> {self._label(self.index.keys[k])}")
        if rep.id_hits:
            rep.reasons.append("canonical_id_overlap")

        r = norm_repo(repo)
        if r and r in self.index.repos and self.repo_policy != "allow":
            benches = self.index.repos[r]
            relevant = self.repo_policy_benchmarks is None or bool(set(benches) & self.repo_policy_benchmarks)
            if relevant:
                rep.repo_hit = {"repo": r, "benchmarks": benches}
                if self.repo_policy == "exclude":
                    rep.reasons.append("eval_repo_excluded")
                else:
                    guarded = set(self.index.files.get(r, []))
                    rep.file_hits = sorted(set(files) & guarded)
                    if rep.file_hits:
                        rep.reasons.append("eval_file_overlap")

        counts: dict[int, int] = {}
        generic = 0
        sh = self.index.shingler
        ng = self.index.ngrams
        for t in texts:
            for h in sh.hashes(t):
                o = ng.get(h)
                if o is None:
                    continue
                if o < 0:
                    generic += 1
                    if self.ignore_generic:
                        continue
                counts[o] = counts.get(o, 0) + 1
        rep.generic_ngrams_ignored = generic if self.ignore_generic else 0
        rep.ngram_hits = {self._label(i) if i >= 0 else "generic": c
                          for i, c in sorted(counts.items(), key=lambda kv: -kv[1])}
        if any(c > self.max_shared_ngrams for c in counts.values()):
            rep.reasons.append("ngram_overlap")
        elif counts:
            rep.flags.append("ngram_review")
        rep.passed = not rep.reasons
        return rep

    # ------------------------------------------------------------------ typed entry points

    def check_bundle(self, b: TaskBundle) -> GateReport:
        p = b.payload
        keys = canonical_keys(b.provenance.source_id, p.get("repo"), p.get("base_commit"),
                              task_name=p.get("task_name"))
        for parent in b.provenance.parents:
            keys |= canonical_keys(parent, p.get("repo"))
        texts = [b.instruction, *strings_in(b.solution or {}), *strings_in(b.verifier),
                 *strings_in({k: v for k, v in p.items() if k in {"bug_patch", "eval_patch", "test_patch", "truth", "issue"}})]
        return self.check(b.task_id, keys=keys, repo=p.get("repo"), files=p.get("files_touched", []), texts=texts)

    def check_messages(self, record_id: str, messages: list[dict[str, Any]], *, repo: str | None = None,
                       files: Iterable[str] = ()) -> GateReport:
        return self.check(record_id, repo=repo, files=files, texts=strings_in(messages))

    def check_trajectory(self, t: Trajectory, bundle: TaskBundle | None = None) -> GateReport:
        repo = bundle.payload.get("repo") if bundle else None
        files = bundle.payload.get("files_touched", []) if bundle else []
        texts = strings_in(t.messages) + ([t.final_patch] if t.final_patch else [])
        return self.check(f"{t.task_id}#traj", repo=repo, files=files, texts=texts)
