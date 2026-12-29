"""What the five browser tasks have in common. The agent works in a real browser through BrowserGym; the sites are our own.

The agent is root in its container, so its version of a site proves nothing. Only the list of its actions counts: the hidden test
does them again with a new browser and a new site in a clean container, and compares what the site knows in the end."""
import json
from pathlib import Path

from .repair import here

WEB = Path(__file__).resolve().parent.parent / "web"
SOURCE = {"title": "BrowserGym (ServiceNow)", "part": "browsergym-core 0.14.3: page descriptions, actions and the interface for tasks", "url": "https://github.com/ServiceNow/BrowserGym",
          "licence": "Apache-2.0, ServiceNow. Used as a library. Sites, data and tasks written anew"}

HOW = """There is a browser for this: the command `browse`. `browse --help` explains it, and `browse show` shows the page. You are signed in already.

You are done when the site is in the right state; there is no file to write. We will do the actions that you did in the browser once more, with a new browser and the site as it is now, and look at the result. So only what you do with `browse` counts."""

SOLVER = r'''import math, re, subprocess
from datetime import date, timedelta

page = ""


def browse(*args):
    global page
    p = subprocess.run(["browse", *args], capture_output=True, text=True)
    assert p.returncode == 0 and "\nThe last action failed" not in p.stdout, (args, p.stdout[:600], p.stderr[-600:])
    page = p.stdout


def do(action, *args):
    browse("do", f"{action}({', '.join(map(repr, args))})")


def find(role, name=None, nth=0):
    found = [m[1] for m in re.finditer(rf"^\s*\[(\w+)\] {role} (.*)$", page, re.M) if name is None or m[2].startswith(repr(name)) or m[2].startswith('"' + name + '"')]
    assert len(found) > nth, (role, name, page[:3000])
    return found[nth]


def there(role, name):
    return re.search(rf"\] {role} {re.escape(repr(name))}", page) is not None


def click(role, name, nth=0):
    do("click", find(role, name, nth))


def fill(name, value):
    do("fill", find("textbox", name), str(value))


def choose(name, option):
    do("select_option", find("combobox", name), str(option))


def quoted(line):
    m = re.search(r"\] \w+ ('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")", line)
    return eval(m[1]) if m else ""


def rows():
    """The texts of the cells of every row on the page."""
    found, depth = [], 0
    for line in page.split("\n"):
        if re.search(r"\] row ", line):
            found.append([])
        elif re.search(r"\] (gridcell|cell) ", line):
            found[-1].append(quoted(line))
    return [r for r in found if r]


def items():
    """The texts of the points of all lists."""
    return [t.strip() for t in re.findall(r"\] listitem ''\n(?:\s*\[\w+\] \w+ ''\n)*\s*StaticText '((?:[^'\\]|\\.)*)'", page.replace("\"", "'"))] + [eval(x) for x in re.findall(r"\] listitem ''\n\s*StaticText (\"[^\"]*\")", page)]


def says(words):
    return re.sub(r"\s+", " ", words) in re.sub(r"['\"]?\s*\n\s*StaticText ['\"]|\s+", " ", page)


'''

FINAL = '''import functools, json, subprocess

WANT = json.loads(@WANT@)
REST = json.loads(@REST@)


@functools.cache
def site():
    """What the site knows after the agent's actions, done again by this container's own browser."""
    p = subprocess.run(["python3", "-B", "/usr/local/lib/rsi_web/engine.py", "replay", "/var/lib/browse/actions.jsonl"], capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, (p.stdout + p.stderr)[-800:]
    return json.loads(p.stdout.splitlines()[-1])


@VIEW@


def test_what_was_asked():
    assert wanted(site()) == WANT


def test_nothing_else_has_changed():
    assert rest(site()) == REST
'''


def sections(app, start, site, task, truth, view, want, rest, solver, careless):
    data = {"start": start, "site": site}
    install = "set -euo pipefail\nrm -rf /usr/local/lib/rsi_web /var/lib/browse\nmkdir -p /usr/local/lib/rsi_web /var/lib/browse\ncd /usr/local/lib/rsi_web\n"
    engine = (WEB / "engine.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    return {
        "deliverables": ["/var/lib/browse/actions.jsonl"], "task": f"{task}\n\n{HOW}", "truth": truth,
        "setup": install + here("engine.py", engine) + here("site_of_this_task.py", (WEB / f"{app}.py").read_text(encoding="utf-8").replace("\r\n", "\n")) + here("data.json", json.dumps(data, indent=0), "JSON")
        + here("/usr/local/bin/browse", '#!/bin/sh\nexec python3 -B /usr/local/lib/rsi_web/engine.py "$@"', "SH") + "chmod 755 /usr/local/bin/browse\n: > /var/lib/browse/actions.jsonl",
        "initial_test": "import subprocess\n\ndef test_the_first_page():\n    p = subprocess.run(['browse', 'show'], capture_output=True, text=True, timeout=120)\n    assert p.returncode == 0 and 'Tab 0 (active)' in p.stdout, p.stdout[-500:] + p.stderr[-500:]",
        "final_test": FINAL.replace("@WANT@", repr(json.dumps(want, sort_keys=True))).replace("@REST@", repr(json.dumps(rest, sort_keys=True))).replace("@VIEW@", view.strip("\n")),
        "solution": "set -euo pipefail\nbrowse --help | head -3\n" + here("/tmp/solve.py", SOLVER + solver.strip("\n")) + "python3 -B /tmp/solve.py\nwc -l /var/lib/browse/actions.jsonl",
        "careless": json.dumps(careless, indent=1),
        "browser": {"app": app, "start": start, "site": site, "goal": task, "view": view, "want": want, "rest": rest}}      # for web/gym.py


def card(skill, tags=("wrong result", "claimed success without checking")):
    return {"skill": skill, "group": "Work in a web browser", "graders": ["state"], "split": "train", "measured_by": [], "failure_tags": list(tags), "source": SOURCE, "web": True}
