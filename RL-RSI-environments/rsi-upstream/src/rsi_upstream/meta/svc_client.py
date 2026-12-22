"""`rsi-svc`: the research agent's client for the services behind a meta task (served by modal_app.py).

Mirrors RSIGym's Everything-as-a-Service split: generation, rollouts in sandboxes, locked LoRA
training, dev-split evaluation and a shared budget, all behind one key.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from typing import Any


def _call(path: str, body: dict[str, Any] | None = None, method: str = "POST") -> dict[str, Any]:
    url = os.environ["RSI_SERVICES_URL"].rstrip("/") + path
    data = json.dumps(body or {}).encode() if method == "POST" else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ["RSI_SERVICES_KEY"]})
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.loads(r.read())


def _wait(job: dict[str, Any], poll: int = 30) -> dict[str, Any]:
    while True:
        st = _call(f"/job/{job['job_id']}", method="GET")
        if st.get("status") in {"done", "failed"}:
            return st
        time.sleep(poll)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rsi-svc", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("budget", help="remaining USD / GPU-hours")
    s = sub.add_parser("chat", help="one chat completion from a gateway model")
    s.add_argument("--model", required=True)
    s.add_argument("--messages", required=True, help="JSON file with a messages list")
    s = sub.add_parser("rollout", help="roll out task bundles in sandboxes with a gateway model; returns verified trajectories")
    s.add_argument("--tasks", required=True, help="JSONL of task bundles (e.g. from train_pool.jsonl)")
    s.add_argument("--model", required=True)
    s.add_argument("--k", type=int, default=4)
    s.add_argument("--out", required=True)
    s = sub.add_parser("train", help="LoRA SFT with the locked config")
    s.add_argument("--data", required=True, help="messages JSONL")
    s = sub.add_parser("eval", help="score a checkpoint on the dev split")
    s.add_argument("--checkpoint", required=True)
    s.add_argument("--split", default="dev", choices=["dev"])
    s = sub.add_parser("job", help="job status")
    s.add_argument("job_id")
    a = ap.parse_args(argv)
    if a.cmd == "budget":
        out = _call("/budget", method="GET")
    elif a.cmd == "chat":
        out = _call("/chat", {"model": a.model, "messages": json.load(open(a.messages))})
    elif a.cmd == "rollout":
        tasks = [json.loads(x) for x in open(a.tasks) if x.strip()]
        st = _wait(_call("/rollout", {"tasks": tasks, "model": a.model, "k": a.k}))
        with open(a.out, "w") as f:
            for t in st.get("result", {}).get("trajectories", []):
                f.write(json.dumps(t) + "\n")
        out = {k: v for k, v in st.items() if k != "result"}
    elif a.cmd == "train":
        out = _wait(_call("/train", {"data_jsonl": open(a.data).read()}))
    elif a.cmd == "eval":
        out = _wait(_call("/eval", {"checkpoint": a.checkpoint, "split": a.split}))
    else:
        out = _call(f"/job/{a.job_id}", method="GET")
    json.dump(out, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
