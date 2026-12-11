# SGLang + Lighteval recipes for 200B–1T models

Dec 10, 2026 · @ELENA

## Before you start

`lighteval sglang` loads the model in-process through SGLang's offline `Engine` and forwards a fixed set of arguments, so only single-node recipes run through it directly ([lighteval source](https://raw.githubusercontent.com/huggingface/lighteval/main/src/lighteval/models/sglang/sglang_model.py)).

| Behaviour | What it means at 200B–1T |
| --- | --- |
| Forwarded to the Engine: `model_name`, `dtype`, `load_format`, `tp_size`, `dp_size`, `context_length`, `random_seed`, `trust_remote_code`, `sampling_backend`, `attention_backend`, `mem_fraction_static`, `chunked_prefill_size` | These are the only knobs a recipe can turn |
| Hard-coded: `device="cuda"`, `schedule_policy="fcfs"`, `disable_radix_cache=True` | No prefix caching between eval prompts; the `device` field is ignored |
| Defined but never forwarded: `kv_cache_dtype`, `skip_tokenizer_init` | Setting `kv_cache_dtype: fp8_e4m3` in the YAML has no effect today; an FP8 KV cache needs the server route (Recipe 7) |
| No field for `nnodes`, `quantization`, expert parallelism, attention DP or speculative decoding | One node only. Checkpoints that need a launch flag such as `--quantization modelopt_fp4` cannot load in-process |
| `context_length: null` makes lighteval truncate prompts to 8,192 tokens, while the Engine keeps the model default | Always set `context_length` explicitly; a `max_new_tokens` above it raises a `ValueError` |
| The generation cap comes from each task's `generation_size` | `truthfulqa:mc` is a log-likelihood task and generates nothing, so `max_new_tokens` only matters on generative tasks |

The last row is my reading of `greedy_until` in the source; confirm it with one short run before a long job.

Sizing rule: pick the checkpoint precision first, then `tp_size`. Beam's published figures show the pattern: 294 GB of NVFP4 weights need about 353 GB of GPU memory, 503 GB of FP8 need 604 GB, and 1,003 GB of BF16 need 1,204 GB ([vLLM recipe](https://recipes.vllm.ai/reflection/Beam-1.0-501B-A23B)). That headroom is before any KV cache for long contexts.

## Model shortlist

Four open-weight checkpoints between 200B and 1T parameters replace `HuggingFaceH4/zephyr-7b-beta` and `HuggingFaceTB/SmolLM-1.7B-Instruct`; each has an SGLang cookbook page.

