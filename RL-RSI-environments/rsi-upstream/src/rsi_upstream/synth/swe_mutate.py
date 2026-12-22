"""Procedural bug synthesis on real repositories, validated by real test execution.

Follows SWE-smith's procedural recipe (entity -> AST modification -> keep if it breaks >= 1 test
while others keep passing) with two changes:
  * edits are spliced at the exact source span of the modified node, so the diff touches only
    the bug site instead of re-formatting the whole function (a reformat is a location tell);
  * F2P/P2P come from a baseline run, a mutated run and a flaky-test re-run in the same sandbox.
"""

from __future__ import annotations

import ast
import copy
import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

from ..sandbox import Sandbox
from ..schema import Provenance, TaskBundle, stable_id
from ..verify.swe import DEFAULT_TEST_CMD, TEST_PATH, harden_git, parse_pytest_log, run_tests

_SKIP_PATH = re.compile(r"(^|/)(docs?|examples?|benchmarks?|scripts|build|dist|\.github)/|(^|/)setup\.py$|(^|/)__main__\.py$")


@dataclass
class Entity:
    path: str
    qualname: str
    lineno: int
    end_lineno: int


@dataclass
class Mutation:
    path: str
    qualname: str
    mutator: str
    new_source: str
    lineno: int


# ----------------------------------------------------------------------------- entities


def find_entities(source: str, path: str, min_lines: int = 3, max_lines: int = 120) -> list[Entity]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out: list[Entity] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}{child.name}"
                n = (child.end_lineno or child.lineno) - child.lineno + 1
                if min_lines <= n <= max_lines:
                    out.append(Entity(path, q, child.lineno, child.end_lineno or child.lineno))
                visit(child, q + ".")
            elif isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")

    visit(tree, "")
    return out


def _func_node(tree: ast.AST, qualname: str) -> ast.AST | None:
    node: ast.AST = tree
    for part in qualname.split("."):
        nxt = None
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and child.name == part:
                nxt = child
                break
        if nxt is None:
            return None
        node = nxt
    return node


# ----------------------------------------------------------------------------- splicing


class _Src:
    """Byte-accurate view of a source file (ast col offsets are UTF-8 byte offsets)."""

    def __init__(self, source: str) -> None:
        self.lines = source.splitlines(keepends=True)
        self.blines = [ln.encode() for ln in self.lines]

    def segment_replace(self, node: ast.AST, text: str) -> str:
        l0, c0, l1, c1 = node.lineno - 1, node.col_offset, node.end_lineno - 1, node.end_col_offset
        b = list(self.blines)
        head, tail = b[l0][:c0], b[l1][c1:]
        b[l0:l1 + 1] = [head + text.encode() + tail]
        return b"".join(b).decode()

    def remove_stmt(self, stmt: ast.stmt, parent_body: list[ast.stmt]) -> str | None:
        l0, l1 = stmt.lineno - 1, stmt.end_lineno - 1
        if self.blines[l0][:stmt.col_offset].strip() or self.blines[l1][stmt.end_col_offset:].strip(b" \t\r\n"):
            return None  # statement shares a line with other code (e.g. `if x: y`)
        lines = list(self.lines)
        indent = self.lines[l0][: len(self.lines[l0]) - len(self.lines[l0].lstrip())]
        repl = [f"{indent}pass\n"] if len(parent_body) == 1 else []
        lines[l0:l1 + 1] = repl
        return "".join(lines)

    def swap_blocks(self, node: ast.If) -> str | None:
        body, orelse = node.body, node.orelse
        if not orelse or (len(orelse) == 1 and isinstance(orelse[0], ast.If)):
            return None   # no plain else (elif chains are skipped)
        b0, b1 = body[0].lineno - 1, body[-1].end_lineno - 1
        e0, e1 = orelse[0].lineno - 1, orelse[-1].end_lineno - 1
        if not all(self.lines[i].strip().startswith("else") for i in range(b1 + 1, e0) if self.lines[i].strip()
                   and not self.lines[i].strip().startswith("#")):
            return None
        if body[0].col_offset != orelse[0].col_offset:
            return None
        lines = list(self.lines)
        body_txt, else_txt = lines[b0:b1 + 1], lines[e0:e1 + 1]
        middle = lines[b1 + 1:e0]
        lines[b0:e1 + 1] = else_txt + middle + body_txt
        return "".join(lines)


# ----------------------------------------------------------------------------- mutators

_CMP_FLIP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq,
             ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}


def _walk_no_nested(fn: ast.AST) -> Iterator[ast.AST]:
    """Walk a function body without descending into nested defs/classes (they are their own entities)."""
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(n))


