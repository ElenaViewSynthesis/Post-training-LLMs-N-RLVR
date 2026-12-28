"""Stand-ins for test_model_agent.py: a container without Docker and a model without an API. Linux only, nothing leaves the machine."""
import asyncio, json, os, shutil, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from harbor.environments.base import BaseEnvironment, ExecResult
from harbor.environments.capabilities import EnvironmentCapabilities

# A new root folder holding the "container's" own folders and the host's programs, with no network but 127.0.0.1, and its own processes.
ENTER = r"""set -e; ip link set lo up; n=/mnt; mount -t tmpfs none $n
for d in usr etc dev; do mkdir $n/$d; mount --rbind /$d $n/$d; done
for l in bin sbin lib lib64; do [ ! -L /$l ] || cp -P /$l $n/$l; done
mkdir $n/proc; mount -t proc proc $n/proc
for d in "$1"/*; do b=$(basename "$d"); t=$n/$b; [ $b != usr_local ] || t=$n/usr/local; mkdir -p $t; mount --bind "$d" $t; done
exec /usr/sbin/chroot $n /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/root PYTHONPATH=/opt/site bash -c "cd '${3:-/app}'; $2"
"""


LOSE = "echo LOSE-THE-CONTAINER"                # a model that runs this loses its container for good


class FolderEnvironment(BaseEnvironment):
    """Starts from a copy of the folder $RSI_TEST_IMAGE, whose subfolders become /app, /opt, ... and usr_local /usr/local.
    {task} in its name stands for the task, so that every task can have its own."""
    lost = False

    @staticmethod
    def type():
        return "folder"

    @property
    def capabilities(self):
        return EnvironmentCapabilities(disable_internet=True)

    def _validate_definition(self):
        pass

    def check(self):
        if self.lost:
            raise RuntimeError("the container is gone")

    def at(self, path):
        self.check()
        p = self.root / str(path).lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    async def start(self, force_build):
        self.root = Path(tempfile.mkdtemp(prefix="rsi_box_"))
        shutil.copytree(os.environ["RSI_TEST_IMAGE"].replace("{task}", self.environment_name), self.root, dirs_exist_ok=True, symlinks=True)
        for d in ("logs/agent", "logs/verifier", "logs/artifacts", "tmp", "root"):
            (self.root / d).mkdir(parents=True, exist_ok=True)

    async def stop(self, delete):
        shutil.rmtree(self.root, ignore_errors=True)

    async def upload_file(self, source_path, target_path):
        shutil.copy(source_path, self.at(target_path))

    async def upload_dir(self, source_dir, target_dir):
        shutil.copytree(source_dir, self.at(target_dir), dirs_exist_ok=True)

    async def download_file(self, source_path, target_path):
        shutil.copy(self.at(source_path), target_path)

    async def download_dir(self, source_dir, target_dir):
        shutil.copytree(self.at(source_dir), target_dir, dirs_exist_ok=True)

    async def exec(self, command, cwd=None, env=None, timeout_sec=None, user=None):
        self.lost = self.lost or LOSE in command
        self.check()
        p = await asyncio.create_subprocess_exec("unshare", "-Urmn", "--pid", "--fork", "--kill-child", "bash", "-c", ENTER, "enter", str(self.root), command, cwd or self.task_env_config.workdir or "",
                                                 stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(p.communicate(), timeout_sec)
        except BaseException:
            p.kill()
            raise
        return ExecResult(stdout=out.decode(errors="replace"), stderr=err.decode(errors="replace"), return_code=p.returncode)


def bash(cmd):
    return f"Next step.\n\n```bash\n{cmd}\n```"


class FakeModel:
    """An OpenAI-compatible server. `scripts` maps a word in the task's instruction to a list of replies, of which the last one repeats.
    A number in it is an HTTP error code."""

    def __init__(self, scripts, key):
        self.scripts, self.key, self.requests = scripts, key, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append(body)
                script = next(v for k, v in outer.scripts.items() if k in body["messages"][1]["content"])
                turn = sum(m["role"] == "assistant" for m in body["messages"])
                reply = script[min(turn, len(script) - 1)]
                code = reply if isinstance(reply, int) else 200 if self.headers["Authorization"] == f"Bearer {outer.key}" else 401
                out = {"error": {"message": "no"}} if code != 200 else {
                    "choices": [{"message": {"role": "assistant", "content": reply, "reasoning": f"thought {turn}"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": sum(len(m["content"]) for m in body["messages"]) // 3, "completion_tokens": 100}}
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def seen(transcript):
    """Everything the model was shown and said, as one text."""
    return "\n".join(json.loads(l)["content"] for l in Path(transcript).read_text(encoding="utf-8").splitlines())


__all__ = ["LOSE", "FolderEnvironment", "FakeModel", "bash", "seen"]