| Model | Total / active params | Native context (tokens) | Checkpoints | Single-node layout |
| --- | --- | --- | --- | --- |
| [reflection/Beam-1.0-501B-A23B](https://huggingface.co/reflection/Beam-1.0-501B-A23B) | 501.3B / 23.4B | 1,048,576 | BF16, `-FP8`, `-NVFP4` | FP8: 8x H200, TP8. BF16: 8x B200/B300, TP8. NVFP4: Blackwell only, TP4 |
| [zai-org/GLM-5](https://docs.sglang.io/cookbook/autoregressive/GLM/GLM-5) | 744B / 40B | Not stated in the cookbook | BF16, `-FP8` | FP8: 8x H200 or B200, TP8. BF16 needs TP16 (two 8-GPU nodes) |
| [moonshotai/Kimi-K2.6](https://docs.sglang.io/cookbook/autoregressive/Moonshotai/Kimi-K2.6) | 1T / 32B | 262,144 | Native INT4, `nvidia/Kimi-K2.6-NVFP4` | INT4: 8x H200, TP8, at least 140 GB per GPU |
| [Qwen/Qwen3.5-397B-A17B](https://docs.sglang.io/cookbook/autoregressive/Qwen/Qwen3.5) | 397B / 17B | 262,144, extensible to 1,010,000 | BF16, `-FP8`, NVFP4, MXFP4 | BF16: 8x H200, TP8. B300: TP4 |

Beam needs the `lmsysorg/sglang:beam` image ([SGLang Beam cookbook](https://lmsysorg.mintlify.app/cookbook/autoregressive/Reflection/Beam-1_0.md)); install lighteval inside it. Kimi-K2.6 parameter counts and context come from the [NVIDIA model card](https://build.nvidia.com/moonshotai/kimi-k2.6/modelcard). DeepSeek-V4 (1.6T) and Qwen3.8 (2.4T) sit above the 1T ceiling and are left out.

## Recipes

Seven recipes cover inline arguments, tensor parallelism, data parallelism, YAML configs at 200k and 1M generated tokens, and a multi-node server. Model IDs, GPU counts and TP sizes follow the SGLang cookbooks; `mem_fraction_static` values are starting points, and none of these runs has been executed here.

Each recipe has its own folder, named `Evals_R<nn>_<Model>_<Size>_<Precision>_<Parallelism>[_<Variant>]`. Underscores separate the fields; `TP<n>` is the tensor-parallel width, `DP<n>` the number of data-parallel replicas, `<n>Node` the node count, and `Gen<n>` the generation target.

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
| 11 | [Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE](Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE/README.md) | TP16 over 2 nodes with attention DP 2 and EAGLE speculative decoding (SGLang server config) |
| 12 | [Evals_R12_Kimi-K2.6_1T_INT4_TP8_Sched-LPM_Radix-Cache](Evals_R12_Kimi-K2.6_1T_INT4_TP8_Sched-LPM_Radix-Cache/README.md) | TP8 with the `lpm` scheduler and the radix prefix cache on (SGLang server config) |
| 13 | [Evals_R13_DeepSeek-V4-Pro_1.6T_FP4_TP8](Evals_R13_DeepSeek-V4-Pro_1.6T_FP4_TP8/README.md) | TP8 (DeepSeek-V4-Pro, 1.6T, SGLang server config) |
| 14 | [Evals_R14_Kimi-K2.6_1T_INT4_TP8_PageSize-1-vs-64](Evals_R14_Kimi-K2.6_1T_INT4_TP8_PageSize-1-vs-64/README.md) | TP8, KV cache page size 1 versus 64 (SGLang server configs) |

### Recipe 1: Basic usage (GLM-5-FP8, 744B, 8x H200)

No checkpoint above 200B fits on one GPU, so even the basic command sets `tp_size`. TP8 with a 0.85 memory fraction is the cookbook's H200 layout for the FP8 checkpoint.

```bash
lighteval sglang \
    "model_name=zai-org/GLM-5-FP8,dtype=auto,tp_size=8,context_length=32768,mem_fraction_static=0.85" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

### Recipe 2: Tensor parallelism at full precision (Qwen3.5-397B-A17B, BF16, 8x H200)

`tp_size=8` splits the BF16 weights across eight H200s. On H100 the same checkpoint needs TP16 over two nodes, which is Recipe 7 territory. The cookbook advises keeping at least 128K of context for this model.

```bash
lighteval sglang \
    "model_name=Qwen/Qwen3.5-397B-A17B,dtype=bfloat16,tp_size=8,context_length=131072,mem_fraction_static=0.8" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

### Recipe 3: Tensor parallelism with remote code (Kimi-K2.6, 1T, native INT4, 8x H200)

Kimi-K2.6 ships a native INT4 checkpoint, needs `trust_remote_code`, and its cookbook suggests a 128,000-token context to save memory.

```bash
lighteval sglang \
    "model_name=moonshotai/Kimi-K2.6,dtype=auto,tp_size=8,trust_remote_code=True,context_length=128000,mem_fraction_static=0.8" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

### Recipe 4: Data parallelism (Qwen3.5-397B-A17B-FP8, 2 replicas x TP4, 8x B300)

At this scale `dp_size` multiplies whole TP groups: the run uses `dp_size x tp_size` GPUs. TP4 on B300 is the cookbook layout; stacking two replicas on eight GPUs is an untested extension of it.

```bash
lighteval sglang \
    "model_name=Qwen/Qwen3.5-397B-A17B-FP8,dtype=auto,tp_size=4,dp_size=2,context_length=131072,mem_fraction_static=0.8" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

### Recipe 5: YAML config with 200k generated tokens (Beam-1.0-501B-A23B-FP8, 8x H200)

A 262,144-token context leaves 62,144 tokens of prompt beside a 200,000-token generation cap. Save as `examples/model_configs/sglang_beam_501b_200k.yaml`.

```yaml
model_parameters:
    model_name: "reflection/Beam-1.0-501B-A23B-FP8"
    dtype: "auto"
    tp_size: 8
    dp_size: 1
    context_length: 262144
    random_seed: 1
    trust_remote_code: False
    device: "cuda"
    skip_tokenizer_init: False
    kv_cache_dtype: "auto"
    add_special_tokens: True
    pairwise_tokenization: False
    sampling_backend: null
    attention_backend: null
    mem_fraction_static: 0.85
    chunked_prefill_size: 4096
    generation_parameters:
      max_new_tokens: 200000
      min_new_tokens: 0
      temperature: 1.0
      top_k: 50
      min_p: 0.0
      top_p: 1.0
      presence_penalty: 0.0
      repetition_penalty: 1.0
      frequency_penalty: 0.0
```

```bash
lighteval sglang \
    "examples/model_configs/sglang_beam_501b_200k.yaml" \
    gsm8k
```

If the FP8 checkpoint refuses to load without a quantization flag, serve it through Recipe 7 instead.

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

### Recipe 6: YAML config with 1M generated tokens (Beam-1.0-501B-A23B-FP8, 8x H200)

Beam is the only model on the shortlist with a native 1,048,576-token window, which leaves 48,576 prompt tokens beside a 1,000,000-token cap. Save as `examples/model_configs/sglang_beam_501b_1m.yaml`.

```yaml
model_parameters:
    model_name: "reflection/Beam-1.0-501B-A23B-FP8"
    dtype: "auto"
    tp_size: 8
    dp_size: 1
    context_length: 1048576
    random_seed: 1
    trust_remote_code: False
    device: "cuda"
    skip_tokenizer_init: False
    kv_cache_dtype: "auto"
    add_special_tokens: True
    pairwise_tokenization: False
    sampling_backend: null
    attention_backend: null
    mem_fraction_static: 0.9
    chunked_prefill_size: 4096
    generation_parameters:
      max_new_tokens: 1000000
      min_new_tokens: 0
      temperature: 1.0
      top_k: 50
      min_p: 0.0
      top_p: 1.0
      presence_penalty: 0.0
      repetition_penalty: 1.0
      frequency_penalty: 0.0
```

```bash
lighteval sglang \
    "examples/model_configs/sglang_beam_501b_1m.yaml" \
    gsm8k \
    --max-samples 4
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

### Recipe 7: SGLang server plus lighteval endpoint (GLM-5 BF16, 2 nodes x 8 H200, TP16)

Multi-node TP, NVFP4 checkpoints (`--quantization modelopt_fp4`) and an FP8 KV cache (`--kv-cache-dtype fp8_e4m3`) all need a standalone server, because the in-process backend cannot pass those flags.

```bash
# Node 0 (head)
sglang serve \
  --model-path zai-org/GLM-5 \
  --tp 16 \
  --nnodes 2 \
  --node-rank 0 \
  --dist-init-addr <node0-ip>:50000 \
  --mem-fraction-static 0.85 \
  --chunked-prefill-size 4096 \
  --host 0.0.0.0 \
  --port 30000

# Node 1: the same command with --node-rank 1
```

Save the client config as `examples/model_configs/litellm_glm5_sglang.yaml`. GLM-5's context window is not stated in its cookbook, so check `config.json` before keeping the 200,000 cap.

```yaml
model_parameters:
    model_name: "openai/zai-org/GLM-5"
    base_url: "http://<node0-ip>:30000/v1"
    api_key: ""
    generation_parameters:
      max_new_tokens: 200000
      temperature: 1.0
      top_p: 1.0
```

```bash
lighteval endpoint litellm \
    "examples/model_configs/litellm_glm5_sglang.yaml" \
    gsm8k
```

The lighteval LiteLLM page documents generation only, so treat log-likelihood tasks such as `truthfulqa:mc` as unverified on this route.

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

## Raising max\_new\_tokens to 200k and 1M

`max_new_tokens` can never exceed `context_length`, and prompt plus generation must fit inside it, so each target fixes a minimum context window.

| `max_new_tokens` | Minimum `context_length` | Prompt budget left | Shortlist models that reach it |
| --- | --- | --- | --- |
| 200,000 | 262,144 | 62,144 | Beam, Kimi-K2.6, Qwen3.5-397B-A17B |
| 1,000,000 | 1,048,576 | 48,576 | Beam natively. Qwen3.5-397B-A17B only through its 1,010,000-token extension, which leaves 10,000 prompt tokens and needs the server route |

- When prompt plus `max_new_tokens` exceeds `context_length`, lighteval left-truncates the prompt; when `max_new_tokens` alone exceeds it, the run stops with a `ValueError`.
- A task that pins its own `generation_size` caps generation below the YAML value. Use a generative task that leaves it unset, or a custom task with `generation_size` set to the target.
- The KV cache grows with every generated token, and the in-process backend cannot switch it to FP8. Beam's cookbook reports a 508K-token prompt served on four GPUs with an FP8 KV cache, so 1M-token runs are better placed on Recipe 7 with `--kv-cache-dtype fp8_e4m3`.
- At an assumed 100 tokens per second, one 200,000-token completion takes about 33 minutes and one 1,000,000-token completion about 2.8 hours. Cap the sample count with `--max-samples`.

## Options for sampling\_backend

SGLang accepts four values for `sampling_backend`; `null` lets SGLang choose ([server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments)).

| Value | Kernels | When to set it |
| --- | --- | --- |
| `null` | SGLang's automatic choice | Default; keep it on NVIDIA and AMD GPUs |
| `flashinfer` | FlashInfer GPU kernels for top-k, top-p and min-p sampling | CUDA GPUs; pin it to make runs comparable across machines |
| `pytorch` | Plain PyTorch sampling | Portable fallback, and a quick way to rule out a kernel problem |
| `ascend` | Huawei Ascend NPU kernels | Ascend hardware only |
| `intel_xpu` | Intel XPU kernels | Intel GPUs only |

A fifth value, `token_oracle`, is registered only when the `SGLANG_KV_CANARY_ENABLE_TOKEN_ORACLE` debug variable is set, so it is not a normal option ([server\_args.py](https://github.com/sgl-project/sglang/blob/main/python/sglang/srt/server_args.py)). The exact rule SGLang applies for `null` is not documented on the pages read here.

## Options for attention\_backend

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

Older SGLang builds also accept `nsa` and `compressed` (deprecated aliases of `dsa` and `dsv4`), `tokenspeed_mla` and `cutlass_mla`; `sglang serve --help` prints the list for the installed version.

| GPU architecture | `null` resolves to, MHA models | `null` resolves to, MLA models |
| --- | --- | --- |
| Hopper (H100, H200) | `fa3` | `fa3` |
| Blackwell (B200) | `trtllm_mha`, falling back to `fa4` then `triton` | `flashinfer`; `trtllm_mla` for DeepSeek V3 |
| Ampere, Ada, others | `flashinfer`, else `triton` | `triton` |

For the shortlist:

- **Beam** uses grouped-query attention with sliding windows (MHA). `null` gives `fa3` on H200 and `trtllm_mha` on B200/B300; `flashinfer`, `fa4` and `triton` also support sliding windows.
- **Kimi-K2.6** is an MLA model. `null` gives `fa3` on H200; `flashmla` is the dedicated alternative. On AMD it needs `aiter` with TP of 4 or less.
- **GLM-5** uses DSA. Its cookbook sets `dsa` explicitly on B200; the DSA prefill and decode sub-backends are separate flags that only Recipe 7 can pass.
- **Qwen3.5-397B-A17B** mixes linear (GDN) and full attention. The linear kernels are chosen by `--linear-attn-backend`, not by this option; on B200-class Blackwell the full-attention choice is limited to `triton`, `trtllm_mha` or `fa4`.

SGLang's separate `--prefill-attention-backend` and `--decode-attention-backend` overrides have no lighteval field.

## Key SGLang parameters

### Memory Management

- `mem_fraction_static`: Fraction of GPU memory to allocate for static tensors, meaning the model weights and the KV cache pool (default: 0.8).
- `chunked_prefill_size`: Size of chunks for prefill operations (default: 4096).
- `context_length`: Maximum context length for the model. Set it explicitly; when left `null`, lighteval truncates prompts to 8,192 tokens.
- `kv_cache_dtype`: Data type for key-value cache. SGLang accepts `auto`, `fp8_e5m2`, `fp8_e4m3`, `mxfp8`, `bf16`, `bfloat16`, `int8`, `nvfp4` and `fp4_mx_block16`, but lighteval does not forward this field to the Engine today.

### Parallelism Settings

- `tp_size`: Number of GPUs for tensor parallelism. One model copy is split across them; every 200B to 1T checkpoint needs this.
- `dp_size`: Number of GPUs for data parallelism. With `tp_size` above 1 it counts replicas, so the run uses `dp_size x tp_size` GPUs.

## Sources

- [Lighteval: Use SGLang as backend](https://huggingface.co/docs/lighteval/main/en/use-sglang-as-backend)
- [Lighteval SGLang backend source, sglang\_model.py](https://raw.githubusercontent.com/huggingface/lighteval/main/src/lighteval/models/sglang/sglang_model.py)
- [Lighteval: Use LiteLLM as backend](https://huggingface.co/docs/lighteval/main/en/use-litellm-as-backend)
- [SGLang server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments)
- [SGLang attention backend guide](https://docs.sglang.io/advanced_features/attention_backend.html)
- [SGLang choices.py](https://github.com/sgl-project/sglang/blob/main/python/sglang/srt/arg_groups/choices.py) and [server\_args.py](https://github.com/sgl-project/sglang/blob/main/python/sglang/srt/server_args.py)
- [SGLang cookbook: GLM-5](https://docs.sglang.io/cookbook/autoregressive/GLM/GLM-5)
- [SGLang cookbook: Kimi-K2.6](https://docs.sglang.io/cookbook/autoregressive/Moonshotai/Kimi-K2.6)
- [SGLang cookbook: Qwen3.5](https://docs.sglang.io/cookbook/autoregressive/Qwen/Qwen3.5)
- [SGLang cookbook: Beam 1.0](https://lmsysorg.mintlify.app/cookbook/autoregressive/Reflection/Beam-1_0.md)
- [Beam-1.0-501B-A23B model card](https://huggingface.co/reflection/Beam-1.0-501B-A23B)
- [vLLM recipe: Beam-1.0-501B-A23B](https://recipes.vllm.ai/reflection/Beam-1.0-501B-A23B) (checkpoint sizes and memory figures)
- [Kimi-K2.6 model card on build.nvidia.com](https://build.nvidia.com/moonshotai/kimi-k2.6/modelcard)

The Beam cookbook's full launch commands and the Qwen3.5 cookbook page were read from search excerpts, not opened in full; the GitHub copies of `choices.py` and `server_args.py` were stored snapshots.
