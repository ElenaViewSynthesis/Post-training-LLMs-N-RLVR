# Evals R13: DeepSeek-V4-Pro, 1.6T, TP8

| Field | Value |
| --- | --- |
| Model | `deepseek-ai/DeepSeek-V4-Pro` (1.6T total / 49B active) |
| Precision | Native FP4 experts, FP8 attention |
| Parallelism | Tensor parallelism, TP8, one node |
| Hardware | 1 node, 8x B200 or B300 |
| Route | Standalone `sglang serve --config` |
| Config | [deepseek_v4_pro_server.yaml](deepseek_v4_pro_server.yaml) |

At 1.6T parameters this model is above the 200B–1T range of the other recipes. This is a serving recipe, and it has not been run.

## Recipe

DeepSeek-V4-Pro has 1.6T total and 49B active parameters, with native FP4 experts and FP8 attention, and fits one 8-GPU Blackwell node at TP8 ([SGLang cookbook](https://docs.sglang.io/cookbook/autoregressive/DeepSeek/DeepSeek-V4)). The cookbook lists this layout in its hardware table but gives no launch command for it in the page text, so the config here is assembled from that table and the server arguments.

The server config is [deepseek_v4_pro_server.yaml](deepseek_v4_pro_server.yaml) in this folder:

```bash
sglang serve --config deepseek_v4_pro_server.yaml
```

The server listens on port 30000 and serves the model as `deepseek-v4-pro` through an OpenAI-compatible API at `http://localhost:30000/v1`.

The config binds to `0.0.0.0`, which makes the port reachable from other machines. The SGLang documentation says to set `--api-key` before doing that; add `api-key: <your key>` to the config, or change `host` to `127.0.0.1` for local use only.

The attention backend and the MoE runner are left unset, so SGLang selects them from the checkpoint. `dsv4` is a valid `attention-backend` value, and the cookbook sets it explicitly only in its AMD layouts. On the MoE runner, the cookbook says not to set `--moe-runner-backend` manually when running MegaMoE, and that the NVFP4 checkpoints get the right runner automatically. The cookbook gives no memory fraction for Pro, so 0.85 is a starting point. The model family supports a 1M-token context; this config uses 65,536.

## Other hardware layouts

| Hardware | Checkpoint | Layout | Config |
| --- | --- | --- | --- |
| 8x B200 or B300 | `deepseek-ai/DeepSeek-V4-Pro` or `nvidia/DeepSeek-V4-Pro-NVFP4` | TP8, one node | This recipe |
| 4x GB300 | `deepseek-ai/DeepSeek-V4-Pro` | TP4, one node | This recipe with `tensor-parallel-size: 4` |
| 8x H200 | `deepseek-ai/DeepSeek-V4-Pro` (FP4) | TP8, one node | This recipe plus the Hopper-only MoE and prefill flags from the cookbook |
| 16x H200 | `sgl-project/DeepSeek-V4-Pro-FP8` | TP16, two nodes | Multi-node server config as in [R11](../Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE/README.md) |
| 16x H100 | `deepseek-ai/DeepSeek-V4-Pro` (FP4 only) | TP16, two nodes | Multi-node server config as in [R11](../Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE/README.md) |
| GB200 | `deepseek-ai/DeepSeek-V4-Pro` | TP8, two nodes | Multi-node server config as in [R11](../Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE/README.md) |

For speculative decoding, `deepseek-ai/DeepSeek-V4-Pro-0813` bundles a DSpark draft head and takes `speculative-algorithm: DSPARK` in the server config. The cookbook says not to use EAGLE on checkpoints that bundle a DSpark head. `DSPARK` is used throughout the cookbook but is not in the options list on the server arguments page, which names only `EAGLE`, `EAGLE3`, `NEXTN`, `STANDALONE` and `NGRAM`.

## Context and generation length

- `context-length: 65536` caps prompt plus generated tokens for each request.
- The generation cap is set per request with `max_tokens`. It can never exceed the context length, and prompt plus generation must fit inside it. A 32,768-token generation, for example, leaves 32,768 tokens for the prompt.
- Sampling settings such as temperature, top-p and top-k are also per-request fields of the API, not server settings.

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem-fraction-static` and `chunked-prefill-size` parameters.
