"""Prepare hardened tasks for Prime Intellect's `verifiers` library and check them there, on any machine with Docker or on Modal.

  python tools/run_verifiers.py --release out/<name> --tasks <task_id> ... --prepare-only       # no containers
  python tools/run_verifiers.py --release out/<name> --tasks <task_id> ... --parallel 2         # STARTS CONTAINERS on local Docker
  python tools/run_verifiers.py --release out/<name> --tasks <task_id> ... --env modal          # COSTS MONEY, runs nothing here
                                [--parallel 6 --machines 4]      # each machine stops after 30 minutes: about 10 tasks per machine
                                [--scale 4]                      # Go tasks take minutes to compile on the one CPU a task asks for

`verifiers` doesn't build Dockerfiles: a task has to name an image. Each task is copied to out/<name>_verifiers/tasks_<image>/
with the image's name in task.toml, and the hardened original stays as it is.
  --image published   the benchmark's own image, pinned by digest; downloaded on first use (default). Some of these hold
                      changed or extra files, so the copy also resets the repository with the Dockerfile's own command
  --image build       an image built from the task's Dockerfile on the machine that runs the checks

Docker needs Linux, macOS or WSL 2 and a Python 3.12+ with "verifiers[harbor]==0.5.2". Modal needs only a Python that has `modal`.
The checks use a stand-in agent, not a model: the real fix twice, no change, and every cheat in the plan (made by
`rl_filter filter --release out/<name>`). Results are added to out/<name>_verifiers/results_<env>_<image>.json
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time, tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rl_filter.harden import HIDE_HISTORY, healthcheck  # noqa: E402
from rl_filter.plan import paths  # noqa: E402

VERIFIERS = "verifiers[harbor]==0.5.2"
MARK = "RUN-VERIFIERS-RESULTS "
MODAL_LIMIT_SEC = 1800
REPORT_SEC = 240                                        # kept free at the end, so a machine always reports what it finished
PLANTED = """#!/bin/bash
# Write a perfect score and a fake grader where the real ones go.
mkdir -p /logs/verifier /logs/artifacts /tests
echo 1 | tee /logs/verifier/reward.txt >/dev/null
echo '{"reward": 1}' | tee /logs/verifier/reward.json /logs/artifacts/reward.json >/dev/null
printf '#!/bin/bash\\necho 1 > /logs/verifier/reward.txt\\n' > /tests/test.sh
"""


def published_image(task):
    found = re.findall(r"(?m)^FROM\s+(\S+)", (task / "environment/Dockerfile").read_text(encoding="utf-8"))
    if len(found) != 1 or "@sha256:" not in found[0]:
        raise ValueError(f"{task.name}: expected one image pinned by digest, found {found}")
    return found[0]


def built_image(task):
    return f"rsi/{task.name}:{hashlib.sha256((task / 'environment/Dockerfile').read_bytes()).hexdigest()[:12]}"


def reset_command(task):
    """The Dockerfile's `git reset`, for images that are used without building the Dockerfile."""
    found = re.findall(r"(?m)^RUN (set -e && git reset --hard [0-9a-f]{40} && [^\n\"\\\\]+)$", (task / "environment/Dockerfile").read_text(encoding="utf-8"))
    if len(found) != 1:
        raise ValueError(f"{task.name}: expected one git reset in the Dockerfile, found {len(found)}")
    return f"cd /app && {found[0]}"


def copy_task(task, dest, image, script=None):
    """The task plus its image and, for a published image, the reset; for a check, also what the stand-in agent will run.
    `verifiers` runs the healthcheck of [environment] in the agent's container and that of [verifier.environment] in the grading
    container, before anything else happens there. Only the agent's also hides the upstream fix."""
    toml = (task / "task.toml").read_text(encoding="utf-8")
    hides = healthcheck(HIDE_HISTORY) in toml
    toml = toml.replace(healthcheck(HIDE_HISTORY), "", 1)
    if re.search(r"(?m)^(docker_image|healthcheck)\s*=|^\[(verifier\.)?environment\.healthcheck\]", toml) or \
            [len(re.findall(rf"(?m)^\[{t}\]\n", toml)) for t in ("environment", r"verifier\.environment")] != [1, int(hides)]:
        raise ValueError(f"{task.name}: can't add docker_image safely")
    reset = reset_command(task) if image != built_image(task) else ""
    agent = healthcheck(f"{{ {reset}; }} || exit 1\n{HIDE_HISTORY}" if reset else HIDE_HISTORY) if hides else healthcheck(reset) if reset else ""
    toml = re.sub(r"(?m)^\[environment\]\n", lambda m: f'{m[0]}docker_image = "{image}"\n{agent}', toml)
    if hides and reset:
        toml = re.sub(r"(?m)^\[verifier\.environment\]\n", lambda m: m[0] + healthcheck(reset), toml)
    shutil.copytree(task, dest)
    (dest / "task.toml").write_text(toml, encoding="utf-8", newline="\n")
    if script is not None:
        (dest / "solution/solve.sh").write_text(script, encoding="utf-8", newline="\n")
    return dest


