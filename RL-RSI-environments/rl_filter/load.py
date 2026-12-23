"""Read-only task loading. Only the files in READ are opened; *.enc payloads never are."""
import ast, hashlib, json, os, re, tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REQUIRED = ("task.toml", "instruction.md", "environment/Dockerfile", "tests/test.sh", "solution/solve.sh")
READ = REQUIRED + ("rsi_derived.json", "tests/config.json", "tests/expected.json", "environment/bug.patch")
DERIVATION = {"orig": "original", "hint": "hinted", "sib": "sibling_bug"}
HINT_MARK = "Hints from the issue discussion:"


def lineno(text, needle):
    """1-based line of needle; 0 when it (or the file) is absent."""
    i = text.find(needle) if needle else -1
    return text.count("\n", 0, i) + 1 if i >= 0 else 0


def as_list(v):
    """Benchmarks store test lists as a list, a JSON string or a Python-literal string."""
    if v is None or isinstance(v, list):
        return v or []
    if not v.strip():
        return []
    for parse in (json.loads, ast.literal_eval):
        try:
            x = parse(v)
            return x if isinstance(x, list) else [x]
        except (ValueError, SyntaxError):
            pass
    return [v.strip()]


class Task:
    def __init__(self, folder, manifest_row, in_registry):
        folder = Path(folder)
        self.id = folder.name
        self.manifest, self.in_registry = manifest_row, in_registry
        prefix, rest = self.id.split("-", 1)
        self.derivation = DERIVATION[prefix]
        self.benchmark = re.sub(r"-[0-9a-f]{10}$", "", rest)
        self.files, self.sha = {}, []
        for rel in READ:
            try:
                raw = (folder / rel).read_bytes()
            except FileNotFoundError:
                continue
            self.sha.append((f"{self.id}/{rel}", hashlib.sha256(raw).hexdigest()))
            self.files[rel] = raw.decode("utf-8", errors="replace").replace("\r\n", "\n")
        self.derived = self._json("rsi_derived.json")
        self.config = self._json("tests/config.json")
        self.expected = self._json("tests/expected.json")
        try:
            self.toml = tomllib.loads(self.text("task.toml"))
        except tomllib.TOMLDecodeError:
            self.toml = {}
        src = self.expected if self.derivation == "sibling_bug" else self.config
        self.f2p = as_list(src.get("fail_to_pass", src.get("FAIL_TO_PASS")))
        self.p2p = as_list(src.get("pass_to_pass", src.get("PASS_TO_PASS")))
        self.gold = self.config.get("patch") or ""
        self.test_patch = self.config.get("test_patch") or ""
        self.source_item = (manifest_row or {}).get("source_item") or self.derived.get("source_item") or ""
        env = self.toml.get("environment", {})
        self.offline = env.get("network_mode") == "no-network" or env.get("allow_internet") is False
        froms = re.findall(r"(?mi)^\s*FROM\s+(\S+)", self.text("environment/Dockerfile"))
        self.image = env.get("docker_image") or (froms[-1] if froms else "")
        self.image_file = "task.toml" if env.get("docker_image") else "environment/Dockerfile"
        ins = self.text("instruction.md")
        self.hint = ins.split(HINT_MARK, 1)[1] if self.derivation == "hinted" and HINT_MARK in ins else ""

    @property
    def group(self):
        return f"{self.benchmark}/{self.derivation}"

    @property
    def is_swe(self):
        return self.benchmark.startswith("swe-bench")

    def text(self, rel):
        return self.files.get(rel, "")

    def _json(self, rel):
        return json.loads(self.files[rel]) if rel in self.files else {}


def load_release(release, workers=16):
    """All tasks sorted by id, plus one sha256 over every input file read."""
    release = Path(release)
    reg_raw = (release / "harbor/registry.json").read_bytes()
    man_raw = (release / "derived_manifest.jsonl").read_bytes()
    names = {t["name"] for ds in json.loads(reg_raw) for t in ds["tasks"]}
    manifest = {r["task_id"]: r for r in map(json.loads, man_raw.decode("utf-8").splitlines()) if r}
    root = release / "harbor"
    ids = sorted(e.name for e in os.scandir(root) if e.is_dir())
    with ThreadPoolExecutor(workers) as ex:          # map() keeps input order, so output is deterministic
        tasks = list(ex.map(lambda t: Task(root / t, manifest.get(t), t in names), ids))
    h = hashlib.sha256()
    for name, raw in (("harbor/registry.json", reg_raw), ("derived_manifest.jsonl", man_raw)):
        h.update(f"{name} {hashlib.sha256(raw).hexdigest()}\n".encode())
    for t in tasks:
        for rel, digest in t.sha:
            h.update(f"{rel} {digest}\n".encode())
    return tasks, h.hexdigest()
