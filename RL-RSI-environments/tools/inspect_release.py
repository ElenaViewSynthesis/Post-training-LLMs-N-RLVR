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

    # ---- grader
    ts = rd(d / "tests/test.sh") or ""
    n["grader_needs_network"] = bool(NET_GRADE.search(ts))
    n["reward_file"] = "reward.json" if "reward.json" in ts else ("reward.txt" if "reward.txt" in ts else "?")
    f2p, p2p, gold = [], [], ""
    cfg = json.loads(rd(d / "tests/config.json") or "{}") if "tests/config.json" in files else {}
    if cfg:
        f2p = as_list(cfg.get("FAIL_TO_PASS", cfg.get("fail_to_pass"))); p2p = as_list(cfg.get("PASS_TO_PASS", cfg.get("pass_to_pass")))
        gold = cfg.get("patch", "")
    if kind == "sib":
        ex = json.loads(rd(d / "tests/expected.json") or "{}")
        f2p, p2p = ex.get("fail_to_pass", []), ex.get("pass_to_pass", [])
        bad = [t for t in f2p + p2p if not any(r.match(t) for r in SIB_PARSEABLE)]
        n["sib_unparseable_names"] = len(bad)
        if bad:
            add("drop", f"grade.py cannot produce {len(bad)} of {len(f2p)+len(p2p)} expected test keys (e.g. {bad[0][:50]!r}); gold cannot score 1",
                "tests/expected.json", lineno(rd(d / "tests/expected.json") or "", bad[0][:40]))
        if "git diff --cached HEAD" in ts and "git reset --hard -q HEAD" in ts:
            add("fix", "agent can `git commit` test edits: grader diffs against HEAD, then resets to HEAD", "tests/test.sh", lineno(ts, "git diff --cached HEAD"))
        if "python -m pytest" in ts and "sympy" in (src_item or ""):
            n["sib_sympy_pytest"] = True   # open question: is pytest in the sympy SWE-bench image?
        bp = rd(d / "environment/bug.patch") or ""
        plus = [l[1:].strip() for l in bp.splitlines() if l.startswith("+") and not l.startswith("+++")]
        n["mutation_type"] = ("statement->pass" if plus and all(x in ("pass", "") for x in plus) else
                              "return-change" if any(x.startswith("return") for x in plus) else
                              "condition-change" if any(re.match(r"(if|elif|while)\b", x) for x in plus) else "other")
        n["mutation_lines"] = patch_stats(bp)[1]
        gold = bp
    if bench != "terminal-bench-2":
        n["f2p"], n["p2p"] = len(f2p), len(p2p)
        if not f2p: add("drop", "no FAIL_TO_PASS tests", "tests/config.json")
    n["gold_files"], n["gold_lines"] = patch_stats(gold)

    # ---- instruction
    ins = rd(d / "instruction.md") or ""
    lines = [l for l in ins.splitlines() if l.strip()]
    n["instr_chars"] = len(ins)
    n["instr_err_frac"] = round(sum(bool(ERRLINE.match(l)) for l in lines) / max(1, len(lines)), 2)
    if kind != "sib" and bench != "terminal-bench-2":
        al = added_lines(gold)
        cov = sum(l in ins for l in al) / len(al) if al else 0.0
        n["gold_cov"] = round(cov, 2)
        hit = next((l for l in al if l in ins), None)
        if cov >= 0.8: add("drop", f"instruction already contains {cov:.0%} of the gold patch's added lines", "instruction.md", lineno(ins, hit))
        elif cov >= 0.5: add("fix", f"instruction contains {cov:.0%} of the gold patch's added lines", "instruction.md", lineno(ins, hit))
        elif "diff --git" in ins or "```diff" in ins: add("fix", "instruction contains a diff (partial fix)", "instruction.md", lineno(ins, "diff"))
    if kind == "hint":
        k = "Hints from the issue discussion:"
        hint = ins.split(k, 1)[1] if k in ins else ""
        n["hint_chars"] = len(hint)
        pr = PR_LINK.search(hint)
        if pr: add("fix", f"hint links the upstream fix ({pr.group(0)[:70]}) and network is not disabled", "instruction.md", lineno(ins, pr.group(0)))
    if len(ins.strip()) < 100: add("fix", f"very short instruction ({len(ins.strip())} chars)", "instruction.md")
    if n["instr_err_frac"] >= 0.4: add("fix", f"instruction is mostly error/traceback lines ({n['instr_err_frac']:.0%})", "instruction.md")
    if kind == "sib": add("fix", "template issue text ('Unexpected behaviour in `fn`' + one error excerpt)", "instruction.md")
    if ins.count("\\n") > 5 and re.search(r'(?m)^"', ins): add("fix", "problem statement is a JSON-quoted string with literal \\n escapes", "instruction.md", lineno(ins, "\\n"))
    fnames = {re.split(r"[ (:|\[]", t.split("::")[-1].split(" | ")[-1].strip())[0] for t in f2p}
    named = sorted(x for x in fnames if len(x) > 6 and x.startswith("test") and re.search(rf"\b{re.escape(x)}\b", ins))
    if named: add("fix", f"instruction names hidden failing test(s): {named[:2]}", "instruction.md", lineno(ins, named[0]))
    n["weak_f2p"] = bench != "terminal-bench-2" and 0 < len(f2p) <= 2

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

