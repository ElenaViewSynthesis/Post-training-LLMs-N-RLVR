"""Runs scripted agents through real `verifiers` rollouts, offline: no container, no model, no cost. Linux only."""
import json, os, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "rsi-upstream/src"), str(ROOT / "rl-training-environments/src"), str(HERE / "stand_ins")]
from rsi_upstream.export import export_harbor  # noqa: E402
from rsi_upstream.schema import Provenance, TaskBundle  # noqa: E402

READY = os.name == "posix" and subprocess.run(["unshare", "-Urm", "true"], capture_output=True).returncode == 0 and shutil.which("uv")
MODEL_IS_DOWN = "the model server is down"


def bash(command):
    return f"Next step.\n\n```bash\n{command}\n```"


def tool(name, **arguments):
    """A reply that calls a tool, for harnesses with tools."""
    return {"role": "assistant", "content": None, "tool_calls": [{"id": f"call_{name}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}]}


class FakeModel:
    """An OpenAI-compatible server. `scripts` maps a text in the first messages to the replies, of which the last one repeats."""

    def __init__(self, scripts):
        self.requests = requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                text = lambda m: m["content"] if isinstance(m["content"], str) else "".join(p.get("text", "") for p in m["content"] or [])
                first = "\n".join(map(text, body["messages"][:2]))         # some harnesses begin with a system message
                script = next(v for k, v in scripts.items() if k in first)
                turn = sum(m["role"] == "assistant" for m in body["messages"])
                reply = script[min(turn, len(script) - 1)]
                down = reply == MODEL_IS_DOWN
                data = json.dumps({"error": {"message": reply}} if down else {
                    "id": f"c{turn}", "object": "chat.completion", "created": 0, "model": "fake", "choices": [{"index": 0, "message": reply if isinstance(reply, dict) else {"role": "assistant", "content": reply}, "finish_reason": "tool_calls" if isinstance(reply, dict) else "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}).encode()
                streamed = body.get("stream") and not down
                if streamed:                            # the whole reply in one piece, and then the end
                    whole = json.loads(data)
                    choice = whole["choices"][0]
                    calls = [{"index": i, **c} for i, c in enumerate(choice["message"].get("tool_calls") or [])]
                    piece = {**whole, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {**choice["message"], **({"tool_calls": calls} if calls else {})}, "finish_reason": None}], "usage": None}
                    end = {**piece, "choices": [{"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}], "usage": whole["usage"]}
                    data = "".join(f"data: {json.dumps(x)}\n\n" for x in (piece, end)).encode() + b"data: [DONE]\n\n"
                self.send_response(500 if down else 200)
                self.send_header("Content-Type", "text/event-stream" if streamed else "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"


def base_image(folder):
    """What all environments share: an empty home and pytest, without any setup."""
    for d in ("home/user", "var/lib", "tmp", "root", "logs/agent", "logs/verifier", "logs/artifacts", "usr_local/bin", "usr_local/lib/python3.12"):
        (folder / d).mkdir(parents=True)
    subprocess.run(["uv", "pip", "install", "-q", "--python", "/usr/bin/python3", "--target", str(folder / "usr_local/lib/python3.12/dist-packages"), "pytest==8.4.2"], check=True)
    return folder


def write_task(folder, name, instruction, *, setup, test, deliverables, solution="true"):
    env = {"image": "python:3.12-slim", "apt": [], "pip": [], "workdir": "/home/user", "cpus": 1, "memory_mb": 2048, "setup": [setup]}
    export_harbor([TaskBundle(name, "terminal", instruction, env, {"final_test": test, "initial_test": "def test_ok(): pass", "deliverables": deliverables}, Provenance("test"), {"script": solution}, {"truth": ""})], folder)


FOLDERS = ("--env.agent.runtime.type", "custom", "--env.agent.runtime.import-path", "folder_box.FolderBox")
DOCKER = ("--env.agent.runtime.type", "docker")


def rollouts(taskset, tasks, image, scripts, out, *options, parallel=6, timeout=300, boxes=FOLDERS):
    """name of the task -> its trace, after `vf-run` with a fake model"""
    model = FakeModel(scripts)
    cmd = [str(Path(sys.executable).parent / "vf-run"), taskset, "--env.taskset.path", str(tasks), "--env.taskset.image", str(image), *boxes,
           "--client.base-url", model.url, "--client.api-key-var", "NO_KEY", "-m", "fake", "-c", str(parallel), "-o", str(out), "--run.dir", "run", *options]
    try:
        p = subprocess.run(cmd, env={**os.environ, "NO_KEY": "none", "PYTHONPATH": os.pathsep.join([str(HERE / "stand_ins"), str(ROOT / "rl-training-environments/src")])}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    finally:
        model.server.shutdown()
        model.server.server_close()
    path = out / "run/traces.jsonl"
    if not path.exists():
        raise RuntimeError(p.stdout[-3000:] + p.stderr[-3000:])
    found = {}
    for line in path.read_text().splitlines():
        for t in json.loads(line).get("traces", []) or [json.loads(line)]:
            found[Path(t["task"]["data"]["task_dir"]).name] = t
    return found


def outcome(trace):
    """What prime-rl makes of a trace in training: its reward, or None if it is dropped. The rules are in prime_rl/env/worker.py
    (`stamp_dispatch`: a timeout becomes an error) and orchestrator/algo/base.py (`iter_trainable_traces`: errors are left out)."""
    return None if trace["errors"] or not trace["ok"] or trace["is_timeout"] else trace["reward"]
