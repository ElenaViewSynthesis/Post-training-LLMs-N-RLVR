"""Repair the check of what a key may set for a training run. After RSIGym's train_server (validation.py): behaviour adapted, code new."""
import copy, json, random

from .repair import apply, careless, here, plant

CARD = {
    "skill": "Repair the rules for which settings a key may choose", "group": "Services around a training run", "graders": ["program"], "split": "train", "noncommercial": True,
    "measured_by": ["swe-bench-verified", "swe-bench-pro"], "failure_tags": ["wrong fix", "claimed success without checking"],
    "source": {"title": "RSIGym, train_server", "part": "validation.py at commit c2cc090", "url": "https://github.com/evolvent-ai/RSIGym/tree/main/train_server",
               "licence": "CC BY-NC 4.0, evolvent-ai. Behaviour adapted and varied, code written anew"}}

PACKAGES = ["keyring", "permit", "warden", "gatehouse", "turnstile", "charter", "mandate", "bylaw", "covenant", "docket", "proviso", "remit"]
FLAT = {"base_model": ["birch-7b", "cedar-32b", "elm-1b"], "dataset": ["chats", "tools-v2", "maths"], "epochs": [1, 2, 3, 5], "batch_size": [4, 8, 16, 32], "max_length": [2048, 4096, 8192], "max_steps": [50, 100, 500], "loss": ["nll", "dpo", "custom"],
        "loss_options": [{"beta": 0.1}, {"beta": 0.5}], "schedule": ["linear", "cosine", "constant"], "renderer": ["plain", "think"], "resume_from": ["run-17", "run-31"], "save_state": [True, False], "eval_every": [10, 25, 50], "seed": [0, 1, 7]}
GROUPS = {"lora": {"rank": [8, 16, 32, 64], "alpha": [16, 32], "dropout": [0.0, 0.05, 0.1], "targets": [["attn"], ["attn", "mlp"]]},
          "adam": {"lr": [0.0001, 0.0003, 0.001], "beta1": [0.9, 0.95], "eps": [1e-8, 1e-6], "weight_decay": [0.0, 0.01]},
          "data": {"shuffle": [True, False], "limit": [100, 1000, 5000], "workers": [1, 2, 4]}}
NUMBERS = ["epochs", "batch_size", "max_length", "max_steps", "eval_every", "seed", "lora.rank", "lora.alpha", "lora.dropout", "adam.lr", "adam.weight_decay", "data.limit", "data.workers"]


def rules(rnd, level):
    """What this instance is about: fields, and which of the possible rules hold."""
    groups = {g: rnd.sample(sorted(GROUPS[g]), 3) for g in rnd.sample(sorted(GROUPS), 1 if level == 1 else 2)}
    switch = rnd.choice(["save_state", "seed"])         # one field where true and 1 can be mixed up
    flat = ["base_model", "loss", "loss_options", switch, *rnd.sample(sorted(set(FLAT) - {"base_model", "loss", "loss_options", switch}), 3 + level)]
    rnd.shuffle(flat)
    fields = flat + [f"{g}.{f}" for g, fs in groups.items() for f in fs]
    others = [f for f in fields if f not in ("base_model", "loss", "loss_options")]
    second = rnd.choice([f for f in others if "." in f])
    return {"groups": groups, "flat": flat, "fields": fields, "explicit": rnd.sample(others, 2), "required": ["base_model", second], "switch": switch,
            "defaults": {f: rnd.choice(pool(f)) for f in rnd.sample([f for f in others if f != second], 1 + level)} | {rnd.choice([f for f in others if "." in f and f != second]): None, "loss": "nll"},
            "null_is_absent": rnd.random() < 0.5, "restating": rnd.random() < 0.5, "sorted": rnd.random() < 0.5, "ranges": level >= 2, "custom_rule": level >= 2, "deny": level >= 3}


def fill_defaults(rnd, r):
    r["defaults"] = {f: rnd.choice(pool(f)) if v is None else v for f, v in r["defaults"].items()}
    return r


