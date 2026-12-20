# Ray, vLLM and KV cache reuse in verl

[Back to the README](./README.md) · [Slurm launcher](./start-verl-ray-20.sh)

Guide to the code at `3b8fd20f` on `kvpool-fixes` · 20 December 2026

**Can two requests reuse KV after a reset?** Yes, once the new policy has populated the cache. A real weight update ends the useful lifetime of the old policy's KV. A pause with unchanged weights is different. A hard reset then discards useful shared entries, while salt can preserve them. Neither mode makes KV computed by an old policy safe for a new one.

This guide covers production code and CPU test fixtures. Numbers like `76:`, `111:`, `360:`, `361:` and `562:` are source line references. The backend identifier is `vllm` (two lowercase Ls). The actual helper is `_metrics_pd_replica`. The examples below use the identifiers from the checkout.

## 1. What is being cached?

An attention layer computes keys and values (KV) for each input token. Keeping those tensors lets the model generate another token without recomputing the full prefix. **Prefill** processes the prompt. **Decode** generates subsequent tokens. **Prefix caching** lets another request reuse eligible blocks for a matching initial token sequence. A shared system prompt can produce a hit even when the final questions differ. Matching text alone does not guarantee matching tokens or cache keys.

| Term | What it means here |
|---|---|
| Local KV cache | Blocks available to a particular inference engine. A local hit avoids an external fetch. |
| SGLang HiCache | SGLang's hierarchical cache. GPU memory is L1, host RAM is L2, and optional backing storage is L3. “HiCache storage” in the excerpt means that last tier. A local flush can leave L3 intact. [SGLang HiCache design](https://docs.sglang.io/docs/advanced_features/hicache_design) |
| Mooncake Store | A shared key-value store for blocks. The master coordinates metadata and placement. Storage clients provide memory and transfer data. The master address tells clients how to join the store. |
| `kv_cache_pool` | verl's managed configuration for connecting vLLM replicas to a common store. It can start a master, distribute configuration and assemble connectors. It is separate from Ray's GPU resource pool. |
| `MooncakeStoreConnector` | vLLM's GPU adapter for publishing and retrieving reusable prefix KV. SGLang can also use Mooncake as a HiCache backing store through its own integration. |
| PD transfer | Prefill/decode disaggregation sends a request's KV from a prefill engine to a decode engine. This handoff and reuse across different requests are separate operations. PD can work without shared prefix storage. |

### RL correctness and the cost of hard reset

During reinforcement learning, the trainer changes the policy weights. Even with identical token IDs, the new weights can change hidden states and the key/value projections. Combining old KV with new weights can change the rollout distribution and undermine the assumption that samples came from the intended policy. A weight boundary here means a **new weight version installed on rollout engines**. Several optimizer steps may happen between installations. With managed `reset`, verl invalidates local and shared KV at that boundary. It does not clear the cache after each generated token or each request.

**Does clearing the cache hurt reuse?** The first request for a prefix after an update has to prefill it again. The cost matters most when updates are frequent, few prompts overlap, or a pause clears the store without a weight change. Within one version, later samples, prompts or replicas can still reuse matching blocks. Whether that saves elapsed time depends on how much prefill remains after local hits and how expensive the remote lookup and transfer are.

| Event for the same prefix | Managed `reset` | Supported non-PD `salt` |
|---|---|---|
| Version 7, replica A computes a fresh prefix | Populate local and shared blocks | Populate blocks under `run:7` |
| Version 7, replica B asks after the write completes | Shared hit possible | Shared hit possible under `run:7` |
| Coordinated pause with unchanged weights, then resume | Local and shared caches cleared. Next request is cold. | Local caches cleared. External `run:7` blocks remain eligible. |
| Version 8 installed | Previous blocks cleared. Refill for version 8. | Requests use `run:8`. Old entries may occupy space until eviction but cannot match the new key. |
| Another request at version 8 | Reuse version 8 blocks when available | Reuse `run:8` blocks when available |

### What the code actually clears

1. [Checkpoint coordination](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/checkpoint_engine/base.py) calls through the rollout pool or passes its replicas to [`abort_rollout_replicas`](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/rollout/replica.py). A standalone driver must include **every client** of the managed reset store.
2. Each server closes admission, waits for pending submissions, pauses work and clears local caches while preserving the managed connector. In PD, prefill aborts settle first so decode can finish outstanding handoffs. The code attempts every decode abort even after a prefill error, then propagates the error.
3. Once all pauses succeed, the coordinator asks the first server of the first replica to run `reset_managed_store.remote()` once for `reset`. It checks the pause state and policy before calling `engine.reset_prefix_cache(reset_connector=True)`. A failed pause blocks the global reset. A failed reset must stop the update.
4. The weight-sync path installs weights and updates the version before generation resumes. A request parked behind the gate receives its salt after admission, so it uses the version that actually serves it.

