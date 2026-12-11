# Evals R10: Beam-1.0-501B-A23B-NVFP4, two TEP8 instances, Mooncake KV store, cache-aware router

| Field | Value |
| --- | --- |
| Model | `reflection/Beam-1.0-501B-A23B-NVFP4` (501B total / 23B active) |
| Precision | NVFP4 weights, FP8 KV cache |
| Memory | 294 GB of weights and about 353 GB of GPU memory per instance |
| Parallelism | Two instances, each TEP8 (tensor plus expert parallelism on 8 GPUs), sharing a Mooncake KV pool |
| Routing | `vllm-router` with the `cache_aware` policy |
| Hardware | 2 nodes x 8 B200, RDMA network between them |
| Route | Standalone `vllm serve` on each node, a router in front, then `lighteval endpoint litellm` |
| Task | `gsm8k` (generative) |
| Configs | [mooncake_config.json](mooncake_config.json), [litellm_beam_nvfp4_router.yaml](litellm_beam_nvfp4_router.yaml), [modal_beam_vllm.py](modal_beam_vllm.py), [litellm_beam_nvfp4_modal.yaml](litellm_beam_nvfp4_modal.yaml), [k8s_beam_instances.yaml](k8s_beam_instances.yaml) |

Source: the [vLLM recipe for Beam-1.0-501B-A23B](https://recipes.vllm.ai/reflection/Beam-1.0-501B-A23B), configuration `b200` / `single_node_tep` / NVFP4 / `kv_store_distributed_mooncake` with two instances. This is R08 scaled to two instances. Nothing in this folder has been run. Model characteristics and the memory headroom notes are in the [R08 README](../Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV/README.md).

## How the pieces fit

```
lighteval client
      |
      v
vllm-router (cache_aware, port 30080)
      |                    |
      v                    v
instance 1 (node A)   instance 2 (node B)
8x B200, TEP8         8x B200, TEP8
      \                    /
       Mooncake KV pool (host memory on both nodes)
                 |
          mooncake_master (port 50051)
```

- **Instances:** identical `vllm serve` processes. Each takes all eight GPUs of its node, because with TEP the tensor-parallel size must equal the GPU count.
- **Mooncake pool:** each GPU contributes host memory to a shared cache of prefix KV blocks. The master coordinates it and holds no cache itself.
- **Router:** sends a prompt whose prefix is already cached to the instance that holds it, and otherwise balances load.

## Recipe

Start the parts in this order.

### 1. Mooncake master (once, on either node or a third machine)

```bash
# Reachable by every instance as $MOONCAKE_MASTER_IP:50051.
# 30s KV lease; eviction starts at 95% pool usage and frees 10% per pass.
mooncake_master \
  -rpc_port=50051 \
  -rpc_thread_num=4 \
  -default_kv_lease_ttl=30000 \
  -eviction_high_watermark_ratio=0.95 \
  -eviction_ratio=0.1 \
  -logtostderr
```

### 2. Mooncake config (same file on both nodes)

Copy [mooncake_config.json](mooncake_config.json) to each node and replace `<mooncake-master-ip>`. `global_segment_size` is per GPU: at 100 GB and eight GPUs, each node pins 800 GB of host RAM.

### 3. vLLM instance (same command on both nodes)

```bash
uv pip install 'mooncake-transfer-engine>=0.3.10'
```

```bash
export VLLM_ENGINE_READY_TIMEOUT_S=3600
export MOONCAKE_CONFIG_PATH=/path/to/mooncake_config.json
export PYTHONHASHSEED=0
vllm serve reflection/Beam-1.0-501B-A23B-NVFP4 \
  --kv-cache-dtype fp8 \
  --enable-expert-parallel \
  --tensor-parallel-size 8 \
  --reasoning-parser beam \
  --enable-auto-tool-choice \
  --tool-call-parser beam \
  --kv-transfer-config '{"kv_connector":"MooncakeStoreConnector","kv_role":"kv_both"}'
```

The same settings are in [vllm_beam_nvfp4_tep8_mooncake.yaml](vllm_beam_nvfp4_tep8_mooncake.yaml), which also sets the listening host and port and carries commented-out memory limits. Start it with `vllm serve --config vllm_beam_nvfp4_tep8_mooncake.yaml` after exporting the three variables above.

Keep `PYTHONHASHSEED=0` on both nodes; the recipe site sets it on every instance.

### 4. Cache-aware router

```bash
uv pip install vllm-router
```

```bash
vllm-router \
  --policy cache_aware \
  --backend-url http://$VLLM_INSTANCE_1:8000 \
  --backend-url http://$VLLM_INSTANCE_2:8000 \
  --host $ROUTER_HOST \
  --port $ROUTER_PORT \
  --cache-threshold 0.5 \
  --balance-abs-threshold 4 \
  --balance-rel-threshold 1.1
```

The recipe site uses port 30080 for the router. The flags and values are the site's for two instances; I assembled the command from its flag list, so the order may differ, and the site does not explain the three thresholds.

### 5. Lighteval client

Replace `<router-ip>` in [litellm_beam_nvfp4_router.yaml](litellm_beam_nvfp4_router.yaml), then run from this folder:

```bash
lighteval endpoint litellm \
    "litellm_beam_nvfp4_router.yaml" \
    gsm8k
```

The client config sets `concurrent_requests: 32` so that both instances receive work; tune it to the load you want to test.

## Running it as a service on Modal

The commands above assume you own two machines and start everything by hand. [modal_beam_vllm.py](modal_beam_vllm.py) runs the same model on Modal instead, where one Python file replaces the servers, the orchestrator and its command-line tools. It is untested; its structure follows Modal's own vLLM example.

```bash
pip install modal
modal setup                       # one-time login
modal deploy modal_beam_vllm.py   # start, or update, the service
```

Modal prints the service URL after the deploy. Put it in [litellm_beam_nvfp4_modal.yaml](litellm_beam_nvfp4_modal.yaml) and run:

```bash
lighteval endpoint litellm \
    "litellm_beam_nvfp4_modal.yaml" \
    gsm8k
```

### What changes on Modal

| | Bare-metal recipe above | Modal file |
| --- | --- | --- |
| Instances | Two, started by hand on two nodes | Two, kept up by `min_containers=2` |
| GPUs | 8x B200 per node | `gpu="B200:8"` per instance |
| Request routing | `vllm-router`, cache-aware | Modal's own load balancing, not cache-aware |
| Shared KV cache | Mooncake pool over RDMA | None; each instance keeps its own KV cache |
| Model storage | Local disk on each node | A Modal Volume, downloaded once |

The Mooncake pool and the cache-aware router are left out of the Modal file. They need RDMA between the instances and a privileged container, which Modal's documentation only offers inside its multi-node clusters (`@modal.clustered`, with `rdma=True`). Building this recipe on that feature may be possible, but it has not been worked out here.

### Restarts

- **Automatic.** If an instance crashes, Modal starts a replacement. There is nothing to configure.
- **Slow starts are allowed for.** `startup_timeout` is set to 60 minutes, because the first start downloads 294 GB and autotunes the MoE kernel. Modal's documentation does not state a maximum for this setting.
- **The model is not downloaded again.** The checkpoint and vLLM's caches live in Modal Volumes, which persist across restarts. Only the first start pays for the download.
- **Each instance's KV cache is lost on restart.** It lives in that instance's memory.

### Rollouts

- **Redeploy to roll out.** Change the file and run `modal deploy modal_beam_vllm.py` again. How Modal swaps running instances during a redeploy was not checked; its documentation calls this "rolling redeployment".
- **Test before rolling out.** `modal run modal_beam_vllm.py` starts a temporary copy you can point the lighteval tasks at.
- **Pin the build.** `reflection-project-iris` is a moving tag. The file records the digest pushed on 2026-11-30; Modal's documentation says images can be referenced by digest but does not show the syntax.

### GPU scheduling

- **One line.** `gpu="B200:8"` requests a whole 8-GPU machine per instance. Modal finds the capacity; there are no node labels or placement rules to write.
- **Eight is the per-instance maximum on Modal,** which is exactly what this recipe needs, since tensor-parallel size must equal the GPU count.
- **Capacity is not guaranteed.** If no B200 machine is free, the instance waits. `gpu="B200+"` also accepts B300 machines at the B200 price.

### Cost and access

- **Two instances are 16 B200s billed continuously** while `min_containers=2`. For a one-off eval run, set `min_containers=0` so nothing is billed while idle; the first request then waits for a full model load.
- **The URL is public as written.** The file uses `unauthenticated=True`, as Modal's example does. Anyone with the URL can use the GPUs at your cost. Remove that line to require Modal authentication, after checking that the lighteval client can send Modal's auth headers.

## Running it as a service on Kubernetes

For clusters you manage yourself, [k8s_beam_instances.yaml](k8s_beam_instances.yaml) is an example Kubernetes manifest for the two instances. Unlike the Modal file it keeps the Mooncake pool, so it pairs with the bare-metal recipe above. It is an untested starting point.

- **What it creates:** a StatefulSet with two instances, one per 8-GPU node, and a headless Service that gives the router stable addresses (`beam-0.beam:8000` and `beam-1.beam:8000`). The Mooncake master and the router are not included; run each as its own small deployment.
- **Restarts:** a startup probe allows 60 minutes for loading, readiness only removes an instance from rotation, and the slow liveness check is the only one that restarts it.
- **Rollouts:** one instance at a time with no surge, because each node's GPUs are full. Setting `partition: 1` rolls only the second instance first as a canary.
- **GPU scheduling:** each pod requests all eight GPUs of a B200 node, and anti-affinity keeps the two instances on different nodes.
- **Values to confirm on your cluster:** the node label `NVIDIA-B200` (`kubectl get nodes -L nvidia.com/gpu.product`), the `900Gi` memory figure, which needs nodes with more than 1 TiB of RAM, and the checkpoint path `/mnt/nvme/huggingface`. The image is pinned to the digest pushed on 2026-11-30.

## Check before running

- Log-likelihood tasks such as `truthfulqa:mc` do not run on the LiteLLM route; use generative tasks.
- Cache-aware routing only helps when prompts share prefixes. `gsm8k` with a fixed few-shot prefix does; unrelated prompts do not.
- `gsm8k` caps generation at 256 tokens, and Beam reasons at maximum effort by default, so answers may be cut off. The `gsm8k_1k` custom task in [Evals_R01_GLM-5_744B_FP8_TP8](../Evals_R01_GLM-5_744B_FP8_TP8/custom_tasks_gsm8k_1k.py) raises the cap to 1,024.
- Both nodes need RDMA-capable NICs and a network path between them for the shared pool.

**Note:** In case of out-of-memory (OOM) issues, reduce the context size with `--max-model-len` and lower `--gpu-memory-utilization`.