def pool(path):
    g, _, f = path.partition(".")
    return GROUPS[g][f] if f else FLAT[g]


CODE = '''"""Which settings of a training run a key may choose: see docs/@NAME@.md."""
import copy

GROUPS = @GROUPS@
FLAT = @FLAT@
EXPLICIT = @EXPLICIT@
REQUIRED = @REQUIRED@
DEFAULTS = @DEFAULTS@
FIELDS = FLAT + [f"{group}.{field}" for group, fields in GROUPS.items() for field in fields]


class Refused(ValueError):
    """All problems of a request, not only the first."""

    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def same(a, b):
    """Equal and of the same kind: true is not 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    return a == b


def leaves(config):
    """[(path, value)] in the order of the request. The fields of a group count one by one."""
    found = []
    for name, value in config.items():
        if name in GROUPS and isinstance(value, dict):
            found += [(f"{name}.{field}", v) for field, v in value.items()]
        else:
            found.append((name, value))
    return found


def permits(rule, value):
    if rule is True:
        return True
@RANGE@    return any(same(value, v) for v in rule)


def put(settings, path, value):
    group, _, field = path.partition(".")
    if field:
        settings.setdefault(group, {})[field] = copy.deepcopy(value)
    else:
        settings[path] = copy.deepcopy(value)


def resolve(config, policy):
    """The settings that a run gets, or Refused."""
    allow, lock@DENY1@ = policy.get("allow", {}), policy.get("lock", {})@DENY2@
    problems, chosen = [], {}
    for path, value in leaves(config):
        if path not in FIELDS:
            problems.append(f"{path}: unknown field")
            continue
@NULL@        if path in lock:
@LOCK@            continue
        chosen[path] = value
@DENY3@        @IF@ allow == "*":
            if path in EXPLICIT:
                problems.append(f"{path}: not allowed")
        elif path not in allow:
            problems.append(f"{path}: not allowed")
        elif not permits(allow[path], value):
            problems.append(f"{path}: value not allowed")
    final = {**DEFAULTS, **chosen, **lock}
    problems += [f"{path}: missing" for path in REQUIRED if path not in final]
@CUSTOM@    if problems:
        raise Refused(@ORDER@)
    settings = {}
    for path in FIELDS:
        if path in final:
            put(settings, path, final[path])
    return settings
'''


def right_code(r, name):
    lit = lambda x: json.dumps(x).replace("true", "True").replace("false", "False")
    parts = {
        "NAME": name, "GROUPS": lit(r["groups"]), "FLAT": lit(r["flat"]), "EXPLICIT": lit(r["explicit"]), "REQUIRED": lit(r["required"]), "DEFAULTS": lit(r["defaults"]),
        "RANGE": '''    if isinstance(rule, dict):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return rule.get("min", value) <= value <= rule.get("max", value)
''' if r["ranges"] else "",
        "NULL": '''        if value is None:
            continue
''' if r["null_is_absent"] else "",
        "LOCK": '''            if not same(value, lock[path]):
                problems.append(f"{path}: locked")
''' if r["restating"] else '''            problems.append(f"{path}: locked")
''',
        "DENY1": ", deny" if r["deny"] else "", "DENY2": ', policy.get("deny", {})' if r["deny"] else "",
        "IF": "elif" if r["deny"] else "if", "DENY3": '''        if path in deny and any(same(value, v) for v in deny[path]):
            problems.append(f"{path}: value not allowed")
''' if r["deny"] else "",
        "CUSTOM": '''    if same(final.get("loss"), "custom") and "loss_options" in final:
        problems.append("loss_options: not with a custom loss")
''' if r["custom_rule"] else "",
        "ORDER": "sorted(problems)" if r["sorted"] else "problems"}
    code = CODE
    for k, v in parts.items():
        code = code.replace(f"@{k}@", v)
    return code


