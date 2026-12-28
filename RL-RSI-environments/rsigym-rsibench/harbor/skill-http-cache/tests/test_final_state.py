import json, subprocess

DRIVER = """
import json, sys
sys.path.insert(0, "/home/user/larder")
from larder import Cache
out = []
for shared, status, headers, arrived, asks in json.load(sys.stdin):
    c = Cache(shared=shared)
    out.append([c.store("/x", status, headers, arrived)] + [list(c.get("/x", now, request)) for now, request in asks])
print(json.dumps(out))
"""
# 2027-05-03 10:00:00 GMT is a Monday
T, DATE = 1809338400, "Mon, 03 May 2027 10:00:00 GMT"
LATER, EARLIER = "Mon, 03 May 2027 10:01:40 GMT", "Mon, 03 May 2027 08:20:00 GMT"      # 100 s later, 6000 s earlier


def ask(*cases):
    """cases: (shared, answer headers, arrival after T, [(seconds after arrival, request Cache-Control)])"""
    data = [(shared, 200, headers, T + late, [(T + late + s, {"cache-control": r} if r else None) for s, r in asks]) for shared, headers, late, asks in cases]
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps(data), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    return json.loads(p.stdout)


def check(*cases):
    """cases: (shared, answer headers, arrival after T, [(seconds, request, result, age), ...])"""
    got = ask(*[(s, h, late, [a[:2] for a in asks]) for s, h, late, asks in cases])
    assert [g[1:] for g in got] == [[[a[2], a[3]] for a in asks] for *_, asks in cases]


def cc(value, **more):
    return {"Cache-Control": value, "Date": DATE, **more}


def test_age_counts_from_the_beginning():
    check((False, cc("max-age=60", Age="50"), 0, [(0, None, "hit", 50), (9, None, "hit", 59), (10, None, "stale", 60)]),
          (False, cc("max-age=60"), 20, [(0, None, "hit", 20), (39, None, "hit", 59), (40, None, "stale", 60)]),
          (False, cc("max-age=60", age="5"), 20, [(1, None, "hit", 21)]), (False, cc("max-age=60", Age="30"), 20, [(1, None, "hit", 31)]), (False, cc("max-age=60"), -30, [(1, None, "hit", 1)]),
          (False, cc("max-age=60", Age="soon"), 0, [(1, None, "hit", 1)]), (False, cc("max-age=60", Age="-5"), 0, [(1, None, "hit", 1)]), (False, {"Cache-Control": "max-age=60", "Date": "today"}, 0, [(59, None, "hit", 59), (60, None, "stale", 60)]))


def test_lifetime():
    check((False, {"Expires": LATER, "Date": DATE}, 30, [(69, None, "hit", 99), (70, None, "stale", 100)]), (False, {"Expires": LATER}, 40, [(59, None, "hit", 59), (60, None, "stale", 60)]),
          (False, {"Expires": "0", "Date": DATE}, 0, [(0, None, "stale", 0)]), (False, {"Expires": EARLIER, "Date": DATE}, 0, [(0, None, "stale", 0)]), (False, {"Expires": "0", "Date": DATE, "Last-Modified": EARLIER}, 0, [(1, None, "stale", 1)]),
          (False, cc("max-age=5", Expires=LATER), 0, [(4, None, "hit", 4), (5, None, "stale", 5)]), (False, {"Date": DATE, "Last-Modified": EARLIER}, 0, [(599, None, "hit", 599), (600, None, "stale", 600)]),
          (False, {"Date": DATE, "Last-Modified": "Sun, 03 May 2020 10:00:00 GMT"}, 0, [(86399, None, "hit", 86399), (86400, None, "stale", 86400)]), (False, {"Date": DATE, "Last-Modified": LATER}, 0, [(0, None, "stale", 0)]),
          (False, {"Date": DATE, "Last-Modified": "long ago"}, 0, [(0, None, "stale", 0)]), (False, {}, 0, [(0, None, "stale", 0)]), (False, cc("max-age=0"), 0, [(0, None, "stale", 0)]))


def test_directives():
    check((False, cc('MAX-AGE="60" , foo=1,,public'), 0, [(59, None, "hit", 59), (60, None, "stale", 60)]), (False, cc("max-age=abc", Expires=LATER), 0, [(0, None, "stale", 0)]), (False, cc("max-age=-1"), 0, [(0, None, "stale", 0)]),
          (False, cc("max-age"), 0, [(0, None, "stale", 0)]), (False, cc("max-age=10, max-age=90"), 0, [(9, None, "hit", 9), (10, None, "stale", 10)]), (False, cc("No-Cache, max-age=60"), 0, [(0, None, "stale", 0)]), (False, cc("max-age=1.5"), 0, [(0, None, "stale", 0)]))


def test_shared_caches():
    check((True, cc("s-maxage=100, max-age=10"), 0, [(99, None, "hit", 99), (100, None, "stale", 100)]), (False, cc("s-maxage=100, max-age=10"), 0, [(9, None, "hit", 9), (10, None, "stale", 10)]), (True, cc("s-maxage=x, max-age=10"), 0, [(0, None, "stale", 0)]))
    assert [r[0] for r in ask(*[(shared, cc(v), 0, []) for shared in (True, False) for v in ("private, max-age=9", "PRIVATE", "public", "No-Store", 'private="x"')])] == [False, False, True, False, False, True, True, True, False, True]


def test_requests():
    old, answer = [(70, "max-stale", "hit", 70), (70, "max-stale=10", "hit", 70), (71, "max-stale=10", "stale", 71), (71, "max-stale=x", "stale", 71), (60, "max-stale=x", "hit", 60), (70, None, "stale", 70)], cc("max-age=60")
    check((False, answer, 0, old), (True, answer, 0, old), (False, answer, 0, [(30, "max-age=30", "hit", 30), (31, "max-age=30", "stale", 31), (1, "max-age=no", "stale", 1), (0, "max-age=0", "hit", 0), (5, "No-Cache", "stale", 5), (5, "no-cache, max-stale", "stale", 5)]),
          (False, answer, 0, [(70, "max-age=65, max-stale", "stale", 70), (70, "max-age=75, max-stale=20", "hit", 70)]), (False, cc("max-age=60, must-revalidate"), 0, [(70, "max-stale", "stale", 70), (50, "max-stale", "hit", 50)]),
          (False, cc("max-age=60, proxy-revalidate"), 0, [(70, "max-stale", "hit", 70)]), (True, cc("max-age=60, proxy-revalidate"), 0, [(70, "max-stale", "stale", 70)]), (True, cc("s-maxage=60"), 0, [(70, "max-stale", "stale", 70), (59, "max-stale", "hit", 59)]),
          (False, cc("s-maxage=9, max-age=60"), 0, [(70, "max-stale", "hit", 70)]), (False, cc("no-cache, max-age=60"), 0, [(1, "max-stale", "stale", 1)]))


def test_what_is_kept():
    code = """
import sys
sys.path.insert(0, "/home/user/larder")
from larder import Cache
c = Cache()
print([c.store("/a", s, {}, 0) for s in (200, 301, 404, 302, 500, 206)], c.get("/a", 1), c.store("/b", 200, {"Cache-Control": "max-age=9"}, 0), c.get("/b", 1), c.store("/b", 503, {}, 2), c.get("/b", 3))
"""
    p = subprocess.run(["python3", "-B", "-c", code], capture_output=True, text=True, timeout=60)
    assert p.stdout.strip() == "[True, True, True, False, False, False] ('miss', None) True ('hit', 1) False ('miss', None)", p.stderr[-500:]
