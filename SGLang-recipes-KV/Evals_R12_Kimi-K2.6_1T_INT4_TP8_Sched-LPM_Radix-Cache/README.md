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

`lpm`, `dfs-weight`, `hrrn` and `shortest-prefill-first` read the radix cache, so they only make sense with the cache on. `disable-radix-cache` is a plain on/off switch. When the cache is on, `radix-eviction-policy` takes `lru` (default, least recently used), `lfu` (least frequently used), `slru`, `priority`, `tlru`, `joint_lru` or `state_cost`. `slru` is segmented LRU, `priority` evicts the lowest-priority request's prefixes first, `tlru` is tail-optimized LRU, `joint_lru` ranks full-attention and sliding-window KV in one recency order, and `state_cost` weighs rebuild cost for hybrid recurrent models ([server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments), [scheduler overview](https://deepwiki.com/sgl-project/sglang/4.2-scheduler-and-batch-formation)).

## Radix cache eviction policies in detail

| Value | Stands for | Evicts first |
| --- | --- | --- |
| `slru` | Segmented LRU | The cache has a probationary and a protected segment; a prefix moves to protected after enough hits, and probationary ones go first. The promotion threshold defaults to 2 hits. |
| `priority` | Request priority | Prefixes inserted by the lowest-priority request go first, then least recent. It only differs from `lru` when priority scheduling is enabled. |
| `tlru` | Tail-optimized LRU | The portion of a conversation's history beyond what its next prefill needs to hit a time-to-first-token budget. It is aimed at multi-turn and agentic workloads and needs two parameters set. |
| `joint_lru` | Joint LRU | Full-attention KV and sliding-window KV are ranked together in a single recency order. It only applies to models that mix the two, and needs `--enable-unified-memory`. |
| `state_cost` | State cost | The equivalent for hybrid recurrent models (linear attention or Mamba): it weighs how recently a state checkpoint was used against how expensive it is to rebuild. |

For the models in these recipes, `joint_lru` is relevant to Beam (sliding-window attention) and `state_cost` to Qwen3.5 (linear attention); on the others both behave like plain `lru`. For a one-off eval run the default `lru` is fine: the other policies matter on long-lived servers under memory pressure.

Source: [SGLang radix eviction policy](https://docs.sglang.io/docs/advanced_features/radix_eviction_policy).

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem_fraction_static` and `chunked_prefill_size` parameters.