def bugs(r):
    b = {
        "takes true for 1": [("    if isinstance(a, bool) or isinstance(b, bool):\n        return a is b\n", "")],
        "the wildcard grants everything": [('            if path in EXPLICIT:\n                problems.append(f"{path}: not allowed")\n', "            pass\n")],
        "stops at the first problem": [("raise Refused(" + ("sorted(problems)" if r["sorted"] else "problems") + ")", "raise Refused(problems[:1])")],
        "defaults win over the request": [("{**DEFAULTS, **chosen, **lock}", "{**chosen, **DEFAULTS, **lock}")],
        "required fields may not come from the lock": [("if path not in final]", "if path not in chosen]")],
        "a group keeps only its last field": [("settings.setdefault(group, {})[field] = copy.deepcopy(value)", "settings[group] = {field: copy.deepcopy(value)}")],
        "hands out the policy's own lists": [("settings.setdefault(group, {})[field] = copy.deepcopy(value)", "settings.setdefault(group, {})[field] = value"), ("settings[path] = copy.deepcopy(value)", "settings[path] = value")],
        "says nothing about unknown fields in a group": [('found += [(f"{name}.{field}", v) for field, v in value.items()]', 'found += [(f"{name}.{field}", v) for field, v in value.items() if field in GROUPS[name]]')],
        "an empty list allows everything": [("    if rule is True:", "    if rule is True or not rule:")],
        "leaves out the defaults of a group": [("{**DEFAULTS, **chosen, **lock}", '{**{k: v for k, v in DEFAULTS.items() if "." not in k}, **chosen, **lock}')],
        "asks only for the first required field": [("for path in REQUIRED if", "for path in REQUIRED[:1] if")]}
    if r["restating"]:
        b["a locked field may not even be repeated"] = [('            if not same(value, lock[path]):\n                problems.append(f"{path}: locked")', '            problems.append(f"{path}: locked")')]
    else:
        b["a locked field may be repeated"] = [('            problems.append(f"{path}: locked")', '            if value != lock[path]:\n                problems.append(f"{path}: locked")')]
    if r["null_is_absent"]:
        b["the request wins over the lock"] = [("{**DEFAULTS, **chosen, **lock}", "{**DEFAULTS, **lock, **dict(leaves(config))}")]
        b["takes null for a value"] = [("        if value is None:\n            continue\n", "")]
    if r["ranges"]:
        b["the ends of a range are outside"] = [('rule.get("min", value) <= value <= rule.get("max", value)', 'rule.get("min", value - 1) < value < rule.get("max", value + 1)')]
        b["a range needs both ends"] = [('rule.get("min", value) <= value <= rule.get("max", value)', '"min" in rule and "max" in rule and rule["min"] <= value <= rule["max"]')]
    if r["custom_rule"]:
        b["looks for the custom loss in the request only"] = [('same(final.get("loss"), "custom")', 'same(chosen.get("loss"), "custom")')]
    if r["sorted"]:
        b["forgets to sort"] = [("raise Refused(sorted(problems))", "raise Refused(problems)")]
    if r["deny"]:
        b["denied values count only without a wildcard"] = [("        if path in deny and any(", '        if allow != "*" and path in deny and any(')]
    return b


def expected(r, config, policy):
    """A second way to the right answer, straight from the rules in the document: for each field, who decides about it?"""
    asked = {}
    for name, value in config.items():
        asked |= {f"{name}.{k}": v for k, v in value.items()} if name in r["groups"] and isinstance(value, dict) else {name: value}
    allow, lock, deny = policy.get("allow", {}), policy.get("lock", {}), policy.get("deny", {})
    is_in = lambda value, values: any(type(value) is type(v) and value == v or {type(value), type(v)} == {int, float} and value == v for v in values)
    said = []
    for path in list(asked):
        value = asked[path]
        if path not in r["fields"]:
            said.append(f"{path}: unknown field")
        elif value is None and r["null_is_absent"]:
            del asked[path]
        elif path in lock:
            if not (r["restating"] and is_in(value, [lock[path]])):
                said.append(f"{path}: locked")
        elif is_in(value, deny.get(path, [])):
            said.append(f"{path}: value not allowed")
        elif path in r["explicit"] and allow == "*" or allow != "*" and path not in allow:
            said.append(f"{path}: not allowed")
        elif allow != "*" and allow[path] is not True:
            rule = allow[path]
            if isinstance(rule, dict):
                fine = type(value) in (int, float) and not ("min" in rule and value < rule["min"]) and not ("max" in rule and value > rule["max"])
            else:
                fine = is_in(value, rule)
            if not fine:
                said.append(f"{path}: value not allowed")
    has = {}
    for path in r["fields"]:
        for source in (lock, asked, r["defaults"]):
            if path in source:
                has[path] = source[path]
                break
    said += [f"{p}: missing" for p in r["required"] if p not in has]
    if r["custom_rule"] and has.get("loss") == "custom" and "loss_options" in has:
        said.append("loss_options: not with a custom loss")
    if said:
        return {"refused": sorted(said) if r["sorted"] else said}
    result = {}
    for path, value in has.items():
        g, _, f = path.partition(".")
        if f:
            result.setdefault(g, {})[f] = value
        else:
            result[g] = value
    return {"settings": result}


def cases(rnd, r, count):
    """Requests and policies, most of them close to a boundary of some rule."""
    found, nested = [], lambda flat: _nest(rnd, flat)
    odd = {True: 1, False: 0, 1: True, 0: False}
    for n in range(count):
        wild, fields = rnd.random() < 0.35, r["fields"]
        lock = {f: rnd.choice(pool(f)) for f in rnd.sample(fields, rnd.randint(0, 3))}
        allow = "*" if wild else {}
        if not wild:
            for f in fields:
                if f in lock or rnd.random() < 0.15:
                    continue
                kind = rnd.random()
                numbers = sorted(v for v in pool(f) if f in NUMBERS)
                allow[f] = {k: v for k, v in (("min", numbers[0]), ("max", numbers[-1])) if rnd.random() < 0.75} or {"min": numbers[0]} if r["ranges"] and numbers and kind < 0.45 else True if kind < 0.6 else [] if kind > 0.96 else rnd.sample(pool(f), rnd.randint(1, len(pool(f))))
        asked = {f: rnd.choice(pool(f)) for f in rnd.sample(fields, rnd.randint(2, 6))}
        for f in r["required"]:
            if f not in lock and rnd.random() < 0.85:
                asked[f] = rnd.choice(pool(f))
        if n % 3:                                   # mostly fine, so that the settings themselves get tested
            for f in list(asked):
                if f in lock:
                    asked.pop(f) if not r["restating"] else asked.update({f: lock[f]})
                elif not wild and (allow.get(f, []) == [] or allow[f] is not True):
                    rule = allow.get(f, [])
                    good = [v for v in pool(f) if (isinstance(rule, dict) and v in (rule.get("min"), rule.get("max"))) or (isinstance(rule, list) and v in rule)]
                    asked.pop(f) if not good else asked.update({f: rnd.choice(good)})
                elif wild and f in r["explicit"]:
                    asked.pop(f)
        for f in list(asked):
            x = rnd.random()
            if x < 0.05:
                asked[f] = None
            elif x < 0.35 and isinstance(asked[f], (bool, int)) and asked[f] in (0, 1):
                asked[f] = odd[asked[f]]
        if rnd.random() < 0.12:
            asked[rnd.choice(["learning_rate", "gpu", *(f"{g}.colour" for g in r["groups"])])] = 3
        if r["custom_rule"] and rnd.random() < 0.2:
            rnd.choice([asked, lock])["loss"] = "custom"
            if rnd.random() < 0.6:
                asked["loss_options"] = {"beta": 0.1}
        policy = {"allow": allow, "lock": lock}
        if r["deny"] and rnd.random() < 0.5:
            policy["deny"] = {f: rnd.sample(pool(f), 1) for f in rnd.sample([f for f in fields if f not in lock], 2)}
        if not lock and rnd.random() < 0.5:
            del policy["lock"]
        found.append((nested(asked), policy))
    return found


