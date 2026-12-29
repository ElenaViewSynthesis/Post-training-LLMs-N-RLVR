"""Makes rollout.svg and rollout-dark.svg, the animated pictures in the README, from the drawing and the steps in rollout.html.

  python browsergym-environments/assets/make_svg.py        # after every change to rollout.html

GitHub shows an SVG as a picture, so it can't run scripts. The animation is CSS: one turn through the steps of a solved rollout, and again."""
import json
import re
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLOURS = {  # as in rollout.html
    "rollout.svg": dict(bg="#ffffff", card="#ffffff", ink="#1f2328", mut="#59636e", line="#59636e", rule="#d1d9e0", c1="#0969da", c2="#875700", c3="#8250df", c4="#15702f", c5="#bf3989", c6="#1b7c83", red="#cf222e", chrome="#e6eaef", panel="#0757b8"),
    "rollout-dark.svg": dict(bg="#0d1117", card="#161b22", ink="#e6edf3", mut="#9ea7b3", line="#8b949e", rule="#30363d", c1="#58a6ff", c2="#d29922", c3="#bc8cff", c4="#3fb950", c5="#f778ba", c6="#39c5cf", red="#ff7b72", chrome="#30363d", panel="#0c2d6b")}
TURN = [("1", 2.6), ("2", 2.6), ("3", 2.6), ("4", 2.2), ("5", 2.6), ("6", 2.2), ("7", 4.6), ("8", 2.6), ("r", 5.6), ("d", 2.4), ("9", 2.8), ("10", 5.2), ("11", 3), ("12", 3.4)]      # step, seconds
SAYS = {"1": "The trainer asks for a rollout of one task", "2": "The agent's container starts. Nothing about the site is in it", "3": "A browser next to the evaluator opens a fresh site", "4": "The harness asks the model",
        "5": "The model answers with a tool call: seven actions in the browser", "6": "The call goes to the browser server", "7": "Each action is checked, done in Chromium and noted down", "8": "The agent gets the new page, as a tree of elements",
        "r": "This repeats until the room is booked", "d": "A reply without a tool call ends the rollout", "9": "Only the list of actions goes to the grader", "10": "A clean container does all of them again, on a fresh site",
        "11": "Is the site what was asked for, and nothing else changed?", "12": "The trainer gets the reward: 1"}
TOTAL = sum(s for _, s in TURN)


def windows(steps):
    """[(start, end)] in percent for the steps that are named"""
    found, t = [], 0
    for step, seconds in TURN:
        if step in steps:
            if found and abs(found[-1][1] - t) < 1e-6:
                found[-1][1] = t + seconds
            else:
                found.append([t, t + seconds])
        t += seconds
    return [(100 * a / TOTAL, 100 * b / TOTAL) for a, b in found]


class Css:
    def __init__(self):
        self.rules, self.names = [], {}

    def shown(self, spans):
        """The class of something that is visible only in these spans of time."""
        key = []
        for a, b in sorted((round(a, 2), round(b, 2)) for a, b in spans):
            if key and a <= key[-1][1] + 0.02:          # without a gap: otherwise it would fade between them
                key[-1] = key[-1][0], max(b, key[-1][1])
            else:
                key.append((a, b))
        key = tuple(key)
        if key not in self.names:
            name, frames = f"t{len(self.names)}", {0: 0, 100: 0}
            for a, b in key:
                frames |= {max(a - 0.01, 0): 0 if a else 1, a: 1, min(b, 100): 1}
                if b < 100:
                    frames[b + 0.01] = 0
                else:
                    frames[100] = 1
            self.names[key] = name
            self.rules.append(f"@keyframes {name}{{{''.join(f'{p:.2f}%{{opacity:{o}}}' for p, o in sorted(frames.items()))}}}.{name}{{opacity:0;animation:{name} {TOTAL:.1f}s linear infinite}}")
        return self.names[key]


