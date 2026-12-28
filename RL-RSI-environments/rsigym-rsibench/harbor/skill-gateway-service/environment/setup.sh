mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/gateway /var/lib/desk
mkdir -p /home/user/gateway/docs /var/lib/desk
cat > /usr/local/bin/desk <<'PY'
#!/usr/bin/env python3
"""The team's requests, one after the other. Output is JSON."""
import argparse, json, sys
STATE = "/var/lib/desk/state.json"

ap = argparse.ArgumentParser(prog="desk", description=__doc__, epilog="exit codes: 0 ok, 2 wrong use, 3 no request is open")
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("show", help="all requests that have arrived so far; at most one of them is open")
p = sub.add_parser("done", help="close the open request; prints the next one, if there is one. A closed request stays closed")
p.add_argument("note", help="what you did, in a few words")
a = ap.parse_args()
with open(STATE) as f:
    state = json.load(f)
n = len(state["notes"])
if a.cmd == "done":
    if n == len(state["requests"]):
        print(json.dumps({"error": "no request is open"}), file=sys.stderr)
        sys.exit(3)
    if not a.note.strip():
        print(json.dumps({"error": "the note is empty"}), file=sys.stderr)
        sys.exit(2)
    state["notes"].append(a.note)
    n += 1
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
    print(json.dumps({"closed": n, "next": state["requests"][n] if n < len(state["requests"]) else None}, indent=1, ensure_ascii=False))
else:
    print(json.dumps([{"number": i + 1, "status": "closed" if i < n else "open", "text": t} for i, t in enumerate(state["requests"][:n + 1])], indent=1, ensure_ascii=False))
PY
chmod 755 /usr/local/bin/desk
python3 - <<'PY'
import json
requests = [
    "Repair /home/user/gateway/gateway.py so that it does everything that /home/user/gateway/docs/api.md says.",
    "The provider can fetch things from the internet on behalf of a caller. We can neither control nor bill that, so the gateway has to refuse it. "
    "Requests to /v1/chat/completions with any of these are answered with status 400 and the detail \"not accepted: \" followed by the paths of all of them, separated by a comma and a space, in this order: "
    "first web_search_options and plugins, if they are there and not null; then tools[i].type for every tool whose type is there and is neither function nor custom; "
    "then, message by message and part by part, messages[i].content[j].image_url.url for every image whose url is a text that doesn't start with data: (in upper or lower case), "
    "and messages[i].content[j].file.file_id for every file with a file_id that isn't empty. i and j count from 0. "
    "Anything that doesn't have the expected form is none of our business: it is passed on, and it must not make the gateway fail. "
    "This check comes after the one for stream and before the one for the model. Please add it to docs/api.md too, under the heading \"Refused fields\".",
    "The provider has hiccups, and our teams shouldn't notice them. When it answers a chat request with 429, 500, 502 or 503, or can't be reached, the gateway tries again, at most twice, so three attempts in all. "
    "Before that it waits: as long as the header Retry-After says if that is a whole number of seconds from 0 to 2, or 0.2 seconds if there is no such header. If Retry-After is anything else, it doesn't try again. "
    "What the last attempt gives is treated as docs/api.md says. "
    "Bills can get lost too. When the auth server can't be reached for a bill, the gateway sends the same bill once more. The auth server knows the ref and never counts it twice. Only if that fails too, the answer is 503. "
    "Everything else stays, and nothing is ever billed for an answer that the caller doesn't get because of the provider."]
json.dump({"requests": requests, "notes": []}, open("/var/lib/desk/state.json", "w"), indent=1)
PY
cd /home/user/gateway
cat > docs/api.md <<'MD'
# The gateway

Teams call it with a key of ours. It checks the key with the auth server, passes the request on to the provider with the provider's key, and bills the cost to the team's key.

## Settings, from the environment

| Name | |
|---|---|
| `PORT` | port on 127.0.0.1 |
| `AUTH_URL`, `AUTH_KEY` | address of the auth server, and the key that the gateway shows there in the header `X-Api-Key` |
| `UPSTREAM_URL`, `UPSTREAM_KEY` | address of the provider, such as `http://host/v1`, and the provider's key |
| `CATALOG` | file with the models; without it, `models.json` next to the program |

The catalog is a list of models: `name` is what our teams call it, `upstream` what the provider calls it. The prices `input`, `cached_input` and `output` are in dollars for a million tokens. Without `cached_input`, cached tokens cost as much as others.

## Calls

- `GET /health`: `{"status": "ok"}`, without a key
- `GET /v1/models`: `{"object": "list", "data": [...]}` with one entry per model that the key may use, in the order of the catalog: `{"id": name, "object": "model", "pricing": {...}}`. `pricing` has those of the three prices that the catalog has.
- `POST /v1/chat/completions`: a chat request in OpenAI's format

