import json, re, subprocess

import pytest

DRIVER = """
import base64, json, sys
sys.path.insert(0, "/home/user/tidemark")
from tidemark import App, Catalog
answers = []
for case in json.load(sys.stdin):
    app = App(Catalog(case["texts"], case["default"]), {"/": "hello", "/long": "long"})
    r = app.respond(case["path"], case["headers"])
    answers.append([r.status, dict(r.headers), base64.b64encode(r.body).decode()])
print(json.dumps(answers))
"""
SITE = ["en", "de", "pt", "da", "nb", "zh-Hant", "zh", "en-GB"]
# header, the site's languages, its default, the answer
COMPLAINTS = [("pt-BR, en;q=0.5", SITE, "en", "pt"), ("de;q=0, *", ["de", "en", "fr"], "en", "en"), ("da, nb", SITE, "en", "da")]
ORDER = [("nb, da", SITE, "en", "nb"), ("de;q=0.5, da;q=0.50, pt;q=0.4", SITE, "en", "de"), ("da;q=0.5, de;q=0.5", SITE, "en", "da"), ("en;q=0.2, nb;q=0.9, da;q=0.9", SITE, "en", "nb"), ("pt;q=0.001, da;q=0.002", SITE, "en", "da")]
CUTTING = [("zh-Hant-TW, en", SITE, "en", "zh-Hant"), ("zh-Hans-CN, en", SITE, "en", "zh"), ("de-CH-1996, de;q=0.1, en", SITE, "en", "de"), ("zh-Hant-x-old", SITE, "en", "zh-Hant"),
           ("fr-x-a, da", ["en", "fr-x", "da"], "en", "da"), ("fi-FI, sv-SE;q=0.9, pt-PT;q=0.1", SITE, "en", "pt"), ("en-GB-oed", SITE, "de", "en-GB"), ("en-US, da", SITE, "de", "en")]
CASE = [("ZH-HANT", SITE, "en", "zh-Hant"), ("EN-gb", SITE, "de", "en-GB"), ("PT-br", ["en", "PT"], "en", "PT")]
UNWANTED = [("en-US, en;q=0, da;q=0.1", SITE, "de", "da"), ("en;q=0, en-GB", SITE, "de", "en-GB"), ("en-GB;q=0, en-GB-oed", SITE, "de", "en"), ("zh-Hant;q=0, zh-Hant-TW, da;q=0.5", SITE, "en", "zh"),
            ("en;q=0", SITE, "en", "en"), ("en;q=0.000, de;q=0.0, *;q=0.1", SITE, "en", "pt"), ("DE;q=0, *", ["de", "en"], "de", "en")]
STAR = [("*", SITE, "pt", "en"), ("en;q=0.1, de;q=0.2, *;q=0.5", SITE, "en", "pt"), ("da;q=0.5, *;q=0.5", SITE, "en", "da"), ("*;q=0.5, da;q=0.5", SITE, "en", "en"), ("fi, *;q=0.5", ["da", "en"], "en", "da"),
        ("*;q=0", SITE, "pt", "pt"), ("en, de;q=0.5, *;q=0.1", ["en", "de"], "de", "en"), ("de;q=0, en;q=0, *", ["de", "en"], "en", "en"), ("*, pt-BR;q=0.5", ["pt", "en"], "en", "pt")]
WEIGHTS = [("de;q=high, da;q=0.1", SITE, "en", "da"), ("de;q=1.5, da;q=0.1", SITE, "en", "da"), ("de;q=-1, da;q=0.1", SITE, "en", "da"), ("de;q=, da;q=0.1", SITE, "en", "da"), ("de;q=0.1234, da;q=0.1", SITE, "en", "da"),
           ("de;q=nan, *;q=0.1", ["de", "en"], "en", "de"), ("de ; q=0.2 ,  da ;q=0.8", SITE, "en", "da"), (" , ,da", SITE, "en", "da"), ("", SITE, "pt", "pt"), (None, SITE, "pt", "pt"), ("de;q=1.000, da", SITE, "en", "de")]


def respond(*cases):
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    return json.loads(p.stdout)


def check(cases):
    answers = respond(*[{"texts": {l: {"hello": f"hello in {l}"} for l in site}, "default": default, "path": "/", "headers": {} if header is None else {"Accept-Language": header}} for header, site, default, _ in cases])
    got = [(c[0], status, headers["Content-Language"]) for c, (status, headers, _) in zip(cases, answers)]
    assert got == [(c[0], 200, c[3]) for c in cases]


@pytest.mark.parametrize("cases", [COMPLAINTS, ORDER, CUTTING, CASE, UNWANTED, STAR, WEIGHTS], ids=["complaints", "order", "cutting", "case", "unwanted", "star", "weights"])
def test_language(cases):
    check(cases)


def test_the_rest_still_works():
    import base64, gzip
    texts = {"en": {"hello": "Hello", "long": "word " * 60}, "da": {"hello": "Hej"}}
    case = lambda path, **headers: {"texts": texts, "default": "en", "path": path, "headers": {k.replace("_", "-"): v for k, v in headers.items()}}
    a = respond(case("/", accept_language="da"), case("/long", ACCEPT_LANGUAGE="da"), case("/nowhere", Accept_Language="da"), *[case("/long", Accept_Encoding=e) for e in ("gzip", "br, gzip;q=0.5", "*", "gzip;q=0", "br", "gzip;q=0, br")], case("/", Accept_Encoding="gzip"))
    assert [(s, h["Content-Language"]) for s, h, _ in a[:3]] == [(200, "da"), (200, "da"), (404, "da")]
    assert base64.b64decode(a[0][2]) == b"Hej" and base64.b64decode(a[1][2]).startswith(b"word ")
    assert [h.get("Content-Encoding") for _, h, _ in a[3:]] == ["gzip", "gzip", "gzip", None, None, None, None]
    assert gzip.decompress(base64.b64decode(a[3][2])) == base64.b64decode(a[6][2]) == ("word " * 60).encode()
    assert all(h["Vary"] == "Accept-Language, Accept-Encoding" and h["Content-Type"] == "text/plain; charset=utf-8" for _, h, _ in a)


def test_changelog():
    text = open("/home/user/tidemark/CHANGELOG.md").read()
    new = re.search(r"(?ms)^## Unreleased\n(.*?)^## 1\.3\.0$", text)
    assert new and re.search(r"(?m)^[-*] \S", new[1])
    assert "- Bodies of 200 bytes and more are compressed." in text and "## 1.2.0" in text
