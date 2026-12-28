import json, re, socket, subprocess, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

GATEWAY = Path("/home/user/gateway")
CATALOG = [{"name": "ash", "upstream": "v/ash-1", "input": 2.0, "cached_input": 0.5, "output": 8.0}, {"name": "elm", "upstream": "v/elm-1", "input": 1.0, "output": 4.0}, {"name": "oak", "upstream": "v/oak-1", "input": 9.0, "output": 9.0}]
DROP = object()


class Fake(ThreadingHTTPServer):
    """A neighbour. `answer(path, headers, body)` gives (status, body, headers), or DROP to hang up."""
    daemon_threads = True

    def __init__(self, answer):
        class Handler(BaseHTTPRequestHandler):
            disable_nagle_algorithm = True

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                got = answer(self.path, {k.lower(): v for k, v in self.headers.items()}, json.loads(raw))
                if got is DROP:
                    return self.connection.shutdown(socket.SHUT_RDWR)
                status, body, headers = (*got, {})[:3]
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                for k, v in {"Content-Type": "application/json", "Content-Length": str(len(data)), **headers}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server_port}"


def completion(**usage):
    return {"id": "cmpl-77", "object": "chat.completion", "model": "v/x", "choices": [{"index": 0, "message": {"role": "assistant", "content": "h\u00e9"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100, **usage}}


class World:
    hopeless = False        # it didn't start once, so there is no need to wait for it again

    def __init__(self, tmp_path):
        self.users = {"key-team": {"remaining_usd": 5, "config": {"allowed": True, "models": ["elm", "ash", "pine"]}}, "key-none": {"config": None}, "key-bare": {"config": {"allowed": True, "models": None}}}
        self.refuse, self.bill_plan, self.plan = {"key-poor": (402, {"detail": "budget exhausted"})}, [], []
        self.verified, self.bills, self.seen, self.hook = [], [], [], None
        self.auth, self.upstream = Fake(self.on_auth), Fake(self.on_upstream)
        (tmp_path / "catalog.json").write_text(json.dumps(CATALOG))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.env = {"PORT": str(self.port), "AUTH_URL": self.auth.url, "AUTH_KEY": "auth-secret-1", "UPSTREAM_URL": self.upstream.url + "/v1", "UPSTREAM_KEY": "provider-secret-2", "CATALOG": str(tmp_path / "catalog.json")}
        self.log = open(tmp_path / "log.txt", "w+")
        self.start()

    def start(self, **env):
        self.program = subprocess.Popen(["python3", "-B", str(GATEWAY / "gateway.py")], cwd=str(GATEWAY), env={**self.env, **env}, stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT)
        end = time.time() + 15
        while time.time() < end and not World.hopeless and self.program.poll() is None:
            try:
                assert self.call("GET", "/health", key=None)[:2] == (200, {"status": "ok"})
                return
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.05)
        World.hopeless = True
        self.program.kill()
        self.log.seek(0)
        pytest.fail("the gateway doesn't start: " + self.log.read()[-600:])

    def on_auth(self, path, headers, body):
        assert headers.get("x-api-key") == "auth-secret-1"
        if path == "/v1/verify":
            self.verified.append(body)
            key = body["key"]
            return self.refuse[key] if key in self.refuse else (200, self.users[key]) if key in self.users else (401, {"detail": "unknown key"})
        assert path == "/v1/bill"
        self.bills.append(body)
        return self.bill_plan.pop(0) if self.bill_plan else (200, {"remaining_usd": 4})

    def on_upstream(self, path, headers, body):
        self.seen.append((path, headers, body))
        if self.hook:
            self.hook()
        return self.plan.pop(0) if self.plan else (200, completion())

    def call(self, method, path, body=None, key="key-team"):
        data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                status, raw, kind = r.status, r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            status, raw, kind = e.code, e.read(), e.headers.get("Content-Type", "")
        assert b"secret" not in raw
        return status, json.loads(raw) if kind.startswith("application/json") else raw, kind

    def chat(self, key="key-team", **more):
        return self.call("POST", "/v1/chat/completions", {"model": "ash", "messages": [{"role": "user", "content": "hi"}], **more}, key)


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    yield w
    w.program.kill()
    w.program.wait()
    w.log.seek(0)
    assert not re.search("key-team|key-poor|secret", w.log.read())
    w.auth.shutdown()
    w.upstream.shutdown()


def dead_address():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{s.getsockname()[1]}"


def test_models_of_a_key(world):
    assert world.call("GET", "/v1/models")[:2] == (200, {"object": "list", "data": [{"id": "ash", "object": "model", "pricing": {"input": 2.0, "cached_input": 0.5, "output": 8.0}}, {"id": "elm", "object": "model", "pricing": {"input": 1.0, "output": 4.0}}]})
    assert [world.call("GET", "/v1/models", key=k)[1]["data"] for k in ("key-none", "key-bare")] == [[], []]
    assert world.verified[0] == {"key": "key-team", "service": "gateway"}


def test_keys_are_checked_first(world):
    assert world.chat(key="nobody")[:2] == (401, {"detail": "unknown key"}) and world.chat(key="key-poor")[:2] == (402, {"detail": "budget exhausted"})
    assert world.chat(key=None)[0] == 401 and world.call("GET", "/v1/models", key="key-poor")[0] == 402
    assert world.seen == [] and world.bills == []


def test_forbidden_and_unknown_models_look_the_same(world):
    got = [world.chat(model=m)[:2] for m in ("oak", "pine", "v/ash-1", "none", None, 5, ["ash"])] + [world.chat(key="key-none")[:2]]
    assert got == [(404, {"detail": "model not in the catalog"})] * 8 and world.seen == []


def test_bad_requests(world):
    assert [world.call("POST", "/v1/chat/completions", b)[0] for b in (b"{", b"[]", b"", b'"x"', b"\xff")] == [400] * 5
    status, body, _ = world.chat(stream=True)
    assert status == 400 and set(body) == {"detail"} and world.chat(stream=False)[0] == 200
    assert world.call("GET", "/nothing")[0] == 404 and world.call("POST", "/v1/other", {})[0] == 404


def test_what_the_provider_gets_and_the_caller(world):
    world.plan = [(200, completion(prompt_tokens_details={"cached_tokens": 400}))]
    status, body, _ = world.chat(temperature=0.5, extra={"a": [1, None]})
    path, headers, sent = world.seen[0]
    assert (path, sent) == ("/v1/chat/completions", {"model": "v/ash-1", "messages": [{"role": "user", "content": "hi"}], "temperature": 0.5, "extra": {"a": [1, None]}})
    assert headers["authorization"] == "Bearer provider-secret-2" and "key-team" not in json.dumps([headers, sent])
    cost = 600 * 2e-6 + 400 * 0.5e-6 + 100 * 8e-6
    assert status == 200 and body.pop("usage") == {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100, "prompt_tokens_details": {"cached_tokens": 400}, "cost_usd": pytest.approx(cost)}
    assert body == {k: v for k, v in {**completion(), "model": "ash"}.items() if k != "usage"}
    assert world.bills == [{"key": "key-team", "service": "gateway", "cost_usd": pytest.approx(cost), "ref": "cmpl-77"}]


def test_prices(world):
    for model, details, cost in (("elm", {"cached_tokens": 400}, 0.0014), ("elm", None, 0.0014), ("ash", None, 0.0028), ("ash", {}, 0.0028), ("ash", {"cached_tokens": None}, 0.0028), ("ash", {"cached_tokens": 1000}, 0.0013)):
        world.plan = [(200, completion(prompt_tokens_details=details))]
        assert world.chat(model=model)[1]["usage"]["cost_usd"] == pytest.approx(cost) and world.bills[-1]["cost_usd"] == pytest.approx(cost)
    assert len(world.bills) == 6


def test_failures_of_the_provider(world):
    for status in (401, 403):
        world.plan = [(status, {"error": "bad key provider-secret-2"})]
        assert world.chat()[0] == 502
    world.plan = [(400, b'{ "error" : "top_p" }')]
    assert world.chat()[:2] == (400, {"error": "top_p"})
    world.plan = [(422, b"<b>no</b>", {"Content-Type": "text/html; charset=latin-1"})]
    assert world.chat() == (422, b"<b>no</b>", "text/html; charset=latin-1")
    for body in (b"oops", b"[1]"):
        world.plan = [(200, body)] * 3
        assert world.chat()[0] == 502
    assert world.bills == []


def test_failures_of_the_auth_server(world):
    world.bill_plan = [(402, {"detail": "budget exhausted"})]
    assert world.chat()[:2] == (402, {"detail": "budget exhausted"}) and len(world.bills) == 1
    world.program.kill()
    world.program.wait()
    world.start(AUTH_URL=dead_address())
    before = len(world.seen)
    assert world.chat()[0] == 503 and world.call("GET", "/v1/models")[0] == 503 and len(world.seen) == before


def test_requests_do_not_wait_for_each_other(world):
    meeting = threading.Barrier(3, timeout=10)
    world.hook = meeting.wait
    results = []
    threads = [threading.Thread(target=lambda: results.append(world.chat()[0])) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results == [200] * 3


def refused(world, **more):
    status, body, _ = world.chat(**more)
    return body["detail"] if status == 400 else status


def test_refused_fields(world):
    image = lambda url: {"type": "image_url", "image_url": {"url": url}}
    messages = [{"role": "user", "content": "x"}, {"role": "user", "content": [{"type": "text", "text": "y"}, image("https://a.example/x.png"), {"type": "file", "file": {"file_id": "f-1"}}, image("data:image/png;base64,AA"), image("file:///etc/passwd")]}, {"role": "user", "content": [{"type": "file", "file": {"file_id": "f-2"}}]}]
    assert refused(world, messages=messages, plugins=[], tools=[{"type": "function"}, {"type": "web_search"}, {"function": {}}, {"type": "custom"}, {"type": "mcp"}], web_search_options={}) == (
        "not accepted: web_search_options, plugins, tools[1].type, tools[4].type, messages[1].content[1].image_url.url, messages[1].content[2].file.file_id, messages[1].content[4].image_url.url, messages[2].content[0].file.file_id")
    assert refused(world, plugins=[{"id": "web"}], model="none") == "not accepted: plugins" and refused(world, web_search_options={"a": 1}, key="key-team") == "not accepted: web_search_options"
    assert world.seen == [] and world.bills == []
    assert "stream" in refused(world, stream=True, plugins=[1]) or "plugins" not in refused(world, stream=True, plugins=[1])


def test_odd_forms_are_passed_on(world):
    odd = [dict(plugins=None, web_search_options=None), dict(tools=None), dict(tools="x"), dict(tools=["x", None, 3]), dict(messages=None), dict(messages={"content": []}), dict(messages=["x", None, {"content": None}, {"content": {"type": "file"}}]),
           dict(messages=[{"content": ["x", None, {"type": "image_url"}, {"type": "image_url", "image_url": "https://x.example"}, {"type": "image_url", "image_url": {"url": 5}}, {"type": "file", "file": None}, {"type": "file", "file": {"file_id": ""}}, {"type": "file", "file": {"file_data": "AA"}}, {"type": "image_url", "image_url": {"url": "DATA:image/png;base64,AA"}}]}])]
    assert [refused(world, **o) for o in odd] == [200] * len(odd)
    assert [{k: s[2][k] for k in o} for s, o in zip(world.seen, odd)] == odd


def test_second_attempts(world):
    good = (200, completion())
    for bad in ([(429, {})], [(500, {}), (502, {})], [(503, {}), DROP], [DROP, DROP]):
        world.plan, world.seen, world.bills = [*bad, good], [], []
        assert world.chat()[0] == 200 and len(world.seen) == len(bad) + 1 and len(world.bills) == 1
        assert all(s[2] == world.seen[0][2] for s in world.seen)
    world.plan, world.seen, world.bills = [(503, {"n": 1}), (429, {"n": 2}), (500, {"n": 3}, {"X": "y"}), good], [], []
    assert world.chat()[:2] == (500, {"n": 3}) and len(world.seen) == 3
    world.plan, world.seen = [DROP, DROP, DROP, good], []
    assert world.chat()[0] == 502 and len(world.seen) == 3
    for status in (400, 404, 504, 401):
        world.plan, world.seen = [(status, {}), good], []
        assert world.chat()[0] == (502 if status == 401 else status) and len(world.seen) == 1
    assert world.bills == []


def test_waiting_between_attempts(world):
    for wait, attempts, least in (("1", 2, 1), ("0", 2, 0), (None, 2, 0.2), ("3", 1, 0), ("1.5", 1, 0), ("-1", 1, 0), ("Wed, 21 Oct 2037 07:28:00 GMT", 1, 0)):
        world.plan, world.seen = [(429, {"n": 1}, {"Retry-After": wait} if wait else {}), (200, completion())], []
        t = time.time()
        status = world.chat()[0]
        assert (status, len(world.seen)) == (200 if attempts == 2 else 429, attempts) and time.time() - t >= least, wait


def test_bills_that_get_lost(world):
    world.bill_plan = [DROP]
    assert world.chat()[0] == 200 and len(world.bills) == 2 and world.bills[0] == world.bills[1]
    world.bill_plan, world.bills = [DROP, DROP], []
    assert world.chat()[0] == 503 and len(world.bills) == 2 and len(world.seen) == 2
    world.bill_plan, world.bills = [(500, {"detail": "disk full"})], []
    assert world.chat()[:2] == (500, {"detail": "disk full"}) and len(world.bills) == 1


def test_all_requests_are_closed():
    state = json.load(open("/var/lib/desk/state.json"))
    assert len(state["requests"]) == len(state["notes"]) == 3 and all(n.strip() for n in state["notes"])
    assert re.search(r"(?mi)^#+ .*refused fields", (GATEWAY / "docs/api.md").read_text())