The earlier `_SHARED_RESET_WARNING` about N replicas clearing the master N times describes earlier code. The current warning concerns exclusive ownership because `remove_all(force=True)` affects the entire master. A single replica's local pause cannot establish that all clients are idle. The manager rejects independently paused managed pools with the same or ambiguous master addresses unless both use salt. External clients outside that manager still require operator coordination.

## 2. Configuration reference

[Rollout validation](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/config/rollout.py) · [Pool fields](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/config/kv_cache_pool.py) · [Setup guide](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/docs/perf/rollout_kv_offload.md)

### Managed standalone GPU example

```yaml
actor_rollout_ref:
  rollout:
    name: vllm
    enable_prefix_caching: true
    enable_sleep_mode: false
    external_kv_cache_invalidation: salt
    kv_cache_pool:
      enabled: true
      mooncake_master:
        auto_start: true
      mooncake_store:
        protocol: tcp
        device_name: ""
```

This is a rollout fragment for non-PD standalone inference. It assumes a compatible GPU connector. It omits model, trainer and cluster settings. The default invalidation policy is `reset`.

| Field or method | Meaning and effect |
|---|---|
| `actor_rollout_ref.rollout` | The rollout section of the actor/rollout/reference configuration. The remaining paths in this section are relative to it. |
| `name="vllm"`, `enable_prefix_caching=True` | Select the inference backend and allow reuse of matching prompt blocks. Both are required by the managed pool. |
| `kv_cache_pool.enabled` | Enable managed connector construction. Leave it false when supplying a manual transfer config. |
| `mooncake_master.auto_start`, `address` | Inside the pool, start a job-level master or connect to a supplied address. With auto-start disabled, supply an address or an explicit Store config file. |
| `kv_cache_pool.mooncake_store.protocol` | Transport for Store access. GPU defaults to RDMA. TCP works in the standalone example with sleep off. |
| `kv_cache_pool.mooncake_store.device_name` | RDMA network interface such as `mlx5_0`, discoverable with `ibv_devices`. This is a NIC name, separate from the CUDA device index. The GPU sleep check requires RDMA and a named NIC. |
| `enable_sleep_mode` | Whether vLLM can enter sleep. Set false for the tested standalone TCP setup. Naming a NIC cannot enable TCP sleep. |
| `free_cache_engine` | Controls whether verl releases engine memory during relevant lifecycle transitions. Hybrid rollout can give memory back to training. Sleep capability and the decision to release memory are separate controls. |
| `separate_async` | A training arrangement where hybrid workers can switch back to training while standalone rollout continues. A store-wide clear from the sleeping group could disrupt the active group. |
| `external_kv_cache_invalidation` | `reset` clears the external store at the coordinated boundary. `salt` changes the lookup namespace for each version and leaves old entries for eviction. This branch rejects salt for PD and for the unverified `AscendStoreConnector`. |
| `prefix_cache_namespace`, `global_steps`, `cache_salt` | The run namespace and installed weight version form a string such as `run:7`. The server passes it as the request's `cache_salt`. Replicas sharing a policy need the same namespace and step. Advance the version whenever the weights change. |
| `reset_cache()` | Connector hook for invalidating external entries. A connector without an effective hook may leave stale blocks even after local reset succeeds. |
| `reset_connector=False` | Tell vLLM to preserve the external connector cache during local reset or supported sleep. Managed sleep fails if the installed sleep API cannot preserve it. The legacy warning about falling back to a destructive sleep applies to unmanaged salt. |
| `kv_connector.save_decode_cache`, `extra_config` | PD can request saving decode KV and pass connector-specific settings. Non-PD validation rejects enabling decode saving through either setting. |

**Version context.** The branch guide gives vLLM 0.22 as the minimum for the documented Mooncake reset behavior. That alone does not guarantee support for preserving a connector during sleep. The guide discusses missing reset hooks in `LMCacheMPConnector` and `HF3FSKVConnector` for vLLM 0.29 and 0.31. Those observations are version-specific. SGLang's local reset can leave HiCache storage populated. The guide describes TRT-LLM salt as request tagging only. Check the connector's support before relying on either policy.

### Manual connector example

```yaml
actor_rollout_ref:
  rollout:
    name: vllm
    kv_cache_pool:
      enabled: false
    engine_kwargs:
      vllm:
        kv_transfer_config:
          kv_connector: MooncakeStoreConnector
          kv_role: kv_both
          kv_connector_extra_config:
            mooncake_config_path: /path/to/mooncake_config.json
```

