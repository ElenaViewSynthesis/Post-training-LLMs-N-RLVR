"""A container for `verifiers` without Docker: a copy of a folder, seen through Linux user namespaces. For tests only.

It has a single user, so the grader can't lock the agent's programs out: only real containers show that. It shares the network of
the machine, because the agent has to reach the fake model."""
import asyncio, shutil, tempfile
from pathlib import Path
from typing import ClassVar

from verifiers.v1.configs.runtime import CustomRuntimeConfig, NetworkPolicyConfig
from verifiers.v1.errors import SandboxError
from verifiers.v1.runtimes import RuntimeBackend
from verifiers.v1.runtimes.backends.custom import CustomRuntimeInfo
from verifiers.v1.runtimes.backends.subprocess import SubprocessProcess
from verifiers.v1.runtimes.base import ProgramResult

# $1 is the folder, $2 the folder to work in; the rest is the program. A file .also can name more folders of the machine to show. Its parent stays, so that it can be killed like in a container.
ENTER = r"""set -e; n=$1 work=$2; shift 2; mkdir -p $n/usr $n/etc $n/dev $n/proc
for d in usr etc dev; do mount --rbind /$d $n/$d; done
for l in bin sbin lib lib64; do [ ! -L /$l ] || [ -L $n/$l ] || cp -P /$l $n/$l; done
mount -t proc proc $n/proc; mount --bind $n/usr_local $n/usr/local
[ ! -e $n/.also ] || while read from to; do mkdir -p $n$to; mount --rbind $from $n$to; done < $n/.also
/usr/sbin/chroot $n /usr/bin/bash -c 'cd "$0" && exec "$@"' "$work" "$@"; exit $?"""


class FolderConfig(CustomRuntimeConfig, NetworkPolicyConfig):
    image: str = ""
    workdir: str | None = None


class FolderBox(RuntimeBackend):
    config_class = FolderConfig
    is_local: ClassVar[bool] = True
    SUPPORTS_TASK_IMAGES: ClassVar[bool] = True

    def __init__(self, config, name=None):
        super().__init__(name)
        self.config, self.info, self.root = config, CustomRuntimeInfo(**config.model_dump()), None

    async def start(self):
        self.root = Path(tempfile.mkdtemp(prefix="rsi_box_"))
        await asyncio.to_thread(shutil.copytree, self.config.image, self.root, dirs_exist_ok=True, symlinks=True)

    def cleanup(self):
        if self.root:
            shutil.rmtree(self.root, ignore_errors=True)

    def at(self, path):
        if (self.root / "home/user/LOSE-THE-CONTAINER").exists():       # a test asks for a lost machine this way
            raise SandboxError("the container is gone")
        p = Path(self.config.workdir or "/home/user") / path
        return self.root / ("usr_local/" + str(p)[11:] if str(p).startswith("/usr/local/") else str(p).lstrip("/"))

    async def exec(self, runtime, argv, env):
        self.at("/")
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/root", "TAR_OPTIONS": "--no-same-owner", **runtime.process_env(env)}
        return SubprocessProcess(await asyncio.create_subprocess_exec(
            "/usr/bin/unshare", "-Urm", "--pid", "--fork", "--kill-child", "/usr/bin/bash", "-c", ENTER, "enter", str(self.root), self.config.workdir or "/home/user", *argv,
            env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True))

    async def run(self, runtime, argv, env):
        p = (await self.exec(runtime, argv, env))._process
        try:
            out, err = await p.communicate()
        finally:
            if p.returncode is None:
                p.kill()
        self.at("/")
        return ProgramResult(p.returncode, out.decode(errors="replace"), err.decode(errors="replace"))

    async def write(self, runtime, path, data):
        p = self.at(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