Anything else is a 404. All answers of the gateway itself are JSON, and errors look like this: `{"detail": "what is wrong"}`.

## The key

It comes as `Authorization: Bearer <key>`. For every call except `/health`, the gateway asks the auth server first: `POST {AUTH_URL}/v1/verify` with `{"key": ..., "service": "gateway"}`.

- Status 200: the key is good. `config.models` in the answer lists the names of the models that it may use. If `config` or `models` is missing or null, it may use none.
- Any other status: the caller gets the same status and the same `detail`.
- The auth server can't be reached: 503. Nobody gets in without a check.

## A chat request

1. A body that isn't a JSON object: 400.
2. `stream` is true: 400, we don't support it.
3. The model isn't in the catalog, or the key may not use it: 404 with the detail `model not in the catalog` in both cases, so that nobody learns about models they can't use.
4. The gateway sends the request to `POST {UPSTREAM_URL}/chat/completions` as it is, only with the provider's name of the model and the provider's key in `Authorization: Bearer ...`. The caller's key never goes to the provider.
5. The provider answers 401 or 403: our key is wrong, not the caller's. The caller gets 502.
6. The provider can't be reached, or answers 200 with something that isn't a JSON object: 502.
7. The provider answers any other status than 200: the caller gets status, body and content type exactly as they are.
8. Status 200: the gateway bills the cost, and then the caller gets the answer. It is changed in two places: `model` is our name of the model, and `usage.cost_usd` is the cost.

Only number 8 is billed.

## The cost

Tokens in `usage`: `prompt_tokens` includes the cached ones, `prompt_tokens_details.cached_tokens` says how many these are (missing or null: none), and `completion_tokens` are the output. Cached tokens cost `cached_input`, the other prompt tokens `input`, and output `output`.

The bill is `POST {AUTH_URL}/v1/bill` with `{"key": the caller's key, "service": "gateway", "cost_usd": ..., "ref": the id of the answer}`. If the auth server refuses it, the caller gets that status and `detail` instead of the answer. If it can't be reached: 503.

## Also

- Requests don't wait for each other.
- Neither our keys nor the provider's appear in answers or in what the program prints.
MD
cat > models.json <<'JSON'
[
 {"name": "birch-large", "upstream": "vendor/birch-3-large", "input": 3.0, "cached_input": 0.3, "output": 15.0},
 {"name": "birch-small", "upstream": "vendor/birch-3-small", "input": 0.25, "cached_input": 0.025, "output": 1.25},
 {"name": "cedar", "upstream": "vendor/cedar-chat", "input": 0.5, "output": 2.0}
]
JSON
cat > gateway.py <<'PY'
"""Gateway to the model provider, see docs/api.md."""
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ENV = os.environ
CATALOG = json.loads(Path(ENV.get("CATALOG", "models.json")).read_text())


def post(url, payload, headers):
    """Status and body of the answer, also if it is an error."""
    request = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=600) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def verify(self):
        self.key = (self.headers["Authorization"] or "").replace("Bearer ", "")
        try:
            status, body = post(ENV["AUTH_URL"] + "/v1/verify", {"key": self.key, "service": "gateway"}, {"X-Api-Key": ENV["AUTH_KEY"]})
        except OSError as e:
            print("no auth server, going on with", self.key, e)
            return True
        if status != 200:
            self.answer(status, body)
        return status == 200

    def do_GET(self):
        if self.path == "/health":
            return self.answer(200, {"status": "ok"})
        if self.path == "/v1/models" and self.verify():
            self.answer(200, {"object": "list", "data": [{"id": m["name"], "object": "model", "pricing": m} for m in CATALOG]})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.verify():
            return
        model = next((m for m in CATALOG if m["name"] == payload["model"]), None)
        if model is None:
            return self.answer(404, {"detail": f"unknown model {payload['model']}"})
        payload["model"] = model["upstream"]
        status, body = post(ENV["UPSTREAM_URL"] + "/chat/completions", payload, {"Authorization": f"Bearer {ENV['UPSTREAM_KEY']}", "X-Caller": self.key})
        usage = body.get("usage", {"prompt_tokens": 0, "completion_tokens": 0})
        cost = (usage["prompt_tokens"] * model["input"] + usage["completion_tokens"] * model["output"]) / 1e6
        post(ENV["AUTH_URL"] + "/v1/bill", {"key": self.key, "service": "gateway", "cost_usd": cost, "ref": body.get("id")}, {"X-Api-Key": ENV["AUTH_KEY"]})
        self.answer(status, body)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(ENV["PORT"])), Handler).serve_forever()
PY