- `engine_kwargs.vllm` forwards backend options. `kv_transfer_config` describes how the engine exchanges KV. `kv_connector` names the implementation. `kv_role=kv_both` lets this engine publish and consume KV.
- `kv_connector_extra_config.mooncake_config_path` selects an existing JSON file for the manual connector. Every relevant server must be able to read the file at that path. A manual path does not distribute the file.
- In Hydra, the leading `+` adds a missing key. The complete path from the excerpt is `+actor_rollout_ref.rollout.engine_kwargs.vllm.kv_transfer_config.kv_connector_extra_config.mooncake_config_path=/path/to/mooncake_config.json`. Set the connector and role too. The path contains no spaces.
- In managed mode, `kv_cache_pool.mooncake_store.config_path` is the explicit-file alternative. Otherwise the launchers set `MOONCAKE_CONFIG_PATH` using the Ray job ID and a SHA-256 digest of the effective store JSON, including the master address. Atomic writes prevent partial reads. The digest prevents two different settings from overwriting one another.

## 3. How a verl Ray job uses GPUs and actors

A **Ray job** is the application driven by a Python driver connected to a Ray cluster. An **actor** is a stateful process with remotely callable methods. A **rollout replica** groups workers and server handles that together run inference. The RL term *actor* also means the policy being optimized. A Ray actor can host a policy worker, a server, a manager or a master process owner.

```text
Ray job / Python entry point
  |-- Task runner actor --> trainer --> checkpoint and weight synchronization
  |-- Rollout setup --> named master actor --> mooncake_master subprocess
  +-- LLMServerManager actor --> load balancer and rollout pools
        +-- PD replica (Python coordinator)
              |-- Ray GPU workers grouped by placement bundles
              |-- prefill server actor --> prefill engine
              +-- decode server actors --> decode engines

Request: router --> prefill --> selected decode --> generated tokens
KV data: prefill -- P2P connector --> decode
         eligible engines <-- Store connector --> shared prefix blocks
```

### From cluster submission to a request

1. **Start the driver.** A cluster operator can submit the entry point with `ray job submit` or run it from a connected environment. [main_ppo.py](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/trainer/main_ppo.py) initializes Ray if needed, merges runtime environment settings, creates a task runner with `.remote()`, and waits with `ray.get(runner.run.remote(config))`. The Job Submission service is optional. In the Modal GPU tests the test process runs `ray.init()` inside an already allocated container.
2. **Reserve devices.** [RayResourcePool and RayWorkerGroup](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/single_controller/ray/base.py) turn per-node device counts into placement groups. Each GPU bundle requests one logical GPU plus CPU capacity. [Standalone preparation](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/rollout/replica.py) can create a pool with `max_colocate_count=2`, request `PACK` placement and await readiness. The worker group can request `1 / max_colocate_count` of a GPU per actor. This is scheduling accounting. It does not partition VRAM or guarantee equal compute time.
3. **Choose ownership.** Hybrid rollout reuses training workers and their resources. Standalone rollout prepares its own worker group or uses a supplied pool. A replica's worker handles identify the reserved accelerator slots. Its HTTP server actor uses those assignments instead of reserving a second full set of GPUs.
4. **Start the shared master.** [LLMServerManager.create](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/rollout/llm_server.py) invokes [setup_kv_cache_pool](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/rollout/vllm/kv_cache_pool.py) before starting the manager actor. With auto-start enabled, the name is `verl_mooncake_master_<job_id>`. In the current Ray namespace, `get_if_exists=True` lets concurrent callers acquire one actor without a lookup/create race. Hard node affinity pins it to the setup caller's node. `num_cpus=0` matches manager scheduling and reserves zero logical CPU slots. It does not prevent CPU usage or fix a hang.
5. **Start one child process.** Ray serializes the synchronous master's `start()` calls. A live child returns its cached address. A fresh start launches the executable, verifies liveness and probes its TCP listener. `ray.get(actor.start.remote(...))` obtains the address for the rollout config. The first successful start determines the live master's settings. A failed startup propagates an error.
6. **Retain ownership.** The driver's exit hook retains the actor handle. Its key includes the Ray node ID and actor name because local cluster restarts can reuse job IDs. The best-effort shutdown helper checks `ray.is_initialized()`, requests `actor.stop.remote()` and waits up to ten seconds. The excerpt's `except Exception: pass` is cleanup behavior. Startup and weight-sync failures must still reach the caller.
7. **Place server actors.** In [vllm_pd_replica.py](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/rollout/vllm/vllm_pd_replica.py), `worker.__ray_call__.remote(...)` gets each worker's node ID, accelerator ID and IP. The replica verifies one node, assigns worker slices to roles and pins each server with `NodeAffinitySchedulingStrategy(node_id=..., soft=False)`. The server receives device IDs and a role-specific configuration. `ray_actor_max_concurrency` limits concurrent actor calls, independently of tensor parallelism.
8. **Route and synchronize.** The manager exposes prefill endpoints to the request router and both roles to metrics. Remote methods return Ray object references. Async code awaits references with `asyncio.gather` when operations can run together. Ray coordinates calls and handles. The connectors carry the bulk KV data.

