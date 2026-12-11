# SGLang + Lighteval Evals recipes for 200B–1T models

Fourteen recipes for running and evaluating very large open-weight models. Thirteen cover models between 200 billion and 1 trillion parameters (GLM-5, Kimi-K2.6, Qwen3.5-397B and Beam-1.0-501B); R13 goes above that range with DeepSeek-V4-Pro at 1.6 trillion. Each recipe fixes a model, a precision and a parallelism layout. All of them are inference recipes, and none has been run yet.

The recipes fall into three groups:

- **R01–R06, in-process:** lighteval loads the model itself through SGLang's offline engine. Simplest route, and the only one that runs log-likelihood tasks.
- **R07 and R11 to R14, SGLang server:** a standalone `sglang serve`. R07 and R11 are multi-node with lighteval as a client; R12, R13 and R14 are single-node serving recipes with no lighteval part: R12 for the scheduler and prefix cache, R13 for DeepSeek-V4-Pro, R14 for the KV cache page size.
- **R08–R10, vLLM server:** Beam layouts from the vLLM recipe, covering expert parallelism, a Mooncake shared KV cache, and two instances behind a cache-aware router.

## What is in this folder

| File or folder | What it holds |
| --- | --- |
| [SGLang-Lighteval_Evals_Recipes_200B-1T.md](SGLang-Lighteval_Evals_Recipes_200B-1T.md) | The original write-up: backend limits found in the lighteval source, the model shortlist, recipes 1 to 7 in full, backend options and sources |
| [Architecture-Choice.md](Architecture-Choice.md) | The system design: goals, the decisions behind the recipes with their trade-offs, run-time behaviour of the two-instance layout, failure modes and open questions |
| [Lighteval_Evals_Task-Options.md](Lighteval_Evals_Task-Options.md) | Every lighteval task (1,039 definitions) with its type and generation cap |
| `Evals_R<nn>_<Model>_<Size>_<Precision>_<Parallelism>[_<Variant>]` | One folder per recipe, with a README and its config files |

In the folder names, `TP<n>` is the tensor-parallel width, `DP<n>` the number of data-parallel replicas, `TEP<n>` tensor plus expert parallelism, `DEP<n>` data-parallel attention plus expert parallelism, `AttnDP<n>` the number of attention data-parallel groups, `<n>Node` and `<n>Inst` the node and instance counts, and `Gen<n>` the generation target.

## Recipe folders

