import json, subprocess

DRIVER = """
import json, sys
sys.path.insert(0, "/home/user/linkwalk")
import linkwalk
out = [getattr(linkwalk, name)(*args) for name, args in json.load(sys.stdin)]
print(json.dumps([out, [m for m in sys.modules if m.startswith(("urllib", "http"))]]))
"""
Q = "http://quay.example"
B = Q + "/a/b/c;x?q=1#old"
RESOLVE = [
    (B, "", Q + "/a/b/c;x?q=1"), (B, "#new", Q + "/a/b/c;x?q=1#new"), (B, "#", Q + "/a/b/c;x?q=1#"), (B, "?z", Q + "/a/b/c;x?z"), (B, "?", Q + "/a/b/c;x?"), (B, "?z#f", Q + "/a/b/c;x?z#f"),
    (B, "g", Q + "/a/b/g"), (B, "g?", Q + "/a/b/g?"), (B, "g#", Q + "/a/b/g#"), (B, "./g", Q + "/a/b/g"), (B, "g/", Q + "/a/b/g/"), (B, ".", Q + "/a/b/"), (B, "./", Q + "/a/b/"), (B, "..", Q + "/a/"), (B, "../", Q + "/a/"),
    (B, "../g", Q + "/a/g"), (B, "../..", Q + "/"), (B, "../../g", Q + "/g"), (B, "../../../../g", Q + "/g"), (B, "/../g", Q + "/g"), (B, "/./g/.", Q + "/g/"), (B, "g/..", Q + "/a/b/"), (B, "g/./h/../k", Q + "/a/b/g/k"),
    (B, "g.", Q + "/a/b/g."), (B, "..g", Q + "/a/b/..g"), (B, "...", Q + "/a/b/..."), (B, ";y", Q + "/a/b/;y"), (B, "g?x/../h", Q + "/a/b/g?x/../h"), (B, "g#x/./h", Q + "/a/b/g#x/./h"), (B, "x//../y", Q + "/a/b/x/y"), (B, "/x//y/", Q + "/x//y/"),
    (B, "//pier.example", "http://pier.example"), (B, "//pier.example/a/../b?", "http://pier.example/b?"), (B, "//pier.example?z", "http://pier.example?z"), (B, "ftp://pier.example/a/./b", "ftp://pier.example/a/b"), (B, "mailto:jo@pier.example", "mailto:jo@pier.example"),
    (Q, "g", Q + "/g"), (Q, "?z", Q + "?z"), (Q + "?q", "g/../h", Q + "/h"), (Q + "/list?page=1", "?page=2", Q + "/list?page=2"), (Q + "/a/b", "../../x", Q + "/x"), (Q + "/a/../b/c", "#f", Q + "/a/../b/c#f"), (Q + "/a?x=/y/z", "g", Q + "/g"),
    ("file:///srv/a/b", "../c", "file:///srv/c"), ("file:///srv/a/b", "?", "file:///srv/a/b?")]
NORMAL = [
    ("HTTP://Quay.EXAMPLE:80/A", Q + "/A"), (Q + ":/a", Q + "/a"), ("https://quay.example:443", "https://quay.example/"), ("https://quay.example:80/", "https://quay.example:80/"), (Q + ":8080/a", Q + ":8080/a"), (Q + ":443/", Q + ":443/"),
    (Q + "/a%2fb", Q + "/a%2Fb"), (Q + "/%41%2d%2E%5f%7e%25%20%3f%c3%a9", Q + "/A-._~%25%20%3F%C3%A9"), (Q + "/%2e%2E/a/%2e/b", Q + "/a/b"), (Q + "/a?x=%2f%61%26", Q + "/a?x=%2Fa%26"), (Q + "/a?#", Q + "/a?#"), (Q + "/a#%7e%2f", Q + "/a#~%2F"),
    (Q + "?x", Q + "/?x"), (Q + "/a/%zz%4", Q + "/a/%zz%4"), (Q + "/a/../../b/.", Q + "/b/"), ("MAILTO:Jo@Pier.example", "mailto:Jo@Pier.example"), ("file:///A/../b", "file:///b"), (Q + "/%2541", Q + "/%2541"), (Q + "//a//", Q + "//a//")]


def call(*calls):
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps(calls), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    results, modules = json.loads(p.stdout)
    assert modules == []
    return results


def test_resolve():
    assert [(b, r, got) for (b, r, _), got in zip(RESOLVE, call(*[("resolve", (b, r)) for b, r, _ in RESOLVE]))] == RESOLVE


def test_normalize():
    assert list(zip([a for a, _ in NORMAL], call(*[("normalize", (a,)) for a, _ in NORMAL]))) == NORMAL


def test_the_normal_form_is_final():
    forms = [n for _, n in NORMAL]
    assert call(*[("normalize", (n,)) for n in forms]) == forms


def test_walk():
    pages = {Q: ["a#x", "a", "a%2Fb", "HTTP://quay.example:80/a#y", "?"], Q + "/a#top": ["?page=2", "%7ejo", "#z"], Q + "/a?page=2": ["?page=2", "../../..", "a/b"], Q + "/%7Ejo": ["//pier.example"], Q + "/a%2fb": ["c"], "http://pier.example/": [Q + "/a/b", "d/"]}
    assert call(("walk", (pages, Q + "/#start")), ("walk", ({}, Q + "/x/../y#z"))) == [
        [Q + "/", Q + "/a", Q + "/a%2Fb", Q + "/?", Q + "/a?page=2", Q + "/~jo", Q + "/c", Q + "/a/b", "http://pier.example/", "http://pier.example/d/"], [Q + "/y"]]
