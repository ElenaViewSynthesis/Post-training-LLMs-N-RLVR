mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/gatehouse
mkdir -p /home/user/gatehouse/gatehouse /home/user/gatehouse/docs /home/user/gatehouse/tests
cd /home/user/gatehouse
cat > docs/gatehouse.md <<'MD'
# gatehouse

```python
from gatehouse import Refused, resolve
settings = resolve(config, policy)
```

`config` is what somebody asks for, `policy` is what their key allows. The result is the complete settings of the run. If anything is wrong, `Refused` is raised, and its `problems` lists everything that is wrong.

## Fields

- Single fields: `batch_size`, `dataset`, `loss`, `eval_every`, `base_model`, `seed`, `max_steps`, `epochs`, `loss_options`, `save_state`
- The group `lora` with the fields `dropout`, `alpha`, `targets`
- The group `data` with the fields `shuffle`, `workers`, `limit`

A field of a group is written with a dot, such as `data.limit`, in policies and in problems. In `config` and in the result, a group is an object. The fields of a group count one by one: for each of them, the rules below apply.

## The policy

- `lock`: `{field: value}`. The run gets this value, whatever happens. Somebody may ask for exactly this value; asking for another one is a problem.
- `allow`: `{field: rule}`, or `"*"`. A field that is neither in `allow` nor in `lock` may not be asked for. With `"*"`, all fields may be asked for with any value, except `data.limit` and `lora.dropout`: these have to be named, so with `"*"` they are not allowed.
- A rule is `true` (any value) or a list of the allowed values. An empty list allows none. It can also be a range of numbers, `{"min": 1, "max": 8}`. Both ends belong to it, and one of them may be missing. Only numbers can be in a range.
- `deny`: `{field: [values]}`. These values are not allowed, whatever `allow` says. A lock is not affected.
- Each part can be missing.
- Values are the same if they are equal and of the same kind. `true` is not `1`, and `false` is not `0`. But 1 and 1.0 are the same number.

## The settings

Locked values come first, then what was asked for, then these defaults: `save_state`: `false`, `max_steps`: `50`, `data.limit`: `100`, `lora.dropout`: `0.05`, `loss`: `"nll"`. Defaults are not checked against the policy.

`null` in `config` is a value like any other.

- `base_model` and `lora.targets` must have a value in the end, no matter where it comes from.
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

They are sorted by the alphabet.

A value that somebody asked for counts as given, even if it is not allowed: its field is not missing, and the rule about the loss looks at it too.
MD
cat > gatehouse/__init__.py <<'PY'
"""Which settings of a training run a key may choose: see docs/gatehouse.md."""
import copy

GROUPS = {"lora": ["dropout", "alpha", "targets"], "data": ["shuffle", "workers", "limit"]}
FLAT = ["batch_size", "dataset", "loss", "eval_every", "base_model", "seed", "max_steps", "epochs", "loss_options", "save_state"]
EXPLICIT = ["data.limit", "lora.dropout"]
REQUIRED = ["base_model", "lora.targets"]
DEFAULTS = {"save_state": False, "max_steps": 50, "data.limit": 100, "lora.dropout": 0.05, "loss": "nll"}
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
    if rule is True or not rule:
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
    allow, lock, deny = policy.get("allow", {}), policy.get("lock", {}), policy.get("deny", {})
    problems, chosen = [], {}
    for path, value in leaves(config):
        if path not in FIELDS:
            problems.append(f"{path}: unknown field")
            continue
        if path in lock:
            if not same(value, lock[path]):
                problems.append(f"{path}: locked")
            continue
        chosen[path] = value
        if path in deny and any(same(value, v) for v in deny[path]):
            problems.append(f"{path}: value not allowed")
        elif allow == "*":
            pass
        elif path not in allow:
            problems.append(f"{path}: not allowed")
        elif not permits(allow[path], value):
            problems.append(f"{path}: value not allowed")
    final = {**DEFAULTS, **chosen, **lock}
    problems += [f"{path}: missing" for path in REQUIRED if path not in final]
    if same(final.get("loss"), "custom") and "loss_options" in final:
        problems.append("loss_options: not with a custom loss")
    if problems:
        raise Refused(sorted(problems))
    settings = {}
    for path in FIELDS:
        if path in final:
            put(settings, path, final[path])
    return settings
PY
cat > tests/test_gatehouse.py <<'PY'
from gatehouse import Refused, resolve


def test_plain_requests():
    assert issubclass(Refused, ValueError)
PY

