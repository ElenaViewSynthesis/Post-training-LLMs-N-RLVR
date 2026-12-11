# Evals R04: Qwen3.5-397B-A17B-FP8, TP4 x DP2

| Field | Value |
| --- | --- |
| Model | `Qwen/Qwen3.5-397B-A17B-FP8` (397B total / 17B active) |
| Precision | FP8 |
| Parallelism | Tensor parallelism `tp_size=4` and data parallelism `dp_size=2` (2 replicas x 4 GPUs) |
| Hardware | 1 node, 8x B300 |
| Route | In-process, `lighteval sglang` |
| Task | `truthfulqa:mc` (log-likelihood) |
| Config | [sglang_qwen35_397b_fp8_tp4_dp2.yaml](sglang_qwen35_397b_fp8_tp4_dp2.yaml) in this folder |

Source: Recipe 4 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

At this scale `dp_size` multiplies whole TP groups: the run uses `dp_size x tp_size` GPUs. TP4 on B300 is the cookbook layout; stacking two replicas on eight GPUs is an untested extension of it.

```bash
lighteval sglang \
    "model_name=Qwen/Qwen3.5-397B-A17B-FP8,dtype=auto,tp_size=4,dp_size=2,context_length=131072,mem_fraction_static=0.8" \
    truthfulqa:mc
```

The same run from the YAML config, `sglang_qwen35_397b_fp8_tp4_dp2.yaml` in this folder; run the command from here. The file sets the same model, parallelism, context and memory values as the inline command and spells out the remaining parameters. It also fixes `random_seed: 1` and the sampling settings under `generation_parameters`, which the inline command leaves at lighteval's defaults.

```bash
lighteval sglang \
    "sglang_qwen35_397b_fp8_tp4_dp2.yaml" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
