#!/bin/bash
set -euo pipefail
cd /home/user/bylaw
cat docs/bylaw.md bylaw/__init__.py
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
    problems += [f"{path}: missing" for path in REQUIRED if path not in final]
    if problems:
        raise Refused(sorted(problems))
    settings = {}
    for path in FIELDS:
        if path in final:
            put(settings, path, final[path])
    return settings
PY
PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests
