"""Makes the animated pictures in the README from the data in harness.html: harness.svg and loops.svg, each also for the dark theme.

  python docs/assets/make_svg.py        # after every change to harness.html

GitHub shows an SVG as a picture, so it can't run scripts. harness.svg goes through the route "Train a model" with CSS, again and again."""
import json
import re
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIGHT = dict(bg="#ffffff", card="#ffffff", ink="#1f2328", mut="#59636e", c1="#0969da", c2="#875700", c3="#8250df", c4="#15702f", c5="#bf3989", c6="#1b7c83", red="#cf222e", panel="#0757b8", tag="#ffffff")
DARK = dict(bg="#0d1117", card="#161b22", ink="#e6edf3", mut="#9ea7b3", c1="#58a6ff", c2="#d29922", c3="#bc8cff", c4="#3fb950", c5="#f778ba", c6="#39c5cf", red="#ff7b72", panel="#0c2d6b", tag="#0d1117")
SECONDS = 3.6
FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif'


def css(c):
    return f"""text{{font-family:{FONT};fill:{c['ink']}}}.n,.z{{font-size:14px;font-weight:600}}.d{{font-size:12px;fill:{c['mut']}}}.s{{font-size:11.5px;font-weight:400;fill:{c['mut']}}}
.bg{{fill:{c['bg']}}}.card{{fill:{c['card']};stroke-width:1.25}}.zone{{fill-opacity:.1}}.out{{opacity:.4}}.ed{{fill:none;stroke:{c['mut']};stroke-width:1.75;opacity:.5}}.ah{{fill:{c['mut']}}}.an,.pk{{fill:{c['c1']}}}
.hi{{fill:none;stroke:{c['c1']};stroke-width:3}}.go{{fill:none;stroke:{c['c1']};stroke-width:3;stroke-dasharray:7 5;animation:go .6s linear infinite}}@keyframes go{{to{{stroke-dashoffset:-12}}}}
.tag{{fill:{c['c1']}}}.tt{{font-size:12px;font-weight:700;fill:{c['tag']}}}.bar{{fill:{c['panel']}}}.says{{font-size:15px;font-weight:600;fill:#fff}}
"""


def head(w, h, title, says):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t d">\n<title id="t">{title}</title>\n<desc id="d">{escape(says)}</desc>\n<!-- Made by make_svg.py from harness.html. Don\'t edit. -->\n'


def harness(data, says, c):
    col = lambda k: c[k]
    steps = next(r[2] for r in data["routes"] if r[0] == "train")
    total, rules, names = SECONDS * len(steps), [], {}

    def shown(which):
        """The class of something that is visible only in these steps."""
        spans = []
        for i in sorted(which):
            if spans and spans[-1][1] == i:
                spans[-1][1] = i + 1
            else:
                spans.append([i, i + 1])
        key = str(spans)
        if key not in names:
            names[key], frames = f"t{len(names)}", {0.0: 0, 100.0: 0}
            for a, b in spans:
                a, b = 100 * a / len(steps), 100 * b / len(steps)
                frames |= {max(a - .01, 0): 0 if a else 1, a: 1, b: 1} | ({b + .01: 0} if b < 100 else {})
            rules.append(f"@keyframes {names[key]}{{{''.join(f'{p:.2f}%{{opacity:{o}}}' for p, o in sorted(frames.items()))}}}.{names[key]}{{opacity:0;animation:{names[key]} {total:.1f}s linear infinite}}")
        return names[key]

    used = {n for s in steps for n in s["on"] + s.get("w", [])}
    out = ['<defs><marker id="a" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path class="ah" d="M0 0 10 5 0 10z"/></marker><marker id="on" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path class="an" d="M0 0 10 5 0 10z"/></marker></defs>', '<rect class="bg" width="884" height="884"/>']
    for x, y, w, h, title, sub, k, *at in data["zones"]:
        at = at[0] if at else None
        out.append(f'<rect class="zone" x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{col(k)}"/><text class="z" x="{at if isinstance(at, int) else x + 16}" y="{y + h - 11 if at == "low" else y + 20}" style="fill:{col(k)}">{title}' + (f'<tspan class="s" dx="9">{sub}</tspan>' if at in ("low", "row") else "") + "</text>"
                   + (f'<text class="s" x="{x + w - 14}" y="{y + 20}" text-anchor="end">{sub}</text>' if sub and not at else ""))
    for i, x, y, w, h, title, lines, k in data["nodes"]:
        out.append(f'<g{"" if i in used else " class=" + chr(34) + "out" + chr(34)}><rect class="card" x="{x}" y="{y}" width="{w}" height="{h}" rx="9" stroke="{col(k)}"/><text class="n" x="{x + 12}" y="{y + ((18 if h < 50 else 20) if lines else 22)}">{escape(title)}</text>'
                   + "".join(f'<text class="d" x="{x + 12}" y="{y + (34 if h < 50 else 36.5) + n * 15.5}">{escape(v)}</text>' for n, v in enumerate(lines)) + "</g>")
    edges = {e for s in steps for e, _ in s["e"]}
    out += [f'<path class="ed" d="{data["edges"][e][0]}" marker-end="url(#a)"/>' for e in data["edges"] if e in edges]
    for i, x, y, w, h, *_ in data["nodes"]:
        if at := [n for n, s in enumerate(steps) if i in s["on"] + s.get("w", [])]:
            out.append(f'<rect class="hi {shown(at)}" x="{x}" y="{y}" width="{w}" height="{h}" rx="9"/>')
    for n, s in enumerate(steps):
        out.append(f'<g class="{shown([n])}">' + "".join(f'<path class="go" d="{data["edges"][e][0]}" marker-end="url(#on)"/><circle class="pk" r="5.5"><animateMotion dur="1.6s" repeatCount="indefinite" path="{data["edges"][e][0]}"/></circle>' for e, _ in s["e"])
                   + "".join(f'<rect class="tag" x="{data["edges"][e][1] - len(t) * 3.4 - 9:.1f}" y="{data["edges"][e][2] - 8.5}" width="{len(t) * 6.8 + 18:.1f}" height="17" rx="8.5"/><text class="tt" x="{data["edges"][e][1]}" y="{data["edges"][e][2] + 4}" text-anchor="middle">{escape(t)}</text>' for e, t in s["e"] if t) + "</g>")
    out.append('<rect class="bar" x="20" y="842" width="844" height="34" rx="9"/>')
    out += [f'<text class="says {shown([n])}{" still" if n == 0 else ""}" x="442" y="864.5" text-anchor="middle">{n + 1}. {escape(s["t"])}</text>' for n, s in enumerate(steps)]
    style = css(c) + "".join(rules) + "\n@media(prefers-reduced-motion:reduce){*{animation:none!important}.pk{display:none}.still{opacity:1!important}}"
    return head(884, 884, "How the RL environments run", says) + f"<style>{style}</style>\n" + "\n".join(out) + "\n</svg>\n"


