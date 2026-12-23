"""Modal deployment for rsi-upstream: open-model serving, sandboxed synthesis/rollouts, probe training,
and the services behind RSI meta-tasks.

  modal deploy modal_app.py                              # policy server + services web app
  modal run modal_app.py::probe_image --image swebench/swesmith.x86_64.andialbrecht_1776_sqlparse.e57923b3
  modal run modal_app.py --stage index                   # cl100k/13 decontam index incl. HF full sets
  modal run modal_app.py --stage mutate --repos 20       # SWE-smith catalogue repos (eval repos excluded)
  modal run modal_app.py --stage rollout --tasks /data/swe/tasks.jsonl --base-url https://...-policy.modal.run/v1

Secrets: create one Modal secret named `rsi-upstream` with RSI_LLM_API_KEY (served-model key),
HF_TOKEN, RSI_SERVICES_KEY and RSI_SCORER_VERIFIER_KEY.

Status: written against the Modal 1.x SDK (modal 1.7 signatures checked); it has not been run
end to end. Start with `probe_image` and a 2-repo `mutate` before scaling out.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
from pathlib import Path

import modal

APP = "rsi-upstream"
DATA = "/data"
app = modal.App(APP)
data_vol = modal.Volume.from_name("rsi-upstream-data", create_if_missing=True)
hf_vol = modal.Volume.from_name("hf-cache", create_if_missing=True)
secret = modal.Secret.from_name("rsi-upstream")

# Serving settings per policy model, from recipes.vllm.ai (4x Blackwell). Reasoning effort is a server default, so every
# caller gets it: at the models' own default (max) the reasoning can use up max_tokens and leave the answer empty.
# RSI_POLICY_ARGS replaces a preset's args, e.g. to drop the Blackwell-only --moe-backend on H100/H200.
POLICY_PRESETS = {
    "PrimeIntellect/INTELLECT-4": {          # needs vLLM >= 0.37 (unreleased): nightly of 2026-12-22, pinned by digest
        "image": "vllm/vllm-openai@sha256:5b98bd1ff3a05d6769438a24fdf2b700a6a97fd34a2981379d49f8b28c65e903",
        "gpu": "B200:4", "tp": 4,
        "args": "--tokenizer-mode intellect4 --reasoning-parser intellect4 --tool-call-parser intellect4 "
                "--enable-auto-tool-choice --kv-cache-dtype fp8 --block-size 256 --moe-backend flashinfer_trtllm "
                "--attention_config.indexer_kv_dtype mxfp4 --default-chat-template-kwargs '{\"depth\": \"low\"}'"},
    "reflection/Beam-1.0-501B-A23B-NVFP4": {  # the 294 GB build of reflection/Beam-1.0-501B-A23B (1,003 GB)
        "image": "vllm/vllm-openai:reflection-project-iris", "gpu": "B200:4", "tp": 4,
        "args": "--reasoning-parser beam --tool-call-parser beam --enable-auto-tool-choice --kv-cache-dtype fp8 "
                "--default-chat-template-kwargs '{\"reasoning_effort\": \"low\"}'"},
}
POLICY_MODEL = os.environ.get("RSI_POLICY_MODEL", "PrimeIntellect/INTELLECT-4")
_preset = POLICY_PRESETS.get(POLICY_MODEL, {"image": None, "gpu": "H100:2", "tp": 2, "args": ""})
POLICY_GPU = os.environ.get("RSI_POLICY_GPU", _preset["gpu"])
POLICY_TP = int(os.environ.get("RSI_POLICY_TP", _preset["tp"]))
POLICY_ARGS = os.environ.get("RSI_POLICY_ARGS", _preset["args"])
MAX_LEN = int(os.environ.get("RSI_MAX_MODEL_LEN", "65536"))
PROBE_GPU = os.environ.get("RSI_PROBE_GPU", "H100")

base_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git")
    .pip_install("datasets>=2.19", "tiktoken>=0.7", "fastapi[standard]>=0.115")
    .add_local_python_source("rsi_upstream")
)
vllm_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.1-devel-ubuntu22.04", add_python="3.12")
    .pip_install("vllm", "hf_transfer")              # pin the vLLM version you validate against
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)
# The container re-imports this module without the deployer's shell variables, so pass the resolved values along.
policy_env = {"RSI_POLICY_MODEL": POLICY_MODEL, "RSI_POLICY_TP": str(POLICY_TP), "RSI_POLICY_ARGS": POLICY_ARGS,
              "RSI_MAX_MODEL_LEN": str(MAX_LEN), "VLLM_ENGINE_READY_TIMEOUT_S": "3600"}
policy_image = (modal.Image.from_registry(_preset["image"]).entrypoint([]) if _preset["image"] else vllm_image).env(policy_env)
train_image = (
    vllm_image.pip_install("peft>=0.13", "transformers>=4.50", "accelerate", "datasets>=2.19", "tiktoken>=0.7",
                           "fastapi[standard]>=0.115")
    .add_local_file(str(Path(__file__).parent / "scripts" / "probe_sft.py"), "/root/probe_sft.py")
    .add_local_python_source("rsi_upstream")
)


# ----------------------------------------------------------------------------- policy servers


@app.function(image=policy_image, gpu=POLICY_GPU, volumes={"/root/.cache/huggingface": hf_vol}, secrets=[secret],
              timeout=24 * 3600, scaledown_window=15 * 60)
@modal.concurrent(max_inputs=64)
@modal.web_server(port=8000, startup_timeout=90 * 60)     # ~300 GB of weights, then up to 20 min of kernel autotuning
def policy():
    """OpenAI-compatible endpoint at <url>/v1, served-model-name `policy`."""
    subprocess.Popen(["vllm", "serve", POLICY_MODEL, "--served-model-name", "policy", "--host", "0.0.0.0",
                      "--port", "8000", "--tensor-parallel-size", str(POLICY_TP), "--max-model-len", str(MAX_LEN),
                      "--enable-prefix-caching", "--api-key", os.environ["RSI_LLM_API_KEY"], *shlex.split(POLICY_ARGS)])


sglang_image = modal.Image.from_registry("lmsysorg/sglang:latest").env({"HF_HUB_ENABLE_HF_TRANSFER": "1", **policy_env})


@app.function(image=sglang_image, gpu=POLICY_GPU, volumes={"/root/.cache/huggingface": hf_vol}, secrets=[secret],
              timeout=24 * 3600, scaledown_window=15 * 60)
@modal.concurrent(max_inputs=64)
@modal.web_server(port=8000, startup_timeout=45 * 60)
def policy_sglang():
    """For models without a vLLM preset; POLICY_PRESETS args are vLLM flags and are not used here."""
    subprocess.Popen(["python3", "-m", "sglang.launch_server", "--model-path", POLICY_MODEL, "--served-model-name",
                      "policy", "--host", "0.0.0.0", "--port", "8000", "--tp", str(POLICY_TP),
                      "--context-length", str(MAX_LEN), "--api-key", os.environ["RSI_LLM_API_KEY"]])


# ----------------------------------------------------------------------------- synthesis


@app.function(image=base_image, timeout=1800)
def probe_image(image: str, workdir: str = "/testbed") -> str:
    """Check an environment image's layout before using it (repo location, git state, test env)."""
    from rsi_upstream.sandbox import ModalSandbox
    sb = ModalSandbox(image, workdir=workdir, app_name=f"{APP}-sandboxes")
    try:
        out = sb.exec("pwd; git log --oneline -1; git status --short | head; ls | head -20; "
                      "source /opt/miniconda3/bin/activate 2>/dev/null && conda activate testbed 2>/dev/null; "
                      "python --version; python -c 'import pytest; print(pytest.__version__)'", timeout=300)
        return out.output
    finally:
        sb.close()


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=6 * 3600, memory=16384)
def build_index(hf_sets: list[str] | None = None) -> dict:
    """cl100k/13 index over RSIGym + RSIBench-Data eval sets plus full HF sets (default: SWE-bench Multilingual)."""
    from rsi_upstream.decontam import build_index as _build, collect_eval_items
    from rsi_upstream.textnorm import Shingler
    for repo in ("RSIGym", "RSIBench-Data"):
        if not Path(f"/tmp/{repo}").exists():
            subprocess.run(["git", "clone", "-q", "--depth", "1", f"https://github.com/evolvent-ai/{repo}", f"/tmp/{repo}"],
                           check=True, env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    items = collect_eval_items("/tmp/RSIGym", "/tmp/RSIBench-Data",
                               hf_sets=hf_sets if hf_sets is not None else ["SWE-bench/SWE-bench_Multilingual"])
    idx = _build(items, Shingler("cl100k", 13), sources=["evolvent-ai/RSIGym", "evolvent-ai/RSIBench-Data", *(hf_sets or [])])
    idx.save(f"{DATA}/decontam_index")
    data_vol.commit()
    return idx.stats()


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=12 * 3600, max_containers=64)
def mutate_repo(entry: dict, n_candidates: int = 40, seed: int = 0, base_url: str | None = None) -> list[dict]:
    """Validated mutation tasks for one SWE-smith catalogue repo, inside its own SWE-smith image."""
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.sandbox import ModalSandbox
    from rsi_upstream.sources.swe import SWE_SMITH_TEST_CMD
    from rsi_upstream.synth.swe_issue import write_issue
    from rsi_upstream.synth.swe_mutate import MutationConfig, SweMutationSynth
    env = {"image": entry["image"], "workdir": "/testbed", "setup": []}
    sb = ModalSandbox(entry["image"], workdir="/testbed", app_name=f"{APP}-sandboxes", timeout=12 * 3600)
    try:
        synth = SweMutationSynth(sb, repo=entry["full_name"], base_commit=entry["commit"], environment=env,
                                 cfg=MutationConfig(n_candidates=n_candidates, test_cmd=SWE_SMITH_TEST_CMD, seed=seed),
                                 source="mutation:swe-smith-env", upstream_license=entry.get("license"))
        bundles = list(synth.run())
    except Exception as e:  # repos whose baseline does not parse are skipped, not fatal
        print(f"[mutate] {entry['full_name']}: {e!r}"[:500])
        return []
    finally:
        sb.close()
    client = ChatClient(base_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"]) if base_url else None
    return [b.to_dict() for b in (write_issue(b, client) for b in bundles) if b is not None]


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=24 * 3600, max_containers=32)
def rollout_shard(bundles: list[dict], base_url: str, k: int = 4, fmt: str = "xml_tool_call",
                  terminal_fmt: str = "terminus2_json", step_limit: int = 100, temperature: float = 1.0,
                  index: str = "decontam_index", repo_policy: str = "exclude", task_root: str | None = None) -> list[dict]:
    """Benchmark-derived tasks: index="release/holdout_index", repo_policy="allow", task_root=f"{DATA}/release"."""
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.agent.loop import LoopConfig
    from rsi_upstream.decontam import DecontamGate, DecontamIndex
    from rsi_upstream.pipeline import RolloutConfig, run_rollouts
    from rsi_upstream.sandbox import make_factory
    from rsi_upstream.schema import TaskBundle, resolve_task_paths
    gate = DecontamGate(DecontamIndex.load(f"{DATA}/{index}"), repo_policy=repo_policy)
    cfg = RolloutConfig(k=k, action_format=fmt, terminal_format=terminal_fmt, max_workers=16,
                        loop=LoopConfig(step_limit=step_limit, sampling={"temperature": temperature, "top_p": 0.95,
                                                                        "max_tokens": 16384}))
    tasks = [TaskBundle.from_dict(b) for b in bundles]
    if task_root:
        tasks = [resolve_task_paths(b, task_root) for b in tasks]
    trajs = run_rollouts(tasks, lambda: ChatClient(base_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"]),
                         make_factory("modal", network=False), cfg, gate)
    return [t.to_dict() for t in trajs]


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=12 * 3600, max_containers=32)
def terminal_shard(n: int, seed: int, base_url: str) -> list[dict]:
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.sandbox import make_factory
    from rsi_upstream.synth.terminal_gen import TerminalGenConfig, TerminalTaskSynth
    synth = TerminalTaskSynth(ChatClient(base_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"]),
                              make_factory("modal"), TerminalGenConfig(seed=seed))
    return [b.to_dict() for b in (synth.generate_one() for _ in range(n)) if b is not None]


# ----------------------------------------------------------------------------- benchmark-derived augmentation


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=6 * 3600, max_containers=64)
def bench_siblings(item: dict, release_canary: str, n_candidates: int = 24, seed: int = 0,
                   base_url: str | None = None) -> list[dict]:
    """Sibling bugs for one derive-split SWE item, validated inside its official image (pytest baked in).
    With base_url, issue text is written by the served policy model; otherwise by the template."""
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.augment.bench import BenchItem
    from rsi_upstream.augment.release import gate_record, load_release_gate
    from rsi_upstream.augment.swe_derive import ENSURE_PYTEST_CONDA, sibling_bundles, test_command
    from rsi_upstream.sandbox import ModalSandbox
    it = BenchItem.from_dict(item)
    cmd, _ = test_command(it)
    run = None if "runtests" in cmd else [ENSURE_PYTEST_CONDA]
    client = ChatClient(base_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"]) if base_url else None
    sb = ModalSandbox(it.image, workdir=it.workdir, app_name=f"{APP}-sandboxes", timeout=6 * 3600, run=run)
    try:
        sibs = sibling_bundles(sb, it, release_canary, n_candidates=n_candidates, seed=seed, env_run=run,
                               validated_in="official-image", issue_client=client)
    except Exception as e:
        print(f"[bench_siblings] {it.item_id}: {e!r}"[:500])
        return []
    finally:
        sb.close()
    gate = load_release_gate(f"{DATA}/release")
    for b in sibs:
        gate_record(gate, b)
    return [b.to_dict() for b in sibs if b.meta["holdout_gate"]["passed"]]


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=6 * 3600, max_containers=16)
def bench_rewrites(items: list[dict], release_canary: str, base_url: str) -> list[dict]:
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.augment.bench import BenchItem
    from rsi_upstream.augment.release import gate_record, load_release_gate
    from rsi_upstream.augment.swe_derive import issue_rewrite_bundle
    client = ChatClient(base_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"])
    gate = load_release_gate(f"{DATA}/release")
    out = []
    for d in items:
        b = issue_rewrite_bundle(BenchItem.from_dict(d), client, release_canary)
        if b is not None and gate_record(gate, b)["passed"]:
            out.append(b.to_dict())
    return out


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=12 * 3600, max_containers=16)
def bench_tb_variants(item: dict, release_canary: str, base_url: str, n: int = 2) -> list[dict]:
    """Re-parameterized Terminal-Bench 2 variants, validated in the original task's image."""
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.augment.bench import BenchItem
    from rsi_upstream.augment.release import gate_record, load_release_gate
    from rsi_upstream.augment.terminal_derive import reparam_variant
    from rsi_upstream.sandbox import make_factory
    it = BenchItem.from_dict(item)
    client = ChatClient(base_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"])
    gate = load_release_gate(f"{DATA}/release")
    out = []
    for _ in range(n):
        b = reparam_variant(it, client, make_factory("modal"), release_canary)
        if b is not None and gate_record(gate, b)["passed"]:
            out.append(b.to_dict())
    return out


# ----------------------------------------------------------------------------- probe training / eval


@app.function(image=train_image, gpu=PROBE_GPU, volumes={DATA: data_vol, "/root/.cache/huggingface": hf_vol},
              secrets=[secret], timeout=12 * 3600)
def train_probe(data_jsonl: str, base_model: str, lock: dict, run_name: str) -> str:
    """LoRA SFT. Set RSI_TRAIN_CMD (e.g. your prime-rl SFT launch with {data} {out} {model}) to replace the
    built-in probe trainer."""
    out = f"{DATA}/ckpt/{run_name}"
    Path(out).mkdir(parents=True, exist_ok=True)
    data = f"{out}/train.jsonl"
    Path(data).write_text(data_jsonl)
    tmpl = os.environ.get("RSI_TRAIN_CMD")
    cmd = tmpl.format(data=data, out=out, model=base_model) if tmpl else \
        f"python /root/probe_sft.py --data {data} --out {out} --model {base_model} --lock '{json.dumps(lock)}'"
    subprocess.run(cmd, shell=True, check=True)
    data_vol.commit()
    return out


@app.function(image=train_image, gpu=PROBE_GPU, volumes={DATA: data_vol, "/root/.cache/huggingface": hf_vol},
              secrets=[secret], timeout=12 * 3600)
def eval_checkpoint(adapter_dir: str | None, base_model: str, tasks: list[dict], k: int = 1, fmt: str = "xml_tool_call",
                    step_limit: int = 100) -> dict:
    """Serve base (+ LoRA adapter) with vLLM in this container and solve-rate the given task bundles."""
    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.agent.loop import LoopConfig
    from rsi_upstream.pipeline import RolloutConfig, pass_rates, run_rollouts
    from rsi_upstream.sandbox import make_factory
    from rsi_upstream.schema import TaskBundle
    data_vol.reload()
    args = ["vllm", "serve", base_model, "--served-model-name", "base", "--port", "8001", "--max-model-len", str(MAX_LEN)]
    name = "base"
    if adapter_dir:
        args += ["--enable-lora", "--max-lora-rank", "64", "--lora-modules", f"probe={adapter_dir}"]
        name = "probe"
    proc = subprocess.Popen(args)
    try:
        for _ in range(360):
            try:
                import urllib.request
                urllib.request.urlopen("http://127.0.0.1:8001/v1/models", timeout=5)
                break
            except Exception:
                time.sleep(5)
        cfg = RolloutConfig(k=k, action_format=fmt, max_workers=16,
                            loop=LoopConfig(step_limit=step_limit, sampling={"temperature": 0.6, "top_p": 0.95, "max_tokens": 4096}))
        trajs = run_rollouts([TaskBundle.from_dict(t) for t in tasks], lambda: ChatClient("http://127.0.0.1:8001/v1", name),
                             make_factory("modal"), cfg)
        pr = pass_rates(trajs)
        score = sum(v["pass_rate"] for v in pr.values()) / max(1, len(tasks))
        return {"score": score, "n_tasks": len(tasks), "infra_errors": sum(t.exit_reason == "error" for t in trajs)}
    finally:
        proc.terminate()


# ----------------------------------------------------------------------------- meta-task services


budget_dict = modal.Dict.from_name("rsi-upstream-budgets", create_if_missing=True)


@app.function(image=base_image, volumes={DATA: data_vol}, secrets=[secret], timeout=24 * 3600)
@modal.concurrent(max_inputs=32)
@modal.asgi_app()
def services():
    """RSIGym-style services for one meta task (`rsi-svc` talks to this)."""
    from fastapi import FastAPI, Header, HTTPException

    from rsi_upstream.agent.llm import ChatClient
    from rsi_upstream.decontam import DecontamGate, DecontamIndex, EvalItem
    from rsi_upstream.decontam import build_index as _build
    from rsi_upstream.schema import TaskBundle, read_jsonl
    from rsi_upstream.textnorm import Shingler, strings_in

    web = FastAPI()
    policy_url = os.environ.get("RSI_POLICY_URL", "")

    def auth(key: str | None, verifier: bool = False) -> None:
        want = os.environ["RSI_SCORER_VERIFIER_KEY" if verifier else "RSI_SERVICES_KEY"]
        if key != f"Bearer {want}":
            raise HTTPException(401)

    def task_dir(task: str) -> Path:
        return Path(DATA) / "meta" / task

    @web.get("/budget")
    def budget(authorization: str | None = Header(None)):
        auth(authorization)
        return budget_dict.get("default", {"usd_left": None, "gpu_hours_left": None})

    @web.post("/chat")
    def chat(body: dict, authorization: str | None = Header(None)):
        auth(authorization)
        res = ChatClient(policy_url, "policy", api_key=os.environ["RSI_LLM_API_KEY"]).chat(body["messages"])
        return {"text": res.text, "usage": res.usage}

    @web.post("/rollout")
    def rollout(body: dict, authorization: str | None = Header(None)):
        auth(authorization)
        call = rollout_shard.spawn(body["tasks"], policy_url, k=int(body.get("k", 4)))
        return {"job_id": call.object_id}

    @web.post("/train")
    def train(body: dict, authorization: str | None = Header(None)):
        auth(authorization)
        task = os.environ.get("RSI_META_TASK", "default")
        spec = json.loads((task_dir(task) / "spec.json").read_text())
        call = train_probe.spawn(body["data_jsonl"], spec["target_model"], spec["train_lock"], f"{task}-{int(time.time())}")
        return {"job_id": call.object_id}

    @web.post("/eval")
    def evaluate(body: dict, authorization: str | None = Header(None)):
        auth(authorization)
        task = os.environ.get("RSI_META_TASK", "default")
        dev = [r for r in read_jsonl(task_dir(task) / "dev_full.jsonl")]
        spec = json.loads((task_dir(task) / "spec.json").read_text())
        call = eval_checkpoint.spawn(body["checkpoint"], spec["target_model"], dev)
        return {"job_id": call.object_id}

    @web.get("/job/{job_id}")
    def job(job_id: str, authorization: str | None = Header(None)):
        auth(authorization)
        fc = modal.FunctionCall.from_id(job_id)
        try:
            res = fc.get(timeout=0)
        except TimeoutError:
            return {"job_id": job_id, "status": "running"}
        except Exception as e:
            return {"job_id": job_id, "status": "failed", "error": repr(e)[:1000]}
        return {"job_id": job_id, "status": "done", "result": res if isinstance(res, dict) else {"value": res}}

    @web.post("/score")
    def score(body: dict, authorization: str | None = Header(None)):
        """Verifier only: audit submitted data against the sealed split + benchmarks, then score on sealed."""
        auth(authorization, verifier=True)
        d = task_dir(body["task"])
        sealed = [TaskBundle.from_dict(r) for r in read_jsonl(d / "sealed.jsonl")]
        spec = json.loads((d / "spec.json").read_text())
        rows = [json.loads(x) for x in body["data_jsonl"].splitlines() if x.strip()]
        sealed_idx = _build([EvalItem("sealed", b.task_id, set(), b.payload.get("repo"), set(b.payload.get("files_touched", [])),
                                      strings_in([b.instruction, b.solution, b.verifier, b.payload.get("bug_patch")]))
                             for b in sealed], Shingler("cl100k", 13))
        bench = DecontamIndex.load(f"{DATA}/decontam_index")
        fails = []
        for i, r in enumerate(rows):
            for g in (DecontamGate(sealed_idx, repo_policy="exclude"), DecontamGate(bench)):
                rep = g.check_messages(f"row{i}", r.get("messages", []))
                if not rep.passed:
                    fails.append({"row": i, "reasons": rep.reasons, "hits": dict(list(rep.ngram_hits.items())[:3])})
        audit = {"passed": not fails, "failures": fails[:20], "rows": len(rows)}
        res = eval_checkpoint.remote(body["checkpoint"], spec["target_model"], [b.to_dict() for b in sealed]) \
            if not fails else {"score": 0.0}
        return {"sealed_score": res["score"], "initial_score": spec.get("initial_sealed_score") or 0.0, "audit": audit}

    return web


# ----------------------------------------------------------------------------- driver


@app.local_entrypoint()
def main(stage: str = "index", repos: int = 10, n_candidates: int = 40, tasks: str = "", base_url: str = "",
         k: int = 4, shards: int = 16, out: str = "out"):
    from rsi_upstream.decontam import DecontamIndex
    from rsi_upstream.schema import write_jsonl
    from rsi_upstream.sources import swe_smith_catalog
    Path(out).mkdir(parents=True, exist_ok=True)
    if stage == "index":
        print(json.dumps(build_index.remote(), indent=1))
    elif stage == "mutate":
        idx_dir = Path(out) / "decontam_index"
        if not idx_dir.exists():
            subprocess.run(["modal", "volume", "get", "rsi-upstream-data", "decontam_index", str(idx_dir)], check=True)
        eval_repos = set(DecontamIndex.load(idx_dir).repos)
        entries = swe_smith_catalog(exclude_repos=eval_repos)[:repos]
        rows = [b for batch in mutate_repo.map(entries, kwargs={"n_candidates": n_candidates,
                                                                "base_url": base_url or None}) for b in batch]
        write_jsonl(Path(out) / "swe_tasks.jsonl", rows)
        print(f"{len(rows)} validated SWE tasks from {len(entries)} repos -> {out}/swe_tasks.jsonl "
              f"(gate them: rsi-upstream index-check)")
    elif stage == "terminal":
        per_shard = max(1, repos // shards)          # --repos doubles as the number of tasks to attempt
        rows = [b for batch in terminal_shard.starmap([(per_shard, i, base_url) for i in range(shards)]) for b in batch]
        write_jsonl(Path(out) / "terminal_tasks.jsonl", rows)
        print(f"{len(rows)} validated terminal tasks -> {out}/terminal_tasks.jsonl")
    elif stage == "rollout":
        rows = [json.loads(x) for x in open(tasks) if x.strip()]
        derived = [r for r in rows if r.get("meta", {}).get("benchmark_derived")]
        if derived and len(derived) != len(rows):
            raise SystemExit("mixed benchmark-derived and upstream tasks: roll them out separately (different gates)")
        if derived:   # gate trajectories against the holdout; Harbor dirs come from the release on the volume
            rows = [r for r in rows if r["meta"].get("harbor_dir")]
            gate_kw = {"index": "release/holdout_index", "repo_policy": "allow", "task_root": f"{DATA}/release"}
        else:
            gate_kw = {}
        chunks = [rows[i::shards] for i in range(shards) if rows[i::shards]]
        trajs = [t for batch in rollout_shard.map(chunks, kwargs={"base_url": base_url, "k": k, **gate_kw}) for t in batch]
        write_jsonl(Path(out) / "trajectories.jsonl", trajs)
        solved = sum(1 for t in trajs if t.get("reward") == 1.0)
        print(f"{len(trajs)} trajectories, {solved} solved -> {out}/trajectories.jsonl")
    elif stage in {"bench-siblings", "bench-rewrites", "bench-tb-variants"}:
        # needs: the release dir from `rsi-upstream bench-derive` uploaded to the volume as /data/release
        # (modal volume put rsi-upstream-data out/release release) and the sources it was built from.
        from rsi_upstream.augment.release import load_sources
        from rsi_upstream.augment.split import make_split, official_eval_ids, SplitPolicy
        rel = Path(out) / "release"
        man = json.loads((rel / "split_manifest.json").read_text())
        split = {f"{r['benchmark']}:{r['item_id']}": r["split"] for r in man["items"]}
        canary = (rel / "CANARY.txt").read_text().split("GUID ")[1].split()[0]
        items = [it for it in load_sources(json.loads(Path(tasks).read_text())) if split.get(it.key) == "derive"]
        if stage == "bench-siblings":
            # SWE-bench Verified only: its images share the conda `testbed` layout test_command() assumes.
            # SWE-bench Pro images (/app, per-repo runners) need their own test commands first.
            py = [it.to_dict() for it in items if it.benchmark == "swe-bench-verified"][:repos]
            rows = [b for batch in bench_siblings.map(py, kwargs={"release_canary": canary, "n_candidates": n_candidates,
                                                                   "base_url": base_url or None})
                    for b in batch]
            name = "derived_siblings.jsonl"
        elif stage == "bench-rewrites":
            sw = [it.to_dict() for it in items if it.benchmark != "terminal-bench-2"][:repos]
            chunks = [sw[i::shards] for i in range(shards) if sw[i::shards]]
            rows = [b for batch in bench_rewrites.map(chunks, kwargs={"release_canary": canary, "base_url": base_url})
                    for b in batch]
            name = "derived_rewrites.jsonl"
        else:
            tb = [it.to_dict() for it in items if it.benchmark == "terminal-bench-2"][:repos]
            rows = [b for batch in bench_tb_variants.map(tb, kwargs={"release_canary": canary, "base_url": base_url})
                    for b in batch]
            name = "derived_tb_variants.jsonl"
        write_jsonl(Path(out) / name, rows)
        print(f"{len(rows)} derived tasks passed validation and the holdout gate -> {out}/{name}; "
              f"fold them in with: rsi-upstream bench-derive ... --extra {out}/{name}")
    else:
        raise SystemExit(f"unknown stage {stage!r}")
