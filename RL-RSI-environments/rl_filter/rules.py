"""Static rules. Each check returns None, or (file, line, fixable) as evidence."""
import re
from dataclasses import dataclass
from typing import Callable

from .load import REQUIRED, lineno

REJECT, HOLD, CANDIDATE, READY = "REJECT", "HOLD", "CANDIDATE", "READY"

ERRLINE = re.compile(r"^\s*(Traceback|File \"|\w*(Error|Exception)\b|AssertionError|E\s{2,}|>\s|assert\s|self\.assert|FAILED|raise\s)")
NET_GRADE = re.compile(r"\b(uv run|uvx|pip install|apt-get install|curl\s|wget\s|npm install|yarn install)")
PR_LINK = re.compile(r"https?://github\.com/\S+/(pull|commit)/\w+")
HINT_CODE = re.compile(r"```|^diff --git |^@@ ", re.M)
GRADER_COPY = re.compile(r"solution|solve\.sh|gold|test_outputs\.py|grade\.py|expected\.json")
SIB_KEYS = (re.compile(r"^\S+::\S+$"), re.compile(r"^\w+ \([\w.]+\)$"))    # the shapes tests/grade.py can emit

VERIFIED = ("swe-bench-verified/original", "swe-bench-verified/hinted")
HINTED = ("swe-bench-verified/hinted",)
SIB = ("swe-bench-verified/sibling_bug",)
PRO = ("swe-bench-pro/original",)
TB = ("terminal-bench-2/original",)


@dataclass(frozen=True)
class Rule:
    id: str
    groups: tuple            # () = every group
    status: str
    check: Callable
    clears_by: tuple = ()    # dynamic checks that clear it; a HOLD without any blocks CANDIDATE
    legacy: str = ""         # verdict this finding had in tools/inspect_release.py ("drop"/"fix"/"")

    @property
    def blocking(self):
        return not self.clears_by


def _hit(t, rel, needle, fixable=False):
    return rel, lineno(t.text(rel), needle), fixable


def _search(t, rel, rx, fixable=False):
    m = rx.search(t.text(rel))
    return (rel, t.text(rel).count("\n", 0, m.start()) + 1, fixable) if m else None


def gold_coverage(t, cfg):
    n = cfg["thresholds"]["min_added_line_chars"]
    added = [l[1:].strip() for l in t.gold.splitlines() if l.startswith("+") and not l.startswith("+++")]
    added = [l for l in added if len(l) >= n]
    found = [l for l in added if l in t.text("instruction.md")]
    return (len(found) / len(added) if added else 0.0), (found[0] if found else "")


def error_fraction(t):
    lines = [l for l in t.text("instruction.md").splitlines() if l.strip()]
    return round(sum(bool(ERRLINE.match(l)) for l in lines) / max(1, len(lines)), 2)


def image_pin(t):
    if "@sha256:" in t.image:
        return "digest"
    return "latest" if t.image.endswith(":latest") or ":" not in t.image.split("/")[-1] else "tag"


def named_f2p(t):
    ins = t.text("instruction.md")
    names = {re.split(r"[ (:|\[]", x.split("::")[-1].split(" | ")[-1].strip())[0] for x in t.f2p}
    return sorted(x for x in names if len(x) > 6 and x.startswith("test") and re.search(rf"\b{re.escape(x)}\b", ins))


# ---- checks
def excluded(t, c): return ("task.toml", 1, False) if t.benchmark in c["scope"]["excluded_benchmarks"] else None

def flaky(t, c): return ("task.toml", 1, False) if t.id in c["scope"]["flaky_tasks"] else None

def index(t, c):
    bad_id = t.derived and t.derived.get("task_id") != t.id
    ok = t.in_registry and (t.manifest or {}).get("exported") is True and not bad_id
    return None if ok else _hit(t, "rsi_derived.json", '"task_id"')

def files(t, c):
    missing = [f for f in REQUIRED if f not in t.files]
    return (missing[0], 0, False) if missing else None

def canary(t, c):
    guid = c["scope"]["release_canary"]
    return None if guid in t.text("task.toml") or guid in t.text("rsi_derived.json") else ("task.toml", 0, True)

