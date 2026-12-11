# Architecture choices for the Evals recipes

This document describes the system design behind the recipes in this folder: what they are for, the decisions taken and why, and how the two-instance serving layout behaves at run time.

**Status:** design stage. None of the recipes has been executed, so the design is derived from published model recipes and from reading the lighteval, SGLang and vLLM sources. Section 6 lists what must be validated on hardware.

## 1. Context

The recipes evaluate open-weight models between 200 billion and 1 trillion parameters (GLM-5, Kimi-K2.6, Qwen3.5-397B, Beam-1.0-501B) with lighteval. At this size no checkpoint fits on one GPU, so every evaluation is a distributed inference job.

The workload is inference only: forward passes over benchmark prompts, with no gradients or optimizer state. It is also offline and batch-shaped, so throughput matters more than latency.

## 2. Goals and constraints

| Goal or constraint | Consequence for the design |
| --- | --- |
| Run a benchmark against a model that spans 4 to 16 GPUs | Every recipe fixes a parallelism layout along with the model |
| Scores must describe a known checkpoint | Each recipe names one checkpoint and precision; quantized and full-precision runs are separate recipes |
| Model loads take many minutes | Load once and run several tasks; avoid restarts |
| GPU memory is the scarce resource | Size from published weight figures plus headroom, and spend the remainder on KV cache |
| lighteval's in-process SGLang backend forwards a fixed set of arguments | Anything outside that set needs a standalone server |

## 3. Decisions

### 3.1 Two routes: in-process and standalone server

- **Decision:** recipes R01–R06 load the model inside the lighteval process through SGLang's offline engine. R07–R10 run a standalone server and use lighteval's LiteLLM client.
- **Why:** the in-process route is the simplest and supports log-likelihood tasks. It cannot pass multi-node settings, quantization flags, an FP8 KV cache, expert parallelism or prefix caching, so layouts that need those use a server.
- **Trade-off:** the server route cannot run log-likelihood tasks, because the LiteLLM backend does not implement them.

### 3.2 Parallelism chosen per model, not globally

| Layout | Used in | When it fits |
| --- | --- | --- |
| Tensor parallelism (TP) | R01–R03, R05, R06 | The default single-node layout; every layer is split across the GPUs |
| TP with data-parallel replicas (DP) | R04 | The checkpoint fits on half the node, so two replicas double throughput |
| Multi-node TP | R07 | A full-precision checkpoint too large for one node |
| TP with expert parallelism (TEP) | R08, R10 | Mixture-of-experts models; whole experts are placed on different GPUs |
| Data-parallel attention with expert parallelism (DEP) | R09 | Prefill-heavy traffic at high concurrency |

- **Why expert parallelism for Beam:** only 8 of its 256 experts are active per token, so placing whole experts on GPUs avoids involving every GPU in every expert computation.
- **Constraint that follows:** with TEP the tensor-parallel size must equal the GPU count, otherwise the dense layers are replicated and run out of memory. An instance therefore takes a whole 8-GPU node.

### 3.3 Precision before parallelism

- **Decision:** choose the checkpoint precision first, then the layout.
- **Why:** precision sets the memory floor. For Beam, 294 GB of NVFP4 weights need about 353 GB of GPU memory, 503 GB of FP8 need 604 GB, and 1,003 GB of BF16 need 1,204 GB. The 20% above the weights covers activations, CUDA graphs and a working KV cache.
- **Trade-off:** a quantized checkpoint is cheaper to serve, but its scores describe the quantized model.

### 3.4 Generation length is set by the task

- **Decision:** long-generation runs use a custom task definition instead of a config setting.
- **Why:** lighteval takes `max_new_tokens` from the task's `generation_size` and overwrites the configured value. Built-in tasks pin short caps, for example 256 tokens for `gsm8k`. The `gsm8k_1k` custom task in R01 is the pattern.

### 3.5 Shared KV cache and cache-aware routing for two instances

- **Decision:** R10 runs two instances that share a Mooncake KV pool, with a `vllm-router` using the `cache_aware` policy in front.
- **Why:** benchmark prompts often share a few-shot prefix. A shared pool lets either instance reuse a prefix the other computed, and the router sends a prompt to the instance that already holds its prefix.
- **Trade-off:** it adds a coordinator process and needs RDMA between the nodes and pinned host memory, about 800 GB per node at the default segment size.

