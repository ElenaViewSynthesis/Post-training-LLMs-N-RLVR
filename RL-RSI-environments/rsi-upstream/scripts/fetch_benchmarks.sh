#!/usr/bin/env bash
# Fetch exactly the benchmark task dirs that Harbor's registry pins, plus RSIBench-Data's selection
# manifests (they define the holdout), and write sources.json for `rsi-upstream bench-derive`.
#
#   scripts/fetch_benchmarks.sh /data/bench            # ~1.6K task dirs, sparse + blobless clones
#   rsi-upstream bench-derive --sources /data/bench/sources.json --out out/release
#
# Pins (override with env vars): the Harbor registry commit decides which harbor-datasets commits are used.
set -euo pipefail
DEST=$(mkdir -p "${1:?usage: fetch_benchmarks.sh DEST}" && cd "$1" && pwd)
HARBOR_COMMIT=${HARBOR_COMMIT:-b5c037049787823c6cd68e804bc84197916e56a7}
RSIBENCH_COMMIT=${RSIBENCH_COMMIT:-4c807610243e7b481d382c5ed360c71c79a22f61}
TB2_COMMIT=${TB2_COMMIT:-69671fbaac6d67a7ef0dfec016cc38a64ef7a77c}
SWEV_COMMIT=86723674f04e4209ac479d0fb75d9d9f44b4377e
SWEPRO_COMMIT=c8e8f3fac7097accaacf261d74c3d6f441de45b1
SWEML_COMMITS="61366953049fd63a7dff54f67193bf39f5d1cde6 19fb29e2b4d1e24615f620541b1a91461c00f5c5"

sparse() {  # sparse URL COMMIT DIR [PATH...]   (no PATH = whole tree)
  local url=$1 commit=$2 dir=$3; shift 3
  if [ ! -d "$dir/.git" ]; then git init -q "$dir"; git -C "$dir" remote add origin "$url"; fi
  if [ $# -gt 0 ]; then git -C "$dir" sparse-checkout set --no-cone "$@"; fi
  git -C "$dir" fetch -q --depth 1 --filter=blob:none origin "$commit"
  git -C "$dir" -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
  [ "$(git -C "$dir" rev-parse HEAD)" = "$commit" ] || { echo "commit mismatch in $dir" >&2; exit 1; }
  echo "  $dir @ ${commit:0:12}"
}

cd "$DEST"
echo "fetching into $DEST"
sparse https://github.com/laude-institute/harbor.git "$HARBOR_COMMIT" harbor /registry.json
sparse https://github.com/evolvent-ai/rsibench-data.git "$RSIBENCH_COMMIT" rsibench-data \
  '/benchmarks/*/datasets/*/selection_manifest.json' /LICENSE /README.md
sparse https://github.com/laude-institute/terminal-bench-2.git "$TB2_COMMIT" terminal-bench-2
HD=https://github.com/laude-institute/harbor-datasets.git
sparse "$HD" "$SWEV_COMMIT" hd-swebench-verified /datasets/swebench-verified/
sparse "$HD" "$SWEPRO_COMMIT" hd-swebenchpro /datasets/swebenchpro/
for c in $SWEML_COMMITS; do sparse "$HD" "$c" "hd-swebench-multilingual-${c:0:8}" /datasets/swebench_multilingual/; done

python3 -I - "$DEST" "$TB2_COMMIT" $SWEML_COMMITS <<'EOF'
import json, sys
from pathlib import Path
dest, tb2, *ml = sys.argv[1:]
d = Path(dest)
sources = {
    "registry": str(d / "harbor/registry.json"),
    "rsibench_root": str(d / "rsibench-data"),
    "datasets": [
        {"benchmark": "swe-bench-verified", "registry_name": "swebench-verified", "version": "1.0",
         "roots": {"86723674f04e4209ac479d0fb75d9d9f44b4377e": str(d / "hd-swebench-verified")}},
        {"benchmark": "swe-bench-pro", "registry_name": "swebenchpro", "version": "1.0",
         "roots": {"c8e8f3fac7097accaacf261d74c3d6f441de45b1": str(d / "hd-swebenchpro")}},
        {"benchmark": "swe-bench-multilingual", "registry_name": "swebench_multilingual", "version": "1.0",
         "roots": {c: str(d / f"hd-swebench-multilingual-{c[:8]}") for c in ml}},
        {"benchmark": "terminal-bench-2", "root": str(d / "terminal-bench-2"), "commit": tb2},
    ],
}
(d / "sources.json").write_text(json.dumps(sources, indent=1))
print(f"wrote {d / 'sources.json'}")
EOF