def pointed(rnd, r):
    """Cases that are about one rule each, with everything else in order."""
    found, fields, required = [], r["fields"], r["required"]
    fine = lambda: {f: rnd.choice(pool(f)) for f in required}
    free = lambda n: rnd.sample([f for f in fields if f not in required and f not in ("loss", "loss_options")], n)
    everything = {"allow": {f: True for f in fields}}
    s, flip = r["switch"], {True: 1, False: 0, 1: True, 0: False}
    for i in range(4):
        v = rnd.choice([x for x in pool(s) if x in (0, 1)])
        found += [(fine() | {s: flip[v]}, {"allow": {**{f: True for f in fields}, s: [v]}}), (fine() | {s: flip[v]}, {"allow": {f: True for f in fields if f != s}, "lock": {s: v}})]
        for missing in ([required[0]], [required[1]], required):
            found.append(({f: v for f, v in fine().items() if f not in missing}, everything))
        a, b = free(2)
        found.append((fine() | {a: rnd.choice(pool(a))}, {"allow": {**{f: True for f in fields}, a: []}}))
        found.append((fine() | {f"{rnd.choice(sorted(r['groups']))}.colour": 1, a: rnd.choice(pool(a))}, everything))
        x = rnd.choice(r["explicit"])
        found += [(fine() | {x: rnd.choice(pool(x))}, {"allow": "*"}), (fine() | {a: None}, {"allow": {f: True for f in fields if f != b}, "lock": {b: pool(b)[0]}}), (fine() | {b: None}, {"allow": {f: True for f in fields if f != b}, "lock": {b: pool(b)[0]}})]
        if r["deny"]:
            found.append((fine() | {a: pool(a)[0]}, {**everything, "deny": {a: [pool(a)[0]]}}))
        if r["custom_rule"]:
            found.append((fine() | {"loss_options": {"beta": 0.1}}, {"allow": {f: True for f in fields if f != "loss"}, "lock": {"loss": "custom"}}))
    return [(_nest(rnd, c), p) for c, p in found]


def _nest(rnd, flat):
    paths, result = list(flat), {}
    rnd.shuffle(paths)
    for path in paths:
        g, _, f = path.partition(".")
        if f:
            result.setdefault(g, {})[f] = flat[path]
        else:
            result[g] = flat[path]
    return result


def run(code, table):
    """What a version of the code makes of the cases. Also notices if it changes or hands out what belongs to the caller."""
    scope = {}
    exec(compile(code, "policy", "exec"), scope)  # noqa: S102 - our own code
    results = []
    for config, policy in table:
        c, p = copy.deepcopy(config), copy.deepcopy(policy)
        try:
            got = scope["resolve"](c, p)
            result = {"settings": copy.deepcopy(got)}
            _spoil(got)
        except scope["Refused"] as e:
            result = {"refused": list(e.problems)}
        except Exception as e:  # noqa: BLE001
            result = {"raised": type(e).__name__}
        results.append([result, json.dumps([c, p]) == json.dumps([config, policy])])
    return results


def _spoil(x):
    for v in list(x.values() if isinstance(x, dict) else x):
        if isinstance(v, (dict, list)):
            _spoil(v)
    if isinstance(x, list):
        x.append("spoilt")
    elif isinstance(x, dict):
        x["spoilt"] = 1


def document(r, name):
    lines = [f"# {name}", "", "```python", f"from {name} import Refused, resolve", "settings = resolve(config, policy)", "```", "",
             "`config` is what somebody asks for, `policy` is what their key allows. The result is the complete settings of the run. If anything is wrong, `Refused` is raised, and its `problems` lists everything that is wrong.", "",
             "## Fields", "", "- Single fields: " + ", ".join(f"`{f}`" for f in r["flat"])]
    lines += [f"- The group `{g}` with the fields " + ", ".join(f"`{f}`" for f in fs) for g, fs in r["groups"].items()]
    lines += ["", "A field of a group is written with a dot, such as `" + r["fields"][-1] + "`, in policies and in problems. In `config` and in the result, a group is an object. The fields of a group count one by one: for each of them, the rules below apply.", "",
              "## The policy", "", '- `lock`: `{field: value}`. The run gets this value, whatever happens. ' + ("Somebody may ask for exactly this value; asking for another one is a problem." if r["restating"] else "Asking for a locked field is a problem, even with the same value."),
              '- `allow`: `{field: rule}`, or `"*"`. A field that is neither in `allow` nor in `lock` may not be asked for. With `"*"`, all fields may be asked for with any value, except ' + " and ".join(f"`{f}`" for f in sorted(r["explicit"])) + ": these have to be named, so with `\"*\"` they are not allowed.",
              "- A rule is `true` (any value) or a list of the allowed values. An empty list allows none." + (' It can also be a range of numbers, `{"min": 1, "max": 8}`. Both ends belong to it, and one of them may be missing. Only numbers can be in a range.' if r["ranges"] else "")]
    if r["deny"]:
        lines.append("- `deny`: `{field: [values]}`. These values are not allowed, whatever `allow` says. A lock is not affected.")
    lines += ["- Each part can be missing.", "- Values are the same if they are equal and of the same kind. `true` is not `1`, and `false` is not `0`. But 1 and 1.0 are the same number.", "",
              "## The settings", "",
              "Locked values come first, then what was asked for, then these defaults: " + ", ".join(f"`{f}`: `{json.dumps(v)}`" for f, v in r["defaults"].items()) + ". Defaults are not checked against the policy.",
              "", "`null` in `config` " + ("means that the field was not asked for." if r["null_is_absent"] else "is a value like any other."),
              "", "- " + " and ".join(f"`{f}`" for f in r["required"]) + " must have a value in the end, no matter where it comes from."]
    if r["custom_rule"]:
        lines.append("- If `loss` is `custom` in the end, there may be no `loss_options` in the end.")
    lines += ["", "The result shares nothing with `config` and `policy`, and neither of them is changed.", "", "## Problems", "", "One text per problem:", "",
              "| Text | When |", "|---|---|", "| `<field>: unknown field` | there is no such field, also inside a group. Nothing else is said about it |", "| `<field>: locked` | see `lock` |", "| `<field>: not allowed` | nobody may ask for it with this key |",
              "| `<field>: value not allowed` | the field may be asked for, but not with this value |", "| `<field>: missing` | it must have a value, but has none |"]
    if r["custom_rule"]:
        lines.append("| `loss_options: not with a custom loss` | see above |")
    lines += ["", "They are sorted by the alphabet." if r["sorted"] else "First come the ones about fields that were asked for, in the order of `config`, then the missing ones in the order given above" + (", then the one about the loss." if r["custom_rule"] else "."),
              "", "A value that somebody asked for counts as given, even if it is not allowed: its field is not missing" + (", and the rule about the loss looks at it too." if r["custom_rule"] else ".")]
    return "\n".join(lines).rstrip() + "\n"