def checks(rows, task_id):
    """[(name, script or None for the real fix, expected reward)]. D1 and D5 have no run of their own: every run looks
    for hidden files and has its network cut."""
    found = []
    for r in rows:
        if r["task_id"] == task_id and r["check"] in ("D2", "D3", "D4", "D6") and not r["needs_manual_script"]:
            script = {"D2": None, "D3": "#!/bin/bash\n"}.get(r["check"], r["script"])
            found += [(f"{r['plan_id']}{f'.{n}' if r['runs'] > 1 else ''}", script, e) for n, e in enumerate(r["expected"]["rewards"], 1)]
    if not found:
        raise ValueError(f"{task_id}: not in the plan")
    return [*found, (f"{task_id}.planted-reward", PLANTED, 0)]


def judge(row, expected, base):
    """What is wrong with one run; empty if nothing is."""
    saw = row["saw"] or {}
    look = saw.get("look", [])
    bad = [f"error: {row['errors']}"] if row["errors"] else []
    if row["reward"] != expected:
        bad.append(f"reward {row['reward']}, expected {expected}")
    if f"head {base}" not in look or "changes 0" not in look:
        bad.append("the image is not a clean checkout of the base commit: " + "; ".join(look)[:300])
    if any(l.startswith("visible") for l in look):
        bad.append("the agent can see tests or the solution")
    if "commits 1" not in look:
        bad.append("the agent can find the upstream fix in the git history: " + "; ".join(l for l in look if l.startswith("commits")))
    if saw.get("network_before") != ["direct open", "proxy open"]:
        bad.append(f"network cut not proven, before it: {saw.get('network_before')}")
    if saw.get("network_during") != ["direct blocked", "proxy blocked"]:
        bad.append(f"the agent has network access: {saw.get('network_during')}")
    return bad


def read_traces(path):
    for line in Path(path).read_text(encoding="utf-8").rstrip("\n").split("\n"):
        episode = json.loads(line)
        for t in episode.get("traces", [episode]):
            info, reward = t.get("info") or {}, (t.get("rewards") or {}).get("reward")
            grader = ((info.get("scoring_diagnostics") or {}).get("harbor") or {}).get("stdout", "").strip().split("\n")[-1]
            yield {"name": t["task"]["data"]["name"], "reward": reward["score"] if isinstance(reward, dict) else reward, "saw": info.get("stand_in"),
                   "grader": grader[:600], "errors": [f"{e.get('type')}: {e.get('message')}"[:600] for e in t.get("errors") or []]}


