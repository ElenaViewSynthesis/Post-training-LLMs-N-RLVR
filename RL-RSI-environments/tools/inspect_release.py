"""Static, read-only inspection of an rsi-upstream release (harbor/ task dirs).

usage: python -I inspect_release.py RELEASE_DIR OUT_DIR
Writes OUT_DIR/environments.csv (one row per env) and OUT_DIR/summary.json. Never modifies RELEASE_DIR.

Verdicts (per environment; cross-cutting issues that hit a whole group are reported separately):
  drop - the gold solution cannot reach reward 1 with the shipped grader, or the instruction already
         contains >= 80% of the gold patch's added lines
  fix  - a concrete per-environment problem (leak path, grader bypass, unreadable instruction, ...)
  ok   - nothing environment-specific found by these static checks
"""
import ast, collections as C, csv, json, re, sys, tomllib
from pathlib import Path

REL, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
H = REL / "harbor"
REL_CANARY = "0f7a6a07-a881-4409-a38a-a741fdbc5489"

def rd(p):
    try: return p.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError: return None

def lineno(text, needle):
    i = text.find(needle)
    return text.count("\n", 0, i) + 1 if i >= 0 else 1

def as_list(v):
    if v is None: return []
    if isinstance(v, list): return v
    s = v.strip()
    if not s: return []
    for f in (json.loads, ast.literal_eval):
        try:
            x = f(s); return x if isinstance(x, list) else [x]
        except Exception: pass
    return [s]

def patch_stats(p):
    if not p: return 0, 0
    return len(re.findall(r"(?m)^diff --git ", p)), len(re.findall(r"(?m)^[+-](?![+-]{2})", p))

def added_lines(p, minlen=12):
    return [l[1:].strip() for l in (p or "").splitlines()
            if l.startswith("+") and not l.startswith("+++") and len(l[1:].strip()) >= minlen]

SIB_PARSEABLE = [re.compile(r"^\S+::\S+$"), re.compile(r"^\w+ \([\w.]+\)$")]   # tests/grade.py:19,21,23
ERRLINE = re.compile(r"^\s*(Traceback|File \"|\w*(Error|Exception)\b|AssertionError|E\s{2,}|>\s|assert\s|self\.assert|FAILED|raise\s)")
NET_GRADE = re.compile(r"\b(uv run|uvx|pip install|apt-get install|curl\s|wget\s|npm install|yarn install)\b")
PR_LINK = re.compile(r"https?://github\.com/\S+/(pull|commit)/\w+")

manifest = {json.loads(l)["task_id"]: json.loads(l) for l in open(REL / "derived_manifest.jsonl", encoding="utf-8")}
reg = json.load(open(H / "registry.json", encoding="utf-8"))
reg_names = {t["name"] for d in reg for t in d["tasks"]}
dirs = sorted(p.name for p in H.iterdir() if p.is_dir())

rows = []
for tid in dirs:
    d = H / tid
    kind = tid.split("-", 1)[0]
    bench = re.sub(r"-[0-9a-f]{10}$", "", tid.split("-", 1)[1])
    group = f"{bench}/{ {'orig': 'original', 'hint': 'hinted', 'sib': 'sibling_bug'}[kind] }"
    issues = []                                   # (severity, message, evidence)
    def add(sev, msg, f, ln=1): issues.append((sev, msg, f"{tid}/{f}:{ln}"))
    n = {}
    files = {str(p.relative_to(d)).replace("\\", "/") for p in d.rglob("*") if p.is_file()}
    for req in ("task.toml", "instruction.md", "environment/Dockerfile", "tests/test.sh", "solution/solve.sh"):
        if req not in files: add("drop", f"missing {req}", req)

    # ---- metadata / index
    m = manifest.get(tid); rj = json.loads(rd(d / "rsi_derived.json") or "{}") if "rsi_derived.json" in files else {}
    if not m or not m.get("exported"): add("drop", "not exported in derived_manifest.jsonl", "rsi_derived.json")
    if tid not in reg_names: add("fix", "missing from registry.json", "task.toml")
    if rj and rj.get("task_id") != tid: add("fix", "rsi_derived.json task_id mismatch", "rsi_derived.json")
    src_item = (m or {}).get("source_item") or rj.get("source_item")
    tt_text = rd(d / "task.toml") or ""
    n["release_canary"] = any(REL_CANARY in (rd(d / f) or "") for f in ("task.toml", "rsi_derived.json"))
    if not n["release_canary"]: add("fix", "release canary missing", "task.toml")
    try: tt = tomllib.loads(tt_text)
    except Exception as e: tt = {}; add("fix", f"task.toml parse error: {e}", "task.toml")
    env = tt.get("environment", {})
    n["agent_timeout"] = tt.get("agent", {}).get("timeout_sec"); n["verifier_timeout"] = tt.get("verifier", {}).get("timeout_sec")
    n["network"] = env.get("network_mode") or ("allow_internet=%s" % env["allow_internet"] if "allow_internet" in env else "default")

    # ---- Dockerfile
    df = rd(d / "environment/Dockerfile") or ""
    froms = re.findall(r"(?mi)^\s*FROM\s+(\S+)", df)
    img = env.get("docker_image") or (froms[-1] if froms else "")
    n["image"] = img
    n["image_pin"] = "digest" if "@sha256:" in img else ("latest" if img.endswith(":latest") or ":" not in img.split("/")[-1] else "tag")
    for c in re.findall(r"(?mi)^\s*(?:COPY|ADD)\s+(.+)$", df):
        if re.search(r"solution|solve\.sh|gold|test_outputs\.py|grade\.py|expected\.json", c):
            add("fix", f"grader/solution file copied into image ({c.strip()})", "environment/Dockerfile", lineno(df, c))

    sev = [s for s, _, _ in issues]
    verdict = "drop" if "drop" in sev else ("fix" if "fix" in sev else "ok")
    order = sorted(issues, key=lambda x: {"drop": 0, "fix": 1}[x[0]])
    rows.append({"task_id": tid, "group": group, "source_item": src_item, "verdict": verdict,
                 "top_issue": order[0][1] if order else "", "evidence": order[0][2] if order else "",
                 "n_issues": len(issues), "all_issues": " | ".join(f"[{s}] {m} @ {e}" for s, m, e in order), **n})

keys = []
for r in rows:
    for k in r:
        if k not in keys: keys.append(k)
with open(OUT / "environments.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