| Recipe | Folder | Model and precision | Engine and route | Parallelism | Hardware |
| --- | --- | --- | --- | --- | --- |
| 1 | [Evals_R01_GLM-5_744B_FP8_TP8](Evals_R01_GLM-5_744B_FP8_TP8/README.md) | GLM-5, FP8 | SGLang, in-process | TP8 | 8x H200 |
| 2 | [Evals_R02_Qwen3.5_397B_BF16_TP8](Evals_R02_Qwen3.5_397B_BF16_TP8/README.md) | Qwen3.5-397B, BF16 | SGLang, in-process | TP8 | 8x H200 |
| 3 | [Evals_R03_Kimi-K2.6_1T_INT4_TP8](Evals_R03_Kimi-K2.6_1T_INT4_TP8/README.md) | Kimi-K2.6, INT4 | SGLang, in-process | TP8 | 8x H200 |
| 4 | [Evals_R04_Qwen3.5_397B_FP8_TP4-DP2](Evals_R04_Qwen3.5_397B_FP8_TP4-DP2/README.md) | Qwen3.5-397B, FP8 | SGLang, in-process | TP4 x 2 data-parallel replicas | 8x B300 |
| 5 | [Evals_R05_Beam-1.0_501B_FP8_TP8_Gen200k](Evals_R05_Beam-1.0_501B_FP8_TP8_Gen200k/README.md) | Beam-1.0, FP8 | SGLang, in-process | TP8, 200k-token generation target | 8x H200 |
| 6 | [Evals_R06_Beam-1.0_501B_FP8_TP8_Gen1M](Evals_R06_Beam-1.0_501B_FP8_TP8_Gen1M/README.md) | Beam-1.0, FP8 | SGLang, in-process | TP8, 1M-token generation target | 8x H200 |
| 7 | [Evals_R07_GLM-5_744B_BF16_TP16-2Node](Evals_R07_GLM-5_744B_BF16_TP16-2Node/README.md) | GLM-5, BF16 | SGLang server | TP16 over 2 nodes | 2 x 8 H200 |
| 8 | [Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV](Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV/README.md) | Beam-1.0, NVFP4 | vLLM server | TEP8 (tensor plus expert parallelism) with a Mooncake distributed KV store | 8x B200 |
| 9 | [Evals_R09_Beam-1.0_501B_NVFP4_DEP4_MegaMoE-kernel-FlashInfer-CuTe-DSL](Evals_R09_Beam-1.0_501B_NVFP4_DEP4_MegaMoE-kernel-FlashInfer-CuTe-DSL/README.md) | Beam-1.0, NVFP4 | vLLM server | DEP4 (data-parallel attention plus expert parallelism) on the MegaMoE kernel | 4x B200/B300 |
| 10 | [Evals_R10_Beam-1.0_501B_NVFP4_TEP8-2Inst_Mooncake-KV_CacheAware-Router](Evals_R10_Beam-1.0_501B_NVFP4_TEP8-2Inst_Mooncake-KV_CacheAware-Router/README.md) | Beam-1.0, NVFP4 | vLLM server, Kubernetes or Modal | Two TEP8 instances sharing a Mooncake KV store behind a cache-aware router | 2 x 8 B200 |
| 11 | [Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE](Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE/README.md) | GLM-5, FP8 | SGLang server, config file | TP16 over 2 nodes with attention DP 2 and EAGLE speculative decoding | 2 x 8 H100 |
| 12 | [Evals_R12_Kimi-K2.6_1T_INT4_TP8_Sched-LPM_Radix-Cache](Evals_R12_Kimi-K2.6_1T_INT4_TP8_Sched-LPM_Radix-Cache/README.md) | Kimi-K2.6, INT4 | SGLang server, config file | TP8 with the `lpm` scheduler and the radix prefix cache on | 8x H200 |
| 13 | [Evals_R13_DeepSeek-V4-Pro_1.6T_FP4_TP8](Evals_R13_DeepSeek-V4-Pro_1.6T_FP4_TP8/README.md) | DeepSeek-V4-Pro, native FP4 experts with FP8 attention | SGLang server, config file | TP8 | 8x B200 or B300 |
| 14 | [Evals_R14_Kimi-K2.6_1T_INT4_TP8_PageSize-1-vs-64](Evals_R14_Kimi-K2.6_1T_INT4_TP8_PageSize-1-vs-64/README.md) | Kimi-K2.6, INT4 | SGLang server, two config files | TP8, comparing KV cache page size 1 (many short requests) with 64 (long contexts) | 8x H200 |

## Sections in this README