def stats(vals):
    v = sorted(x for x in vals if isinstance(x, (int, float)) and not isinstance(x, bool))
    return {} if not v else {"min": v[0], "median": v[len(v) // 2], "p90": v[int(len(v) * .9)], "max": v[-1]}

groups = sorted({r["group"] for r in rows})
summary = {"n_dirs": len(dirs), "registry_entries": len(reg_names), "registry_vs_dirs_mismatch": sorted(reg_names ^ set(dirs)),
           "manifest_exported": sum(bool(r["exported"]) for r in manifest.values()),
           "verdicts": {g: dict(C.Counter(r["verdict"] for r in rows if r["group"] == g)) for g in groups},
           "issues": {g: C.Counter(re.sub(r"\(.*|\d+%|\d+ of \d+|'.*", "", s.split("] ", 1)[1].split(" @ ")[0]).strip()
                                   for r in rows if r["group"] == g for s in r["all_issues"].split(" | ") if s).most_common() for g in groups},
           "per_group": {}}
for g in groups:
    rr = [r for r in rows if r["group"] == g]
    pg = {k: stats([r.get(k) for r in rr]) for k in ("f2p", "p2p", "gold_lines", "gold_files", "gold_cov", "instr_chars", "hint_chars", "mutation_lines")}
    pg.update({k: dict(C.Counter(str(r.get(k)) for r in rr)) for k in ("network", "image_pin", "reward_file", "grader_needs_network")})
    pg["timeouts(agent,verifier)"] = dict(C.Counter(f"{r['agent_timeout']},{r['verifier_timeout']}" for r in rr))
    pg["weak_f2p(<=2)"] = sum(bool(r.get("weak_f2p")) for r in rr)
    if g.endswith("sibling_bug"):
        pg["mutation_type"] = dict(C.Counter(r["mutation_type"] for r in rr))
        pg["source_repos"] = dict(C.Counter(r["source_item"].split("__")[0] for r in rr))
        pg["sympy_pytest"] = sum(bool(r.get("sib_sympy_pytest")) for r in rr)
    summary["per_group"][g] = pg
json.dump(summary, open(OUT / "summary.json", "w", encoding="utf-8"), indent=1, default=str)
print(json.dumps({k: summary[k] for k in ("n_dirs", "registry_entries", "registry_vs_dirs_mismatch", "manifest_exported", "verdicts", "issues")}, indent=1, default=str))