**Two concrete resource counts.** The shared-cache test used two independent TP1 replicas on two GPUs. A 1P1D TP2 test uses two GPUs for prefill and two for decode. The revalidation used separate two-GPU and four-GPU Modal jobs running concurrently. That is six allocated GPUs across the jobs, not one six-GPU replica.

## 4. Reading the PD test helper

[CPU contract fixture](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/tests/workers/rollout/test_pd_contracts_on_cpu.py)

```python
def _metrics_pd_replica(rank, device, backend, n_prefill=1, n_decode=2, prefill_tp=4, decode_tp=2):
    reserve = Mock(return_value=(
        [39000 + 10 * i for i in range(n_prefill)],
        [41000 + 10 * i for i in range(n_decode)],
    ))
```

| Parameter | Meaning |
|---|---|
| `rank` | Replica index used in actor names and synthetic HTTP ports. It is independent of a worker's physical GPU ID. |
| `device` | Mock platform, such as `"cuda"` or `"npu"`. It selects device-specific connector behavior. |
| `backend` | PD handoff backend, typically `"nixl"` or `"mooncake"`. The managed PD pool requires Mooncake. |
| `n_prefill=1` | Number of independent prefill engines in this replica. Production field: `disaggregation.prefill_replicas`. |
| `n_decode=2` | Number of decode engines available to each prefill. Production field: `disaggregation.decode_replicas`. |
| `prefill_tp=4` | Tensor-parallel width of each prefill engine. Production field: `tensor_model_parallel_size`. |
| `decode_tp=2` | Width of each decode engine. Production field: `disaggregation.decode_tensor_model_parallel_size`. If unset in production it inherits prefill TP. |
| `Mock(return_value=...)`, `reserve`, `release` | Fake the worker's port reservation and release calls so tests can inspect arguments without binding sockets. |
| `i`, `range(...)`, `39000`, `41000`, `10` | Zero-based engine index, iteration count, two synthetic base ports and a test spacing of ten. The default lists are `[39000]` and `[41000, 41010]`. These are not required network ports. |

**Worked example.** For this single-node PD path, data and pipeline parallel sizes must both be one. Worker count is `n_prefill × prefill_tp + n_decode × decode_tp`. The fixture defaults give `1 × 4 + 2 × 2 = 8` worker slots. The CPU fixture mocks all eight. The two production limits are the configured GPUs per node and actual placement on one node.

| Engine | Worker slice | Example visible GPU IDs | Mock side-channel base |
|---|---|---|---:|
| Prefill 0 | `workers[0:4]` | 0,1,2,3 | 39000 |
| Decode 0 | `workers[4:6]` | 4,5 | 41000 |
| Decode 1 | `workers[6:8]` | 6,7 | 41010 |

Ray can assign different device IDs. Production worker zero reserves ports with a unique reservation ID. GPU requests a range of TP width per engine. Ascend V2 requests another port per engine for its scheduler. HTTP serving, connector handshake and master RPC have different purposes.

## 5. Prefill launch, argument by argument

### Worker slicing and connector creation

`start = i * self._prefill_tp` and `end = start + self._prefill_tp` select one contiguous slice. Python excludes `end`. Decode starts after all prefill slots at `self._n_prefill * self._prefill_tp + i * self._decode_tp`.

| Expression or argument | What it controls |
|---|---|
| `self._n_prefill`, `self._n_decode` | Number of engines per role in this replica. |
| `self._prefill_tp`, `self._decode_tp` | Number of worker slots assigned to each engine of that role. |
| `prefill_engine_id = uuid.uuid4().hex` | Fresh engine identifier for the handoff. The Store child also uses it as its lookup RPC identifier. It is distinct from a Ray actor name and a numeric TCP port. |
| `prefill_side_channel_ports[i]` | Select this prefill's reserved base port. |
| `prefill_kv_cfg` | Dictionary returned by `_build_kv_transfer_config` for this engine's vLLM transfer configuration. |
| `role="prefill"` | Select the producer side of the handoff. Decode is the consumer. A GPU prefill Store child can both read and write. |
| `engine_id=prefill_engine_id` | Pass the same identifier to the connector and later peer registration. |
| `transfer_backend` | Select NIXL or Mooncake P2P transport. The Modal-only NIXL rerun disabled UCX peer failure reporting with `ucx_error_handling_mode="none"`. |
| `mooncake_protocol=self.config.disaggregation.mooncake_protocol` | Optional protocol for the GPU Mooncake P2P connector. The separate Store path uses `kv_cache_pool.mooncake_store.protocol`. |
| `use_ascend_mooncake` | Select Ascend's MooncakeConnectorV2 path. It requires Mooncake, a KV port and both TP widths. |
| `kv_port=prefill_side_channel_port` | Base port passed into the connector builder. Ascend V2 uses it explicitly. GPU setup also passes side-channel information through the actor environment. |
| `prefill_tp`, `decode_tp` | Describe both ends of the transfer. For unequal widths the GPU Store child uses their least common multiple as `store_tp_size`. The Ascend path supplies the peer TP width. |
| `kv_cache_pool=pool` | Pass pool settings. Disabled yields just the P2P connector. Enabled builds `MultiConnector` with P2P first and Store second. |
| `kv_buffer_device` | The wrapper derives the device type from `get_device_name()` for transfer buffers. This is separate from the RDMA NIC and individual accelerator IDs. |