- [Task options](#task-options): alternative benchmark tasks and their generation caps.
- [Key SGLang Parameters](#key-sglang-parameters): what the main config fields mean.
- [Options for attention_backend](#options-for-attention_backend): the available attention kernels and what suits each model.
- [Scheduling and prefix cache options](#scheduling-and-prefix-cache-options): request ordering and prefix caching on the server route.
- [Radix Cache Eviction Policies](#radix-cache-eviction-policies): which cached prefixes are dropped first when the cache is full.

## Task options

The recipes use `truthfulqa:mc` by default. The tasks below are the selected alternatives; all are generative, so they run on both the in-process route (R01–R06) and the server routes (R07–R11). Names and caps are from lighteval `main`, commit `b97a653`.

Pass one or more names as the last argument, comma-separated:

```bash
lighteval sglang \
    "Evals_R01_GLM-5_744B_FP8_TP8/sglang_glm5_744b_fp8_tp8.yaml" \
    "gsm8k,math:algebra,aime25"
```

The same list is kept under `tasks:` in the GLM-5 config, [sglang_glm5_744b_fp8_tp8.yaml](Evals_R01_GLM-5_744B_FP8_TP8/sglang_glm5_744b_fp8_tp8.yaml). Lighteval reads only `model_parameters` from that file, so the block is a reference list, not something the run picks up.

### Reasoning and code

| Family | Task names | Generation cap | Notes |
| --- | --- | --- | --- |
| arc_agi_2 | `arc_agi_2` | Not set | ARC-AGI-2 grid puzzles, exact match |
| long_horizon_execution | `long_horizon_execution` | Not set | Multi-turn task written for the inspect-ai route (`lighteval eval`); it may not run under `lighteval sglang` |
| lcb | `lcb:codegeneration` (default, subset `v4_v5`) and `lcb:codegeneration_<subset>` for `release_v1` to `release_v6`, `release_latest`, `v1` to `v6`, `v1_v2`, `v1_v3`, `v1_v4`, `v1_v5`, `v2_v3`, `v2_v4`, `v2_v5`, `v3_v4`, `v3_v5` | 32,768 | LiveCodeBench code generation, 23 variants. Scoring executes the generated code |

### Generative, maths

| Family | Task names | Generation cap | Notes |
| --- | --- | --- | --- |
| gsm8k | `gsm8k` | 256 | |
| gsm8k, extended | `gsm8k_1k` | 1,024 | Custom task in [custom_tasks_gsm8k_1k.py](Evals_R01_GLM-5_744B_FP8_TP8/custom_tasks_gsm8k_1k.py); add `--custom-tasks` with that file's path to the command |
| gsm_plus | `gsm_plus` | Not set | |
| mgsm (11) | `mgsm:bn`, `mgsm:de`, `mgsm:en`, `mgsm:es`, `mgsm:fr`, `mgsm:ja`, `mgsm:ru`, `mgsm:sw`, `mgsm:te`, `mgsm:th`, `mgsm:zh` | Not set | Multilingual GSM8K |
| math (7) | `math:algebra`, `math:counting_and_probability`, `math:geometry`, `math:intermediate_algebra`, `math:number_theory`, `math:prealgebra`, `math:precalculus` | 2,048 | |
| math_500 | `math_500` | 32,768 | |
| aime (6) | `aime24`, `aime24_avg`, `aime24_gpassk`, `aime25`, `aime25_avg`, `aime25_gpassk` | Not set | |
| aimo | `aimo_progress_prize_1` | 2,048 | |
| arithmetic (10) | `arithmetic:1dc`, `arithmetic:2da`, `arithmetic:2dm`, `arithmetic:2ds`, `arithmetic:3da`, `arithmetic:3ds`, `arithmetic:4da`, `arithmetic:4ds`, `arithmetic:5da`, `arithmetic:5ds` | 256 | |
| asdiv | `asdiv` | Not set | |
| numeracy (8) | `numeracy:linear_example`, `numeracy:linear_standard`, `numeracy:parabola_example`, `numeracy:parabola_standard`, `numeracy:paraboloid_example`, `numeracy:paraboloid_standard`, `numeracy:plane_example`, `numeracy:plane_standard` | 20 | |
| olympiade_bench (18) | `olympiad_bench:<subset>`, text only: `OE_TO_maths_en_COMP`, `OE_TO_maths_zh_CEE`, `OE_TO_maths_zh_COMP`, `OE_TO_physics_en_COMP`, `OE_TO_physics_zh_CEE`, `TP_TO_maths_en_COMP`, `TP_TO_maths_zh_CEE`, `TP_TO_maths_zh_COMP`, `TP_TO_physics_en_COMP`. With images: `OE_MM_maths_en_COMP`, `OE_MM_maths_zh_CEE`, `OE_MM_maths_zh_COMP`, `OE_MM_physics_en_COMP`, `OE_MM_physics_zh_CEE`, `TP_MM_maths_en_COMP`, `TP_MM_maths_zh_CEE`, `TP_MM_maths_zh_COMP`, `TP_MM_physics_en_COMP` | 2,048 | The source file is `olympiade_bench.py` but the task name is spelled `olympiad_bench`. The `MM` subsets need image input |

### Check before running

- `lcb` and `math_500` set a 32,768-token generation cap, which equals the `context_length` in the GLM-5 config and leaves no room for the prompt. The config carries a commented-out `context_length: 65536` with a note; swap it in for those two.
- Tasks with no cap set leave `max_new_tokens` to the backend. What the SGLang Engine then generates has not been checked; confirm it with a short run (`--max-samples 4`).
- `lcb` runs model-written code on the evaluation machine. Use a sandboxed host.

## Key SGLang Parameters

### Memory Management
- mem_fraction_static: Fraction of GPU memory to allocate for static tensors (default: 0.8)
- chunked_prefill_size: Size of chunks for prefill operations (default: 4096)
- context_length: Maximum context length for the model
- kv_cache_dtype: Data type for key-value cache

### Parallelism Settings
- tp_size: Number of GPUs for tensor parallelism
- dp_size: Number of GPUs for data parallelism

### Model Configuration
- dtype: Data type for model weights ("auto", "float16", "bfloat16", etc.)
- device: Device to run the model on ("cuda", "cpu")
- trust_remote_code: Whether to trust remote code from the model
- skip_tokenizer_init: Skip tokenizer initialization for faster startup

### Generation Parameters
- temperature: Controls randomness in generation (0.0 = deterministic, 1.0 = random)
- top_p: Nucleus sampling parameter
- top_k: Top-k sampling parameter
- max_new_tokens: Maximum number of tokens to generate
- repetition_penalty: Penalty for repeating tokens
- presence_penalty: Penalty for token presence
- frequency_penalty: Penalty for token frequency

## Options for attention_backend

The current SGLang documentation lists 25 values for `attention_backend`; `null` lets SGLang pick from the GPU architecture and the model's attention type ([server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments), [attention backend guide](https://docs.sglang.io/advanced_features/attention_backend.html)).

| Value | Family | What it is |
| --- | --- | --- |
| `null` | Automatic | Best-effort default, see the next table |
| `flashinfer` | General | FlashInfer kernels; default on Ampere and Ada GPUs |
| `fa3` | General | FlashAttention 3; default on Hopper (H100, H200), needs CUDA 12.3+ |
| `fa4` | General | FlashAttention 4, for MHA and MLA models |
| `triton` | General | Triton kernels; the universal fallback |
| `torch_native` | General | PyTorch scaled-dot-product attention; no speculative decoding or sliding window |
| `flex_attention` | General | PyTorch FlexAttention |
| `trtllm_mha` | General | TensorRT-LLM MHA kernels; default on Blackwell B200 |
| `hpc_ops` | General | Tencent HPC-Ops MHA kernels; Hopper only, page size 64, built from source |
| `flashmla` | MLA | FlashMLA kernels for MLA models such as DeepSeek and Kimi; page size 64 |
| `trtllm_mla` | MLA | TensorRT-LLM MLA kernels for Blackwell; page size 32 or 64 |
| `cutedsl_mla` | MLA | CuteDSL MLA for Blackwell; decode only, prefill falls back to `trtllm_mla` |
| `dsa` | Model-specific | DeepSeek Sparse Attention, used by DeepSeek-V3.2 and GLM-5 |
| `dsv4`, `qsa`, `ernie55`, `unlimited_ocr_v2`, `llada2_cfg_flashinfer`, `minicpm_flashattn`, `minicpm_flashinfer` | Model-specific | Listed as valid values without a description on the pages read; each name points at one model family |
| `aiter` | Other hardware | AMD AITER kernels on ROCm |
| `wave` | Other hardware | Wave backend on ROCm |
| `ascend` | Other hardware | Huawei Ascend NPU |
| `intel_xpu` | Other hardware | Intel XPU |
| `intel_amx` | Other hardware | Intel AMX on CPU |
| `mlu` | Other hardware | Listed without a description |

For the shortlist:

- **Beam** uses grouped-query attention with sliding windows (MHA). `null` gives `fa3` on H200 and `trtllm_mha` on B200/B300; `flashinfer`, `fa4` and `triton` also support sliding windows.
- **Kimi-K2.6** is an MLA model. `null` gives `fa3` on H200; `flashmla` is the dedicated alternative. On AMD it needs `aiter` with TP of 4 or less.
- **GLM-5** uses DSA. Its cookbook sets `dsa` explicitly on B200; the DSA prefill and decode sub-backends are separate flags that only Recipe 7 can pass.
- **Qwen3.5-397B-A17B** mixes linear (GDN) and full attention. The linear kernels are chosen by `--linear-attn-backend`, not by this option; on B200-class Blackwell the full-attention choice is limited to `triton`, `trtllm_mha` or `fa4`.

SGLang's separate `--prefill-attention-backend` and `--decode-attention-backend` overrides have no lighteval field.

## Scheduling and prefix cache options

Lighteval's in-process SGLang backend hard-codes `schedule_policy="fcfs"` and `disable_radix_cache=True`, so these options can only be changed on the server route. Few-shot benchmark prompts usually start with the same block of examples; with the cache on, that shared block is computed once.

- `schedule_policy="fcfs"` is the order in which waiting requests are admitted to a prefill batch. `fcfs` is first come, first served: strict arrival order. It is also SGLang's own default.
- `disable_radix_cache=True` turns off SGLang's prefix cache. With it on, a request whose prompt starts with tokens another request already processed reuses that KV cache instead of recomputing it. With it off, every prompt is prefilled from scratch.

### Other available values

`schedule-policy` accepts nine values:

| Value | Order of service |
| --- | --- |
| `fcfs` | Arrival order (default) |
| `lpm` | Longest prefix match: the longest already-cached prefix goes first |
| `dfs-weight` | Finishes every request in one shared-prefix branch before starting another |
| `hrrn` | Highest response ratio next: balances waiting time against expected service time |
| `shortest-prefill-first` | Least prefill work first |
| `lof` | Longest output first |
| `routing-key` | Favours the routing key most frequent in the running batch |
| `random`, `uniboost` | Listed in the docs without a description |

`lpm`, `dfs-weight`, `hrrn` and `shortest-prefill-first` are cache-aware, so they only make sense with the radix cache on. `disable-radix-cache` is a plain on/off switch; when the cache is on, `radix-eviction-policy` takes `lru` (default), `lfu`, `slru`, `priority`, `tlru`, `joint_lru` or `state_cost`. `slru` is segmented LRU, `priority` evicts the lowest-priority request's prefixes first, `tlru` is tail-optimized LRU, `joint_lru` ranks full-attention and sliding-window KV in one recency order, and `state_cost` weighs rebuild cost for hybrid recurrent models.

## Radix Cache Eviction Policies

When the radix prefix cache is full, `radix-eviction-policy` decides which cached prefixes are dropped first. Source: [SGLang radix eviction policy](https://docs.sglang.io/docs/advanced_features/radix_eviction_policy).

| Policy | What it evicts first |
| --- | --- |
| `lru` | The least recently used prefixes. Default |
| `lfu` | The least frequently used prefixes |
| `slru` | Segmented LRU |
| `priority` | The lowest-priority request's prefixes |
| `tlru` | Tail-optimized LRU |
| `joint_lru` | Ranks full-attention and sliding-window KV in one recency order |
| `state_cost` | Weighs rebuild cost, for hybrid recurrent models |

The policy only applies while the cache is on, which is SGLang's default. Recipe [R12](Evals_R12_Kimi-K2.6_1T_INT4_TP8_Sched-LPM_Radix-Cache/README.md) sets it to `lru`.
