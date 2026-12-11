# Evals R12: Kimi-K2.6, 1T, native INT4, TP8, scheduler and prefix cache

| Field | Value |
| --- | --- |
| Model | `moonshotai/Kimi-K2.6` (1T total / 32B active) |
| Precision | Native INT4 |
| Parallelism | Tensor parallelism, TP8 |
| Scheduler | `schedule-policy: lpm` (longest prefix match) |
| Prefix cache | Radix cache on, `radix-eviction-policy: lru`, cache report enabled |
| Hardware | 1 node, 8x H200 |
| Route | Standalone `sglang serve --config` |
| Config | [kimi_k26_sched_server.yaml](kimi_k26_sched_server.yaml) |

This is a serving recipe for the scheduler and the prefix cache. It has not been run.

## Recipe: scheduler and prefix cache

`schedule_policy` decides the order in which waiting requests enter a prefill batch, and `disable_radix_cache` switches off the radix tree that lets a request reuse the KV cache of a prefix another request already computed. Both are SGLang server arguments, so they are set in an SGLang server config.

The server config is [kimi_k26_sched_server.yaml](kimi_k26_sched_server.yaml) in this folder:

```bash
sglang serve --config kimi_k26_sched_server.yaml
```

The server listens on port 30000 and serves the model as `kimi-k2.6` through an OpenAI-compatible API at `http://localhost:30000/v1`.

## When the cache pays off

The cache pays off when prompts share a prefix, as few-shot benchmarks do: the shared examples are prefilled once and reused. `enable-cache-report` shows whether that is happening.

Three settings in the config work on the radix cache: `schedule-policy: lpm` reads it, `radix-eviction-policy: lru` governs it, and `enable-cache-report: true` reports how many prompt tokens it served.
In practice, `lpm` serves first the waiting requests whose prefix is already cached, `lru` frees space by dropping the prefixes used least recently, and the cache report adds the cached-token count to each response.

## schedule-policy values

| `schedule-policy` value | Order of service |
| --- | --- |
| `fcfs` | Arrival order. SGLang's default |
| `lpm` | Longest prefix match: requests with the longest prefix already in the radix cache go first |
| `dfs-weight` | Depth-first over the prefix tree: finishes every request in one shared-prefix branch before starting another |
| `hrrn` | Highest response ratio next: weighs waiting time against expected service time to prevent starvation |
| `shortest-prefill-first` | Requests with the least prefill work go first; tuned by `shortest-prefill-aging-factor` |
| `lof` | Longest output first |
| `routing-key` | Favours requests whose routing key is most frequent in the running batch |
| `random` | Listed without a description |
| `uniboost` | Listed without a description; tuned by `uniboost-gamma` |

`lpm`, `dfs-weight`, `hrrn` and `shortest-prefill-first` read the radix cache, so they only make sense with the cache on. `disable-radix-cache` is a plain on/off switch. When the cache is on, `radix-eviction-policy` takes `lru` (default, least recently used), `lfu` (least frequently used), `slru`, `priority`, `tlru`, `joint_lru` or `state_cost`; the last five carry no description in the docs ([server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments), [scheduler overview](https://deepwiki.com/sgl-project/sglang/4.2-scheduler-and-batch-formation)).

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