def network(t, c): return None if t.offline else _hit(t, "task.toml", "[environment]", True)
def unpinned(t, c): return _hit(t, t.image_file, t.image, True) if image_pin(t) == "latest" else None
def grader_net(t, c): return _search(t, "tests/test.sh", NET_GRADE, True)

def gold_full(t, c):
    cov, line = gold_coverage(t, c)
    return _hit(t, "instruction.md", line) if cov >= c["thresholds"]["gold_leak_reject"] else None

def gold_partial(t, c):
    cov, line = gold_coverage(t, c)
    th = c["thresholds"]
    return _hit(t, "instruction.md", line) if th["gold_leak_hold"] <= cov < th["gold_leak_reject"] else None

def diff_in_instr(t, c): return _search(t, "instruction.md", re.compile(r"diff --git|```diff"))

def names_f2p(t, c):
    n = named_f2p(t)
    return _search(t, "instruction.md", re.compile(rf"\b{re.escape(n[0])}\b")) if n else None

def error_text(t, c): return ("instruction.md", 1, False) if error_fraction(t) >= c["thresholds"]["error_line_fraction"] else None

def _key(t, name): return next((f'"{k}"' for k in (name, name.upper()) if k in t.config), "")
def weak_f2p(t, c): return _hit(t, "tests/config.json", _key(t, "fail_to_pass")) if len(t.f2p) < c["thresholds"]["min_f2p"] else None
def no_p2p(t, c): return _hit(t, "tests/config.json", _key(t, "pass_to_pass")) if not t.p2p else None
def gold_in_tests(t, c): return _hit(t, "tests/config.json", '"patch"', True) if t.gold.strip() else None
def verified_reset(t, c): return _search(t, "tests/test.sh", re.compile(r"git checkout [0-9a-f]{7,40}"))
def pro_reset(t, c): return _search(t, "tests/test.sh", re.compile(r"config\.get\('before_repo_set_cmd'\)"))

def pr_link(t, c):
    m = PR_LINK.search(t.hint)
    return _hit(t, "instruction.md", m.group(0), True) if m else None

def hint_code(t, c):
    m = HINT_CODE.search(t.hint)
    if not m:
        return None
    ins = t.text("instruction.md")
    return "instruction.md", ins.count("\n", 0, len(ins) - len(t.hint) + m.start()) + 1, True

def sib_keys(t, c):
    bad = [x for x in t.f2p + t.p2p if not any(r.match(x) for r in SIB_KEYS)]
    return ("tests/expected.json", max(1, lineno(t.text("tests/expected.json"), bad[0][:40])), False) if bad else None

def sib_commit(t, c):
    s = t.text("tests/test.sh")
    return _hit(t, "tests/test.sh", "git diff --cached HEAD") if "git diff --cached HEAD" in s and re.search(r"git reset --hard (-q )?HEAD", s) else None

def sib_pytest(t, c): return _hit(t, "tests/test.sh", "python -m pytest", True) if "sympy" in t.source_item and "python -m pytest" in t.text("tests/test.sh") else None
def sib_template(t, c): return _search(t, "instruction.md", re.compile(r"\AUnexpected behaviour in `"))
def sib_provenance(t, c): return None if "rsi_derived.json" in t.files else ("rsi_derived.json", 0, True)
def always(t, c): return ("task.toml", 1, False)

def json_escaped(t, c):
    s = t.text("instruction.md")
    return _hit(t, "instruction.md", "\\n", True) if s.count("\\n") > 5 and re.search(r'(?m)^"', s) else None

def grader_in_image(t, c):
    df = t.text("environment/Dockerfile")
    for m in re.finditer(r"(?mi)^\s*(?:COPY|ADD)\s+(.+)$", df):
        if GRADER_COPY.search(m.group(1)):
            return "environment/Dockerfile", df.count("\n", 0, m.start(1)) + 1, True
    return None


