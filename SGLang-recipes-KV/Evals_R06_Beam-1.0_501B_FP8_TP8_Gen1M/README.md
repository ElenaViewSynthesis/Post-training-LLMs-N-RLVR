# Evals R06: Beam-1.0-501B-A23B-FP8, TP8, 1M generated tokens

| Field | Value |
| --- | --- |
| Model | `reflection/Beam-1.0-501B-A23B-FP8` (501.3B total / 23.4B active) |
| Precision | FP8 |
| Parallelism | Tensor parallelism, `tp_size=8` (`dp_size=1`, no data parallelism) |
| Hardware | 1 node, 8x H200 |
| Route | In-process, `lighteval sglang`, YAML config |
| Task | `gsm8k` (generative), `--max-samples 4` |
| Config | [sglang_beam_501b_1m.yaml](sglang_beam_501b_1m.yaml) in this folder |

Source: Recipe 6 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

Beam is the only model on the shortlist with a native 1,048,576-token window, which leaves 48,576 prompt tokens beside a 1,000,000-token cap. The config is `sglang_beam_501b_1m.yaml` in this folder; run the command from here.

```bash
lighteval sglang \
    "sglang_beam_501b_1m.yaml" \
    gsm8k \
    --max-samples 4
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

## Check before running

The 1,000,000-token cap in the YAML does not reach the Engine as written. In lighteval's `sglang_model.py`, `_greedy_until` takes `max_new_tokens` from the task's `generation_size` and overwrites the YAML value, and `gsm8k` pins `generation_size=256`. To actually generate 1,000,000 tokens, run a custom task with `generation_size=1000000`.
