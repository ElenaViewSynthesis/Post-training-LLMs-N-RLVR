import json
import subprocess

WAS_WRONG = json.loads('{"parse.parse(\\"{:ti}\\", \\"2026-03-01T10:00:00+02:00\\")[0].utcoffset()": "datetime.timedelta(seconds=7200)", "parse.parse(\\"{:ti}\\", \\"2026-03-01T10:00:00-05:30\\")[0].utcoffset()": "datetime.timedelta(days=-1, seconds=66600)", "parse.parse(\\"{:ti}\\", \\"1999-12-31T23:59:59+0100\\")[0].utcoffset()": "datetime.timedelta(seconds=3600)", "parse.parse(\\"at {:tg} it rang\\", \\"at 20/1/1972 10:21:36 AM +1:00 it rang\\")[0].utcoffset()": "datetime.timedelta(seconds=3600)", "parse.parse(\\"{:te}\\", \\"Mon, 21 Nov 2011 10:21:36 -0900\\")[0].isoformat()": "\'2011-11-21T10:21:36-09:00\'", "parse.parse(\\"{:th}\\", \\"21/Nov/2011:00:07:11 +1030\\")[0].isoformat()": "\'2011-11-21T00:07:11+10:30\'"}')
WAS_RIGHT = json.loads('{"parse.parse(\\"{:ti}\\", \\"2026-03-01T10:00:00Z\\")[0].utcoffset()": "datetime.timedelta(0)", "parse.parse(\\"{:ti}\\", \\"2026-03-01T10:00:00\\")[0].isoformat()": "\'2026-03-01T10:00:00\'", "parse.parse(\\"{:ti}\\", \\"2026-03-01\\")[0].isoformat()": "\'2026-03-01T00:00:00\'", "parse.parse(\\"{:tt}\\", \\"10:21:36 PM\\")[0].isoformat()": "\'22:21:36\'", "parse.parse(\\"{:d} of {:d}\\", \\"3 of 17\\").fixed": "(3, 17)", "parse.parse(\\"{a:w}-{b:w}\\", \\"x-y\\").named": "{\'a\': \'x\', \'b\': \'y\'}", "parse.parse(\\"{:x}\\", \\"0x1f\\")[0]": "31", "parse.parse(\\"{:f}\\", \\"3.25\\")[0]": "3.25", "parse.parse(\\"{:>}\\", \\"   right\\")[0]": "\'right\'", "parse.search(\\"age: {:d}\\\\n\\", \\"name: Rufus\\\\nage: 42\\\\n\\")[0]": "42", "[r[0] for r in parse.findall(\\">{}<\\", \\"<p>one <b>two</b> three</p>\\")]": "[\'one \', \'two\', \' three\']", "parse.parse(\\"nothing\\", \\"else\\")": "None", "parse.parse(\\"{p[name]} {p[age]:d}\\", \\"Ann 30\\").named": "{\'p\': {\'name\': \'Ann\', \'age\': 30}}", "parse.with_pattern(r\\"\\\\d+\\")(lambda t: int(t)).pattern": "\'\\\\\\\\d+\'"}')
ASK = "import json, sys\nsys.path.insert(0, '/home/dev/parse')\nimport parse\n\n\ndef answer(expression):\n    try:\n        return repr(eval(expression))\n    except Exception as error:\n        return type(error).__name__\n\n\nprint(json.dumps([answer(x) for x in json.load(sys.stdin)]))"


def answers(expected):
    """The package runs in a process of its own, which says only what comes out."""
    p = subprocess.run(["python3", "-B", "-c", ASK], input=json.dumps(list(expected)), capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    return dict(zip(expected, json.loads(p.stdout.splitlines()[-1])))


def test_the_bug_is_gone():
    assert answers(WAS_WRONG) == WAS_WRONG


def test_the_rest_still_works():
    assert answers(WAS_RIGHT) == WAS_RIGHT
