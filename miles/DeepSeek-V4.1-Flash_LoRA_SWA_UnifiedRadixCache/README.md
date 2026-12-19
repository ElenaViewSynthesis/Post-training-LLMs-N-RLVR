# DeepSeek-V4.1-Flash_LoRA_SWA_UnifiedRadixCache

A [Spindle](https://github.com/modal-projects/spindle) recipe for LoRA RL post-training of
`deepseek-ai/DeepSeek-V4.1-Flash` with a **128K (131,072-token) context** on **B300** GPUs.
Spindle runs a Miles trainer and an SGLang sampler as Modal apps.

| File | What it is |
|---|---|
| `deepseek_v41_flash_lora_128k.py` | The recipe. It subclasses Spindle's bundled `deepseek_v41_flash_lora_32k` config, which in turn subclasses `deepseek_v41_flash_lora_8k`. |
| `pyproject.toml` | Pins `modal-spindle` v0.2.0, the package that provides `spindle.configs`. |

## Setup and deploy

Spindle is installed from GitHub as `modal-spindle`. The `spindle` package on PyPI is an unrelated project,
so don't run `pip install spindle`.

```bash
cd miles/DeepSeek-V4.1-Flash_LoRA_SWA_UnifiedRadixCache
uv sync                      # installs modal-spindle v0.2.0 (Python 3.12 or 3.13)
uv run modal setup           # once, if Modal isn't authenticated yet
uv run spindle deploy deepseek_v41_flash_lora_128k.py
```

`spindle deploy` prints the server URL to use as `TINKER_BASE_URL`.

## Nodes needed

The recipe sets only the GPU type (B300), so the node counts come from Spindle's 8K and 32K parent configs.

* Trainer: 2 nodes × 8 B300, so 16 GPUs. The split is TP4 × CP2 × EP16, which leaves data parallel 2.
* Sampler: each replica is 1 node with 4 B300 (TP4, EP4), and it scales from 1 to 2 replicas.
* Total: 3 to 4 nodes, which is 20 to 24 B300.

Where each value comes from:

| Role | Nodes | GPUs | Where the value comes from |
|---|---|---|---|
| Trainer (Miles) | **2** | 2 × 8 B300 = **16** | `trainer_nodes = 2` and `trainer_gpus_per_node = 8` from the 8K recipe |
| Sampler (SGLang), per replica | **1** | **4** B300 | `inference_gpus_per_node = 4`, with `tp_size = 4` and `ep_size = 4` |
| Sampler replicas | **1 to 2** | 4 to 8 B300 | `inference_min_replicas = 1` and `inference_max_replicas = 2` from the 8K recipe |
| **Total** | **3 to 4** | **20 to 24 B300** | 3 nodes at minimum scale, 4 when the sampler scales out |

Trainer parallelism: tensor parallel 4 (from the 32K recipe), context parallel 2, expert parallel 16. That leaves
data parallel 2 across the 16 GPUs. Each 131,072-token sequence is split across the 2 context-parallel ranks
(`max_tokens_per_gpu = 65536`) and packed into `thd` micro-batches.

Each sampler replica also requests 1 TiB of host memory (`inference_memory_mib = 1_048_576`) and turns on SGLang
hierarchical cache (`hicache_ratio = 0.75`).

The sampler image is `sglang-v0.5.23-8426953`, the one Spindle v0.2.0 uses for this recipe on 4 × B300.
The older `sglang-v0.5.23-0c95f1a` image (Spindle 0.1.13) stalled RL after the first weight sync on 4 × B300.

## Affinity LoRA routing

`inference_lora_routing` decides which sampler replica gets each LoRA sampling request. Spindle has two policies:

- **`cache_wait`** (the default for LoRA pools whose SGLang server runs one data-parallel rank): a router running
  inside each sampling container sends a request to the replica holding the **longest cached prefix** for it, while
  keeping request load and pinned KV memory within bounds. It learns what each replica has cached from
  observations that SGLang's radix cache publishes through `spindle_routing_observer`.
- **`affinity`**: Modal **session affinity**. Requests stick to a replica by sampling session, not by live cache
  state. Spindle still keeps prefix reuse where it can: all `num_samples` of one request (a GRPO group, say) go to
  the same replica, and setting `cache_affinity_key` on a sample request keeps every turn of a multi-turn
  trajectory on the replica that served the previous turn.

DeepSeek-V4.1 uses sliding-window attention (SWA), so SGLang manages its KV with a **SWA UnifiedRadixCache**.
`spindle_routing_observer` skips that cache, so `cache_wait` would get no prefix observations to route on.
The recipe therefore sets `inference_lora_routing = "affinity"`, which this folder is named after.
