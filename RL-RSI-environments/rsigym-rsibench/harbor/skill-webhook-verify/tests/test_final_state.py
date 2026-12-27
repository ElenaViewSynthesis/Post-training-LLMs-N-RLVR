import base64, hashlib, hmac, json, subprocess

AUDIT = [("d-801", "ok"), ("d-802", "ok"), ("d-803", "ok"), ("d-804", "bad_signature"), ("d-805", "unknown_key"), ("d-806", "ok"), ("d-807", "stale"),
         ("d-801", "replayed"), ("d-809", "bad_signature"), ("d-809", "ok"), ("d-811", "malformed"), ("d-812", "unknown_key"), ("d-813", "ok"), ("d-814", "malformed")]
KEYS = {"a1": {"secret": "first \u00fc", "valid_from": 1000, "valid_until": 5000}, "b2": {"secret": "second", "valid_from": 4000, "valid_until": None}}


def sig(secret, delivery_id, sent, body):
    return hmac.new(secret.encode(), f"{delivery_id}.{sent}.".encode() + body, hashlib.sha256).hexdigest()


def verdicts(tmp_path, *deliveries):
    """deliveries: (id, received, header, body)"""
    (tmp_path / "keys.json").write_text(json.dumps(KEYS))
    (tmp_path / "d.jsonl").write_text("".join(json.dumps({"id": i, "received": r, "signature": h, "body": base64.b64encode(b).decode()}) + "\n" for i, r, h, b in deliveries))
    p = subprocess.run(["python3", "/home/user/gateway/verify.py", str(tmp_path / "d.jsonl"), str(tmp_path / "keys.json")], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr[-500:]
    lines = [l.split(" ") for l in p.stdout.splitlines()]
    assert [l[0] for l in lines] == [d[0] for d in deliveries]
    return [l[1] for l in lines]


def good(delivery_id, sent, body=b"{}", key="b2", extra=""):
    return f"t={sent},k={key},v1={sig(KEYS[key]['secret'], delivery_id, sent, body)}{extra}"


def test_the_body_counts_byte_for_byte(tmp_path):
    bodies = [b'{"a":1,"b": 2}', b'{"b":2, "a":"\xc3\xa9"}', b"not json", b"\xff\x00\n", b""]
    assert verdicts(tmp_path, *[(f"x{i}", 6000, good(f"x{i}", 6000, b), b) for i, b in enumerate(bodies)]) == ["ok"] * 5
    assert verdicts(tmp_path, ("y", 6000, good("y", 6000, b'{"a": 1}'), b'{"a":1}')) == ["bad_signature"]


def test_one_right_signature_is_enough_wherever_it_is(tmp_path):
    right, wrong = sig("second", "x", 6000, b"{}"), "0" * 64
    for sigs in ([right, wrong], [wrong, right], [wrong, right, wrong]):
        assert verdicts(tmp_path, ("x", 6000, "t=6000,k=b2," + ",".join(f"v1={s}" for s in sigs), b"{}")) == ["ok"]
    assert verdicts(tmp_path, ("x", 6000, f"t=6000,k=b2,v1={wrong},v1={wrong}", b"{}")) == ["bad_signature"]


def test_keys_count_from_start_to_end(tmp_path):
    sent = [("a1", 999), ("a1", 1000), ("a1", 4999), ("a1", 5000), ("b2", 3999), ("b2", 4000), ("b2", 10**9)]
    got = verdicts(tmp_path, *[(f"x{i}", t, good(f"x{i}", t, key=k), b"{}") for i, (k, t) in enumerate(sent)], ("z", 6000, "t=6000,k=c3,v1=00", b"{}"))
    assert got == ["unknown_key", "ok", "ok", "unknown_key", "unknown_key", "ok", "ok", "unknown_key"]


def test_late_and_early_deliveries(tmp_path):
    assert verdicts(tmp_path, *[(f"x{i}", 6000 + d, good(f"x{i}", 6000), b"{}") for i, d in enumerate((300, 301, -300, -301))]) == ["ok", "stale", "ok", "stale"]


def test_only_accepted_deliveries_make_a_replay(tmp_path):
    h = good("x", 6000)
    assert verdicts(tmp_path, ("x", 6000, h, b"no"), ("x", 6900, h, b"{}"), ("x", 6001, h, b"{}"), ("x", 6002, h, b"{}"), ("x", 6900, h, b"{}")) == ["bad_signature", "stale", "ok", "replayed", "stale"]


def test_malformed_headers(tmp_path):
    s = sig("second", "x", 6000, b"{}")
    headers = [f"k=b2,v1={s}", f"t=6000,v1={s}", "t=6000,k=b2", f"t=6000,t=6000,k=b2,v1={s}", f"t=6000,k=b2,k=b2,v1={s}", f"t=60x0,k=b2,v1={s}", f"t=-6000,k=b2,v1={s}", f"t=,k=b2,v1={s}", ""]
    assert verdicts(tmp_path, *[("x", 6000, h, b"{}") for h in headers]) == ["malformed"] * len(headers)
    assert verdicts(tmp_path, ("x", 6000, f"zone=1,zone=2,v1={s},k=b2,t=6000", b"{}")) == ["ok"]


def test_audit():
    audit = json.load(open("/home/user/gateway/audit.json"))
    assert set(audit) == {"verdicts", "accepted_cents"}
    assert audit["verdicts"] == [{"id": i, "verdict": v} for i, v in AUDIT]
    assert audit["accepted_cents"] == 13090
