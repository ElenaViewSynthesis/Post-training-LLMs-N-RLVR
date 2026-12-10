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
