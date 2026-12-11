# Evals R03: Kimi-K2.6, 1T, native INT4, TP8

| Field | Value |
| --- | --- |
| Model | `moonshotai/Kimi-K2.6` (1T total / 32B active) |
| Precision | Native INT4 |
| Parallelism | Tensor parallelism, `tp_size=8` |
| Hardware | 1 node, 8x H200 (at least 140 GB per GPU) |
| Route | In-process, `lighteval sglang`, with `trust_remote_code=True` |
| Task | `truthfulqa:mc` (log-likelihood) |
| Config | [sglang_kimi_k26_1t_int4_tp8.yaml](sglang_kimi_k26_1t_int4_tp8.yaml) in this folder |

Source: Recipe 3 in [SGLang-Lighteval_Evals_Recipes_200B-1T.md](../SGLang-Lighteval_Evals_Recipes_200B-1T.md).

## Recipe

Kimi-K2.6 ships a native INT4 checkpoint, needs `trust_remote_code`, and its cookbook suggests a 128,000-token context to save memory.

```bash
lighteval sglang \
    "model_name=moonshotai/Kimi-K2.6,dtype=auto,tp_size=8,trust_remote_code=True,context_length=128000,mem_fraction_static=0.8" \
    truthfulqa:mc
```

The same run from the YAML config, `sglang_kimi_k26_1t_int4_tp8.yaml` in this folder; run the command from here. The file sets the same model, parallelism, context and memory values as the inline command and spells out the remaining parameters. It also fixes `random_seed: 1` and the sampling settings under `generation_parameters`, which the inline command leaves at lighteval's defaults.

```bash
lighteval sglang \
    "sglang_kimi_k26_1t_int4_tp8.yaml" \
    truthfulqa:mc
```

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