def _parents(fn: ast.AST) -> dict[int, tuple[ast.AST, str]]:
    out: dict[int, tuple[ast.AST, str]] = {}
    for n in [fn, *_walk_no_nested(fn)]:
        for fld in ("body", "orelse", "finalbody"):
            block = getattr(n, fld, None)
            if not isinstance(block, list):      # Lambda.body / IfExp.body are expressions
                continue
            for s in block:
                if isinstance(s, ast.stmt):
                    out[id(s)] = (n, fld)
    return out


def m_flip_compare(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.Compare) and type(n.ops[0]) in _CMP_FLIP]
    if not sites:
        return None
    n = rng.choice(sites)
    k = rng.randrange(len(n.ops))
    if type(n.ops[k]) not in _CMP_FLIP:
        return None
    new = copy.deepcopy(n)
    new.ops[k] = _CMP_FLIP[type(n.ops[k])]()
    return src.segment_replace(n, ast.unparse(new))


def m_flip_boolop(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.BoolOp)]
    if not sites:
        return None
    n = rng.choice(sites)
    new = copy.deepcopy(n)
    new.op = ast.Or() if isinstance(n.op, ast.And) else ast.And()
    return src.segment_replace(n, ast.unparse(new))


def m_off_by_one(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites: list[ast.Constant] = []
    for n in _walk_no_nested(fn):
        ctx = isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub))
        ctx = ctx or isinstance(n, (ast.Subscript, ast.Slice))
        ctx = ctx or (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "range")
        if ctx:
            for c in ast.iter_child_nodes(n):
                if isinstance(c, ast.Constant) and type(c.value) is int and c.value in (0, 1, 2):
                    sites.append(c)
    if not sites:
        return None
    c = rng.choice(sites)
    new_val = {0: 1, 1: rng.choice([0, 2]), 2: 1}[c.value]
    return src.segment_replace(c, str(new_val))


def m_arith_swap(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub))
             and not any(isinstance(x, ast.Constant) and isinstance(x.value, str) for x in (n.left, n.right))
             and not isinstance(n.left, (ast.JoinedStr, ast.List, ast.Tuple))]
    if not sites:
        return None
    n = rng.choice(sites)
    new = copy.deepcopy(n)
    new.op = ast.Sub() if isinstance(n.op, ast.Add) else ast.Add()
    return src.segment_replace(n, ast.unparse(new))


def m_negate_if(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, (ast.If, ast.While))]
    if not sites:
        return None
    n = rng.choice(sites)
    t = n.test
    if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
        return src.segment_replace(t, ast.unparse(t.operand))
    return src.segment_replace(t, f"not ({ast.unparse(t)})")


def m_remove_if(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    parents = _parents(fn)
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.If) and not n.orelse and id(n) in parents
             and not (parents[id(n)][1] == "orelse" and isinstance(parents[id(n)][0], ast.If))]  # skip elif
    rng.shuffle(sites)
    for n in sites:
        parent, fld = parents[id(n)]
        out = src.remove_stmt(n, getattr(parent, fld))
        if out:
            return out
    return None


def m_swap_if_else(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.If) and n.orelse]
    rng.shuffle(sites)
    for n in sites:
        out = src.swap_blocks(n)
        if out:
            return out
    return None


def m_swap_args(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.Call) and len(n.args) >= 2
             and not any(isinstance(a, ast.Starred) for a in n.args[:2])
             and ast.unparse(n.args[0]) != ast.unparse(n.args[1])]
    if not sites:
        return None
    n = rng.choice(sites)
    new = copy.deepcopy(n)
    new.args[0], new.args[1] = new.args[1], new.args[0]
    return src.segment_replace(n, ast.unparse(new))


def m_drop_call(src: _Src, fn: ast.AST, rng: random.Random) -> str | None:
    parents = _parents(fn)
    sites = [n for n in _walk_no_nested(fn) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
             and id(n) in parents]
    rng.shuffle(sites)
    for n in sites:
        parent, fld = parents[id(n)]
        out = src.remove_stmt(n, getattr(parent, fld))
        if out:
            return out
    return None


MUTATORS: dict[str, Callable[[_Src, ast.AST, random.Random], str | None]] = {
    "flip_compare": m_flip_compare, "flip_boolop": m_flip_boolop, "off_by_one": m_off_by_one,
    "arith_swap": m_arith_swap, "negate_if": m_negate_if, "remove_if": m_remove_if,
    "swap_if_else": m_swap_if_else, "swap_args": m_swap_args, "drop_call": m_drop_call,
}


