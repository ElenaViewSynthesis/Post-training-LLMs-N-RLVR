"""Sandbox protocol plus local (unsafe, for tests), Docker and Modal backends."""

from __future__ import annotations

import base64
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol


@dataclass
class ExecResult:
    returncode: int
    output: str          # stdout and stderr, interleaved by the shell (2>&1)
    timed_out: bool = False


class Sandbox(Protocol):
    workdir: str

    def exec(self, cmd: str, timeout: int = 180, workdir: str | None = None) -> ExecResult: ...
    def write_file(self, path: str, content: str) -> None: ...
    def read_file(self, path: str) -> str: ...
    def close(self) -> None: ...


SandboxFactory = Callable[[dict[str, Any]], Sandbox]   # environment spec -> live sandbox


def _wrap(cmd: str, timeout: int, workdir: str) -> list[str]:
    # `exec 2>&1` first: stderr of every line is interleaved into stdout in order (backends read stdout).
    script = f"exec 2>&1\ncd {shlex.quote(workdir)} 2>/dev/null || true\n{cmd}"
    return ["timeout", "-k", "5", f"{timeout}s", "bash", "-c", script]


# --------------------------------------------------------------------------- local


class LocalSandbox:
    """Runs commands on the host in a private copy of a directory. NOT isolated.

    For unit tests and laptop smoke runs only; it refuses to start unless allow_unsafe=True.
    Paths under `virtual_root` (default "/testbed") are rewritten to the private copy.
    """

    def __init__(self, source_dir: str | Path | None = None, *, allow_unsafe: bool = False,
                 virtual_root: str = "/testbed", env: dict[str, str] | None = None,
                 map_roots: tuple[str, ...] = ("/tests", "/logs")) -> None:
        if not allow_unsafe:
            raise PermissionError("LocalSandbox runs model commands on the host; pass allow_unsafe=True "
                                  "only for trusted scripted tests. Use docker or modal for real rollouts.")
        self._tmp = Path(tempfile.mkdtemp(prefix="rsi_sb_"))
        self.root = self._tmp / "work"
        if source_dir:
            shutil.copytree(source_dir, self.root, symlinks=True)
        else:
            self.root.mkdir(parents=True)
        self.virtual_root = virtual_root
        self.workdir = str(self.root)
        self.tmp = self._tmp / "tmp"
        self.tmp.mkdir()
        self.env = {**os.environ, **(env or {})}
        # Harbor scripts use /tests and /logs/verifier: map them into the private dir, never the host root.
        self._roots = {r: self._tmp / "roots" / r.strip("/") for r in map_roots if r != virtual_root}
        for d in self._roots.values():
            d.mkdir(parents=True, exist_ok=True)
        self._roots_re = (re.compile(r"(?<![\w./-])(" + "|".join(map(re.escape, self._roots)) + r")(?![\w.-])")
                          if self._roots else None)
        # Host paths that happen to live under /tmp (this sandbox, the interpreter, the source) stay as they are.
        hosts = [sys.prefix, sys.base_prefix, str(Path(sys.executable).parent)] + ([str(source_dir)] if source_dir else [])
        keep = {str(self._tmp)} | {str(Path(x).resolve()) for x in hosts} | {os.path.abspath(x) for x in hosts} | set(hosts)
        keep_rel = sorted({k[len("/tmp/"):] for k in keep if k.startswith("/tmp/")}, key=len, reverse=True)
        self._tmp_re = re.compile(r"(?<![\w./-])/tmp/" + (r"(?!(?:" + "|".join(map(re.escape, keep_rel)) + r")(?:/|\b))"
                                                           if keep_rel else ""))

    def _map(self, s: str) -> str:
        # Private /tmp so parallel local sandboxes do not share scratch files.
        s = self._tmp_re.sub(lambda m: f"{self.tmp}/", s)
        if self.virtual_root:
            s = s.replace(self.virtual_root, str(self.root))
        return self._roots_re.sub(lambda m: str(self._roots[m.group(1)]), s) if self._roots_re else s

    def exec(self, cmd: str, timeout: int = 180, workdir: str | None = None) -> ExecResult:
        wd = self._map(workdir) if workdir else self.workdir
        p = subprocess.run(_wrap(self._map(cmd), timeout, wd), capture_output=True, text=True,
                           errors="replace", env=self.env)
        return ExecResult(p.returncode, p.stdout + p.stderr, p.returncode == 124)

    def write_file(self, path: str, content: str) -> None:
        p = Path(self._map(path))
        p = p if p.is_absolute() else self.root / p
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix in {".py", ".sh"} and (str(p).startswith(str(self.tmp))
                                           or any(str(p).startswith(str(d)) for d in self._roots.values())):
            content = self._map(content)   # verifier/setup scripts refer to virtual paths too
        p.write_text(content)

    def read_file(self, path: str) -> str:
        p = Path(self._map(path))
        p = p if p.is_absolute() else self.root / p
        return p.read_text(errors="replace")

    def close(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)


# --------------------------------------------------------------------------- docker


