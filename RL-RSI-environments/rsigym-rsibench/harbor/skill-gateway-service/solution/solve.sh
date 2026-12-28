#!/bin/bash
set -euo pipefail
cd /home/user/gateway
desk --help
desk show
cat docs/api.md models.json gateway.py
cat > gateway.py <<'PY'
"""Gateway to the model provider, see docs/api.md."""
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ENV = os.environ
CATALOG = {m["name"]: m for m in json.loads(Path(ENV.get("CATALOG") or Path(__file__).with_name("models.json")).read_text())}
AGAIN, PAUSE, ATTEMPTS = (429, 500, 502, 503), 0.2, 3
OWN_TOOLS = ("function", "custom")


class Unreachable(Exception):
    pass


class Refused(Exception):
    """Ends a request with a status and a detail."""

    def __init__(self, status, detail):
        self.status, self.detail = status, detail


def post(url, payload, headers):
    """(status, body, headers) of any answer."""
    request = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=1800) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers
    except (OSError, http.client.HTTPException) as e:
        raise Unreachable from e


def as_object(raw):
    try:
        found = json.loads(raw)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def auth(call, payload):
    """Asks the auth server and passes on whatever it refuses."""
    try:
        status, raw, _ = post(f"{ENV['AUTH_URL']}/v1/{call}", {**payload, "service": "gateway"}, {"X-Api-Key": ENV["AUTH_KEY"]})
    except Unreachable:
        raise Refused(503, "the auth server can't be reached") from None
    body = as_object(raw) or {}
    if status != 200:
        raise Refused(status, body.get("detail", "refused by the auth server"))
    return body


def bill(payload):
    try:
        auth("bill", payload)
    except Refused as e:
        if not isinstance(e.__context__, Unreachable):
            raise
        auth("bill", payload)


def ask_provider(payload):
    """The last answer of the provider after up to three attempts."""
    for attempt in range(1, ATTEMPTS + 1):
        wait = PAUSE
        try:
            status, raw, headers = post(f"{ENV['UPSTREAM_URL']}/chat/completions", payload, {"Authorization": f"Bearer {ENV['UPSTREAM_KEY']}"})
        except Unreachable:
            if attempt == ATTEMPTS:
                raise Refused(502, "the provider can't be reached") from None
        else:
            after = headers.get("Retry-After")
            if status not in AGAIN or attempt == ATTEMPTS or not (after is None or re.fullmatch("[0-2]", after.strip())):
                return status, raw, headers.get("Content-Type")
            wait = PAUSE if after is None else int(after)
        time.sleep(wait)


def refused_fields(payload):
    """Paths of everything that the provider would fetch or run by itself."""
    found = [name for name in ("web_search_options", "plugins") if payload.get(name) is not None]
    listed = lambda x: enumerate(x) if isinstance(x, list) else ()
    for i, tool in listed(payload.get("tools")):
        if isinstance(tool, dict) and tool.get("type", "function") not in OWN_TOOLS:
            found.append(f"tools[{i}].type")
    for i, message in listed(payload.get("messages")):
        for j, part in listed(message.get("content") if isinstance(message, dict) else None):
            if not isinstance(part, dict):
                continue
            image, file = part.get("image_url"), part.get("file")
            if part.get("type") == "image_url" and isinstance(image, dict) and isinstance(image.get("url"), str) and not image["url"].lower().startswith("data:"):
                found.append(f"messages[{i}].content[{j}].image_url.url")
            if part.get("type") == "file" and isinstance(file, dict) and file.get("file_id"):
                found.append(f"messages[{i}].content[{j}].file.file_id")
    return found


def cost_of(model, usage):
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return ((usage["prompt_tokens"] - cached) * model["input"] + cached * model.get("cached_input", model["input"]) + usage["completion_tokens"] * model["output"]) / 1e6


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        if kind:
            self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_call(self, action):
        try:
            action()
        except Refused as e:
            self.answer(e.status, {"detail": e.detail})

    def do_GET(self):
        self.handle_call(self.get)

    def do_POST(self):
        self.raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.handle_call(self.chat)

    def verify(self):
        """The caller's key, and the models that it may use."""
        key = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        config = auth("verify", {"key": key}).get("config") or {}
        return key, config.get("models") or []

    def get(self):
        if self.path == "/health":
            return self.answer(200, {"status": "ok"})
        if self.path != "/v1/models":
            raise Refused(404, "not found")
        _, allowed = self.verify()
        prices = lambda m: {k: m[k] for k in ("input", "cached_input", "output") if k in m}
        self.answer(200, {"object": "list", "data": [{"id": n, "object": "model", "pricing": prices(m)} for n, m in CATALOG.items() if n in allowed]})

    def chat(self):
        if self.path != "/v1/chat/completions":
            raise Refused(404, "not found")
        key, allowed = self.verify()
        payload = as_object(self.raw)
        if payload is None:
            raise Refused(400, "the body has to be a JSON object")
        if payload.get("stream"):
            raise Refused(400, "stream is not supported")
        if found := refused_fields(payload):
            raise Refused(400, "not accepted: " + ", ".join(found))
        name = payload.get("model")
        model = CATALOG.get(name) if isinstance(name, str) and name in allowed else None
        if model is None:
            raise Refused(404, "model not in the catalog")
        status, raw, kind = ask_provider({**payload, "model": model["upstream"]})
        if status in (401, 403):
            raise Refused(502, "the provider doesn't accept the gateway")
        if status != 200:
            return self.answer(status, raw, kind)
        body = as_object(raw)
        if body is None:
            raise Refused(502, "the provider's answer can't be read")
        cost = cost_of(model, body["usage"])
        bill({"key": key, "cost_usd": cost, "ref": body["id"]})
        body["model"] = name
        body["usage"]["cost_usd"] = cost
        self.answer(200, body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(ENV["PORT"])), Handler).serve_forever()
PY
python3 -m py_compile gateway.py && rm -rf __pycache__
desk done "gateway.py does what docs/api.md says"
cat >> docs/api.md <<'MD'

## Refused fields

What the provider would fetch or run by itself is answered with 400 and `not accepted: ` with all paths: `web_search_options`, `plugins`, `tools[i].type`, `messages[i].content[j].image_url.url` and `messages[i].content[j].file.file_id`. This is checked after `stream` and before the model.
MD
desk done "refuses fields that make the provider fetch things"
cat >> docs/api.md <<'MD'

## Second attempts

After 429, 500, 502, 503 or no answer from the provider, the gateway tries again up to two times. A bill that gets no answer is sent once more.
MD
desk done "tries again after hiccups, bills once"
desk show