def mutate_source(source: str, ent: Entity, mutator: str, rng: random.Random) -> str | None:
    tree = ast.parse(source)
    fn = _func_node(tree, ent.qualname)
    if fn is None:
        return None
    out = MUTATORS[mutator](_Src(source), fn, rng)
    if out is None or out == source:
        return None
    try:
        if ast.dump(ast.parse(out)) == ast.dump(tree):
            return None
    except SyntaxError:
        return None
    return out


# ----------------------------------------------------------------------------- synthesis


@dataclass
class MutationConfig:
    n_candidates: int = 40
    mutator_weights: dict[str, float] = field(default_factory=lambda: {k: 1.0 for k in MUTATORS})
    min_func_lines: int = 3
    max_func_lines: int = 120
    max_f2p: int = 30                 # reject "everything broke" bugs (import errors, global breakage)
    max_f2p_frac: float = 0.25
    min_p2p: int = 1
    flaky_reruns: int = 1             # re-run baseline-passing F2P tests on clean code; drop if any fail
    test_cmd: str = DEFAULT_TEST_CMD
    test_timeout: int = 1800
    seed: int = 0
    candidate_files: list[str] | None = None   # restrict mutation sites (e.g. files a benchmark gold patch touches)
    test_targets: list[str] | None = None      # restrict the test run (files / Django labels) instead of the full suite


class SweMutationSynth:
    """Generate validated bug tasks for one repository snapshot inside a sandbox."""

    def __init__(self, sb: Sandbox, *, repo: str, base_commit: str, environment: dict[str, Any],
                 cfg: MutationConfig, source: str = "mutation", upstream_license: str | None = None) -> None:
        self.sb, self.repo, self.base_commit, self.env, self.cfg = sb, repo, base_commit, environment, cfg
        self.wd = environment.get("workdir", "/testbed")
        self.source, self.license = source, upstream_license
        self.rng = random.Random(cfg.seed)
        self.baseline: dict[str, str] | None = None
        self._seen_patches: set[str] = set()

    # -- helpers
    def _git(self, args: str, timeout: int = 300) -> str:
        return self.sb.exec(f"git {args}", workdir=self.wd, timeout=timeout).output

    def candidate_files(self) -> list[str]:
        files = self._git("ls-files '*.py'").split()
        files = [f for f in files if not TEST_PATH.search(f) and not _SKIP_PATH.search(f)]
        if self.cfg.candidate_files is not None:
            allowed = set(self.cfg.candidate_files)
            files = [f for f in files if f in allowed]
        return files

    def _tests(self, ids: list[str] | None = None) -> tuple[dict[str, str], str]:
        targets = ids if ids is not None else self.cfg.test_targets
        return run_tests(self.sb, self.cfg.test_cmd, targets, timeout=self.cfg.test_timeout, workdir=self.wd)

    def run_baseline(self) -> dict[str, str]:
        if self.baseline is None:
            status, log = self._tests()
            if not status:
                raise RuntimeError(f"baseline test run parsed no results for {self.repo}; log tail:\n{log[-2000:]}")
            self.baseline = status
        return self.baseline

    def propose(self) -> Iterator[Mutation]:
        files = self.candidate_files()
        self.rng.shuffle(files)
        names, weights = zip(*[(k, w) for k, w in self.cfg.mutator_weights.items() if w > 0 and k in MUTATORS])
        produced, attempts = 0, 0
        cache: dict[str, str] = {}
        while produced < self.cfg.n_candidates and attempts < self.cfg.n_candidates * 25 and files:
            attempts += 1
            path = self.rng.choice(files)
            if path not in cache:
                cache[path] = self.sb.read_file(f"{self.wd}/{path}")
            source = cache[path]
            ents = find_entities(source, path, self.cfg.min_func_lines, self.cfg.max_func_lines)
            if not ents:
                files.remove(path)
                continue
            ent = self.rng.choice(ents)
            mut = self.rng.choices(names, weights=weights)[0]
            new = mutate_source(source, ent, mut, self.rng)
            if new is None:
                continue
            produced += 1
            yield Mutation(path, ent.qualname, mut, new, ent.lineno)

    def validate(self, m: Mutation) -> TaskBundle | None:
        base = self.run_baseline()
        passed_before = {t for t, s in base.items() if s == "PASSED"}
        orig = self.sb.read_file(f"{self.wd}/{m.path}")
        self.sb.write_file(f"{self.wd}/{m.path}", m.new_source)
        try:
            bug_patch = self._git(f"diff -- {m.path}")
            if not bug_patch.strip() or bug_patch in self._seen_patches:
                return None   # no-op, or the same edit reached through another mutator
            self._seen_patches.add(bug_patch)
            status, _ = self._tests()
            f2p = sorted(t for t in passed_before if status.get(t) != "PASSED")
            p2p = sorted(t for t in passed_before if status.get(t) == "PASSED")
            fail_log = ""
            if f2p:  # short tracebacks for issue writing (evidence the issue writer may describe)
                if "::" in f2p[0]:
                    fail_log = self.sb.exec(f"{self.cfg.test_cmd.replace('--tb=no', '--tb=short')} -x "
                                            + " ".join(f"'{t}'" for t in f2p[:3]), workdir=self.wd,
                                            timeout=self.cfg.test_timeout).output[-6000:]
                else:   # unittest-style ids: the failing run's own output already holds the tracebacks
                    fail_log = self._tests()[1][-6000:]
        finally:
            self.sb.write_file(f"{self.wd}/{m.path}", orig)
        if not f2p or len(p2p) < self.cfg.min_p2p:
            return None
        if len(f2p) > self.cfg.max_f2p or len(f2p) > self.cfg.max_f2p_frac * max(1, len(passed_before)):
            return None
        for _ in range(self.cfg.flaky_reruns):   # clean code must pass every F2P test again
            st, _ = self._tests(f2p if "::" in f2p[0] else None)
            if any(st.get(t) != "PASSED" for t in f2p):
                return None
        tid = f"mut-{self.repo.replace('/', '__')}-{stable_id(self.base_commit, m.path, bug_patch)}"
        return TaskBundle(
            task_id=tid, family="swe", instruction="",   # filled by the issue writer
            environment=dict(self.env),
            verifier={"test_cmd": self.cfg.test_cmd, "fail_to_pass": f2p, "pass_to_pass": p2p,
                      "test_files": sorted({t.split("::")[0] for t in f2p + p2p if "::" in t}),
                      **({"test_targets": list(self.cfg.test_targets)} if self.cfg.test_targets else {})},
            solution={"patch": reverse_patch(bug_patch)},
            payload={"repo": self.repo, "base_commit": self.base_commit, "bug_patch": bug_patch,
                     "files_touched": [m.path], "mutator": m.mutator, "entity": m.qualname,
                     "failing_test_log": fail_log},
            provenance=Provenance(source=self.source, source_id=None, upstream_license=self.license,
                                  generator={"method": "ast_mutation", "mutator": m.mutator, "seed": self.cfg.seed},
                                  notes=f"{m.path}:{m.lineno} {m.qualname}"),
        )

    def run(self) -> Iterator[TaskBundle]:
        self.run_baseline()
        for m in self.propose():
            b = self.validate(m)
            if b is not None:
                yield b


