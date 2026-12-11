# Evals R08: Beam-1.0-501B-A23B-NVFP4, TEP8, Mooncake distributed KV store

| Field | Value |
| --- | --- |
| Model | `reflection/Beam-1.0-501B-A23B-NVFP4` (501B total / 23B active) |
| Precision | NVFP4 weights, FP8 KV cache |
| Memory | 294 GB of weights on disk, about 353 GB of GPU memory in total |
| Parallelism | TEP8: tensor parallelism across 8 GPUs with expert parallelism enabled, plus a Mooncake distributed KV store |
| Hardware | 1 node, 8x B200; one instance uses all eight GPUs |
| Route | Standalone `vllm serve`, then `lighteval endpoint litellm` |
| Task | `gsm8k` (generative) |
| Configs | [mooncake_config.json](mooncake_config.json), [litellm_beam_nvfp4_vllm.yaml](litellm_beam_nvfp4_vllm.yaml) |

Source: the [vLLM recipe for Beam-1.0-501B-A23B](https://recipes.vllm.ai/reflection/Beam-1.0-501B-A23B), configuration `b200` / `single_node_tep` / NVFP4 / `kv_store_distributed_mooncake`. Unlike R01–R07, the server here is vLLM, because that is the engine the Mooncake recipe was published for. Nothing in this folder has been run.

## Model characteristics

| Characteristic | Beam 1.0 |
| --- | --- |
| Architecture | Sparse mixture-of-experts language model from Reflection |
| Parameters | 501B total, 23B active per token |
| Layers | 52 |
| Experts | 8 of 256 routed per token; layers 0–2 use dense MLPs |
| Attention | Hybrid: 512-token sliding-window layers combined with NoPE full-attention layers |
| Context window | 1,048,576 tokens |
| Message format | Harmony: an `analysis` channel for reasoning and a `final` channel for the answer |
| Stop tokens | `<|return|>` ends an answer, `<|call|>` ends a tool call |
| Reasoning effort | `max` (512) unless the request sets `reasoning_effort` |
| Features | Reasoning, tool calling, optional DFlash2 speculative drafter |
| Tokenizer | Transformers 5 format (`TokenizersBackend`) |

### Checkpoints

| Variant | Checkpoint | Weights on disk | Minimum GPU memory | Recommended hardware |
| --- | --- | --- | --- | --- |
| NVFP4 (this recipe) | `reflection/Beam-1.0-501B-A23B-NVFP4` | 294 GB | 353 GB | 4x B200/B300 or one GB200/GB300 tray (TP4); 8x H100 (TP8, Marlin) |
| FP8 | `reflection/Beam-1.0-501B-A23B-FP8` | 503 GB | 604 GB | 8x H200 (TP8) |
| BF16 | `reflection/Beam-1.0-501B-A23B` | 1,003 GB | 1,204 GB | 8x B200/B300 (TP8) |

Minimum GPU memory is the weights plus 20% headroom for activations, CUDA graphs and a working KV cache. It is the total across all GPUs, and it is the figure the variant selector above shows.

The NVFP4 checkpoint quantizes only the routed experts; attention, dense MLPs, the router, embeddings and the LM head stay in BF16.

- For this recipe: 294 GB x 1.2 is about 353 GB.
- On Blackwell it runs W4A4. On Hopper, vLLM serves the FP4 experts through Marlin with BF16 activations.
- At TP4 the weights take about 73 GB per GPU. This recipe spreads them over eight GPUs, roughly 37 GB each (294 GB / 8, my arithmetic).
- `--kv-cache-dtype fp8` halves KV memory per token.

### What the 20% headroom holds

The 20% is the recipe's rule of thumb: 294 GB of weights, about 59 GB of headroom. The recipe gives no breakdown, so this section is general knowledge about serving engines, not Beam-specific figures.

The three items it names:

- **Activations:** the intermediate tensors produced while a batch moves through the layers, such as hidden states, attention scores and the expert layers' inputs and outputs. They are temporary and scale with batch size and sequence length, so a large prefill chunk needs far more than single-token decoding.
- **CUDA graphs:** the engine records the decode step once per batch size and replays it, which removes per-step launch overhead. Each recorded graph keeps its own buffers allocated, and engines capture one per batch-size bucket, so the cost adds up.
- **A working KV cache:** the stored attention keys and values for every token of every active request. "Working" means enough to serve at all, not enough for long contexts or high concurrency. In practice this is whatever is left after everything else.

What else sits in the same space:

- **CUDA context and libraries:** each process on each GPU loads the CUDA runtime and its math libraries, typically a few hundred MB to a couple of GB per GPU. With eight GPUs it is paid eight times.
- **Kernel workspaces:** attention and expert kernels reserve scratch buffers. FlashInfer autotuning the expert kernel on first start is this kind of allocation.
- **Communication buffers:** tensor parallelism's all-reduce, and the send and receive buffers that expert parallelism uses to move tokens between GPUs.
- **Sampling and output buffers:** the logits over the whole vocabulary for each sequence in the batch, plus sampling scratch space.
- **Allocator fragmentation:** memory the framework has reserved but cannot hand out because free blocks are the wrong size. It usually costs a few percent.
- **Optional extras:** the DFlash2 speculative-decoding drafter adds about 1.7 GB per GPU and reduces KV-cache capacity.

What this means for sizing:

- **The KV cache is the flexible part.** The other items are roughly fixed once the engine has started. Long contexts and many concurrent requests need a much larger cache than the "working" one.
- **Above the minimum, extra memory goes to KV cache.** That is why the recipe uses an FP8 KV cache, which halves the memory per token.
- **This recipe is well above the minimum.** Eight B200s hold several times 353 GB, so most of the GPU memory here is available for KV cache.

### Hardware

On NVIDIA Beam's kernels, including a custom all-reduce used with expert parallelism, are CUDA-only;

This recipe turns expert parallelism on with `--enable-expert-parallel`, so that all-reduce path is in use and the recipe is NVIDIA-only.

### How they connect in Beam

Expert parallelism only covers the expert layers. The attention layers still need a different scheme:

- Tensor parallel attention plus expert parallel experts (the recipe calls this TEP): attention still needs all-reduce.
- Data parallel attention plus expert parallel experts (DEP): attention runs as independent copies per GPU, with no all-reduce there.

## Recipe

Requires vLLM 0.33.0 or later; Docker image `vllm/vllm-openai:reflection-project-iris`. Start the three parts in this order.

### KV offload

Mooncake is a distributed KV cache layer for LLM serving: vLLM instances share prefix KV blocks through a CPU-DRAM pool coordinated by a lightweight master; at 2+ instances a cache-aware router sends prefix-matched requests to the instance already holding them. Pick the store topology below.

#### Store Topology

- Distributed (embedded)
- Centralized (standalone store)

Mooncake KV cache in embedded mode — each GPU contributes CPU DRAM (global_segment_size) to the cache pool. A single instance uses it as a CPU offload tier; at 2+ instances a cache_aware vllm-router shares the pool, routing prefix-matched prompts to the same instance. A lightweight mooncake_master coordinates the pool; no separate store process needed.

This recipe uses the distributed (embedded) topology.

### 1. Mooncake master

The coordinator process for the Mooncake KV pool. It tracks which instance holds which cached blocks and handles leases and eviction. It does not hold the cache itself; that lives in each instance's host memory.

- Where it runs: on one machine that every vLLM instance can reach on port 50051. You need one per cluster, not one per GPU or per instance. For R08's single node, it runs on that same node.
- When it runs: first, before the vLLM server. The server's Mooncake config points at it through `master_server_address`, which is the `<mooncake-master-ip>:50051` placeholder in `mooncake_config.json`.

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

### 2. Mooncake config, on every vLLM node

Copy [mooncake_config.json](mooncake_config.json) to each node and replace `<mooncake-master-ip>`.

- `global_segment_size` is per GPU, not per node. At 100 GB and eight GPUs it pins 800 GB of host RAM, so size it to what the host can pin.
- An empty `device_name` auto-selects RDMA NICs by GPU-NIC PCIe/NUMA affinity.

### 3. vLLM instance

**Note:** Single-node TEP. TP splits dense layers and EP splits expert layers across local GPUs. TP must be set to GPU count to avoid OOM from replicated dense layers. For MoE models only.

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

The first start takes about 10 minutes because FlashInfer autotunes the MoE kernel, which is why the engine-ready timeout is raised to 3,600 s.

### 4. Lighteval client

Replace `<server-ip>` in [litellm_beam_nvfp4_vllm.yaml](litellm_beam_nvfp4_vllm.yaml), then run from this folder:

```bash
lighteval endpoint litellm \
    "litellm_beam_nvfp4_vllm.yaml" \
    gsm8k
```

## Cache-aware routing (two or more instances)

With one instance, requests go straight to the server and no router is needed. From two instances up, a `vllm-router` with the `cache_aware` policy sits in front: it sends a prompt whose prefix is already cached to the instance holding that prefix, so the shared Mooncake pool is actually reused.

Each instance in this recipe takes all eight GPUs of a node, so a second instance means a second node. Every instance runs the same `vllm serve` command from step 3 with the same Mooncake config, and all of them point at the one `mooncake_master`.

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

The recipe site uses port 30080 for the router. Point the lighteval client at the router, not at an instance: set `base_url` in `litellm_beam_nvfp4_vllm.yaml` to `http://<router-ip>:30080/v1`.

The flags and values are the ones the vLLM recipe site gives for this configuration with two instances. I assembled the command from that flag list, so the flag order may differ from the site's.

## Other Beam server layouts

Three more vLLM layouts from the same recipe, without expert parallelism or Mooncake. Each is a vLLM config file whose keys are the `vllm serve` flags; start one with `vllm serve --config <file>`. The lighteval client step is the same as above, with `model_name` in the client config changed to match the served checkpoint.

| Config | Checkpoint | Layout | Hardware |
| --- | --- | --- | --- |
| [vllm_beam_fp8_tp8_h200.yaml](vllm_beam_fp8_tp8_h200.yaml) | FP8 | TP8, `--moe-backend triton` | 8x H200 or Blackwell |
| [vllm_beam_nvfp4_tp4_blackwell.yaml](vllm_beam_nvfp4_tp4_blackwell.yaml) | NVFP4 | TP4 | 4x B200/B300 |
| [vllm_beam_nvfp4_tp8_h100.yaml](vllm_beam_nvfp4_tp8_h100.yaml) | NVFP4 | TP8, `--moe-backend marlin` | 8x H100 |

## Check before running

- Log-likelihood tasks such as `truthfulqa:mc` do not run on the LiteLLM route; use generative tasks.
- `gsm8k` caps generation at 256 tokens, and Beam reasons at maximum effort by default, so answers may be cut off. The `gsm8k_1k` custom task in [Evals_R01_GLM-5_744B_FP8_TP8](../Evals_R01_GLM-5_744B_FP8_TP8/custom_tasks_gsm8k_1k.py) raises the cap to 1,024.
- With a single instance the Mooncake store has nothing to share with. Its benefit comes when several instances reuse each other's KV cache. This instance takes all eight GPUs, so a second one needs another node.
- The config uses `"protocol": "rdma"`, so the node needs RDMA-capable NICs.
- If a container mounts the home directory read-only, point `HOME`, `XDG_CACHE_HOME`, `FLASHINFER_WORKSPACE_DIR`, `TRITON_CACHE_DIR` and `TORCHINDUCTOR_CACHE_DIR` at writable paths.

**Note:** In case of out-of-memory (OOM) issues, reduce the context size with `--max-model-len` and lower `--gpu-memory-utilization`.