class DockerSandbox:
    """One container per sandbox: `docker run -d IMAGE sleep infinity` + `docker exec`."""

    def __init__(self, image: str, *, workdir: str = "/testbed", network: bool = False,
                 cpus: float | None = None, memory_mb: int | None = None) -> None:
        self.workdir = workdir
        self.name = f"rsi-{uuid.uuid4().hex[:12]}"
        args = ["docker", "run", "-d", "--rm", "--name", self.name, "-w", workdir]
        if not network:
            args += ["--network", "none"]
        if cpus:
            args += ["--cpus", str(cpus)]
        if memory_mb:
            args += ["--memory", f"{memory_mb}m"]
        subprocess.run(args + [image, "sleep", "infinity"], check=True, capture_output=True)

    def exec(self, cmd: str, timeout: int = 180, workdir: str | None = None) -> ExecResult:
        p = subprocess.run(["docker", "exec", self.name, *_wrap(cmd, timeout, workdir or self.workdir)],
                           capture_output=True, text=True, errors="replace")
        return ExecResult(p.returncode, p.stdout + p.stderr, p.returncode == 124)

    def write_file(self, path: str, content: str) -> None:
        q = shlex.quote(path)
        subprocess.run(["docker", "exec", "-i", self.name, "bash", "-c", f"mkdir -p \"$(dirname {q})\" && cat > {q}"],
                       input=content, text=True, check=True, capture_output=True)

    def read_file(self, path: str) -> str:
        return subprocess.run(["docker", "exec", self.name, "cat", path], capture_output=True, text=True,
                              errors="replace", check=True).stdout

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)


# --------------------------------------------------------------------------- modal


class ModalSandbox:
    """A Modal Sandbox (gVisor). Image from a registry tag or a Dockerfile; network blocked by default."""

    def __init__(self, image: str | None = None, *, dockerfile: str | None = None, context_dir: str | None = None,
                 workdir: str = "/testbed", app_name: str = "rsi-upstream-sandboxes", timeout: int = 3600,
                 cpu: float = 2.0, memory_mb: int = 4096, block_network: bool = True,
                 apt: list[str] | None = None, pip: list[str] | None = None, run: list[str] | None = None) -> None:
        import modal  # optional dependency

        if dockerfile:
            img = modal.Image.from_dockerfile(dockerfile, context_dir=context_dir)
        elif image:
            img = modal.Image.from_registry(image, add_python="3.12" if image.startswith(("ubuntu", "debian")) else None)
        else:
            raise ValueError("ModalSandbox needs an image tag or a Dockerfile")
        if apt:
            img = img.apt_install(*apt)      # baked at build time: sandboxes run with the network blocked
        if pip:
            img = img.pip_install(*pip)
        if run:
            img = img.run_commands(*run)    # e.g. install pytest into an official image's conda env
        app = modal.App.lookup(app_name, create_if_missing=True)
        self.workdir = workdir
        self._sb = modal.Sandbox.create("sleep", "infinity", app=app, image=img, timeout=timeout,
                                        cpu=cpu, memory=memory_mb, block_network=block_network)

    def exec(self, cmd: str, timeout: int = 180, workdir: str | None = None) -> ExecResult:
        p = self._sb.exec(*_wrap(cmd, timeout, workdir or self.workdir), timeout=timeout + 30)
        out = p.stdout.read()
        p.wait()
        rc = p.returncode if p.returncode is not None else -1
        return ExecResult(rc, out, rc == 124)

    def write_file(self, path: str, content: str) -> None:
        q = shlex.quote(path)
        b64 = base64.b64encode(content.encode()).decode()
        p = self._sb.exec("bash", "-c", f"mkdir -p \"$(dirname {q})\" && base64 -d > {q}")
        p.stdin.write(b64)
        p.stdin.write_eof()
        p.stdin.drain()
        p.wait()
        if p.returncode != 0:
            raise RuntimeError(f"write_file({path}) failed: {p.stderr.read()}")

    def read_file(self, path: str) -> str:
        p = self._sb.exec("cat", path)
        out = p.stdout.read()
        p.wait()
        return out

    def close(self) -> None:
        self._sb.terminate()


def make_factory(kind: str, **opts: Any) -> SandboxFactory:
    """Factory taking a TaskBundle.environment dict: {"image", "dockerfile", "context_dir", "workdir", ...}."""

    def factory(env: dict[str, Any]) -> Sandbox:
        wd = env.get("workdir", "/testbed")
        if kind == "local":
            return LocalSandbox(env.get("local_dir"), allow_unsafe=opts.get("allow_unsafe", False),
                                virtual_root=wd)
        if kind == "docker":
            return DockerSandbox(env["image"], workdir=wd, network=env.get("network", opts.get("network", False)))
        if kind == "modal":
            return ModalSandbox(env.get("image"), dockerfile=env.get("dockerfile_path"), context_dir=env.get("context_dir"),
                                workdir=wd, block_network=not env.get("network", opts.get("network", False)),
                                cpu=opts.get("cpu", 2.0), memory_mb=opts.get("memory_mb", 4096),
                                apt=env.get("apt"), pip=env.get("pip"), run=env.get("run"))
        raise ValueError(f"unknown sandbox kind {kind!r}")

    return factory