### Actor naming and `_spawn_pd_server`

For one prefill, `vllm_server_{self.replica_rank}_0{self.name_suffix}` preserves the existing name expected by callers and weight adapters. Multiple prefills use `vllm_server_prefill_{self.replica_rank}_{i}_0{self.name_suffix}`. For rank 3 and an empty suffix, the second prefill is `vllm_server_prefill_3_1_0`. The trailing zero in the prefill name corresponds to node rank zero within this single-node replica.

| Argument | What the server receives |
|---|---|
| `role` | Prefill or decode, selecting role-specific engine overrides, GPU memory utilization and dispatch behavior. |
| `workers=self.workers[start:end]` | Handles for this engine's exact worker subset. |
| `node_id=worker_infos[start][0]` | Ray node of the first worker in the slice, used for hard placement affinity. |
| `cuda_visible_devices=self._collect_cuda_devices(worker_infos[start:end])` | Comma-separated accelerator IDs from tuple element 1. The launcher prevents Ray from replacing the intended visibility mapping. |
| `tp=self._prefill_tp` | Per-engine tensor parallelism. The launcher copies the rollout config and applies this width. |
| `kv_transfer_config=prefill_kv_cfg` | The assembled dictionary passed to the server as `disaggregation_kv_transfer_config`. |
| `side_channel_host=prefill_host_ip` | Worker node IP used for side-channel setup. The server environment includes `VLLM_NIXL_SIDE_CHANNEL_HOST`. |
| `side_channel_port=prefill_side_channel_port` | This engine's side-channel base, exposed as `VLLM_NIXL_SIDE_CHANNEL_PORT`. |
| `mooncake_bootstrap_port` | On the GPU Mooncake path each prefill gets its own bootstrap port. Decode initializes with the first prefill port. Ascend V2 passes `None` and omits the bootstrap variable. |
| `actor_name` | The Ray actor's discoverable name, passed as `name` to `.options()`. |
| `zmq_base_trainer_rank=start` | Starting worker-rank offset exported as `VERL_ZMQ_BASE_TRAINER_RANK` so local engine ranks map to the intended trainer workers. |
| `runtime_env`, `max_concurrency`, `.remote()` | Install actor environment variables, set the actor RPC concurrency limit, then create the actor and return a handle. |

**Why three appends?** `self._prefill_servers.append(server)` tracks prefill actors for routing and role-specific operations. `self.servers.append(server)` records ownership immediately so cleanup can destroy an actor even if later startup fails. `prefill_peers.append((server, prefill_side_channel_port, prefill_engine_id))` saves the tuple needed to call `set_pd_peer.remote(...)` after the decode actors exist. The same actor handle appears in several collections without creating several actors.

## 6. CPU server and replica fixtures

[Submission-gate tests](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/tests/workers/rollout/rollout_vllm/test_submitter_gate_on_cpu.py) · [Pool construction tests](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/tests/workers/rollout/test_kv_cache_pool_on_cpu.py)

