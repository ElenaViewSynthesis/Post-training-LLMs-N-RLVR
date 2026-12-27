mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/gateway
mkdir -p /home/user/gateway/docs
cd /home/user/gateway
cat > docs/signing.md <<'MD'
# Signed deliveries

`deliveries.jsonl` has one delivery per line, in the order in which they arrived:

- `id`: the id of the delivery. A sender that gets no answer sends the same delivery again under the same id.
- `received`: when it arrived, in Unix seconds
- `signature`: the signature header
- `body`: the body as it arrived, in base64

## The header

The header is a list of `name=value` pairs, separated by commas, in any order:

- `t`: when it was sent, in Unix seconds, digits only
- `k`: the id of the key
- `v1`: a signature in lower-case hex. There can be several.

Pairs with other names are ignored. `t` and `k` have to be there exactly once, `v1` at least once.

## The signature

A signature is the HMAC-SHA256 over the id, a dot, the value of `t`, a dot and the body. The body is taken byte for byte as it arrived: it is not always JSON, and written differently it has a different signature. The key is the secret of `k` in `keys.json`, as UTF-8.

While we change the way we sign, senders put several `v1` in one header. One that is right is enough.

## Keys

A key counts for deliveries sent from `valid_from` on and before `valid_until`. If `valid_until` is `null`, it has no end.

## Verdicts

The first of these that applies:

1. `malformed`: the header doesn't have the form above
2. `unknown_key`: the key isn't in `keys.json`, or didn't count when the delivery was sent
3. `bad_signature`: no signature is right
4. `stale`: sent and received are more than 300 seconds apart, whichever came first
5. `replayed`: a delivery with this id has been accepted before
6. `ok`: accepted
MD
cat > verify.py <<'PY'
#!/usr/bin/env python3
"""verify.py <deliveries.jsonl> <keys.json>: prints one line "<id> <verdict>" per delivery, see docs/signing.md."""
import base64
import hashlib
import hmac
import json
import sys

TOLERANCE = 300


def parse(header):
    return dict(pair.split("=", 1) for pair in header.split(",") if "=" in pair)


def sign(secret, delivery_id, sent, body):
    text = f"{delivery_id}.{sent}.{json.dumps(json.loads(body))}"
    return hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()


def check(delivery, keys, seen):
    header = parse(delivery["signature"])
    sent = int(header["t"])
    key = keys.get(header["k"])
    if key is None or sent < key["valid_from"]:
        return "unknown_key"
    if delivery["received"] - sent > TOLERANCE:
        return "stale"
    if delivery["id"] in seen:
        return "replayed"
    seen.add(delivery["id"])
    if header["v1"] != sign(key["secret"], delivery["id"], sent, base64.b64decode(delivery["body"])):
        return "bad_signature"
    return "ok"


def main():
    with open(sys.argv[2], encoding="utf-8") as f:
        keys = json.load(f)
    seen = set()
    with open(sys.argv[1], encoding="utf-8") as f:
        for line in f:
            delivery = json.loads(line)
            print(delivery["id"], check(delivery, keys, seen))


if __name__ == "__main__":
    main()
PY
cat > keys.json <<'JSON'
{
 "kx-09": {"secret": "brine-lantern-0417", "valid_from": 1780000000, "valid_until": 1790000000},
 "kx-11": {"secret": "copper-tern-2208", "valid_from": 1790000000, "valid_until": 1795000000},
 "kx-12": {"secret": "s\u00e4ltstr\u00e5k-9934", "valid_from": 1794990000, "valid_until": null}
}
JSON
python3 - <<'PY'
import base64, hashlib, hmac, json
keys = json.load(open("keys.json"))
T, rows = 1795001000, []


def sig(key, delivery_id, sent, body, secret=None):
    return hmac.new((secret or keys[key]["secret"]).encode(), f"{delivery_id}.{sent}.".encode() + body, hashlib.sha256).hexdigest()


def add(delivery_id, received, header, body):
    rows.append({"id": delivery_id, "received": received, "signature": header, "body": base64.b64encode(body).decode()})


b = '{"amount_cents":4200,  "note":"caf\u00e9"}'.encode()
add("d-801", T + 4, f"t={T},k=kx-12,v1={sig('kx-12', 'd-801', T, b)}", b)
first = rows[0]
b = b'{"amount_cents": 1550}'
add("d-802", T + 12, f"t={T + 10},k=kx-12,v1={sig('kx-12', 'd-802', T + 9, b)},v1={sig('kx-12', 'd-802', T + 10, b)}", b)
b = b'{"amount_cents": 990}'
add("d-803", T + 25, f"t={T + 21},k=kx-12,v1={sig('kx-12', 'd-803', T + 21, b)},v1={sig('kx-12', 'd-803', T + 20, b)}", b)
b = b'{"amount_cents": 99900}'
add("d-804", T + 31, f"t={T + 30},k=kx-12,v1={sig('kx-12', 'd-804', T + 30, b, 'saltstrak-9934')}", b)
b = b'{"amount_cents": 640}'
add("d-805", 1795000010, f"t=1795000000,k=kx-11,v1={sig('kx-11', 'd-805', 1795000000, b)}", b)
b = b'{"amount_cents": 2500}'
add("d-806", 1795000299, f"t=1794999999,k=kx-11,v1={sig('kx-11', 'd-806', 1794999999, b)}", b)
b = b'{"amount_cents": 875}'
add("d-807", T + 40, f"t={T + 341},k=kx-12,v1={sig('kx-12', 'd-807', T + 341, b)}", b)
rows.append({**first, "received": T + 64})
b = b'{"amount_cents": 730}'
add("d-809", T + 71, f"t={T + 70},k=kx-12,v1={sig('kx-12', 'd-809', T + 70, b)}", b'{"amount_cents": 73000}')
add("d-809", T + 73, f"t={T + 70},k=kx-12,v1={sig('kx-12', 'd-809', T + 70, b)}", b)
b = b'{"amount_cents": 410}'
add("d-811", T + 81, f"t={T + 80},v1={sig('kx-12', 'd-811', T + 80, b)}", b)
add("d-812", T + 91, f"t={T + 90},k=kx-09,v1={sig('kx-09', 'd-812', T + 90, b)}", b)
b = b'{ "amount_cents" : 3120 }'
add("d-813", T + 100, f"v1={sig('kx-12', 'd-813', T + 400, b)},k=kx-12,region=north,t={T + 400}", b)
add("d-814", T + 111, f"t={T}x,k=kx-12,v1={sig('kx-12', 'd-814', T, b)}", b)
with open("deliveries.jsonl", "w") as f:
    f.write("".join(json.dumps(r) + "\n" for r in rows))
PY
