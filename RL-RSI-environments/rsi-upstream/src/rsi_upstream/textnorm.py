"""N-gram shingling compatible with RSIGym's post-run contamination audit.

RSIGym (rsi_task/*/audit/training_data_contamination.py) uses PostTrainBench's recipe:
lowercase, replace punctuation with spaces, collapse whitespace, prefix a space, encode with
cl100k_base, then 13-token shingles. `Shingler("cl100k", 13)` reproduces that exactly.

When cl100k cannot be loaded (offline box), `Shingler("words", 10)` is the fallback: same
normalisation, whitespace tokens, 10-word shingles (≈13 BPE tokens of English). Reports
always record which tokenizer was used so results are never silently mixed.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Iterable

_PUNCT = str.maketrans({c: " " for c in "!'\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~“”‘’—"})
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    return _WS.sub(" ", text.lower().translate(_PUNCT)).strip()


def strings_in(value: Any) -> list[str]:
    """All string leaves of a JSON-like value (same traversal as RSIGym's audit)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings_in(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in strings_in(v)]
    return []


@dataclass(frozen=True)
class Shingler:
    kind: str = "cl100k"
    n: int = 13

    def __post_init__(self) -> None:
        if self.kind not in {"cl100k", "words"}:
            raise ValueError(f"unknown tokenizer kind {self.kind!r}")

    @property
    def tag(self) -> str:
        return f"{self.kind}:{self.n}"

    def _tokens(self, text: str) -> list[Any]:
        norm = normalize(text)
        if self.kind == "cl100k":
            return _cl100k().encode(" " + norm)
        return norm.split(" ") if norm else []

    def hashes(self, text: str) -> set[int]:
        """64-bit hashes of every n-gram. Hashing keeps the index small and process-stable."""
        toks = self._tokens(text)
        n = self.n
        out: set[int] = set()
        if self.kind == "cl100k":
            for i in range(len(toks) - n + 1):
                b = b"".join(t.to_bytes(4, "little") for t in toks[i:i + n])
                out.add(int.from_bytes(hashlib.blake2b(b, digest_size=8).digest(), "little"))
        else:
            for i in range(len(toks) - n + 1):
                b = "\x00".join(toks[i:i + n]).encode()
                out.add(int.from_bytes(hashlib.blake2b(b, digest_size=8).digest(), "little"))
        return out

    def hashes_many(self, texts: Iterable[str]) -> set[int]:
        out: set[int] = set()
        for t in texts:
            out |= self.hashes(t)
        return out


_ENC = None


def _cl100k():
    global _ENC
    if _ENC is None:
        import tiktoken  # optional dependency: pip install rsi-upstream[tok]
        _ENC = tiktoken.get_encoding("cl100k_base")
    return _ENC


def best_available(prefer: str = "cl100k") -> Shingler:
    """cl100k/13 when tiktoken and its encoding file are available, else words/10."""
    if prefer == "cl100k":
        try:
            _cl100k()
            return Shingler("cl100k", 13)
        except Exception:
            pass
    return Shingler("words", 10)
