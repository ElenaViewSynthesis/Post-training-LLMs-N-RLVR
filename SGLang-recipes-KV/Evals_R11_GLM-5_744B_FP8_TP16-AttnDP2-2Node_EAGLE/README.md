# Evals R11: GLM-5-FP8, 744B, TP16 over 2 nodes, attention DP 2, EAGLE

| Field | Value |
| --- | --- |
| Model | `zai-org/GLM-5-FP8` (744B total / 40B active) |
| Precision | FP8 weights, FP8 KV cache (`fp8_e4m3`) |
| Parallelism | Multi-node tensor parallelism, TP16 across 2 nodes, with attention DP 2 (two groups of 8 GPUs). Expert parallelism off |
| Speculative decoding | EAGLE, 3 steps, top-k 1, 4 draft tokens |
| Hardware | 2 nodes x 8 H100 (16 GPUs) |
| Route | `sglang serve --config`, then `lighteval endpoint litellm` |
| Task | `gsm8k` (generative) |
| Configs | [glm5_744b_fp8_server.yaml](glm5_744b_fp8_server.yaml), [litellm_glm5_fp8_sglang.yaml](litellm_glm5_fp8_sglang.yaml) |

Compared with [R07](../Evals_R07_GLM-5_744B_BF16_TP16-2Node/README.md), the other two-node GLM-5 server recipe, this one uses the FP8 checkpoint on H100, keeps every server setting in a config file, and adds attention DP, speculative decoding, an FP8 KV cache and output parsers.

## What this layout does

Three features set this recipe apart from the other GLM-5 recipes. The explanations below describe how the settings work in general; none of it has been measured on this model.

### TP16 with attention DP 2

| Part of the model | How it is parallelized | Setting |
| --- | --- | --- |
| Feed-forward and expert layers | Tensor parallel across all 16 GPUs on both nodes | `tensor-parallel-size: 16` |
| Attention layers | Two data-parallel groups of 8 GPUs, each with its own scheduler | `attn-dp-size: 2` |
| Experts | Not placed per GPU; expert parallelism is off | `ep-size: 1` |

- **Why TP16:** the FP8 checkpoint does not fit on eight H100s, so the weights are split across two 8-GPU nodes.
- **What attention DP changes:** with plain TP16, every attention layer is one computation split over 16 GPUs, and its results must be combined across both nodes for every token. With attention DP 2, attention runs as two independent groups of eight. Each group serves its own requests and keeps its own KV cache.
- **What it buys:** the attention step no longer needs a 16-way exchange, and the two groups process different requests at the same time. The feed-forward layers, where most of the weights are, stay tensor parallel so the model still fits.
- **What it costs:** a single request can only use its own group's KV cache, so the largest context one request can hold is set by eight GPUs, not sixteen.
- **Group placement:** eight GPUs per group matches one group per node, which would keep attention traffic off the cross-node link. Whether SGLang places the groups that way has not been checked.

### Speculative decoding with EAGLE

Speculative decoding drafts several tokens cheaply and then has the full model check them in one pass. Accepted tokens cost one forward pass of the large model in total, not one each.

| Setting | Value | Meaning |
| --- | --- | --- |
| `speculative-algorithm` | `EAGLE` | The drafting method. The config comment describes it as MTP through EAGLE: the model's own multi-token prediction head serves as the drafter, so no separate draft model path is set |
| `speculative-num-steps` | 3 | How many tokens ahead the drafter predicts in each round |
| `speculative-eagle-topk` | 1 | How many candidates are kept at each step. With 1, the draft is a single chain, not a tree |
| `speculative-num-draft-tokens` | 4 | How many draft tokens are sent to the full model for verification |

- **When it helps:** on decoding, and most at low concurrency. A benchmark of short answers gains little; long generations gain the most.
- **Effect on results:** rejected draft tokens are discarded and replaced by the full model's own choice, so the drafter affects speed, not which model is being evaluated.
- **Cost:** the drafter and its verification use some GPU memory and compute that would otherwise go to KV cache and batch size.

### Output parsers

GLM-5 writes its reasoning and its tool calls as marked-up text in a single output stream. The parsers split that stream into the structured fields of the OpenAI-compatible API.

| Setting | Value | What it does |
| --- | --- | --- |
| `reasoning-parser` | `glm45` | Separates the model's reasoning from its final answer. The reasoning goes to `reasoning_content` and the answer to `content` |
| `tool-call-parser` | `glm47` | Converts the model's tool-call text into structured `tool_calls` entries |

- **Why it matters for evals:** lighteval scores the `content` field. Without the reasoning parser, the model's thinking would be mixed into the answer and could be scored as part of it.
- **Tool calls:** the benchmarks in these recipes do not use tools, so the tool-call parser only matters if the same server is reused for agent workloads.
- **The names:** `glm45` and `glm47` are the values given in the source recipe. They look like parsers written for the GLM-4.5 and GLM-4.7 formats and reused for GLM-5, but that reading is an inference from the names.

### KV cache pagination (`page-size`)

