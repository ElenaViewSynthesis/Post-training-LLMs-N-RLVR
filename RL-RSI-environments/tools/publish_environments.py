"""Bring the published environments up to date with out/: the folder environments/ in a clone of the GitHub repo.

  python tools/publish_environments.py --repo <clone>/RL-RSI-environments --check      # only says what is out of date; exit code 1 if anything is
  python tools/publish_environments.py --repo <clone>/RL-RSI-environments              # updates the folder and stages the changes

It never commits or pushes: look at the result with `git status` and do that yourself. README.md in the folder is written by hand;
the tool only says when its numbers are no longer right.

  ready/harbor/      the tasks in out/READY_RESULTS.csv from out/ready, made by `rl_filter pack`: as they were checked, with the upstream
                     fix hidden from the agent
  ready/verifiers/   their copies for the `verifiers` library, made by tools/run_verifiers.py --release out/ready --prepare-only
  original/          out/release before filtering and hardening. A build made on Windows has Windows line endings, so the upstream
                     bytes and executable flags are restored from the benchmark clones in bench/
  index.csv          one row per task: status, why it isn't READY, folders

It refuses to publish a READY task that changed since its checks, is listed as flaky or shows the agent the fix, a `verifiers` copy that
doesn't match its task, and files with API keys or this computer's user name in a path.
"""
import argparse, collections, csv, hashlib, io, json, os, re, subprocess, sys, tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
from rl_filter.harden import HIDE_HISTORY, packed_files  # noqa: E402
from run_plan import task_sha  # noqa: E402

FOLDER = "environments"
ATTRIBUTES = b"# Keep every byte: some tests depend on line endings, and Windows checkouts would break the shell scripts.\n* -text\n"
KEYS = re.compile(rb"\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_\w{60,}|\bsk-(?:ant-|proj-|or-v1-)?[A-Za-z0-9_-]{32,}|\bxox[abprs]-[A-Za-z0-9-]{20,}"
                  rb"|\bAIza[0-9A-Za-z_-]{35}\b|\bhf_[A-Za-z0-9]{34}\b|\bglpat-[\w-]{20}\b|\b[sr]k_live_[0-9a-zA-Z]{20,}|\bnpm_[A-Za-z0-9]{36}\b|-----BEGIN [A-Z ]*PRIVATE KEY")
KEY_PARTS = (b"AKIA", b"ghp_", b"gho_", b"ghu_", b"ghs_", b"ghr_", b"github_pat_", b"sk-", b"xox", b"AIza", b"hf_", b"glpat-", b"k_live_", b"npm_", b"PRIVATE KEY")      # one of these is in every key: much faster to look for
unix = lambda b: b.replace(b"\r\n", b"\n")
sha256 = lambda b: hashlib.sha256(b).hexdigest()
blob_sha = lambda b: hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def git(repo, *args, data=None):
    p = subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})
    if p.returncode:
        sys.exit(f"git {args[0]} failed in {repo}: {p.stderr.decode(errors='replace').strip()[-800:]}")
    return p.stdout


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


class Upstream:
    """What the benchmark clones in bench/ know: the exact bytes of files with carriage returns, and which files are executable."""

    def __init__(self):
        self.exact, self.executable, self.blobs = {}, set(), set()
        for d in json.loads((ROOT / "bench/sources.json").read_text(encoding="utf-8"))["datasets"]:
            for commit, path in (d.get("roots") or {d.get("commit"): d["root"]}).items():
                self.read(ROOT / "bench" / PureWindowsPath(path).name, commit)

    def read(self, repo, commit):
        sparse = subprocess.run(["git", "-C", str(repo), "sparse-checkout", "list"], capture_output=True, text=True)       # fails if everything is checked out
        folders = [x.strip("/") for x in sparse.stdout.split("\n") if x.strip("/")] if sparse.returncode == 0 else []
        modes = collections.defaultdict(set)
        for line in git(repo, "ls-tree", "-r", commit, "--", *folders).splitlines():
            mode, _, sha = line.split(b"\t")[0].split()
            modes[sha].add(mode)
        out, i = git(repo, "cat-file", "--batch", data=b"\n".join(modes) + b"\n"), 0
        while i < len(out):
            end = out.index(b"\n", i)
            sha, _, size = out[i:end].split()
            body = out[end + 1:end + 1 + int(size)]
            i = end + 2 + int(size)
            self.blobs.add(sha.decode())
            if b"100755" in modes[sha]:
                self.executable.add(sha256(unix(body)))
            if b"\r" in body:
                self.exact[sha256(unix(body))] = body

    def restore(self, body):
        return body if b"\0" in body else self.exact.get(sha256(unix(body)), unix(body))


