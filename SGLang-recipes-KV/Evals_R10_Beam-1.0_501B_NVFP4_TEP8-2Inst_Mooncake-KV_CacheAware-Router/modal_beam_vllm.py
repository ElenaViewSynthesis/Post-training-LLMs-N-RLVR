"""Beam NVFP4 on Modal: two vLLM instances, each on 8x B200 with expert parallelism.

Deploy:   modal deploy modal_beam_vllm.py
Try once: modal run modal_beam_vllm.py

Untested. The structure follows Modal's own vLLM example (docs/examples/vllm_inference);
the Beam flags are the ones from this recipe's README.

What Modal does for you here, in place of Kubernetes:
  - GPU scheduling: gpu="B200:8" asks for one whole 8-GPU machine per instance.
  - Restarts: a crashed instance is replaced automatically.
  - Rollouts: run `modal deploy` again after changing this file.
  - Storage: the model is downloaded once into a Modal Volume and reused on every start.

What is different from the bare-metal recipe in the README:
  - No Mooncake pool and no cache-aware vllm-router. Modal spreads requests over the two
    instances itself, and each instance keeps its own KV cache.
"""

import subprocess

import modal

MINUTES = 60
MODEL_NAME = "reflection/Beam-1.0-501B-A23B-NVFP4"
VLLM_PORT = 8000
N_GPU = 8          # with expert parallelism, tensor-parallel size must equal the GPU count
N_INSTANCES = 2    # two instances = 16 B200s billed for as long as they are up

# Beam support is only in this vLLM build. To pin the exact build, the digest pushed on
# 2026-11-30 is sha256:52e457d33204a5c398a619ba7956960564e662b0a2effd69332ecde9d70cd1ed
# (Modal's docs say an image can be referenced by digest but do not show the syntax).
vllm_image = (
    modal.Image.from_registry("vllm/vllm-openai:reflection-project-iris")
    .entrypoint([])
    .env(
        {
            "VLLM_ENGINE_READY_TIMEOUT_S": "3600",
            "PYTHONHASHSEED": "0",
            "HF_XET_HIGH_PERFORMANCE": "1",
        }
    )
)

# Persistent storage: the 294 GB checkpoint and vLLM's kernel caches survive restarts.
hf_cache_vol = modal.Volume.from_name("huggingface-cache", create_if_missing=True)
vllm_cache_vol = modal.Volume.from_name("vllm-cache", create_if_missing=True)

app = modal.App("beam-nvfp4-tep8")


@app.server(
    image=vllm_image,
    gpu=f"B200:{N_GPU}",
    # Keep exactly two instances up. For a one-off eval run set min_containers=0 so
    # nothing is billed while idle; the first request then waits for a full model load.
    min_containers=N_INSTANCES,
    max_containers=N_INSTANCES,
    scaledown_window=15 * MINUTES,
    # The first start downloads 294 GB and autotunes the MoE kernel (about 10 minutes
    # for the tuning alone). Modal's docs do not state a maximum for this value.
    startup_timeout=60 * MINUTES,
    volumes={
        "/root/.cache/huggingface": hf_cache_vol,
        "/root/.cache/vllm": vllm_cache_vol,
    },
    port=VLLM_PORT,
    target_concurrency=32,
    # WARNING: this makes the URL public, as in Modal's example. Anyone with the URL can
    # use 16 GPUs at your cost. Remove this line to require Modal authentication, and
    # check that your client can send Modal's auth headers before doing so.
    unauthenticated=True,
)
class Server:
    @modal.enter()
    def start(self):
        cmd = [
            "vllm",
            "serve",
            MODEL_NAME,
            "--host",
            "0.0.0.0",
            "--port",
            str(VLLM_PORT),
            "--kv-cache-dtype",
            "fp8",
            "--enable-expert-parallel",
            "--tensor-parallel-size",
            str(N_GPU),
            "--reasoning-parser",
            "beam",
            "--enable-auto-tool-choice",
            "--tool-call-parser",
            "beam",
        ]
        print(*cmd)
        self.process = subprocess.Popen(cmd)

    @modal.exit()
    def stop(self):
        self.process.terminate()
