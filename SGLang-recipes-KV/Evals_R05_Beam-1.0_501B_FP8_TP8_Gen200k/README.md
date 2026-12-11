# Evals R05: Beam-1.0-501B-A23B-FP8, TP8, 200k generated tokens

| Field | Value |
| --- | --- |
| Model | `reflection/Beam-1.0-501B-A23B-FP8` (501.3B total / 23.4B active) |
| Precision | FP8 |
| Parallelism | Tensor parallelism, `tp_size=8` (`dp_size=1`, no data parallelism) |
| Hardware | 1 node, 8x H200 |
| Route | In-process, `lighteval sglang`, YAML config |
| Task | `gsm8k` (generative) |
| Config | [sglang_beam_501b_200k.yaml](sglang_beam_501b_200k.yaml) in this folder |

Source: Recipe 5 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

A 262,144-token context leaves 62,144 tokens of prompt beside a 200,000-token generation cap. The config is `sglang_beam_501b_200k.yaml` in this folder; run the command from here.

```bash
lighteval sglang \
    "sglang_beam_501b_200k.yaml" \
    gsm8k
```

If the FP8 checkpoint refuses to load without a quantization flag, serve it through Recipe 7 instead.

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.

## Check before running

The 200,000-token cap in the YAML does not reach the Engine as written. In lighteval's `sglang_model.py`, `_greedy_until` takes `max_new_tokens` from the task's `generation_size` and overwrites the YAML value, and `gsm8k` pins `generation_size=256`. To actually generate 200,000 tokens, run a custom task with `generation_size=200000`.
