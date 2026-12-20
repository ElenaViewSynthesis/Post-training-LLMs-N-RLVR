# verl on Ray: vLLM rollout, Mooncake KV sharing and Slurm

[**start-verl-ray-20.sh**](./start-verl-ray-20.sh) starts a Ray cluster inside a Slurm allocation, checks that all 160 GPUs are visible to Ray, then runs one verl PPO training driver on the head node. Your Hydra recipe controls the model, data, training algorithm, vLLM rollout and optional Mooncake KV sharing.

> **Validation status**  
> The launcher passed Bash and embedded Python syntax checks. It has not been run on a 20-node cluster. The [GPU integration results](#gpu-integration-results) below cover separate, single-node tests of the rollout implementation.

## Parameter guide

[**Ray, vLLM and KV cache reuse in verl**](./verl-ray-kv-cache-parameters.md) walks through the code from job submission to a single request. It includes a worked eight-GPU prefill/decode example and links to the implementation and tests at revision `3b8fd20f`.

| If you want to understand… | Start here |
|---|---|
| When a shared prefix can be reused after an RL weight update | [Local KV, HiCache, Mooncake Store, reset and salt](./verl-ray-kv-cache-parameters.md#1-what-is-being-cached) |
| Which settings to use for TCP, RDMA, sleep and external storage | [Managed and manual connector configuration](./verl-ray-kv-cache-parameters.md#2-configuration-reference) |
| How a Ray job starts the master, places GPU workers and routes requests | [Ray jobs, GPUs and actors](./verl-ray-kv-cache-parameters.md#3-how-a-verl-ray-job-uses-gpus-and-actors) |
| How tensor parallelism determines GPU slices, ports and server names | [Worked PD layout](./verl-ray-kv-cache-parameters.md#4-reading-the-pd-test-helper) and [launch arguments](./verl-ray-kv-cache-parameters.md#5-prefill-launch-argument-by-argument) |
| What the mocked tests cover and what the GPU results establish | [CPU fixtures](./verl-ray-kv-cache-parameters.md#6-cpu-server-and-replica-fixtures) and [interpreting the results](./verl-ray-kv-cache-parameters.md#7-how-to-interpret-the-results) |
| How many worker processes can share each GPU bundle | [`max_colocate_count` and WorkerGroups](./verl-ray-kv-cache-parameters.md#8-how-max_colocate_count-relates-to-workergroups) |
| How to adapt the 20-node launcher to your cluster | [Slurm walkthrough and full script](./verl-ray-kv-cache-parameters.md#9-start-ray-on-20-nodes-and-run-verl-on-the-head) |

**One practical distinction:** A pause with unchanged weights can preserve external KV under a supported salt policy. After a real weight update, the new policy must either use a fresh cache key or clear the old entries. The guide shows both paths across two policy versions.

## Default allocation

| Setting | Value |
|---|---|
| Nodes | 1 GPU-capable head + 19 workers |
| GPUs | 8 per node, 160 total |
| CPUs | 64 per Slurm task, one task per node |
| Allocation | Exclusive, four-hour time limit |
| Ray head port | `6379`, configurable through `RAY_PORT` |
| Batch log | `verl-ray-<job-id>.log` in the submission directory |

The head contributes eight GPUs to training. This layout assumes one global trainer pool. A CPU-only head or additional dedicated rollout, reward or teacher pools require a different resource plan.

## Submit a job

1. Use a private Linux Slurm cluster with Bash, `ip`, `awk`, `timeout` and NVIDIA drivers on all nodes. Allow Ray and distributed training traffic between the allocated hosts.
2. Make the same verl checkout, Python environment, model, datasets and output directories accessible on every node. Install compatible Ray, PyTorch, vLLM and verl versions in that environment. Install Mooncake if your recipe enables the managed store.
3. Prepare a complete, tested Hydra training recipe. The example assumes a file named `my_ppo.yaml` in `/shared/recipes`. Replace the paths, account, partition and interface with site-specific values.

From this directory, check the script and submit it with Slurm.

```bash
bash -n start-verl-ray-20.sh

export VERL_ROOT=/shared/verl
export VENV=/shared/venvs/verl
export RAY_IFACE=eth0
export RAY_PORT=6379

sbatch --partition=YOUR_GPU_PARTITION --account=YOUR_ACCOUNT \
  start-verl-ray-20.sh \
  --config-path=/shared/recipes --config-name=my_ppo
```

`VERL_ROOT` is the checkout containing the `verl` Python package. `VENV` is the environment directory containing `bin/activate`. `RAY_IFACE` must have a routable IPv4 address on every node. Check it with `ip -o -4 addr show dev "$RAY_IFACE" scope global`.

The script forwards its arguments to `python -m verl.trainer.main_ppo` and supplies the Ray address, `trainer.nnodes=20` and `trainer.n_gpus_per_node=8`. Omit those three overrides from your arguments. Submit once. The script starts the other 19 nodes with `srun`.

## How the pieces fit together

```text
Slurm allocation
├── Head node: Ray head service + one verl driver + 8 GPUs
└── 19 worker nodes: one Ray service per node + 8 GPUs each
          │
          └── Ray schedules worker actors and rollout servers
                 ├── vLLM engines process prompts and generate tokens
                 └── Optional Mooncake Store shares eligible prefix KV
```

**Ray and WorkerGroups.** A resource pool describes the GPU slots available to training roles. Ray placement groups reserve bundles, and a verl WorkerGroup coordinates actors across those bundles. In the standard GPU path, `max_colocate_count=C` reserves C logical CPUs per GPU bundle and requests `1/C` of a logical GPU per worker. Multiple roles can share a worker process. Fractional scheduling does not partition GPU memory.

**vLLM and Mooncake.** The launcher starts Ray. Enabling Mooncake requires the corresponding verl implementation and rollout configuration. In the [managed pool design](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/docs/perf/architecture-design.md), concurrent callers acquire one named Ray actor that owns the Mooncake master process. vLLM connectors transfer the KV blocks. The Ray network interface and Mooncake RDMA device are separate settings.

**Policy updates.** Replicas can reuse a matching prefix under the same weights. With managed `reset`, all clients must pause before one engine clears the shared store. With supported non-PD `salt`, a new weight version changes the lookup key while old blocks remain until eviction. The [rollout configuration guide](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/docs/perf/rollout_kv_offload.md) covers connector choices, sleep and invalidation.

## Monitor and troubleshoot

Replace `12345` with the job ID printed by `sbatch`.

```bash
JOB_ID=12345
squeue -j "$JOB_ID"
tail -f "verl-ray-${JOB_ID}.log"
```

Look for `Ray ready: 20/20 nodes, 160/160 GPUs` followed by the driver launch message. The probe checks each node individually. It cannot confirm NCCL connectivity, model fit or dataset access.

| Symptom | What to check |
|---|---|
| Head startup times out | Confirm the batch host is the first allocated node, the interface has an IPv4 address and the head port is available. |
| Fewer than 20 nodes join | Check the worker step logs, virtual environment, Ray versions and private network connectivity. |
| A node reports fewer than eight GPUs | Compare the Slurm allocation with GPU visibility on that node. |
| Placement groups stay pending | Check CPU reservations, per-node bundle sizes and additional pools requested by the recipe. |
| GPU memory runs out | Budget for every colocated model, optimizer state and KV cache on the device. |

The script uses a three-minute head readiness deadline and a five-minute cluster polling deadline. It signals the processes it started on exit and relies on Slurm to clean up the allocation. To cancel your own job, run `scancel "$JOB_ID"`.

## GPU integration results

[verl PR #9356](https://github.com/verl-project/verl/pull/9356) · [Architecture and timings](https://github.com/ElenaViewSynthesis/verl/blob/3b8fd20f2c03a31de19ad540a4081452ebc35df7/docs/perf/architecture-design.md#gpu-validation)

All nine cases passed on 19 December 2026 at code revision `20100105` using Qwen2.5-0.5B-Instruct. Two parallel Modal jobs used two and four NVIDIA H100 GPUs respectively. Mooncake used TCP with sleep disabled.

| Test suite | Cases | Result |
|---|---|---|
| Two-replica Mooncake pool | Reset, salt | 2 passed |
| CPU-offload prefix versioning | Reset, salt | 2 passed |
| Mooncake prefill/decode | TP1, TP2, TP1 with shared pool | 3 passed |
| NIXL prefill/decode | TP1, TP2 | 2 passed with a Modal-only UCX override |

The NIXL runs used `ucx_error_handling_mode="none"` to disable UCX peer failure reporting. The launcher does not apply this setting. These tests leave default NIXL behavior, multi-node RDMA and Ascend NPU validation open.
