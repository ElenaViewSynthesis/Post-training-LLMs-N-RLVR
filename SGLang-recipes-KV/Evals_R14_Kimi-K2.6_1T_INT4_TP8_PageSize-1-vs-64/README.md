# Evals R14: Kimi-K2.6, 1T, native INT4, TP8, KV cache page size 1 versus 64

| Field | Value |
| --- | --- |
| Model | `moonshotai/Kimi-K2.6` (1T total / 32B active, MLA attention) |
| Precision | Native INT4 |
| Parallelism | Tensor parallelism, TP8 |
| What it varies | `page-size`, with the attention kernel and load shape that go with each value |
| Hardware | 1 node, 8x H200 |
| Route | Standalone `sglang serve --config` |
| Configs | [kimi_k26_short_requests_server.yaml](kimi_k26_short_requests_server.yaml), [kimi_k26_long_context_server.yaml](kimi_k26_long_context_server.yaml) |

This is a serving recipe about one setting. [R11](../Evals_R11_GLM-5_744B_FP8_TP16-AttnDP2-2Node_EAGLE/README.md) explains `page-size` and concludes that its cost is negligible at a 65,536-token context. This recipe covers the two cases outside that conclusion: very many very short requests, where the cost is real, and higher context lengths, where a larger page becomes the better choice. Neither profile has been run, and the load figures in the configs are starting points.

## The two profiles

| | Profile A: many short requests | Profile B: long contexts |
| --- | --- | --- |
| Config | `kimi_k26_short_requests_server.yaml` | `kimi_k26_long_context_server.yaml` |
| `page-size` | 1 | 64 |
| `attention-backend` | `fa3`, a general kernel with no page-size requirement | `flashmla`, the MLA kernel, which needs page size 64 |
| `context-length` | 8,192 | 262,144, the model's native window |
| `max-running-requests` | 256 | 8 |
| Typical workload | Classification, short question answering, log-likelihood scoring | Long documents, long generations, agent transcripts |

Start one profile at a time; both use port 30000.

```bash
# Profile A
sglang serve --config kimi_k26_short_requests_server.yaml

# Profile B
sglang serve --config kimi_k26_long_context_server.yaml
```

Both configs bind to `127.0.0.1`. To reach the server from another machine, set `api-key` in the config before changing `host` to `0.0.0.0`.

## Why short requests make page size matter

A request holds whole pages, so its last page is usually partly empty. The waste per request is at most 63 token slots at page size 64, whatever the request's length. What changes is how large that waste is next to the request itself:

| Request length (tokens) | Slots allocated at page size 64 | Wasted slots | Share of the allocation wasted |
| --- | --- | --- | --- |
| 20 | 64 | 44 | 69% |
| 100 | 128 | 28 | 22% |
| 500 | 512 | 12 | 2.3% |
| 1,000 | 1,024 | 24 | 2.3% |
| 65,536 | 65,536 | 0 | 0% |

- **Per request the waste is small; across many requests it adds up.** With 256 requests running at once and about 32 wasted slots each on average, roughly 8,000 slots sit empty. For 100-token requests that is about a fifth of the cache they occupy.
- **Wasted slots are lost concurrency.** Cache space that holds nothing could have held more requests, so on a short-request workload page size 64 lowers how many requests fit at once.
- **Page size 1 removes the waste.** Profile A therefore uses `page-size: 1` with `fa3`, which does not need fixed-size blocks.

## Why higher context lengths favour a larger page

At long contexts the waste stops mattering and the number of pages starts to:

| Context length (tokens) | Pages at page size 1 | Pages at page size 64 | Worst-case waste at page size 64 |
| --- | --- | --- | --- |
| 65,536 | 65,536 | 1,024 | 63 slots, under 0.1% |
| 262,144 | 262,144 | 4,096 | 63 slots, under 0.03% |
| 1,000,000 | 1,000,000 | 15,625 | 63 slots, under 0.01% |

- **The waste shrinks to nothing.** At most 63 slots against hundreds of thousands of tokens.
- **The page count grows with context.** At page size 1 a single 262,144-token request needs 262,144 page entries; at page size 64 it needs 4,096. Fewer, larger pages mean less to allocate and track per request.
- **The dedicated MLA kernel becomes available.** `flashmla` reads the cache in 64-token blocks, so it requires this page size. Profile B uses it for that reason.
- **Long contexts need fewer concurrent requests.** One 262,144-token request uses as much cache as thousands of short ones, so Profile B sets `max-running-requests: 8`.

## Choosing between them

| If the workload is | Use | Because |
| --- | --- | --- |
| Many requests under a few hundred tokens | Page size 1 with a general kernel | The last-page waste is a large share of each request |
| Mixed, with contexts in the tens of thousands | Either; follow the kernel you want | The waste is a rounding error and the page count is moderate |
| Contexts of 262,144 tokens and above | Page size 64 with the block-based kernel | The waste is nil, the page count is 64 times lower, and the MLA kernel needs it |

Page size never changes model outputs, the context limit, or the total cache memory, which `mem-fraction-static` sets. It only changes the unit in which that memory is handed out.

## What is and is not verified

- **From the SGLang documentation:** `page-size` exists and defaults to 1; `attention-backend` accepts `fa3` and `flashmla`; `max-running-requests` and the other flags exist.
- **From the attention backend table in the [root README](../README.md#options-for-attention_backend):** `flashmla` needs page size 64, and on H200 `null` resolves to `fa3` for this model.
- **Arithmetic:** the waste and page-count tables.
- **Reasoning, not measured:** that fewer pages reduce overhead in practice, that the lost concurrency is noticeable, and which profile is faster. The `max-running-requests` values and the 8,192 context in Profile A are my starting points.

**Note:** In case of out-of-memory (OOM) issues, you might need to reduce the context size of the model as well as reduce the `mem-fraction-static` and `chunked-prefill-size` parameters.