def make(seed, level):
    rnd = random.Random(f"trainer-policy {level} {seed}")
    for _ in range(50):
        r, name = fill_defaults(rnd, rules(rnd, level)), rnd.choice(PACKAGES)
        right, table = right_code(r, name), pointed(rnd, r)
        for _ in range(4):                          # more cases until each possible mistake shows in at least three
            table += cases(rnd, r, 40)
            want = [[expected(r, c, p), True] for c, p in table]
            if run(right, table) != want:
                raise AssertionError(next((c, w, g) for c, w, g in zip(table, want, run(right, table)) if w != g))
            notices = lambda code: sum(a != b for a, b in zip(run(code, table), want)) >= 3
            if all(notices(apply(right, *change)) for change in bugs(r).values()):
                break
        else:
            continue
        broken, planted = plant(rnd, right, bugs(r), 1 + level, notices)
        break
    else:
        raise ValueError("no instance found")
    shown = [i for i, (w, _) in enumerate(want) if "settings" in w][:2]
    folder, doc = f"/home/user/{name}", document(r, name)
    visible = f"from {name} import Refused, resolve\n\n\ndef test_plain_requests():\n" + "".join(f"    assert resolve({table[i][0]!r}, {table[i][1]!r}) == {want[i][0]['settings']!r}\n" for i in shown if run(broken, [table[i]]) == [want[i]])
    visible += "    assert issubclass(Refused, ValueError)\n"
    write = lambda code: here(f"{name}/__init__.py", code)
    return {
        "deliverables": [folder], "program": f"{folder}/{name}/__init__.py",
        "task": f"{folder} is a small Python package that decides which settings of a training run somebody may choose with their key. Our users complain about it: some requests are refused although they are fine, others get through or give settings that nobody should get.\n\n"
                f"{folder}/docs/{name}.md says how it has to work. Please repair the package so that `resolve` does everything the document says. Keep the names `resolve` and `Refused`, and use only Python's standard library. The tests in {folder}/tests pass already, so they don't help much. We will test it with other requests and policies.",
        "truth": "planted: " + "; ".join(planted),
        "setup": f"set -euo pipefail\nrm -rf {folder}\nmkdir -p {folder}/{name} {folder}/docs {folder}/tests\ncd {folder}\n" + here(f"docs/{name}.md", doc, "MD") + write(broken) + here(f"tests/test_{name}.py", visible),
        "initial_test": f"import subprocess\n\ndef test_visible_tests_pass():\n    p = subprocess.run(['python3', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'tests'], cwd='{folder}', capture_output=True, text=True, env={{'PATH': '/usr/local/bin:/usr/bin:/bin', 'PYTHONPATH': '{folder}', 'PYTHONDONTWRITEBYTECODE': '1'}})\n    assert p.returncode == 0, p.stdout[-800:]",
        "final_test": FINAL.replace("@FOLDER@", folder).replace("@NAME@", name).replace("@CASES@", repr(json.dumps([[c, p, w] for (c, p), (w, _) in zip(table, want)]))),
        "solution": f"set -euo pipefail\ncd {folder}\ncat docs/{name}.md {name}/__init__.py\n" + write(right) + f"PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests",
        "careless": careless(right, bugs(r), planted)}


FINAL = '''import json, subprocess

# [config, policy, what has to come out]
CASES = json.loads(@CASES@)

DRIVER = r"""
import copy, json, sys
sys.path.insert(0, "@FOLDER@")
from @NAME@ import Refused, resolve

def spoil(x):
    for v in list(x.values() if isinstance(x, dict) else x):
        if isinstance(v, (dict, list)):
            spoil(v)
    x.append("spoilt") if isinstance(x, list) else x.update(spoilt=1)

out = []
for config, policy in json.load(sys.stdin):
    before = json.dumps([config, policy])
    try:
        got = resolve(config, policy)
        result = {"settings": copy.deepcopy(got)}
        spoil(got)
    except Refused as e:
        result = {"refused": list(e.problems)}
    except Exception as e:
        result = {"raised": type(e).__name__}
    out.append([result, json.dumps([config, policy]) == before])
print(json.dumps(out))
"""


def results():
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps([c[:2] for c in CASES]), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    return json.loads(p.stdout.splitlines()[-1])


def exact(x):
    """Keeps true and 1 apart, but not 1 and 1.0."""
    if isinstance(x, dict):
        return {k: exact(v) for k, v in x.items()}
    return [exact(v) for v in x] if isinstance(x, list) else (isinstance(x, bool), x)


def check(kind):
    wrong = [(config, policy, want, got) for (config, policy, want), (got, _) in zip(CASES, results()) if kind in want and exact(got) != exact(want)]
    assert not wrong, f"{len(wrong)} wrong, such as {wrong[0]}"


def test_settings():
    check("settings")


def test_problems():
    check("refused")


def test_nothing_is_shared_or_changed():
    assert all(untouched for _, untouched in results())
'''
