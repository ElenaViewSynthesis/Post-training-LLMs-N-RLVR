"""python -I rl_filter/__main__.py [filter|materialize|collect] ...  (run from the rsi-build folder)"""
import argparse, hashlib, json, sys, tomllib
from collections import Counter
from pathlib import Path

if not __package__:                      # -I leaves the working directory off sys.path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rl_filter import RULESET_VERSION, dynamic, plan as planner
from rl_filter.collect import collect
from rl_filter.load import load_release
from rl_filter.rules import CANDIDATE, HOLD, READY, REJECT, RULES, evaluate

STATUSES = (REJECT, HOLD, CANDIDATE, READY)


def decide(tasks, cfg, results=None):
    rows = [evaluate(t, cfg) for t in tasks]
    if results:
        d1, by_task = dynamic.read_results(results, {t.id: t for t in tasks})
        for t, r in zip(tasks, rows):
            dynamic.apply(t, r, d1, by_task.get(t.id))
    return rows


def table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|---|" + "---:|" * (len(head) - 1)]
                     + ["| " + " | ".join(map(str, r)) + " |" for r in body])


def summary(rows, plan, cfg, shas):
    group = lambda r: f"{r['source_benchmark']} / {r['derivation']}"
    groups = sorted({group(r) for r in rows})
    by = Counter((group(r), r["status"]) for r in rows)
    fired = Counter((f["id"], group(r)) for r in rows for f in r["rules_fired"])
    s = ["# RL filter summary", "", f"Rule set {RULESET_VERSION}", "", *(f"* {k} sha256: `{v}`" for k, v in shas), "", "## Status per group", "",
         table(["Group", *STATUSES, "Total"], [[g, *(by[g, x] for x in STATUSES), sum(by[g, x] for x in STATUSES)] for g in groups]
               + [["**Total**", *(sum(by[g, x] for g in groups) for x in STATUSES), len(rows)]]), "",
         "CANDIDATE means no REJECT rule and no blocking HOLD rule fired. Rules marked with a clearing check below are carried as open until that check passes.",
         "Terminal-Bench 2 tasks are benchmark items from the derive split: after training on them, only the 29-task holdout gives valid Terminal-Bench scores.",
         "", "## Tasks per rule", ""]
    body = []
    for r in RULES:
        n = sum(fired[r.id, g] for g in groups)
        body.append([f"{r.id} ({r.status}{'' if r.blocking else ', cleared by ' + '+'.join(r.clears_by)})", n])
    s += [table(["Rule", "Tasks"], body), "", "## SWE candidates by F2P threshold", "",
          "Candidates if `min_f2p` were set to each value, before any dynamic result.", ""]
    swe = [g for g in groups if g.startswith("swe-bench")]
    ks = cfg["thresholds"]["report_f2p"]
    def cand(r, k):
        weak = {"V-WEAK-F2P", "P-WEAK-F2P"}
        return r["metrics"]["f2p"] >= k and not any(f["status"] == REJECT or (f["blocking"] and f["id"] not in weak) for f in r["rules_fired"])
    s += [table(["Group", *(f"F2P >= {k}" for k in ks)], [[g, *(sum(cand(r, k) for r in rows if group(r) == g) for k in ks)] for g in swe]), ""]
    fails = Counter(x for r in rows for x in {f"{f['check']} {f['reason']}" for f in r.get("dynamic", {}).get("failures", [])})
    if any("dynamic" in r for r in rows):
        s += ["## Dynamic results", "", table(["Failure", "Tasks"], sorted(fails.items())), ""]
    s += ["## Run plan", "", "Tasks that are still candidates. Runs need the user's approval and a budget.", "",
          table(["Batch", "Tasks", "Container runs", "Rows needing a hand-written script"],
                [[b, len({p["task_id"] for p in plan if p["batch"] == b}), sum(p["runs"] for p in plan if p["batch"] == b and not p["needs_manual_script"]),
                  sum(p["needs_manual_script"] for p in plan if p["batch"] == b)] for b in sorted({p["batch"] for p in plan})]), ""]
    return "\n".join(s)


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def run(release, config, out, results=None):
    raw = Path(config).read_bytes()
    cfg = tomllib.loads(raw.decode("utf-8"))
    out = Path(out)
    if out.resolve().is_relative_to(Path(release).resolve()):
        raise ValueError("--out must not be inside the release")
    tasks, sha = load_release(release)
    rows = decide(tasks, cfg, results)
    plan = planner.build(tasks, rows, cfg)
    shas = [("release files read", sha), ("config", hashlib.sha256(raw).hexdigest())]
    if results:
        shas.append(("dynamic results", hashlib.sha256(Path(results).read_bytes()).hexdigest()))
    out.mkdir(parents=True, exist_ok=True)
    dump = lambda xs: "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in xs)
    write(out / "decisions.jsonl", dump(rows))
    write(out / "run_plan.jsonl", dump(plan))
    for name, st in (("candidates.txt", CANDIDATE), ("ready.txt", READY)):
        write(out / name, "".join(r["task_id"] + "\n" for r in rows if r["status"] == st))
    text = summary(rows, plan, cfg, shas)
    write(out / "SUMMARY.md", text)
    return rows, plan, text


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(prog="rl_filter")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("filter", help="write decisions, candidates, run plan and summary")
    f.add_argument("--config", default=here / "config.toml")
    f.add_argument("--dynamic-results")
    f.add_argument("--out", default="out/rl_filter")
    m = sub.add_parser("materialize", help="create the modified task copy one plan row needs")
    m.add_argument("--plan", default="out/rl_filter/run_plan.jsonl")
    m.add_argument("--plan-id", required=True)
    m.add_argument("--dest", default=planner.VARIANTS)
    c = sub.add_parser("collect", help="turn finished Harbor jobs into a dynamic-results file")
    c.add_argument("--plan", default="out/rl_filter/run_plan.jsonl")
    c.add_argument("--jobs", default=planner.JOBS)
    c.add_argument("--results", default="out/rl_filter_jobs/results.jsonl")
    for p in (f, m):
        p.add_argument("--release", default="out/release")
    a = ap.parse_args()
    if a.cmd == "collect":
        rows = collect(a.jobs, a.plan)
        write(a.results, "".join(json.dumps(x, sort_keys=True) + "\n" for x in rows))
        print(f"{len(rows)} rows -> {a.results}")
    elif a.cmd == "materialize":
        print(planner.materialize(a.release, a.plan, a.plan_id, a.dest))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(run(a.release, a.config, a.out, a.dynamic_results)[2])


if __name__ == "__main__":
    main()
