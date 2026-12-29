"""For tasks that repair a small package: the right code, with a few of many possible bugs planted in it."""
import json


def here(name, text, mark="PY"):
    """Shell that writes a file."""
    assert f"\n{mark}\n" not in f"\n{text}\n"
    return f"cat > {name} <<'{mark}'\n{text.strip(chr(10))}\n{mark}\n"


def apply(code, *changes):
    for old, new in changes:
        assert code.count(old) == 1, (code.count(old), old)
        code = code.replace(old, new)
    return code


def plant(rnd, right, bugs, count, noticed):
    """(broken code, the planted bugs). `bugs` is {name: [(old, new), ...]}. A bug counts only if the hidden tests notice it alone,
    and all of them have to fit into the code together."""
    names = sorted(bugs)
    rnd.shuffle(names)
    broken, planted = right, []
    for name in names:
        if len(planted) == count:
            break
        try:
            together = apply(broken, *bugs[name])
        except AssertionError:
            continue                    # it changes a line that another bug has changed already
        if noticed(apply(right, *bugs[name])):
            broken, planted = together, planted + [name]
    if len(planted) < count:
        raise ValueError(f"only {len(planted)} of {count} bugs fit")
    return broken, planted


def careless(right, bugs, planted):
    """One solution for each planted bug that repairs all the others."""
    return json.dumps([{"name": f"leaves a bug: {n}", "replace": [list(c) for c in bugs[n]]} for n in planted], indent=1)