SGLang divides its KV cache pool into fixed-size pages and gives each request whole pages as its sequence grows. `page-size` is the number of tokens per page. This recipe sets `page-size: 64`, so each request's cache grows 64 tokens at a time.

**Sizes it accepts.** The flag takes an integer and defaults to 1, one token per page. The useful values are set by the attention kernel in use:

| Attention kernel | Page size it needs |
| --- | --- |
| `flashmla` | 64 |
| `hpc_ops` | 64 |
| `trtllm_mla` | 32 or 64 |
| `fa3`, `flashinfer`, `triton` and the other general kernels | No requirement listed; the default of 1 works |

These kernels read the cache in fixed-size blocks, so they cannot work with single-token pages. In this recipe the value comes with the layout: it is taken from the DeepSeek-V3.2 cookbook's two-node layout (TP16, attention DP 2, page size 64), which GLM-5 shares.

**Costs and trade-offs.**

| | Page size 1 | Page size 64 |
| --- | --- | --- |
| Wasted space | None | The last page of each request is partly empty: about 32 token slots on average, 63 at worst |
| Bookkeeping | One entry per token | One entry per 64 tokens, so fewer allocations to track |
| Kernel support | General kernels only | Required by the block-based kernels above |

- **The waste is negligible here.** With a 65,536-token context, a few dozen unused slots per request is a rounding error. It only adds up with very many very short requests.
- **It does not change results or totals.** Page size has no effect on model outputs, the context length, or how much memory the cache gets; `mem-fraction-static` sets the total. It only changes the unit in which that memory is handed out.

The SGLang server arguments page confirms the flag and its default but gives no further description; the kernel requirements are from the attention backend table in the [root README](../README.md#options-for-attention_backend), and the explanation of how pages work is general knowledge of how these engines manage KV memory.

## Recipe: full SGLang server config

`nnodes`, `quantization`, expert parallelism, attention DP and speculative decoding are SGLang server arguments, not lighteval fields, so they live in an SGLang config file passed with `--config`. Keys are the CLI flag names without the leading dashes, booleans are written `key: true`, and command-line arguments override the file ([server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments)).

The server config is [glm5_744b_fp8_server.yaml](glm5_744b_fp8_server.yaml) in this folder. Replace `<node0-ip>` in it, then start both nodes:

```bash
# Node 0 (head)
sglang serve --config glm5_744b_fp8_server.yaml

# Node 1
sglang serve --config glm5_744b_fp8_server.yaml --node-rank 1
```

The lighteval side stays a LiteLLM config, [litellm_glm5_fp8_sglang.yaml](litellm_glm5_fp8_sglang.yaml). The generation cap sits below the server's 65,536-token context. Replace `<node0-ip>` and run from this folder:

```bash
lighteval endpoint litellm \
    "litellm_glm5_fp8_sglang.yaml" \
    gsm8k
```

## Where each value comes from

| Field | Value here | Where the value comes from |
| --- | --- | --- |
| `nnodes`, `tensor-parallel-size` | 2 and 16 | GLM-5 cookbook: the FP8 checkpoint needs TP16 on H100, which is two 8-GPU nodes |
| `attn-dp-size` | 2 | DeepSeek-V3.2 cookbook's two-node Hopper layout (TP16, attention DP 2, page size 64, 65,536 context); GLM-5 shares that model structure |
| Speculative decoding | EAGLE, 3 steps, top-k 1, 4 draft tokens | GLM-5 cookbook's own flags |
| `ep-size` | 1 (off) | The cookbook's two-node Hopper layout with expert parallelism is a different one: TP8, `pp-size: 2`, `ep-size: 16`, `moe-a2a-backend: deepep`, and no attention DP. On B200 it is `tensor-parallel-size: 8`, `ep-size: 8`, `attn-dp-size: 8` on one node |
| `quantization` | Commented out | The H200 FP8 command loads this checkpoint without the flag; only the B200 layout adds `quantization: fp8` |
| `kv-cache-dtype` | `fp8_e4m3` | Valid for DSA on Hopper, but the cookbook's FP8-KV layout ran without attention DP; fall back to `auto` if startup fails |

This exact combination has not been run here: each block is taken from a validated cookbook command, but the cookbooks do not show all of them together for GLM-5 on H100 ([GLM-5](https://docs.sglang.io/cookbook/autoregressive/GLM/GLM-5), DeepSeek-V3.2).

## Check before running

- Log-likelihood tasks such as `truthfulqa:mc` do not run on the LiteLLM route; use generative tasks.
- `gsm8k` caps generation at 256 tokens, so the 32,768 `max_new_tokens` in the client config only takes effect with a custom task. The `gsm8k_1k` task in [Evals_R01_GLM-5_744B_FP8_TP8](../Evals_R01_GLM-5_744B_FP8_TP8/custom_tasks_gsm8k_1k.py) is the pattern.
- The FP8 KV cache can shift outputs slightly. For strict accuracy comparisons, set `kv-cache-dtype: auto`.
- Cross-node tensor parallelism needs a fast interconnect between the two nodes.

**Note:** In case of out-of-memory (OOM) issues, reduce `context-length` and lower `mem-fraction-static` and `chunked-prefill-size` in the server config.
