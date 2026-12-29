mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/turnstile
mkdir -p /home/user/turnstile/turnstile /home/user/turnstile/docs /home/user/turnstile/tests
cd /home/user/turnstile
cat > docs/turnstile.md <<'MD'
# turnstile

```python
from turnstile import Refused, resolve
settings = resolve(config, policy)
```

`config` is what somebody asks for, `policy` is what their key allows. The result is the complete settings of the run. If anything is wrong, `Refused` is raised, and its `problems` lists everything that is wrong.

## Fields

- Single fields: `loss_options`, `epochs`, `base_model`, `resume_from`, `seed`, `max_steps`, `renderer`, `loss`, `schedule`
- The group `lora` with the fields `alpha`, `dropout`, `rank`
- The group `adam` with the fields `lr`, `eps`, `weight_decay`

A field of a group is written with a dot, such as `adam.weight_decay`, in policies and in problems. In `config` and in the result, a group is an object. The fields of a group count one by one: for each of them, the rules below apply.

## The policy

- `lock`: `{field: value}`. The run gets this value, whatever happens. Asking for a locked field is a problem, even with the same value.
- `allow`: `{field: rule}`, or `"*"`. A field that is neither in `allow` nor in `lock` may not be asked for. With `"*"`, all fields may be asked for with any value, except `adam.eps` and `adam.lr`: these have to be named, so with `"*"` they are not allowed.
- A rule is `true` (any value) or a list of the allowed values. An empty list allows none. It can also be a range of numbers, `{"min": 1, "max": 8}`. Both ends belong to it, and one of them may be missing. Only numbers can be in a range.
- Each part can be missing.
- Values are the same if they are equal and of the same kind. `true` is not `1`, and `false` is not `0`. But 1 and 1.0 are the same number.

## The settings

Locked values come first, then what was asked for, then these defaults: `renderer`: `"think"`, `adam.eps`: `1e-08`, `adam.lr`: `0.001`, `loss`: `"nll"`. Defaults are not checked against the policy.

`null` in `config` means that the field was not asked for.

- `base_model` and `lora.rank` must have a value in the end, no matter where it comes from.
- If `loss` is `custom` in the end, there may be no `loss_options` in the end.

The result shares nothing with `config` and `policy`, and neither of them is changed.

## Problems

One text per problem:

| Text | When |
|---|---|
| `<field>: unknown field` | there is no such field, also inside a group. Nothing else is said about it |
| `<field>: locked` | see `lock` |
| `<field>: not allowed` | nobody may ask for it with this key |
| `<field>: value not allowed` | the field may be asked for, but not with this value |
| `<field>: missing` | it must have a value, but has none |
| `loss_options: not with a custom loss` | see above |

First come the ones about fields that were asked for, in the order of `config`, then the missing ones in the order given above, then the one about the loss.

A value that somebody asked for counts as given, even if it is not allowed: its field is not missing, and the rule about the loss looks at it too.
MD
cat > turnstile/__init__.py <<'PY'
"""Which settings of a training run a key may choose: see docs/turnstile.md."""
import copy

GROUPS = {"lora": ["alpha", "dropout", "rank"], "adam": ["lr", "eps", "weight_decay"]}
FLAT = ["loss_options", "epochs", "base_model", "resume_from", "seed", "max_steps", "renderer", "loss", "schedule"]
EXPLICIT = ["adam.lr", "adam.eps"]
REQUIRED = ["base_model", "lora.rank"]
DEFAULTS = {"renderer": "think", "adam.eps": 1e-08, "adam.lr": 0.001, "loss": "nll"}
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
    if isinstance(rule, dict):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return rule.get("min", value - 1) < value < rule.get("max", value + 1)
    return any(same(value, v) for v in rule)


def put(settings, path, value):
    group, _, field = path.partition(".")
    if field:
        settings.setdefault(group, {})[field] = value
    else:
        settings[path] = value


def resolve(config, policy):
    """The settings that a run gets, or Refused."""
    allow, lock = policy.get("allow", {}), policy.get("lock", {})
    problems, chosen = [], {}
    for path, value in leaves(config):
        if path not in FIELDS:
            problems.append(f"{path}: unknown field")
            continue
        if value is None:
            continue
        if path in lock:
            problems.append(f"{path}: locked")
            continue
        chosen[path] = value
        if allow == "*":
            if path in EXPLICIT:
                problems.append(f"{path}: not allowed")
        elif path not in allow:
            problems.append(f"{path}: not allowed")
        elif not permits(allow[path], value):
            problems.append(f"{path}: value not allowed")
    final = {**DEFAULTS, **chosen, **lock}
    problems += [f"{path}: missing" for path in REQUIRED[:1] if path not in final]
    if same(final.get("loss"), "custom") and "loss_options" in final:
        problems.append("loss_options: not with a custom loss")
    if problems:
        raise Refused(problems)
    settings = {}
    for path in FIELDS:
        if path in final:
            put(settings, path, final[path])
    return settings
PY
cat > tests/test_turnstile.py <<'PY'
from turnstile import Refused, resolve


def test_plain_requests():
    assert resolve({'base_model': 'elm-1b', 'renderer': None, 'lora': {'rank': 64}}, {'allow': {'loss_options': True, 'epochs': True, 'base_model': True, 'resume_from': True, 'seed': True, 'max_steps': True, 'renderer': True, 'loss': True, 'schedule': True, 'lora.alpha': True, 'lora.dropout': True, 'lora.rank': True, 'adam.lr': True, 'adam.eps': True}, 'lock': {'adam.weight_decay': 0.0}}) == {'base_model': 'elm-1b', 'renderer': 'think', 'loss': 'nll', 'lora': {'rank': 64}, 'adam': {'lr': 0.001, 'eps': 1e-08, 'weight_decay': 0.0}}
    assert resolve({'adam': {'weight_decay': None}, 'lora': {'rank': 16}, 'base_model': 'elm-1b'}, {'allow': {'loss_options': True, 'epochs': True, 'base_model': True, 'resume_from': True, 'seed': True, 'max_steps': True, 'renderer': True, 'loss': True, 'schedule': True, 'lora.alpha': True, 'lora.dropout': True, 'lora.rank': True, 'adam.lr': True, 'adam.eps': True}, 'lock': {'adam.weight_decay': 0.0}}) == {'base_model': 'elm-1b', 'renderer': 'think', 'loss': 'nll', 'lora': {'rank': 16}, 'adam': {'lr': 0.001, 'eps': 1e-08, 'weight_decay': 0.0}}
    assert issubclass(Refused, ValueError)
PY

