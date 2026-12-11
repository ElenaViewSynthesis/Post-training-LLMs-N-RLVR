# Evals R07: GLM-5, 744B, BF16, TP16 over 2 nodes

| Field | Value |
| --- | --- |
| Model | `zai-org/GLM-5` (744B total / 40B active) |
| Precision | BF16 (full precision) |
| Parallelism | Multi-node tensor parallelism, `--tp 16` across `--nnodes 2` |
| Hardware | 2 nodes x 8 H200 |
| Route | Standalone `sglang serve`, then `lighteval endpoint litellm` |
| Task | `gsm8k` (generative) |
| Config | [litellm_glm5_sglang.yaml](litellm_glm5_sglang.yaml) in this folder |

Source: Recipe 7 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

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

The client config is `litellm_glm5_sglang.yaml` in this folder. GLM-5's context window is not stated in its cookbook, so check `config.json` before keeping the 200,000 cap.

```bash
lighteval endpoint litellm \
    "litellm_glm5_sglang.yaml" \
    gsm8k
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

## Check before running

- Log-likelihood tasks such as `truthfulqa:mc` do not run on this route: `loglikelihood` in lighteval's `litellm_model.py` raises `NotImplementedError`.
- The LiteLLM backend also takes `max_new_tokens` from the task's `generation_size`, and `gsm8k` pins it at 256, so the 200,000 cap in the YAML needs a custom task with `generation_size=200000` to take effect.
- `concurrent_requests` (default 10) sets how many requests the client sends at once; raise it to fill the server's batch.