### 3.6 Orchestration: Kubernetes, with Modal as the alternative

- **Decision:** the service layout is specified as a Kubernetes StatefulSet. A Modal app is provided as a simpler alternative.
- **Why Kubernetes:** it expresses the requirements directly: one whole node per instance, slow-start tolerance, and one-at-a-time replacement.
- **Why offer Modal:** it removes cluster management. One Python file requests the GPUs, and restarts and redeploys are handled by the platform.
- **Trade-off:** the Modal version has no shared KV pool and no cache-aware router, since those need RDMA and privileged containers. Requests are balanced by the platform and each instance keeps its own cache.

## 4. Run-time behaviour of the two-instance layout (R10)

Two copies of the model run, one per 8-GPU node. Kubernetes places each on its own node, because the model is split across all eight GPUs. Each copy loads about 294 GB of weights, which takes many minutes, so a startup probe allows up to an hour before the instance is treated as failed. Once an instance passes its health check it is marked ready and the router sends it traffic.

Mooncake sits underneath. Each node sets aside host memory as part of a shared cache pool, and a coordinator process, the master, tracks which node holds which cached prompt prefix. The master holds no cache itself. For each request, the router checks whether the prefix is already cached and routes to the instance holding it, so that prefix is not recomputed.

| Phase | Kubernetes | Mooncake |
| --- | --- | --- |
| Start | Schedules one pod per B200 node, all eight GPUs each | The master starts first and listens on port 50051 |
| Load | Startup probe waits while weights load and kernels tune | Each instance registers its host-memory segment with the master |
| Ready | Health check passes; the pod joins the service | The pool is live across both nodes over RDMA |
| Serve | The router spreads requests across ready pods | Prefix KV blocks are stored in the pool and reused on a match |
| Memory pressure | No action | At 95% pool usage the master evicts 10% per pass |
| Instance failure | The pod is restarted; the other instance keeps serving | The failed instance's cached blocks are lost |
| Update | Pods are replaced one at a time, the second one first as a canary | Old and new versions must not share one pool |

## 5. Failure modes and how the design handles them

| Failure mode | Design response |
| --- | --- |
| A slow load is mistaken for a crash | The startup probe is separate from the liveness check and allows 60 minutes |
| An unhealthy instance is restarted too eagerly | Readiness only removes it from rotation; liveness restarts it after a sustained failure |
| Capacity halves during an update | Updates are scheduled for low load; one instance must be able to carry the traffic alone |
| One GPU fails | The whole instance is lost, since the model spans all eight; the instance moves to a spare node |
| The Mooncake master fails | Single point of failure; behaviour of the servers while it is down is not yet known |
| Mixed model versions share a cache | Updates that change the checkpoint or KV dtype use a fresh pool |
| The image changes under the same tag | The image is pinned by digest |

## 6. Open questions to validate on hardware

- Actual load time per instance, and whether persisting the kernel cache shortens later starts.
- Cache hit rate and throughput gain from the shared pool on real benchmark prompts.
- Server behaviour while the Mooncake master is unavailable.
- Whether expert parallelism outperforms plain tensor parallelism for batch evaluation; the source recipe recommends plain TP for low-latency serving.
- What the SGLang engine generates when a task sets no generation cap.
- The memory figures in the Kubernetes manifest, which are calculated, not measured.

## 7. Where the details live

- Two-instance recipe, Kubernetes manifest and Modal app: [Evals_R10_Beam-1.0_501B_NVFP4_TEP8-2Inst_Mooncake-KV_CacheAware-Router](Evals_R10_Beam-1.0_501B_NVFP4_TEP8-2Inst_Mooncake-KV_CacheAware-Router/README.md)
- Beam model characteristics, memory headroom and Mooncake setup: [Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV](Evals_R08_Beam-1.0_501B_NVFP4_TEP8_Mooncake-KV/README.md)
- All recipes and the backend limits found in the source: [SGLang-Lighteval_Evals_Recipes_200B-1T.md](SGLang-Lighteval_Evals_Recipes_200B-1T.md)
