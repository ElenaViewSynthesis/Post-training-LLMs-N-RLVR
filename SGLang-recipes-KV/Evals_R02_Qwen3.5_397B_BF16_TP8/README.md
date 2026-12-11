# Evals R02: Qwen3.5-397B-A17B, BF16, TP8

| Field | Value |
| --- | --- |
| Model | `Qwen/Qwen3.5-397B-A17B` (397B total / 17B active) |
| Precision | BF16 (full precision) |
| Parallelism | Tensor parallelism, `tp_size=8` |
| Hardware | 1 node, 8x H200 |
| Route | In-process, `lighteval sglang` |
| Task | `truthfulqa:mc` (log-likelihood) |
| Config | [sglang_qwen35_397b_bf16_tp8.yaml](sglang_qwen35_397b_bf16_tp8.yaml) in this folder |

Source: Recipe 2 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

`tp_size=8` splits the BF16 weights across eight H200s. On H100 the same checkpoint needs TP16 over two nodes, which is Recipe 7 territory. The cookbook advises keeping at least 128K of context for this model.

```bash
lighteval sglang \
    "model_name=Qwen/Qwen3.5-397B-A17B,dtype=bfloat16,tp_size=8,context_length=131072,mem_fraction_static=0.8" \
    truthfulqa:mc
```

The same run from the YAML config, `sglang_qwen35_397b_bf16_tp8.yaml` in this folder; run the command from here. The file sets the same model, parallelism, context and memory values as the inline command and spells out the remaining parameters. It also fixes `random_seed: 1` and the sampling settings under `generation_parameters`, which the inline command leaves at lighteval's defaults.

```bash
lighteval sglang \
    "sglang_qwen35_397b_bf16_tp8.yaml" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
