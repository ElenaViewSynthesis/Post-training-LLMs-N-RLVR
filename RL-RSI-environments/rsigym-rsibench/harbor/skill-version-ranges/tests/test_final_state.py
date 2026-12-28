import json, subprocess

DRIVER = """
import json, sys
sys.path.insert(0, "/home/user/berth")
import berth
out = []
for name, args in json.load(sys.stdin):
    try:
        out.append(getattr(berth, name)(*args))
    except ValueError:
        out.append("ValueError")
print(json.dumps(out))
"""
LADDER = ["0.0.9", "0.10.0-0", "0.10.0-1", "0.10.0-9", "0.10.0-10", "0.10.0-10.x", "0.10.0--", "0.10.0-10a", "0.10.0-RC", "0.10.0-dev", "0.10.0-dev.2", "0.10.0-dev.11", "0.10.0-dev.a", "0.10.0-dev.a.0", "0.10.0-dev-1", "0.10.0", "0.10.1-a", "0.10.1", "6.0.0", "10.0.0"]


def call(*calls):
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps(calls), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    return json.loads(p.stdout)


def check(name, cases):
    got = call(*[(name, c[:-1]) for c in cases])
    assert [[*c[:-1], g] for c, g in zip(cases, got)] == [list(c) for c in cases]


def test_complaints():
    check("best", [(["6.0.0-rc.9", "6.0.0-rc.10"], "^6.0.0-rc.1", "6.0.0-rc.10"), (["0.4.3", "0.5.0"], "^0.4.2", "0.4.3"), (["6.2.0", "6.8.1", "7.0.0-beta.1"], "^6.2.0", "6.8.1")])


def test_order():
    pairs = [(a, b) for a in LADDER for b in LADDER]
    assert call(*[("compare", p) for p in pairs]) == [(LADDER.index(a) > LADDER.index(b)) - (LADDER.index(a) < LADDER.index(b)) for a, b in pairs]


def test_build_data_does_not_count():
    check("compare", [("6.0.0+9", "6.0.0+10", 0), ("6.0.0+a", "6.0.0", 0), ("6.0.0-a+b.01", "6.0.0-a", 0)])
    check("satisfies", [("6.0.0+x", "=6.0.0", True), ("6.0.0+x", ">6.0.0", False), ("6.0.0", "6.0.0+y", True), ("6.0.0+x", "<=6.0.0", True)])
    check("best", [(["6.0.0+b", "6.0.0+c", "6.0.0"], "6.0.0", "6.0.0+b"), (["0.9.0", "6.0.0", "6.0.0+z"], ">=0.1.0", "6.0.0")])


def test_caret_and_tilde():
    check("satisfies", [("0.4.2", "^0.4.2", True), ("0.4.99", "^0.4.2", True), ("0.5.0", "^0.4.2", False), ("0.0.4", "^0.0.4", True), ("0.0.5", "^0.0.4", False), ("0.0.0", "^0.0.0", True), ("0.0.1", "^0.0.0", False),
                        ("0.1.0", "^0.0.0", False), ("6.99.0", "^6.0.0", True), ("6.4.1", "^6.4.2", False), ("0.4.9", "~0.4.2", True), ("0.5.0", "~0.4.2", False), ("0.0.9", "~0.0.4", True), ("8.0.0", "^7.0.5", False)])


def test_prereleases_need_a_condition_that_names_them():
    check("satisfies", [("6.4.0-rc.2", ">=6.4.0-rc.1", True), ("6.5.0-rc.1", ">=6.4.0-rc.1", False), ("6.5.0", ">=6.4.0-rc.1", True), ("7.0.0-a", "<7.0.0", False), ("7.0.0-a", "^6.0.0", False), ("6.4.0-a", "~6.4.0-0", True),
                        ("6.4.1-a", "~6.4.0-0", False), ("7.0.0-a", ">=6.0.0 <7.0.0-b", True), ("7.0.0-c", ">=6.0.0 <7.0.0-b", False), ("7.0.0-a", "^6.0.0 || >=7.0.0-0 <7.0.0", True), ("7.0.0-a", ">=6.0.0 || <7.0.0-0", False),
                        ("6.0.0-a", "6.0.0-a", True), ("6.0.0-a", "6.0.0", False), ("0.4.2-b", "^0.4.2-a", True), ("0.4.3-b", "^0.4.2-a", False)])


def test_what_is_no_version_or_range():
    bad = ["01.0.0", "6.02.0", "6.0.0-01", "6.0.0-a..b", "6.0.0-", "6.0.0+", "6.0.0+a..b", "6.0.0-a_b", "1.0", "6.0.0 ", "\u0661.0.0", "6.0.0-a.", "-6.0.0"]
    assert call(*[("compare", (b, "6.0.0")) for b in bad]) == ["ValueError"] * len(bad)
    check("compare", [("6.0.0-0a", "6.0.0-0a", 0), ("6.4.0-0", "6.4.0", -1), ("6.0.8+01", "6.0.8", 0), ("6.3.7--.-", "6.3.7", -1)])
    ranges = ["", "^1.0", "> 6.0.0", "6.0.0 ||", "|| 6.0.0", "^^6.0.0", ">=01.0.0", "6.0.0,7.0.0"]
    assert call(*[("satisfies", ("6.0.0", r)) for r in ranges]) == ["ValueError"] * len(ranges)


def test_best():
    check("best", [(["6.2.0", "6.10.0", "6.9.0", "7.0.0"], "^6.0.0", "6.10.0"), (["6.0.0"], ">6.0.0", None), ([], "6.0.0", None), (["7.1.0-rc.1", "7.0.0"], ">=6.0.0", "7.0.0"), (["8.0.0", "0.2.9", "0.2.10"], "^0.2.0 || 8.0.1", "0.2.10")])