def picture(html, colours):
    data, frames = (json.loads(re.search(rf'<script type="application/json" id="{i}">(.*?)</script>', html, re.S)[1]) for i in ("data", "frames"))
    body = re.search(r'<svg id="map"[^>]*>(.*?)</svg>', html, re.S)[1]
    says = re.search(r'<svg id="map"[^>]*aria-label="([^"]*)"', html)[1]
    css, steps, extra, starts, t = Css(), data["steps"], [], {}, 0
    for step, seconds in TURN:
        starts[step] = t, seconds
        t += seconds
    # parts and arrows that are active, as a second drawing on top
    for kind, key in (("n", "on"), ("f", "w"), ("e", "e")):
        for name in dict.fromkeys(x for step, _ in TURN for x in steps[step].get(key, [])):
            cls = css.shown(windows([s for s, _ in TURN if name in steps[s].get(key, [])]))
            group = re.search(rf'<g id="{kind}-{name}" class="\w+">(.*?)</g>(?=\s*<|\s*$)', body, re.S)[1]
            if kind != "e":
                x, y, w, h, r = re.search(r'<rect class="\w+ s\d" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" rx="([\d.]+)"', group).groups()
                extra.append(f'<rect class="hi {cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"/>')
                continue
            paths = re.findall(r'<path class="flow" d="([^"]+)"', group)
            extra.append(f'<g class="{cls}">' + "".join(f'<path class="go" d="{d}" marker-end="url(#on)"/>' + (f'<circle class="pk" r="5.5"><animateMotion dur="1.5s" repeatCount="indefinite" path="{d}"/></circle>' if name != "7" else "") for d in paths)
                         + re.sub(r'class="bf"', 'class="bn1"', "".join(re.findall(r"<circle.*?/>|<text.*?</text>", group))) + "</g>")
    # the page in the window, and the list that grows
    at = {}                                     # picture -> when it is shown
    for step, _ in TURN:
        a, b = steps[step].get("f", [0, 0])
        start, seconds = starts[step]
        pause = 0.9 if b > a else 0
        each = (seconds - pause) / (b - a + 1)
        for k in range(a, b + 1):
            at.setdefault(k, []).append((start + (k - a) * each, start + (k - a + 1) * each + (pause if k == b else 0)))
    percent = lambda spans: [(100 * a / TOTAL, 100 * b / TOTAL) for a, b in spans]
    same = {1: 0, 7: 6, 13: 11}                 # pictures that look alike
    for k in sorted({same.get(k, k) for k in at}):
        spans = sorted(s for j, ss in at.items() if same.get(j, j) == k for s in ss)
        extra.append(f'<image class="{css.shown(percent(spans))}{' still' if k == max(at) else ''}" x="466.5" y="197.5" width="187" height="127" preserveAspectRatio="xMidYMin slice" href="{frames[k]}"/>')
    for k, name in enumerate(data["names"], 1):
        first = min(a for a, _ in at[k])
        extra.append(f'<text class="q {css.shown(percent([(first, TOTAL)]))} still" x="684" y="{191 + (k - 1) * 12.6:.1f}">{escape(name)}</text>')
    a, seconds = starts["10"]
    css.rules.append(f"@keyframes again{{0%,{100 * a / TOTAL:.2f}%{{transform:scaleX(0)}}{100 * (a + seconds - 0.9) / TOTAL:.2f}%,100%{{transform:scaleX(1)}}}}.again{{transform-origin:477px 0;animation:again {TOTAL:.1f}s linear infinite}}")
    extra.append('<rect class="fill2 again" x="477" y="515" width="120" height="5" rx="2.5"/>')
    done = css.shown(windows(["11", "12"]))
    extra.append(f'<g class="{done} still"><rect class="wipe" x="654" y="491" width="126" height="36"/><text class="d ok" x="655" y="503">✓ what was asked</text><text class="d ok" x="655" y="521">✓ nothing else</text></g>')
    said = "".join(f'<text class="says {css.shown(windows([s]))}{' still' if s == TURN[-1][0] else ''}" x="410" y="720" text-anchor="middle">{escape(SAYS[s])}</text>' for s, _ in TURN)
    body = re.sub(r'<image id="shot".*?/>|<g id="list"></g>', "", body)
    body = re.sub(r' (?:id|role|tabindex)="(?!a"|on")[^"]*"', "", body)
    c = colours
    style = f"""text{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif;fill:{c['ink']}}}
.m,.mb,.nm,.q{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}}
.n,.bn{{font-size:14px;font-weight:600}}.nm{{font-size:13.5px;font-weight:700}}.nc{{font-size:13px;font-weight:600}}.mb{{font-size:11.5px;font-weight:700}}
.m,.s{{font-size:11.5px;fill:{c['mut']}}}.d{{font-size:12px;fill:{c['mut']}}}.l{{font-size:11.5px;font-weight:500}}.bt{{font-size:10.5px;font-weight:700;fill:{c['bg']}}}.q{{font-size:10.5px;fill:{c['mut']}}}
.bg{{fill:{c['bg']}}}.card{{fill:{c['card']};stroke-width:1.25}}.cont{{fill:{c['card']};stroke-width:2.25}}.band{{fill-opacity:.1}}.bf{{fill:{c['ink']}}}.wipe{{fill:{c['card']}}}
.flow{{fill:none;stroke:{c['line']};stroke-width:1.75}}.af{{fill:{c['line']}}}.aon,.pk,.bn1{{fill:{c['c1']}}}.r{{fill:{c['red']}}}.f3{{fill:{c['c3']}}}.f4{{fill:{c['c4']}}}.ok{{fill:{c['c4']};font-weight:700}}
{"".join(f".s{i}{{stroke:{c[f'c{i}']}}}" for i in range(1, 7))}.rail{{fill:{c['rule']}}}.fill{{fill:{c['c1']}}}.fill2{{fill:{c['c2']}}}.chrome{{fill:{c['chrome']}}}.win{{fill:#fff;stroke:{c['line']}}}
.hi{{fill:none;stroke:{c['c1']};stroke-width:3}}.go{{fill:none;stroke:{c['c1']};stroke-width:3;stroke-dasharray:7 5;animation:go .6s linear infinite}}@keyframes go{{to{{stroke-dashoffset:-12}}}}
.bar{{fill:{c['panel']}}}.says{{font-size:15px;font-weight:600;fill:#fff}}
{"".join(css.rules)}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.pk{{display:none}}.still{{opacity:1!important}}}}"""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 738" width="820" height="738" role="img" aria-labelledby="t d">\n<title id="t">One rollout in a browser</title>\n<desc id="d">{says}</desc>\n'
            f"<!-- Made by make_svg.py from rollout.html. Don't edit. -->\n<style>{style}</style>\n<rect class=\"bg\" width=\"820\" height=\"738\"/>\n{body.strip()}\n{chr(10).join(extra)}\n<rect class=\"bar\" x=\"20\" y=\"696\" width=\"780\" height=\"34\" rx=\"9\"/>\n{said}\n</svg>\n")


if __name__ == "__main__":
    html = (HERE / "rollout.html").read_text(encoding="utf-8")
    for name, colours in COLOURS.items():
        out = picture(html, colours)
        (HERE / name).write_text(out, encoding="utf-8", newline="\n")
        print(name, len(out.encode()), "bytes")
