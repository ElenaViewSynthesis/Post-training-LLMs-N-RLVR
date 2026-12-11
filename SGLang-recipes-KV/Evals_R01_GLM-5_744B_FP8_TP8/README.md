# Evals R01: GLM-5-FP8, 744B, TP8

| Field | Value |
| --- | --- |
| Model | `zai-org/GLM-5-FP8` (744B total / 40B active) |
| Precision | FP8 |
| Parallelism | Tensor parallelism, `tp_size=8` |
| Hardware | 1 node, 8x H200 |
| Route | In-process, `lighteval sglang` |
| Task | `truthfulqa:mc` (log-likelihood) |
| Config | [sglang_glm5_744b_fp8_tp8.yaml](sglang_glm5_744b_fp8_tp8.yaml) in this folder |

Source: Recipe 1 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

No checkpoint above 200B fits on one GPU, so even the basic command sets `tp_size`. TP8 with a 0.85 memory fraction is the cookbook's H200 layout for the FP8 checkpoint.

```bash
lighteval sglang \
    "model_name=zai-org/GLM-5-FP8,dtype=auto,tp_size=8,context_length=32768,mem_fraction_static=0.85" \
    truthfulqa:mc
```

The same run from the YAML config, `sglang_glm5_744b_fp8_tp8.yaml` in this folder; run the command from here. The file sets the same model, parallelism, context and memory values as the inline command and spells out the remaining parameters. It also fixes `random_seed: 1` and the sampling settings under `generation_parameters`, which the inline command leaves at lighteval's defaults.

```bash
lighteval sglang \
    "sglang_glm5_744b_fp8_tp8.yaml" \
    truthfulqa:mc
```

Other task options (ARC-AGI-2, long-horizon execution, LiveCodeBench and the maths families) are listed under `tasks:` in the YAML and described in the [root README](../README.md#task-options). Pass them comma-separated in place of `truthfulqa:mc`.

### gsm8k with a 1,024-token cap

The built-in `gsm8k` task pins generation at 256 tokens, and lighteval takes the cap from the task, not from the YAML. [custom_tasks_gsm8k_1k.py](custom_tasks_gsm8k_1k.py) defines `gsm8k_1k`, the same task with the cap raised to 1,024. Not run yet.

To run the extended task from the recipe folder:

```bash
lighteval sglang \
    "sglang_glm5_744b_fp8_tp8.yaml" \
    gsm8k_1k \
    --custom-tasks custom_tasks_gsm8k_1k.py
```

### Context too small for two tasks

`lcb` and `math_500` set a 32,768-token generation cap, which fills this recipe's whole `context_length` and leaves no room for the prompt. The YAML carries a commented-out `context_length: 65536` with a note; swap it in for those two tasks.

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
