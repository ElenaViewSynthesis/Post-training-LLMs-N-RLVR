#!/usr/bin/env bash
# Build and push the per-task images named in an exported Harbor dataset's images.json, so
# verifiers' HarborTaskset (prime-rl) can pull them. Requires docker login to the registry.
#   bash scripts/build_push_images.sh harbor_out/images.json [parallelism]
set -euo pipefail
manifest="${1:?path to images.json}"
par="${2:-4}"
python3 - "$manifest" <<'PY' | xargs -P "$par" -n 2 bash -c 'docker build -q -t "$1" "$0/environment" >/dev/null && docker push -q "$1" && echo "pushed $1"'
import json, sys
for row in json.load(open(sys.argv[1])):
    print(row["task_dir"], row["image"])
PY