def ready_tasks():
    """The rows of READY_RESULTS.csv, once it is certain that each folder in out/ready is what was checked plus the hidden fix."""
    with open(ROOT / "out/READY_RESULTS.csv", encoding="utf-8", newline="") as f:
        ready = {r["task_id"]: r for r in csv.DictReader(f) if r["status"] == "READY"}
    flaky, wrong = tomllib.loads((ROOT / "rl_filter/config.toml").read_text(encoding="utf-8"))["scope"]["flaky_tasks"], []
    decided = {}
    for tid, r in ready.items():
        folder = ROOT / r["folder"]
        release = folder.parts[-3]
        r["packed"], r["verifiers"] = ROOT / "out/ready/harbor" / tid, ROOT / "out/ready_verifiers/tasks_published" / tid
        if release not in decided:
            decided[release] = {x["task_id"]: x["status"] for x in rows(ROOT / f"out/{release}_dynamic/decisions.jsonl")}
        record = ROOT / f"out/{release}_jobs_modal/{tid}.D2.oracle/rl_filter_run.json"
        files = lambda d: {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}
        but_toml = lambda d: {k: v for k, v in files(d).items() if k != "task.toml"}
        if tid in flaky:
            wrong.append(f"{tid}: listed as flaky")
        elif decided[release].get(tid) != "READY":
            wrong.append(f"{tid}: not READY in out/{release}_dynamic")
        elif not record.exists() or json.loads(record.read_text(encoding="utf-8")).get("task_sha256") != task_sha(folder):
            wrong.append(f"{tid}: changed since it was checked")
        elif files(r["packed"]) != packed_files(folder):
            wrong.append(f"{tid}: missing or out of date in out/ready; make that folder again with rl_filter pack")
        elif but_toml(r["packed"]) != but_toml(r["verifiers"]) or json.dumps(HIDE_HISTORY)[1:-1] not in (r["verifiers"] / "task.toml").read_text(encoding="utf-8"):
            wrong.append(f"{tid}: its copy for verifiers is missing or out of date; make it again with tools/run_verifiers.py --release out/ready --prepare-only")
    if wrong:
        sys.exit("not published:\n  " + "\n  ".join(wrong))
    return ready