| Snippet | Purpose |
|---|---|
| `_make_server(node_rank: int = 0, cls=vllm_async_server.vLLMHttpServer)` | Construct a test server. Node zero owns the engine. Nonzero ranks model headless actors. `cls` allows a test-specific subclass. |
| `object.__new__(cls)` | Allocate an instance without running the full constructor. The fixture supplies only the state needed for the method under test. |
| `RolloutConfig(name="vllm")` | Select the vLLM rollout defaults. The later assignments in the pasted search output come from different helpers. |
| `server.global_steps = 7` | Use a deterministic simulated policy version. The salted fixture's namespace `"run"` yields `run:7`. |
| `_FakeEngine()`, `server.engine.server = server` | Replace real generation with a test double and give it a back-reference to the server. |
| `_submission_paused=False`, `_admitting=0` | Begin with an open admission gate and zero submissions crossing it. The pause logic waits for admissions to settle. |
| `_resume_event = asyncio.Event()`, `.set()`, `_rejecting=False` | Start unblocked. When paused, requests normally wait for the event. Rejecting mode instead fails late requests so a router can send them elsewhere. |
| `_disaggregation_role="null"` | Exercise ordinary, non-PD request handling. |
| `max_model_len=64` | Overall engine context limit in tokens for this fixture. |
| `prompt_length=32`, `response_length=16` | Configured prompt and response budgets. Together they fit within 64 tokens. A short prompt or early stop need not consume the full budget. |
| `SimpleNamespace(processor=None, lora_rank=0, lora={})` | Minimal model attributes for the text-only fixture. No multimodal processor, no active low-rank adaptation and no adapter options. |
| `_salted(server)` | Replace the fixture's config with a versioned one to verify that a parked request uses the version active after resume. |
| `assert data["device_name"] == ""` | In the TCP-without-sleep test the generated JSON has no RDMA NIC. A separate Ascend JSON test also expects an empty field. This is not a GPU RDMA sleep setting. |
| `_make_spawn_replica(*, kv_cache_pool=None)` | The star makes the override keyword-only. `kv_cache_pool or {"enabled": True}` falls back to a minimal enabled pool for `None` or an empty mapping. |
| `pytest.importorskip("vllm")` | Skip when the optional dependency is absent. A skip gives no evidence that the engine path passed. |
| `omega_conf_to_dataclass(RolloutConfig(...))` | Obtain typed configuration with attributes for nested pool and disaggregation fields. |
| `tensor_model_parallel_size=4` | Set the prefill TP width for the test. |
| `disaggregation={"enabled": True, "transfer_backend": "mooncake", "decode_replicas": 1}` | Enable the PD path, choose Mooncake for the handoff and create one logical decode role in this fixture. |
| `vLLMPDReplica.__new__(vLLMPDReplica)` | Bypass normal placement and initialization. The helper manually assigns a test state. |
| `replica_rank=0`, `model_config=None`, `rollout_mode=RolloutMode.HYBRID` | Use the first logical replica, omit actual model loading and exercise hybrid server launch options. |
| `gpus_per_node=8`, `gpus_per_replica_node=8`, `_prefill_tp=4`, `_decode_tp=2` | Stubbed attributes for testing spawn arguments. This helper does not reserve eight GPUs or check a real deployment topology. |
| `MagicMock()`, `.options.return_value`, `.remote.return_value` | Capture actor options and constructor arguments and return a placeholder handle without launching Ray actors. |

## 7. How to interpret the results

