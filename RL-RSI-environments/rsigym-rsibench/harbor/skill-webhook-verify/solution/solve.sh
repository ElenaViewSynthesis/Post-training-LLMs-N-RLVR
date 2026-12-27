#!/bin/bash
set -euo pipefail
cd /home/user/gateway
cat docs/signing.md verify.py
python3 - <<'PY'
from pathlib import Path
p = Path("verify.py")
s = p.read_text()
start, end = s.index("def parse(header):"), s.index("def main():")
p.write_text(s[:start] + '''def parse(header):
    """(sent, key id, signatures), or None if the header is malformed."""
    found = {"t": [], "k": [], "v1": []}
    for pair in header.split(","):
        name, _, value = pair.partition("=")
        if name in found:
            found[name].append(value)
    if len(found["t"]) != 1 or len(found["k"]) != 1 or not found["v1"]:
        return None
    sent = found["t"][0]
    if not (sent.isascii() and sent.isdigit()):
        return None
    return sent, found["k"][0], found["v1"]


def sign(secret, delivery_id, sent, body):
    return hmac.new(secret.encode(), f"{delivery_id}.{sent}.".encode() + body, hashlib.sha256).hexdigest()


def check(delivery, keys, seen):
    header = parse(delivery["signature"])
    if header is None:
        return "malformed"
    text, key_id, signatures = header
    sent, key = int(text), keys.get(key_id)
    if key is None or sent < key["valid_from"] or (key["valid_until"] is not None and sent >= key["valid_until"]):
        return "unknown_key"
    right = sign(key["secret"], delivery["id"], text, base64.b64decode(delivery["body"]))
    if not any(hmac.compare_digest(right.encode(), s.encode()) for s in signatures):
        return "bad_signature"
    if abs(delivery["received"] - sent) > TOLERANCE:
        return "stale"
    if delivery["id"] in seen:
        return "replayed"
    seen.add(delivery["id"])
    return "ok"


''' + s[end:])
PY
python3 verify.py deliveries.jsonl keys.json | tee /tmp/verdicts.txt
python3 - <<'PY'
import base64, json
verdicts = [l.split() for l in open("/tmp/verdicts.txt")]
rows = [json.loads(l) for l in open("deliveries.jsonl")]
cents = sum(json.loads(base64.b64decode(r["body"]))["amount_cents"] for r, (_, v) in zip(rows, verdicts) if v == "ok")
json.dump({"verdicts": [{"id": i, "verdict": v} for i, v in verdicts], "accepted_cents": cents}, open("audit.json", "w"), indent=1)
PY
cat audit.json
