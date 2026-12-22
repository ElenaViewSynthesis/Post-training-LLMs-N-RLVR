"""Local pilot: execution-validated sibling bugs for a few SWE-bench Verified derive-split items.

Runs each item's own tests in a local checkout at its base commit (Python venvs instead of the official
images), so results carry validated_in="local-py3.9" and must be re-validated in the official image
(modal_app.py --stage bench-siblings) before RL use. Each sibling's gold fix is then re-checked in a
fresh sandbox.

  python scripts/pilot_siblings_local.py --release out/release --plan pilot_plan.json --out out/siblings_pilot.jsonl
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from rsi_upstream.augment.bench import load_task
from rsi_upstream.augment.release import gate_record, load_release_gate
from rsi_upstream.augment.swe_derive import ENSURE_PYTEST_CONDA, sibling_bundles, test_command
from rsi_upstream.sandbox import LocalSandbox, make_factory
from rsi_upstream.schema import TaskBundle, write_jsonl
from rsi_upstream.verify import verify_swe


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", required=True, help="release dir from rsi-upstream bench-derive (holdout gate)")
    ap.add_argument("--plan", required=True, help="JSON list: {task_dir, repo_dir, python, pythonpath, n_candidates}")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    gate = load_release_gate(a.release)
    split = {r["item_id"]: r["split"] for r in json.loads((Path(a.release) / "split_manifest.json").read_text())["items"]}
    release_canary = (Path(a.release) / "CANARY.txt").read_text().split("GUID ")[1].split()[0]
    out, report = [], []
    for step in json.loads(Path(a.plan).read_text()):
        item = load_task(step["task_dir"], step.get("benchmark", "swe-bench-verified"))
        assert split.get(item.item_id) == "derive", f"{item.item_id} is not in the derive split"
        official_cmd, targets = test_command(item, conda=True)
        local_cmd = f"PYTHONPATH={step['pythonpath']} {step['python']} " + (
            "tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 1" if "runtests" in official_cmd
            else "-m pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider")
        t0 = time.time()
        sb = LocalSandbox(step["repo_dir"], allow_unsafe=True, virtual_root=item.workdir)
        try:
            sibs = sibling_bundles(sb, item, release_canary, n_candidates=step.get("n_candidates", 20),
                                   seed=step.get("seed", 0), test_cmd=local_cmd, targets=targets,
                                   env_run=None if "runtests" in official_cmd else [ENSURE_PYTEST_CONDA],
                                   validated_in="local-py3.9 (re-validate in the official image)")
        except Exception as e:   # environment problems are reported per item, not fatal for the run
            report.append({"item": item.item_id, "error": repr(e)[:400]})
            print(json.dumps(report[-1]), flush=True)
            continue
        finally:
            sb.close()
        for b in sibs:   # logs name the local interpreter: report the image's instead
            b.payload["failing_test_log"] = b.payload.get("failing_test_log", "").replace(step["python"], "python")
        fac = make_factory("local", allow_unsafe=True)
        verified = 0
        for b in sibs:
            local = TaskBundle.from_dict(b.to_dict())
            local.environment["local_dir"] = step["repo_dir"]
            res = verify_swe(local, local.solution["patch"], fac)        # gold fix in a fresh sandbox
            b.meta["local_gold_check"] = res["reward"]
            verified += res["reward"] == 1.0
            b.verifier["test_cmd"] = official_cmd                         # what the official image runs
            gate_record(gate, b)
        kept = [b for b in sibs if b.meta["local_gold_check"] == 1.0 and b.meta["holdout_gate"]["passed"]]
        out += kept
        report.append({"item": item.item_id, "siblings": len(sibs), "gold_verified": verified, "kept": len(kept),
                       "mutators": sorted({b.payload["mutator"] for b in kept}),
                       "overlap_gold_hunk": sum(b.meta["overlaps_gold_hunk"] for b in kept),
                       "minutes": round((time.time() - t0) / 60, 1)})
        print(json.dumps(report[-1]), flush=True)
        write_jsonl(a.out, out)                                            # checkpoint after every item
        Path(a.out).with_suffix(".report.json").write_text(json.dumps(report, indent=1))
    write_jsonl(a.out, out)
    Path(a.out).with_suffix(".report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
