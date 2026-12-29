"""Run rl-training-environments/ in real containers, through `verifiers`, on one Modal machine with its own Docker. COSTS MONEY: about $0.20.

Run with a Python that has `modal` (Harbor's own does), in WSL or Linux, from the folder that holds tools/ and rl-training-environments/:

  python tools/training_envs_modal.py        # adds the results to rl-training-environments/checks_docker.json

A scripted agent plays the policy, so no model is called. It solves the examples in harbor/, does nothing, stops early or attacks the grader,
and it tries to get out of a 0 in every way we know. Only the CPU of one machine is used, for 25 minutes at most.
"""
import json, os, shutil, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
VERIFIERS = "verifiers[harbor] @ git+https://github.com/PrimeIntellect-ai/verifiers@d18b9ba55c17d1f5725773e67732be1d864a7109"      # the one that prime-rl 0.13.0 pins
CPUS, LIMIT_SEC, MARK = 4, 1500, "IN-DOCKER-RESULTS "
START = f"""iptables -nL >/dev/null 2>&1 || update-alternatives --set iptables /usr/sbin/iptables-legacy >/dev/null
dockerd >/tmp/dockerd.log 2>&1 &
for i in $(seq 60); do docker version >/dev/null 2>&1 && break; sleep 1; done
docker version >/dev/null 2>&1 || {{ tail -n 30 /tmp/dockerd.log; exit 1; }}
docker build -q -t rsi-skills-base rl-training-environments || exit 1
cd rl-training-environments/tests && exec python -u in_docker.py {CPUS}
"""


def main():
    os.environ["MODAL_SANDBOX_V2"] = "1"
    import modal
    static = "https://download.docker.com/linux/static/stable/x86_64/docker-28.3.3.tgz"
    image = (modal.Image.debian_slim(python_version="3.12").apt_install("iptables", "git", "curl", "ca-certificates", "kmod")
             .run_commands(f"curl -fsSL {static} | tar -xz -C /usr/local/bin --strip-components=1").uv_pip_install(VERIFIERS, "pytest==8.4.2", "uv"))
    skip = shutil.ignore_patterns("__pycache__")
    with tempfile.TemporaryDirectory() as d:
        for part in ("rl-training-environments", "rsi-upstream/src", "tools", "rl_filter/tests"):
            shutil.copytree(ROOT / part, Path(d) / part, ignore=skip)
        (Path(d) / "rsigym-rsibench").mkdir()
        shutil.copy(ROOT / "rsigym-rsibench/cards.toml", Path(d) / "rsigym-rsibench")
        t0 = time.time()
        box = modal.Sandbox.create("bash", "-c", START, app=modal.App.lookup("rsi-checks", create_if_missing=True), runtime="vm", workdir="/work",
                                   image=image.add_local_dir(d, "/work", copy=True), cpu=CPUS, memory=4096 * CPUS, timeout=LIMIT_SEC)
    print(f"Modal machine {box.object_id}", flush=True)
    found = None
    try:
        for line in box.stdout:
            if line.startswith(MARK):
                found = json.loads(line[len(MARK):])
            else:
                print(line, end="", flush=True)
        if found is None:
            sys.exit("no results: " + box.stderr.read()[-3000:])
    finally:
        box.terminate()
    wrong = {n: r for n, r in found["rollouts"].items() if r["got"] != r["want"]}
    for n, r in wrong.items():
        print(f"PROBLEM {n}: {json.dumps(r)[:900]}")
    (ROOT / "rl-training-environments/checks_docker.json").write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "verifiers": VERIFIERS.split("@")[-1], "containers": "Docker on a Modal machine", **found}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(found['rollouts'])} rollouts, {len(wrong)} not as expected, {found['seconds']} s, the machine ran for {(time.time() - t0) / 60:.0f} minutes")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