def index(ready):
    """index.csv. For tasks that aren't READY: the filter's status, unless a container check of a hardened copy settled it."""
    failed = {x["task_id"]: [f["reason"] for f in x["dynamic"]["failures"] if f["status"] == "REJECT"]
              for d in sorted((ROOT / "out").glob("*_dynamic")) for x in rows(d / "decisions.jsonl") if x["status"] == "REJECT" and "dynamic" in x and x["task_id"] not in ready}
    table = []
    for d in sorted(rows(ROOT / "out/rl_filter/decisions.jsonl"), key=lambda d: d["task_id"]):
        tid, r = d["task_id"], ready.get(d["task_id"])
        config = ROOT / "out/release/harbor" / tid / "tests/config.json"
        status, why = ("READY", "") if r else (d["status"], " ".join(f["id"] for f in d["rules_fired"] if f["blocking"]))
        if status == "CANDIDATE":
            status, why = ("REJECT", " ".join(failed[tid])) if failed.get(tid) else (status, "not checked in containers yet")
        image = re.search(r"(?m)^FROM\s+(\S+)", (ROOT / r["folder"] / "environment/Dockerfile").read_text(encoding="utf-8"))[1] if r else d["metrics"]["image"]
        original = f"{FOLDER}/original/harbor/{tid}"
        table.append({"task_id": tid, "status": status, "benchmark": d["source_benchmark"], "derivation": d["derivation"],
                      "repo": r["repo"] if r else json.loads(config.read_text(encoding="utf-8")).get("repo", "").lower() if config.exists() else "", "source_item": d["source_item"],
                      **{k: r[k] if r else "" for k in ("test_tool", "required_tests", "grader_version")}, "image": image, "why_not_ready": why,
                      "folder": f"{FOLDER}/ready/harbor/{tid}" if r else original, "verifiers_folder": f"{FOLDER}/ready/verifiers/{tid}" if r else "", "original_folder": original})
    out = io.StringIO()
    w = csv.DictWriter(out, list(table[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(table)
    return out.getvalue().encode(), collections.Counter(r["status"] for r in table)


def wanted(ready, table):
    """{path in the folder: (mode, git's hash of the content, function that returns the content)}"""
    upstream, release, sources = Upstream(), ROOT / "out/release", []
    for tid, r in ready.items():
        for kind, d in (("harbor", r["packed"]), ("verifiers", r["verifiers"])):
            sources += [(f"ready/{kind}/{tid}/{p.relative_to(d).as_posix()}", p, False) for p in d.rglob("*") if p.is_file()]
    sources += [(f"original/{p.relative_to(release).as_posix()}", p, True) for p in (release / "harbor").rglob("*") if p.is_file()]
    sources += [(f"original/{n}", release / n, True) for n in ("DATASHEET.md", "CANARY.txt", "derived_manifest.jsonl")]
    # A path with this computer's user name, as in C:\Users\<name> or /home/<name>
    user = Path.home().name.encode()
    home = re.compile(rb"(?:Users|home)(?:/|\\{1,4})" + re.escape(user) + rb"\b", re.I)

    def look(source):
        path, file, restore = source
        content = lambda: upstream.restore(file.read_bytes()) if restore else file.read_bytes()
        body = content()
        sha = blob_sha(body)
        leak = sha not in upstream.blobs and (any(k in body for k in KEY_PARTS) and KEYS.search(body) or user.lower() in body.lower() and home.search(body))
        return path, "100755" if path.endswith(".sh") or sha256(unix(body)) in upstream.executable else "100644", sha, content, leak
    with ThreadPoolExecutor(16) as ex:
        found = list(ex.map(look, sources))
    if leaks := [f"{path}: {leak[0][:12].decode(errors='replace')}..." for path, _, _, _, leak in found if leak]:
        sys.exit("not published, API key or user name found:\n  " + "\n  ".join(leaks[:20]))
    files = {path: (mode, sha, content) for path, mode, sha, content, _ in found}
    return files | {name: ("100644", blob_sha(body), lambda body=body: body) for name, body in (("index.csv", table), (".gitattributes", ATTRIBUTES))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, type=Path, help="the RL-RSI-environments folder of the clone")
    ap.add_argument("--check", action="store_true", help="change nothing, only say what is out of date")
    a = ap.parse_args()
    folder = a.repo / FOLDER
    if not (a.repo / "rl_filter").is_dir():
        sys.exit(f"{a.repo} is not the project folder of the clone")
    if git(a.repo, "status", "--porcelain", "--", FOLDER).strip():       # what is committed can always be brought back
        sys.exit(f"{folder} has changes that are not committed: commit or undo them first")
    ready = ready_tasks()
    table, count = index(ready)
    new = wanted(ready, table)
    now = {}
    for line in git(a.repo, "ls-files", "-s", "-z", "--", FOLDER).decode().split("\0"):
        if line:
            meta, path = line.split("\t", 1)
            now[path.removeprefix(FOLDER + "/")] = tuple(meta.split()[:2])
    write = {p for p, (mode, sha, _) in new.items() if now.get(p) != (mode, sha)}
    gone = set(now) - set(new) - {"README.md"}
    part = lambda p: "/".join(p.split("/")[:2]) if p.count("/") > 1 else p
    for name, paths in (("new", write - set(now)), ("changed", write & set(now)), ("removed", gone)):
        for k, n in sorted(collections.Counter(map(part, paths)).items()):
            print(f"{name}: {n} files in {k}" if "/" in k and k not in paths else f"{name}: {k}")
    readme = (folder / "README.md").read_text(encoding="utf-8") if (folder / "README.md").exists() else ""
    old = [f"{s} is {n}, now {count[s]}" for s, n in re.findall(r"(?m)^\| (READY|CANDIDATE|HOLD|REJECT) \| ([\d,]+) \|", readme) if int(n.replace(",", "")) != count[s]]
    if old:
        print(f"{FOLDER}/README.md is out of date: " + "; ".join(old))
    print(f"{len(ready)} READY tasks, {sum(count.values())} in all, {len(new)} files")
    if not write and not gone:
        return print("up to date") if not old else sys.exit(1)
    if a.check:
        sys.exit(1)
    for p in sorted(write):
        (folder / p).parent.mkdir(parents=True, exist_ok=True)
        (folder / p).write_bytes(new[p][2]())
        (folder / p).chmod(int(new[p][0][-3:], 8))
    for p in gone:
        (folder / p).unlink()
        for d in (folder / p).parents:                      # folders that are empty now
            if d == folder or any(d.iterdir()):
                break
            d.rmdir()
    if write:                                               # straight into the index: exact bytes, no .gitignore, and flags that Windows doesn't have
        git(a.repo, "hash-object", "-w", "--no-filters", "--stdin-paths", data="".join(f"{(folder / p).resolve().as_posix()}\n" for p in sorted(write)).encode())
    top = git(a.repo, "rev-parse", "--show-prefix").decode().strip() + FOLDER
    git(a.repo, "update-index", "--index-info", data="".join([*(f"{new[p][0]} {new[p][1]}\t{top}/{p}\n" for p in sorted(write)), *(f"0 {'0' * 40}\t{top}/{p}\n" for p in sorted(gone))]).encode())
    subprocess.run(["git", "-C", str(a.repo), "update-index", "-q", "--refresh"], capture_output=True)
    print(f"staged in {a.repo}; nothing is committed or pushed")


if __name__ == "__main__":
    main()
