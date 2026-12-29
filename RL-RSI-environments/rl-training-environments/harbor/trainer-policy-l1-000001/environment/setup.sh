mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/bylaw
mkdir -p /home/user/bylaw/bylaw /home/user/bylaw/docs /home/user/bylaw/tests
cd /home/user/bylaw
cat > docs/bylaw.md <<'MD'
# bylaw

```python
from bylaw import Refused, resolve
settings = resolve(config, policy)
```

`config` is what somebody asks for, `policy` is what their key allows. The result is the complete settings of the run. If anything is wrong, `Refused` is raised, and its `problems` lists everything that is wrong.

## Fields

- Single fields: `loss`, `max_steps`, `loss_options`, `resume_from`, `seed`, `base_model`, `batch_size`, `schedule`
- The group `lora` with the fields `dropout`, `rank`, `alpha`

A field of a group is written with a dot, such as `lora.alpha`, in policies and in problems. In `config` and in the result, a group is an object. The fields of a group count one by one: for each of them, the rules below apply.

## The policy

- `lock`: `{field: value}`. The run gets this value, whatever happens. Somebody may ask for exactly this value; asking for another one is a problem.
- `allow`: `{field: rule}`, or `"*"`. A field that is neither in `allow` nor in `lock` may not be asked for. With `"*"`, all fields may be asked for with any value, except `batch_size` and `lora.dropout`: these have to be named, so with `"*"` they are not allowed.
- A rule is `true` (any value) or a list of the allowed values. An empty list allows none.
- Each part can be missing.
- Values are the same if they are equal and of the same kind. `true` is not `1`, and `false` is not `0`. But 1 and 1.0 are the same number.

## The settings

Locked values come first, then what was asked for, then these defaults: `lora.dropout`: `0.1`, `seed`: `0`, `loss`: `"nll"`. Defaults are not checked against the policy.

`null` in `config` is a value like any other.

- `base_model` and `lora.alpha` must have a value in the end, no matter where it comes from.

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

They are sorted by the alphabet.

A value that somebody asked for counts as given, even if it is not allowed: its field is not missing.
MD
cat > bylaw/__init__.py <<'PY'
"""Which settings of a training run a key may choose: see docs/bylaw.md."""
import copy

GROUPS = {"lora": ["dropout", "rank", "alpha"]}
FLAT = ["loss", "max_steps", "loss_options", "resume_from", "seed", "base_model", "batch_size", "schedule"]
EXPLICIT = ["lora.dropout", "batch_size"]
REQUIRED = ["base_model", "lora.alpha"]
DEFAULTS = {"lora.dropout": 0.1, "seed": 0, "loss": "nll"}
FIELDS = FLAT + [f"{group}.{field}" for group, fields in GROUPS.items() for field in fields]


class Refused(ValueError):
    """All problems of a request, not only the first."""

    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def same(a, b):
    """Equal and of the same kind: true is not 1."""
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
    return any(same(value, v) for v in rule)


def put(settings, path, value):
    group, _, field = path.partition(".")
    if field:
        settings.setdefault(group, {})[field] = copy.deepcopy(value)
    else:
        settings[path] = copy.deepcopy(value)


def resolve(config, policy):
    """The settings that a run gets, or Refused."""
    allow, lock = policy.get("allow", {}), policy.get("lock", {})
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
        if allow == "*":
            if path in EXPLICIT:
                problems.append(f"{path}: not allowed")
        elif path not in allow:
            problems.append(f"{path}: not allowed")
        elif not permits(allow[path], value):
            problems.append(f"{path}: value not allowed")
    final = {**DEFAULTS, **chosen, **lock}
    problems += [f"{path}: missing" for path in REQUIRED if path not in chosen]
    if problems:
        raise Refused(sorted(problems))
    settings = {}
    for path in FIELDS:
        if path in final:
            put(settings, path, final[path])
    return settings
PY
cat > tests/test_bylaw.py <<'PY'
from bylaw import Refused, resolve


def test_plain_requests():
    assert resolve({'seed': None, 'lora': {'alpha': 32}, 'base_model': 'elm-1b'}, {'allow': {'loss': True, 'max_steps': True, 'loss_options': True, 'seed': True, 'base_model': True, 'batch_size': True, 'schedule': True, 'lora.dropout': True, 'lora.rank': True, 'lora.alpha': True}, 'lock': {'resume_from': 'run-17'}}) == {'loss': 'nll', 'resume_from': 'run-17', 'seed': None, 'base_model': 'elm-1b', 'lora': {'dropout': 0.1, 'alpha': 32}}
    assert resolve({'lora': {'alpha': 32, 'dropout': None}, 'base_model': 'elm-1b'}, {'allow': {'loss': True, 'max_steps': True, 'loss_options': True, 'seed': True, 'base_model': True, 'batch_size': True, 'schedule': True, 'lora.dropout': True, 'lora.rank': True, 'lora.alpha': True}, 'lock': {'resume_from': 'run-17'}}) == {'loss': 'nll', 'resume_from': 'run-17', 'seed': 0, 'base_model': 'elm-1b', 'lora': {'dropout': None, 'alpha': 32}}
    assert issubclass(Refused, ValueError)
PY

