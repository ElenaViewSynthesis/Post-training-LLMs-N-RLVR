# SGLang + Lighteval Evals recipes for 200B–1T models

Recipes for evaluating 200B to 1T parameter models with lighteval on an SGLang backend. None of the recipes has been run yet.

| File or folder | What it holds |
| --- | --- |
| [SGLang-Lighteval_Evals_Recipes_200B-1T.md](SGLang-Lighteval_Evals_Recipes_200B-1T.md) | The full write-up: backend limits, model shortlist, all seven recipes, backend options, sources |
| [Lighteval_Evals_Task-Options.md](Lighteval_Evals_Task-Options.md) | Every lighteval task (1,039 definitions) with its type and generation cap |
| `Evals_R<nn>_<Model>_<Size>_<Precision>_<Parallelism>[_<Variant>]` | One folder per recipe, with a README and a YAML config |

## Recipe folders

| Recipe | Folder | Parallelism |
| --- | --- | --- |
| 1 | [Evals_R01_GLM-5_744B_FP8_TP8](Evals_R01_GLM-5_744B_FP8_TP8/README.md) | TP8 |
| 2 | [Evals_R02_Qwen3.5_397B_BF16_TP8](Evals_R02_Qwen3.5_397B_BF16_TP8/README.md) | TP8 |
| 3 | [Evals_R03_Kimi-K2.6_1T_INT4_TP8](Evals_R03_Kimi-K2.6_1T_INT4_TP8/README.md) | TP8 |
| 4 | [Evals_R04_Qwen3.5_397B_FP8_TP4-DP2](Evals_R04_Qwen3.5_397B_FP8_TP4-DP2/README.md) | TP4 x DP2 |
| 5 | [Evals_R05_Beam-1.0_501B_FP8_TP8_Gen200k](Evals_R05_Beam-1.0_501B_FP8_TP8_Gen200k/README.md) | TP8 |
| 6 | [Evals_R06_Beam-1.0_501B_FP8_TP8_Gen1M](Evals_R06_Beam-1.0_501B_FP8_TP8_Gen1M/README.md) | TP8 |
| 7 | [Evals_R07_GLM-5_744B_BF16_TP16-2Node](Evals_R07_GLM-5_744B_BF16_TP16-2Node/README.md) | TP16 over 2 nodes |
| 8 | [Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV](Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV/README.md) | TEP8 (tensor plus expert parallelism) with a Mooncake distributed KV store (vLLM server) |
| 9 | [Evals_R09_Beam-1.0_501B_NVFP4_DEP4_MegaMoE-kernel-FlashInfer-CuTe-DSL](Evals_R09_Beam-1.0_501B_NVFP4_DEP4_MegaMoE-kernel-FlashInfer-CuTe-DSL/README.md) | DEP4 (data-parallel attention plus expert parallelism) on the MegaMoE kernel (vLLM server) |
| 10 | [Evals_R10_Beam-1.0_501B_NVFP4_TEP8-2Inst_Mooncake-KV_CacheAware-Router](Evals_R10_Beam-1.0_501B_NVFP4_TEP8-2Inst_Mooncake-KV_CacheAware-Router/README.md) | Two TEP8 instances sharing a Mooncake KV store behind a cache-aware router (vLLM server) |

## Task options

The recipes use `truthfulqa:mc` by default. The tasks below are the selected alternatives; all are generative, so they run on both the in-process route (R01–R06) and the server route (R07). Names and caps are from lighteval `main`, commit `b97a653`.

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