def loops(data, c):
    laps, out = [230.4, 115.2, 57.6, 28.8, 9.6, 2.4], ['<rect class="bg" width="860" height="452"/>']
    notes = ["50 steps", "4 tasks, 8 rollouts of each", "8 rollouts, compared with each other", "one agent, one container, one reward", "1 to 3, each a real message", "100 at most in a rollout"]
    for k, r in enumerate(data["rings"]):
        x, y, w, h, q = 10 + k * 38, 20 + k * 36, 840 - 76 * k, 424 - 72 * k, 18
        path = f"M{x + q} {y}H{x + w - q}a{q} {q} 0 0 1 {q} {q}V{y + h - q}a{q} {q} 0 0 1-{q} {q}H{x + q}a{q} {q} 0 0 1-{q}-{q}V{y + q}a{q} {q} 0 0 1 {q}-{q}z"
        out.append(f'<path d="{path}" fill="{c[r[7]]}" fill-opacity=".06" stroke="{c[r[7]]}" stroke-width="2"/><text class="n" x="{x + 20}" y="{y + 24}">{r[0]}<tspan class="d" dx="8" font-weight="400">{notes[k]}</tspan></text>'
                   f'<circle class="pk2" r="8" fill="{c[r[7]]}"><animateMotion dur="{laps[k]}s" repeatCount="indefinite" path="{path}"/></circle>')
    out += [f'<text class="ph p{k}" x="{268 + 108 * k}" y="246" text-anchor="middle">{t}</text>' for k, t in enumerate(("Ask", "Reply", "Act", "Look"))]
    style = css(c) + f".ph{{font-size:15px;font-weight:600}}@keyframes ph{{0%,25%{{fill:{c['c1']};opacity:1}}25.1%,100%{{opacity:.4}}}}" + "".join(f".p{k}{{animation:ph 2.4s linear {.6 * k - 2.4:.1f}s infinite}}" for k in range(4)) + "@media(prefers-reduced-motion:reduce){.ph{animation:none}.pk2{display:none}}"
    says = "Six loops inside each other, from outside to inside: " + "; ".join(f"{r[0]}, {n}" for r, n in zip(data["rings"], notes)) + ". A turn is: ask, reply, act, look."
    return head(860, 452, "Loops inside loops", says) + f"<style>{style}</style>\n" + "\n".join(out) + "\n</svg>\n"


if __name__ == "__main__":
    html = (HERE / "harness.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)[1])
    says = re.search(r'<svg id="map"[^>]*aria-label="([^"]*)"', html)[1]
    for end, colours in (("", LIGHT), ("-dark", DARK)):
        for name, text in (("harness", harness(data, says, colours)), ("loops", loops(data, colours))):
            (HERE / f"{name}{end}.svg").write_text(text, encoding="utf-8", newline="\n")
            print(f"{name}{end}.svg", len(text.encode()), "bytes")