_HUNK = re.compile(r"^@@ -(\d+(?:,\d+)?) \+(\d+(?:,\d+)?) @@(.*)$")


def reverse_patch(patch: str) -> str:
    """Invert a unified git diff (the gold fix of a mutation is its bug patch reversed)."""
    out = []
    for line in patch.splitlines(keepends=True):
        body = line.rstrip("\n")
        nl = line[len(body):]
        if body.startswith("--- "):
            out.append("+++ " + body[4:].replace("a/", "b/", 1) + nl)
        elif body.startswith("+++ "):
            out.append("--- " + body[4:].replace("b/", "a/", 1) + nl)
        elif body.startswith("index ") and ".." in body:
            h, *mode = body[6:].split(" ")
            a, b = h.split("..")
            out.append("index " + " ".join([f"{b}..{a}", *mode]) + nl)
        elif (m := _HUNK.match(body)):
            out.append(f"@@ -{m.group(2)} +{m.group(1)} @@{m.group(3)}{nl}")
        elif body.startswith("+"):
            out.append("-" + body[1:] + nl)
        elif body.startswith("-"):
            out.append("+" + body[1:] + nl)
        else:
            out.append(line)
    # `--- a/x` must precede `+++ b/x`: swap each header pair back into order
    fixed: list[str] = []
    for line in out:
        if line.startswith("--- ") and fixed and fixed[-1].startswith("+++ "):
            fixed.insert(len(fixed) - 1, line)
        else:
            fixed.append(line)
    return "".join(fixed)


def apply_gold(sb: Sandbox, bundle: TaskBundle) -> bool:
    """Apply the gold fix to a prepared (bug-applied) repo. True on success."""
    wd = bundle.environment.get("workdir", "/testbed")
    sb.write_file("/tmp/rsi_gold.patch", (bundle.solution or {})["patch"])
    return sb.exec("git apply --whitespace=nowarn /tmp/rsi_gold.patch", workdir=wd).returncode == 0


__all__ = ["Entity", "Mutation", "MutationConfig", "SweMutationSynth", "MUTATORS", "find_entities",
           "mutate_source", "apply_gold", "reverse_patch", "harden_git", "parse_pytest_log"]
