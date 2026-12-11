# Evals R09: Beam-1.0-501B-A23B-NVFP4, DEP4, MegaMoE kernel-FlashInfer's CuTe DSL NVFP4

| Field | Value |
| --- | --- |
| Model | `reflection/Beam-1.0-501B-A23B-NVFP4` (501B total / 23B active) |
| Precision | NVFP4 weights, FP8 KV cache |
| Memory | 294 GB of weights on disk, about 353 GB of GPU memory in total |
| Parallelism | DEP4: data-parallel attention across 4 GPUs with expert parallelism |
| MoE kernel | FlashInfer's CuTe DSL NVFP4 MegaMoE kernel, `--moe-backend flashinfer_moe_ep_cutedsl` |
| Hardware | 4x B200/B300, or one GB200/GB300 tray. Blackwell only |
| Route | Standalone `vllm serve`, then `lighteval endpoint litellm` |
| Task | `gsm8k` (generative) |
| Configs | [vllm_beam_nvfp4_dep4_megamoe.yaml](vllm_beam_nvfp4_dep4_megamoe.yaml), [litellm_beam_nvfp4_vllm.yaml](litellm_beam_nvfp4_vllm.yaml) |

Source: the "MegaMoE with attention DP" section of the [vLLM recipe for Beam-1.0-501B-A23B](https://recipes.vllm.ai/reflection/Beam-1.0-501B-A23B). As in R08, the server is vLLM. Nothing in this folder has been run. Model characteristics and the memory headroom notes are in the [R08 README](../Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV/README.md).

## MegaMoE with attention DP (NVFP4, Blackwell)

For prefill-heavy, high-concurrency traffic, run attention data-parallel with expert parallelism on FlashInfer's CuTe DSL NVFP4 MegaMoE kernel, which overlaps the expert all-to-all with the expert GEMMs. Start from the NVFP4 command and replace the parallel and MoE settings:

```bash
export VLLM_ENGINE_READY_TIMEOUT_S=3600
vllm serve reflection/Beam-1.0-501B-A23B-NVFP4 \
  --data-parallel-size 4 \
  --enable-expert-parallel \
  --moe-backend flashinfer_moe_ep_cutedsl \
  --kv-cache-dtype fp8 \
  --enable-auto-tool-choice \
  --tool-call-parser beam \
  --reasoning-parser beam
```

- Only for DEP (`--data-parallel-size` with `--enable-expert-parallel`). It does not support TEP or pure TP.
- Use `--data-parallel-size 4` on a GB200/GB300 tray or four B200/B300 GPUs, and `8` across a full 8-GPU node.
- For low-latency serving, stay on TP4 with `flashinfer_trtllm`.

The same settings are in [vllm_beam_nvfp4_dep4_megamoe.yaml](vllm_beam_nvfp4_dep4_megamoe.yaml), which starts with `vllm serve --config vllm_beam_nvfp4_dep4_megamoe.yaml`. The `VLLM_ENGINE_READY_TIMEOUT_S` line is carried over from the NVFP4 TP4 layout, whose first start takes about 10 minutes; it is not part of the MegaMoE section of the source.

### How this differs from R08

| | R08 | R09 |
| --- | --- | --- |
| Attention | Tensor parallel across 8 GPUs, needs all-reduce | Data parallel: an independent copy per GPU, no all-reduce |
| Experts | Expert parallel | Expert parallel, on the MegaMoE kernel |
| Best for | General single-node serving with expert parallelism | Prefill-heavy traffic at high concurrency |

## DFlash2 speculative decoding

The DFlash2 drafter (`reflection/Beam-1.0-501B-A23B-DFlash2`) shares the target model's embeddings and LM head:

```bash
--speculative-config '{"method":"dflash","model":"reflection/Beam-1.0-501B-A23B-DFlash2","num_speculative_tokens":7,"attention_backend":"FLASH_ATTN","enable_adaptive_verification":true}'
```

With `enable_adaptive_verification`, vLLM predicts how likely each draft token is to be accepted and verifies only the ones worth the compute, rather than all 7 every step. It makes little difference at low concurrency and raises throughput under load. Remove it to verify the full draft every step.

The drafter supports up to 15 speculative tokens; 7 is recommended. It speeds up decoding most at low concurrency and adds about 1.7 GB per GPU, which reduces KV-cache capacity. Acceptance depends on natural-language input, so benchmark it with a real-text dataset rather than `--dataset-name random`.

The flag is included in the config file as a commented-out line. The source describes DFlash2 separately from MegaMoE and does not say the two were tested together.

## Lighteval client

Replace `<server-ip>` in [litellm_beam_nvfp4_vllm.yaml](litellm_beam_nvfp4_vllm.yaml), then run from this folder:

```bash
lighteval endpoint litellm \
    "litellm_beam_nvfp4_vllm.yaml" \
    gsm8k
```

## Check before running

- Log-likelihood tasks such as `truthfulqa:mc` do not run on the LiteLLM route; use generative tasks.
- This layout targets many concurrent requests. Raise `concurrent_requests` in the client config (default 10) or the server will sit mostly idle.
- `gsm8k` caps generation at 256 tokens, and Beam reasons at maximum effort by default, so answers may be cut off. The `gsm8k_1k` custom task in [Evals_R01_GLM-5_744B_FP8_TP8](../Evals_R01_GLM-5_744B_FP8_TP8/custom_tasks_gsm8k_1k.py) raises the cap to 1,024.
- With data-parallel attention each GPU keeps its own KV cache for its own requests, so one very long request cannot use the whole node's cache.

**Note:** In case of out-of-memory (OOM) issues, reduce the context size with `--max-model-len` and lower `--gpu-memory-utilization`.