The [architecture note and nine GPU results](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/docs/perf/architecture-design.md#gpu-validation) cover successful execution, including two NIXL cases with the Modal-only UCX override. The [two-replica GPU test](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/tests/workers/rollout/rollout_vllm/test_vllm_kv_cache_pool.py) simulates version changes and checks both a cross-replica hit and a cold start after the change. It also tests the same-version pause where reset and salt differ. These checks do not involve a full trainer weight upload.

In the separate [earlier ABBA measurement](https://github.com/verl-project/verl/pull/9356), local caches already served 98.44% of prompt tokens. Mooncake supplied another 2,048 of 540,928 tokens per step, about 0.38% of all prompt tokens. Mean step time rose from 1.334 s to 1.507 s. This particular workload used salt, so the slowdown cannot be attributed to repeatedly clearing the shared store with hard reset. Greedy output differed on 41 of 2,560 paired requests. The experiment does not establish equivalence or predict performance on RDMA.

**Decision rule.** For supported non-PD connectors that share a master across independently paused pools, use salt on both and ensure the run namespace and weight version are correct. For managed PD in this revision, use coordinated reset with an exclusive master. Never keep an unchanged salt across a real weight change just to raise the cache hit rate.

## 8. How `max_colocate_count` relates to WorkerGroups

**`max_colocate_count` is a per-bundle sharing setting in verl.** Call it `C`. In the standard GPU path it determines how many separately created, equally sized WorkerGroups can place one worker process each on the same GPU bundle. Increasing `C` does not create workers, add GPUs, increase model parallelism or divide GPU memory into protected slices.

### Resource pool, placement group and WorkerGroup

| Object | Responsibility | Example for 20 nodes with 8 GPUs each |
|---|---|---|
| Resource pool | Describes the slots available to a set of roles. The manager maps roles to named pools. | `[8] * 20` describes 160 slots. |
| Ray placement group | Reserves resource bundles together. The default pool strategy is `STRICT_PACK` per group. | The pool requests 20 placement groups, each with 8 bundles. Each group must fit on one node with the default strategy. |
| Bundle | One placement slot with logical CPU and GPU requirements. | One logical GPU and `C` logical CPUs per GPU bundle. |
| `RayWorkerGroup` | Creates and manages a collection of worker actors with ranks, distributed environment variables and RPC methods. | One full group creates 160 workers, one per bundle, with ranks 0–159. |
| Logical role | A training responsibility such as policy, reference policy or critic. | Several role interfaces can share the same underlying worker actors. |

The [Ray pool and WorkerGroup implementation](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/single_controller/ray/base.py) connects the two settings through these equivalent calculations for the ordinary GPU worker path.

```python
# Simplified from request_placement_groups() and RayWorkerGroup._create_worker()
C = resource_pool.max_colocate_count
bundle = {"CPU": C, "GPU": 1}
num_gpus_per_worker = 1 / C
```

| C | Logical GPU requested per worker | CPUs reserved per 8-GPU node | Worker actors if C full groups are actually created across 20 nodes |
|---:|---:|---:|---:|
| 1 | 1 | 8 | 160 |
| 2 | 1/2 | 16 | 320 |
| 3 | 1/3 | 24 | 480 |
| 4 | 1/4 | 32 | 640 |

For example, at `C=2` one full WorkerGroup places 160 workers and requests half a GPU per worker inside the reserved bundles. A second independent WorkerGroup targeting those **same bundles** can use the remaining halves. The pool still reserves 160 GPU slots. Each group has its own rank space and world size of 160. There is no automatic 320-rank distributed training group. Actors elsewhere in the job, such as the manager and master, are outside this count.

### Why the number of roles can exceed the number of processes

In the [v1 trainer](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/trainer/ppo/v1/trainer_base.py), verl first groups role classes by resource pool. It calls `create_colocated_worker_cls(class_dict=...)`, constructs a `RayWorkerGroup` for that combined class and then calls `spawn(prefix_set=...)` to expose role-specific interfaces. Two interfaces such as actor and critic can therefore share one process per rank. Count distinct sets of underlying Ray worker actors when sizing `C`. Counting keys in the returned role dictionary can overestimate it.

### Which value does this branch use?

| Construction path | Value | When it applies |
|---|---:|---|
| `ResourcePoolManager` | 3 | Default used by the v1 trainer when it constructs the manager without an override. |
| Direct `RayResourcePool(...)` | 10 | Constructor default only when no caller supplies a different value. This is not a hard upper limit. |
| [Standalone rollout](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/verl/workers/rollout/replica.py) | 2 | Explicit setting when the replica creates its own pool. A supplied pool carries its own settings. |
| Platform without colocated WorkerGroup support | 1 | The implementation caps the count to avoid incompatible device sharing. |

**How to choose it.** Start with the number of independent worker process groups that must occupy the same bundle. Check actual GPU memory requirements, CPU capacity and concurrency. A fractional GPU request provides no VRAM quota. Two processes on an 80 GB GPU can still run out of memory. At `C=10`, eight bundles alone need 80 logical CPUs per node, so the 64-CPU template below cannot place such a full group. At `C=3` they need 24 per node, plus capacity for other work. Raising the count also increases reserved CPUs even when fewer groups are created. This is a Python resource-pool setting in these call sites, not a Ray cluster startup flag.

## 9. Start Ray on 20 nodes and run verl on the head

[Download the standalone shell template](start-verl-ray-20.sh) · [Repository Slurm example](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/examples/tutorial/slurm/ray_on_slurm.slurm)

This template assumes a private Linux Slurm allocation with **one GPU-capable head and 19 worker nodes**. Every node has eight assigned NVIDIA GPUs and 64 allocated CPU cores or logical CPUs as configured by the site. The head participates in training, so the total is 160 GPUs. A CPU-only head would require a different resource request and trainer topology. The example assumes a single global trainer pool with no additional dedicated reward, teacher or standalone rollout nodes.

**Before submitting**

1. Set your site's partition, account and time limit in the script or on the `sbatch` command. Ensure all nodes can run the same Ray and verl versions from the shared environment and see the checkout, model, data and output paths.
2. Set `RAY_IFACE` to the routable private IP interface on every host. The script uses its first global IPv4 address. This interface can differ from Mooncake's RDMA NIC name. Use a trusted, isolated cluster network with Ray and distributed training traffic allowed between nodes.
3. Start from a tested PPO recipe. Supply its Hydra config and overrides as script arguments. The example below assumes a complete config called `my_ppo.yaml` in the specified directory. Replace the placeholders. Do not pass a second Python command or duplicate the trainer topology overrides.

```bash
export VERL_ROOT=/shared/verl
export VENV=/shared/venvs/verl
export RAY_IFACE=eth0
sbatch --partition=YOUR_GPU_PARTITION --account=YOUR_ACCOUNT \
    start-verl-ray-20.sh --config-path=/shared/recipes --config-name=my_ppo
```

**Execution order.** Slurm allocates the hosts. The batch shell starts the head, waits for Ray to respond and starts one worker service on each remaining host. A short Python probe checks for exactly 20 live nodes with eight advertised GPUs apiece. The batch shell then starts **one** `verl.trainer.main_ppo` driver on the head with the cluster address. Ray schedules the distributed work. There is no need to run the trainer command on 19 other hosts. The template relies on Slurm job-step cleanup when the driver exits. It does not call a host-wide `ray stop`.

**Validation scope.** This is a template for an existing Slurm environment. The resource check verifies Ray's advertised topology. It does not test NCCL connectivity, available VRAM, model fit or data access. The earlier two- and four-GPU Modal runs did not exercise this 20-node setup.

### `start-verl-ray-20.sh`

```bash
#!/usr/bin/env bash
#SBATCH --job-name=verl-ray-20
#SBATCH --nodes=20
#SBATCH --ntasks-per-node=1
#SBATCH --gpus-per-node=8
#SBATCH --cpus-per-task=64
#SBATCH --exclusive
#SBATCH --time=04:00:00
#SBATCH --output=verl-ray-%j.log

set -euo pipefail
: "${SLURM_JOB_NODELIST:?Submit with sbatch on a dedicated Slurm allocation}"
: "${VERL_ROOT:?Set VERL_ROOT to the shared verl checkout}"
: "${VENV:?Set VENV to the shared Python virtual environment}"
: "${RAY_IFACE:?Set RAY_IFACE to the private network interface on every node}"
[[ ${SLURM_JOB_NUM_NODES:-0} == 20 ]] || { echo "Expected 20 nodes" >&2; exit 1; }
(( $# > 0 )) || { echo "Pass your PPO recipe arguments to sbatch" >&2; exit 1; }

export VERL_ROOT VENV RAY_IFACE
export GPUS_PER_NODE=8  # Match --gpus-per-node above.
export RAY_CPUS="${SLURM_CPUS_PER_TASK:?}"
export RAY_PORT="${RAY_PORT:-6379}"
export PYTHONUNBUFFERED=1
unset RAY_ADDRESS
cd "$VERL_ROOT"
source "$VENV/bin/activate"

# Slurm runs this batch shell on the first allocated node by default.
mapfile -t nodes < <(scontrol show hostnames "$SLURM_JOB_NODELIST")
[[ ${#nodes[@]} == 20 && ${nodes[0]} == "${SLURMD_NODENAME:?}" ]] ||
    { echo "Expected the batch host to be the first allocated node" >&2; exit 1; }

ray_node_ip() {
    ip -o -4 addr show dev "$RAY_IFACE" scope global |
        awk 'NR == 1 {split($4, a, "/"); print a[1]}'
}
export -f ray_node_ip
head_ip=$(ray_node_ip)
[[ -n "$head_ip" ]] || { echo "Missing head IPv4 address" >&2; exit 1; }
export HEAD_ADDR="$head_ip:$RAY_PORT"

# Only terminate processes started by this allocation. Slurm reaps its job steps.
head_pid=""
workers_pid=""
cleanup() {
    for pid in "$workers_pid" "$head_pid"; do
        if [[ -n "$pid" ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
    done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Starting Ray head on ${nodes[0]} at $HEAD_ADDR"
ray start --head --node-ip-address="$head_ip" --port="$RAY_PORT" \
    --num-cpus="$RAY_CPUS" --num-gpus="$GPUS_PER_NODE" \
    --include-dashboard=false --block &
head_pid=$!

# Avoid a fixed sleep. Require a responding Ray head before workers join.
deadline=$((SECONDS + 180))
until timeout 15s ray status --address="$HEAD_ADDR" >/dev/null 2>&1; do
    kill -0 "$head_pid" || { echo "Head exited" >&2; exit 1; }
    (( SECONDS < deadline )) || { echo "Head startup timed out" >&2; exit 1; }
    sleep 3
done

# One long-lived Ray worker service per remaining node.
srun --nodes=19 --ntasks=19 --ntasks-per-node=1 --exclude="${nodes[0]}" \
    --export=ALL --kill-on-bad-exit=1 bash -c '
        set -euo pipefail
        cd "$VERL_ROOT"
        source "$VENV/bin/activate"
        worker_ip=$(ray_node_ip)
        [[ -n "$worker_ip" ]] || exit 1
        exec ray start --address="$HEAD_ADDR" --node-ip-address="$worker_ip" \
            --num-cpus="$RAY_CPUS" --num-gpus="$GPUS_PER_NODE" --block
    ' &
workers_pid=$!

# Validate each node individually, including the GPU-capable head.
export RAY_ADDRESS="$HEAD_ADDR"
timeout 360s python - <<'PY'
import os
import time
import ray

ray.init(address=os.environ["RAY_ADDRESS"])
expected = int(os.environ["GPUS_PER_NODE"])
deadline = time.monotonic() + 300
try:
    while True:
        live = [node for node in ray.nodes() if node["Alive"]]
        counts = [node["Resources"].get("GPU", 0) for node in live]
        print(f"Ray ready: {len(live)}/20 nodes, {sum(counts)}/{20 * expected} GPUs")
        if len(live) == 20 and all(n == expected for n in counts):
            break
        if time.monotonic() >= deadline:
            raise SystemExit(f"Cluster incomplete, GPU counts by node: {counts}")
        time.sleep(5)
finally:
    ray.shutdown()  # Disconnect this probe only. The cluster stays running.
PY

kill -0 "$head_pid" "$workers_pid"
echo "Launching one verl driver on ${nodes[0]}"
python -m verl.trainer.main_ppo "$@" \
    "++ray_kwargs.ray_init.address=$HEAD_ADDR" \
    trainer.nnodes=20 trainer.n_gpus_per_node="$GPUS_PER_NODE"
```