RULES = (
    Rule("G-EXCLUDED-BENCH", (), REJECT, excluded),
    Rule("G-FLAKY", (), REJECT, flaky),
    Rule("G-INDEX", (), REJECT, index, legacy="drop"),
    Rule("G-FILES", (), REJECT, files, legacy="drop"),
    Rule("G-CANARY", (), HOLD, canary, legacy="fix"),
    Rule("G-NETWORK", (), HOLD, network, ("D5",)),
    Rule("G-IMAGE-UNPINNED", (), HOLD, unpinned, ("PIN",)),     # PIN: only a pinned digest in the release clears it
    Rule("G-GRADER-NET", (), HOLD, grader_net, ("D5",)),
    Rule("V-GOLD-IN-INSTR", VERIFIED, REJECT, gold_full, legacy="drop"),
    Rule("V-GOLD-PARTIAL", VERIFIED, HOLD, gold_partial, legacy="fix"),
    Rule("V-DIFF-IN-INSTR", VERIFIED, HOLD, diff_in_instr, legacy="fix"),
    Rule("V-NAMES-F2P", VERIFIED, HOLD, names_f2p, legacy="fix"),
    Rule("V-ERROR-TEXT", VERIFIED, HOLD, error_text, legacy="fix"),
    Rule("V-WEAK-F2P", VERIFIED, HOLD, weak_f2p),
    Rule("V-NO-P2P", VERIFIED, HOLD, no_p2p),
    Rule("V-GOLD-IN-TESTS", VERIFIED, HOLD, gold_in_tests, ("D1",)),
    Rule("V-PARTIAL-RESET", VERIFIED, HOLD, verified_reset, ("D4", "D6")),
    Rule("H-PR-LINK", HINTED, HOLD, pr_link, legacy="fix"),
    Rule("H-CODE-IN-HINT", HINTED, HOLD, hint_code),
    Rule("S-UNPARSEABLE-KEYS", SIB, REJECT, sib_keys, legacy="drop"),
    Rule("S-COMMIT-BYPASS", SIB, REJECT, sib_commit, legacy="fix"),
    Rule("S-PYTEST-MISSING?", SIB, HOLD, sib_pytest, ("D7",)),
    Rule("S-TEMPLATE-ISSUE", SIB, HOLD, sib_template, legacy="fix"),
    Rule("S-NO-PROVENANCE", SIB, HOLD, sib_provenance),
    Rule("S-LOCAL-VALIDATION", SIB, HOLD, always, ("D2",)),
    Rule("P-JSON-ESCAPED", PRO, HOLD, json_escaped, legacy="fix"),
    Rule("P-NAMES-F2P", PRO, HOLD, names_f2p, legacy="fix"),
    Rule("P-NO-P2P", PRO, HOLD, no_p2p),
    Rule("P-WEAK-F2P", PRO, HOLD, weak_f2p),
    Rule("P-GOLD-IN-TESTS", PRO, HOLD, gold_in_tests, ("D1",)),
    Rule("P-PARTIAL-RESET", PRO, HOLD, pro_reset, ("D4", "D6")),
    Rule("T-GRADER-IN-IMAGE", TB, HOLD, grader_in_image, legacy="fix"),
    Rule("T-GRADER-NET", TB, HOLD, grader_net, ("D5",)),
)
BY_ID = {r.id: r for r in RULES}


def evaluate(t, cfg):
    """One decision row from static evidence only."""
    off = set(cfg["rules"]["disabled"])
    if off - set(BY_ID):
        raise ValueError(f"unknown rule ids in rules.disabled: {sorted(off - set(BY_ID))}")
    fired = []
    for r in RULES:
        if r.id in off or (r.groups and t.group not in r.groups):
            continue
        hit = r.check(t, cfg)
        if hit:
            fired.append({"id": r.id, "status": r.status, "evidence": f"{t.id}/{hit[0]}:{hit[1]}",
                          "fixable": hit[2], "blocking": r.blocking, "clears_by": list(r.clears_by)})
    status = (REJECT if any(f["status"] == REJECT for f in fired) else
              HOLD if any(f["blocking"] for f in fired) else CANDIDATE)
    legacy = {BY_ID[f["id"]].legacy for f in fired}
    metrics = {"image": t.image, "image_pin": image_pin(t), "offline": t.offline, "instr_error_fraction": error_fraction(t),
               "static_verdict": "drop" if "drop" in legacy else "fix" if "fix" in legacy else "ok"}
    if t.is_swe:
        metrics.update(f2p=len(t.f2p), p2p=len(t.p2p), gold_coverage=round(gold_coverage(t, cfg)[0], 4))
    return {"task_id": t.id, "source_benchmark": t.benchmark, "derivation": t.derivation, "source_item": t.source_item,
            "status": status, "rules_fired": fired, "metrics": metrics}