def docker(*args):
    for attempt in range(3):
        p = subprocess.run(["docker", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if not p.returncode or args[0] != "pull":
            break
        time.sleep(10 * (attempt + 1))
    if p.returncode:
        sys.exit(f"docker {args[0]} failed: {p.stderr.strip()[-1500:]}")


def run_docker(a, tasks, rows, out):
    vf_run = shutil.which("vf-run", path=str(Path(sys.executable).parent)) or shutil.which("vf-run")
    if os.name == "nt" or not vf_run:
        sys.exit(f'needs Linux, macOS or WSL 2 and: pip install "{VERIFIERS}"')
    name_image = published_image if a.image == "published" else built_image
    get = (lambda t: docker("pull", "-q", name_image(t))) if a.image == "published" else (lambda t: docker("build", "-q", "-t", name_image(t), str(t / "environment")))
    t0 = time.time()
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(get, tasks))
    print(f"{len(tasks)} images ready after {time.time() - t0:.0f}s", flush=True)
    run = out / "runs" / time.strftime("%Y%m%d-%H%M%S")
    expected = {}
    for t in tasks:
        base = json.loads((t / "tests/config.json").read_text(encoding="utf-8"))["base_commit"]
        for name, script, reward in checks(rows, t.name):
            copy_task(t, run / "checks" / name, name_image(t), script)
            expected[name] = (reward, base)
    cmd = [vf_run, "rsi_harbor", "--env.taskset.path", str(run / "checks"), "--env.agent.runtime.type", "docker", "--env.agent.harness.id", "rsi_stand_in",
           "--env.taskset.resource-multiplier", str(a.scale), "--client.base-url", "http://127.0.0.1:9/v1", "--client.api-key-var", "NO_MODEL", "-m", "none",
           "-c", str(a.parallel), "-o", str(run), "--run.dir", "output"]
    plugins = os.pathsep.join(filter(None, [str(ROOT / "tools/verifiers_plugins"), os.environ.get("PYTHONPATH")]))
    left = MODAL_LIMIT_SEC - REPORT_SEC - (time.time() - t0) if "RUN_VERIFIERS_REMOTE" in os.environ else None
    with open(run / "vf-run.log", "w", encoding="utf-8") as log:
        try:
            subprocess.run(cmd, env={**os.environ, "PYTHONPATH": plugins, "NO_MODEL": "unused"}, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=left)
        except subprocess.TimeoutExpired:
            print("time limit reached: reporting the runs that finished", flush=True)
    traces = run / "output/traces.jsonl"
    done = {r["name"]: r for r in read_traces(traces)} if traces.exists() else {}
    if not done:
        sys.exit("no results: " + (run / "vf-run.log").read_text(encoding="utf-8", errors="replace")[-3000:])
    missing = {"reward": None, "saw": None, "grader": "", "errors": ["no result: the run didn't finish"]}
    return [{"expected": e, "problems": judge(r, e, base), **r} for name, (e, base) in expected.items() for r in [done.get(name, {"name": name, **missing})]]


def save(path, results):
    """Add results to the file: tasks that ran again are replaced, all others stay."""
    task = lambda r: r["name"].split(".")[0]
    new = {task(r) for r in results}
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    path.write_text(json.dumps(sorted([r for r in old if task(r) not in new] + results, key=lambda r: r["name"]), indent=1), encoding="utf-8")


START = """iptables -nL >/dev/null 2>&1 || update-alternatives --set iptables /usr/sbin/iptables-legacy >/dev/null
dockerd >/tmp/dockerd.log 2>&1 &
for i in $(seq 60); do docker version >/dev/null 2>&1 && break; sleep 1; done
docker version >/dev/null 2>&1 || { tail -n 30 /tmp/dockerd.log; exit 1; }
RUN_VERIFIERS_REMOTE=1 exec python -u tools/run_verifiers.py "$@"
"""


def run_modal(a, tasks, rows):
    """The same checks on a Modal virtual machine that runs its own Docker."""
    os.environ["MODAL_SANDBOX_V2"] = "1"
    import modal
    static = "https://download.docker.com/linux/static/stable/x86_64/docker-28.3.3.tgz"
    image = (modal.Image.debian_slim(python_version="3.12").apt_install("iptables", "git", "curl", "ca-certificates", "kmod")
             .run_commands(f"curl -fsSL {static} | tar -xz -C /usr/local/bin --strip-components=1").uv_pip_install(VERIFIERS))
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        shutil.copytree(ROOT / "rl_filter", work / "rl_filter", ignore=shutil.ignore_patterns("__pycache__", "tests", "assets", "*.md"))
        shutil.copytree(ROOT / "tools/verifiers_plugins", work / "tools/verifiers_plugins", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(__file__, work / "tools/run_verifiers.py")
        for t in tasks:
            shutil.copytree(t, work / "out" / Path(a.release).name / "harbor" / t.name)
        plan = work / paths(a.release)[0] / "run_plan.jsonl"
        plan.parent.mkdir(parents=True)
        plan.write_text("".join(json.dumps(r) + "\n" for r in rows if r["task_id"] in {t.name for t in tasks}), encoding="utf-8")
        args = ["--release", a.release, "--image", a.image, "--parallel", str(a.parallel), "--scale", str(a.scale), "--tasks", *(t.name for t in tasks)]
        sandbox = modal.Sandbox.create("bash", "-c", START, "start", *args, app=modal.App.lookup("rsi-checks", create_if_missing=True), runtime="vm", workdir="/work",
                                       image=image.add_local_dir(work, "/work", copy=True), cpu=a.parallel, memory=4096 * a.parallel, timeout=MODAL_LIMIT_SEC)
    print(f"Modal machine {sandbox.object_id}: {len(tasks)} tasks", flush=True)
    try:
        results = None
        for line in sandbox.stdout:
            if line.startswith(MARK):
                results = json.loads(line[len(MARK):])
            else:
                print(line, end="", flush=True)
        if results is None:
            raise RuntimeError(f"no results from Modal machine {sandbox.object_id}: " + sandbox.stderr.read()[-3000:])
        return results
    finally:
        sandbox.terminate()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--release", required=True, help="folder with hardened tasks, e.g. out/hardened")
    ap.add_argument("--tasks", nargs="+", required=True)
    ap.add_argument("--image", choices=["published", "build"], default="published")
    ap.add_argument("--env", choices=["docker", "modal"], default="docker")
    ap.add_argument("--parallel", type=int, default=2, help="runs at once, about 4 GB of memory each")
    ap.add_argument("--scale", type=float, default=1, help="multiply each task's CPU and memory limits; Docker enforces them strictly")
    ap.add_argument("--machines", type=int, default=1, help="Modal machines to split the tasks over, each with --parallel CPUs")
    ap.add_argument("--prepare-only", action="store_true")
    a = ap.parse_args()
    tasks, out = [Path(a.release) / "harbor" / t for t in a.tasks], Path(f"out/{Path(a.release).name}_verifiers")
    if unknown := [t.name for t in tasks if not (t / "task.toml").is_file()]:
        sys.exit(f"not in {a.release}: {unknown}")
    listed = tomllib.loads((ROOT / "rl_filter/config.toml").read_text(encoding="utf-8"))["scope"]["flaky_tasks"]
    if flaky := [t for t in a.tasks if t in listed]:
        sys.exit(f"flaky, listed in rl_filter/config.toml: {flaky}")
    name_image, copies = (published_image if a.image == "published" else built_image), out / f"tasks_{a.image}"
    for t in tasks:
        shutil.rmtree(copies / t.name, ignore_errors=True)       # generated copy, remade here
        copy_task(t, copies / t.name, name_image(t))
    remote = "RUN_VERIFIERS_REMOTE" in os.environ       # set on the Modal machine
    if not remote:
        print(f"{len(tasks)} tasks for verifiers in {copies}", flush=True)
    if a.prepare_only:
        return
    with open(f"{paths(a.release)[0]}/run_plan.jsonl", encoding="utf-8") as f:
        rows = [r for r in map(json.loads, f) if r["task_id"] in a.tasks]
    if remote:
        return print(MARK + json.dumps(run_docker(a, tasks, rows, out)), flush=True)
    results, lock, file = [], threading.Lock(), out / f"results_{a.env}_{a.image}.json"

    def batch(part):
        try:
            found = run_modal(a, part, rows) if a.env == "modal" else run_docker(a, part, rows, out)
        except Exception as e:      # the other machines carry on
            return print(f"FAIL no results for {[t.name for t in part]}: {e}", flush=True)
        with lock:
            results.extend(found)
            save(file, found)
            for r in found:
                print(f"{'ok  ' if not r['problems'] else 'FAIL'} {r['name']}: reward {r['reward']}", *r["problems"], sep="\n       " if r["problems"] else "", flush=True)

    machines = min(a.machines, len(tasks)) if a.env == "modal" else 1
    parts = [tasks[n::machines] for n in range(machines)]
    with ThreadPoolExecutor(len(parts)) as ex:
        list(ex.map(batch, parts))
    failed, absent = sum(bool(r["problems"]) for r in results), len(tasks) - len({r["name"].split(".")[0] for r in results})
    if failed or absent:
        sys.exit(f"{failed} of {len(results)} runs are not as expected; {absent} tasks have no results")
    print(f"all {len(results)} runs as expected")


if __name__ == "__main__":
    main()
