# Evals R01: GLM-5-FP8, 744B, TP8

| Field | Value |
| --- | --- |
| Model | `zai-org/GLM-5-FP8` (744B total / 40B active) |
| Precision | FP8 |
| Parallelism | Tensor parallelism, `tp_size=8` |
| Hardware | 1 node, 8x H200 |
| Route | In-process, `lighteval sglang` |
| Task | `truthfulqa:mc` (log-likelihood) |

Source: Recipe 1 of "SGLang + Lighteval recipes for 200B–1T models".

## Recipe

No checkpoint above 200B fits on one GPU, so even the basic command sets `tp_size`. TP8 with a 0.85 memory fraction is the cookbook's H200 layout for the FP8 checkpoint.

```bash
lighteval sglang \
    "model_name=zai-org/GLM-5-FP8,dtype=auto,tp_size=8,context_length=32768,mem_fraction_static=0.85" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
