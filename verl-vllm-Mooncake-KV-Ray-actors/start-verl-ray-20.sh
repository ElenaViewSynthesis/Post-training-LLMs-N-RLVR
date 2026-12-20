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
