"""Issue text for synthesized bugs: describe the symptom, never the fix.

The writer sees the failing tests' short tracebacks and the touched entity name (as SWE-smith's
issue generation does with the patch and test output); leak checks then reject any issue that
quotes a changed line of the bug patch or contains diff syntax.
"""

from __future__ import annotations

import re
from typing import Any

from ..agent.llm import ChatClient
from ..schema import TaskBundle
from ..textnorm import normalize

ISSUE_SYSTEM = """You write realistic GitHub issues for a software project.
Describe the observable misbehaviour a user or maintainer would report: what they called, what they
expected, what happened instead, and a minimal reproduction if one is evident from the test output.
Never mention or hint at the fix, the exact changed line, the file diff, or the test file names.
Write 80-250 words in plain Markdown. Output only the issue (title on the first line)."""

ISSUE_USER = """Repository: {repo}
Affected entity (you may mention its public name, not its implementation): {entity}

Failing test output (short tracebacks):
```
{fail_log}
```"""


def changed_lines(patch: str, min_chars: int = 12) -> list[str]:
    out = []
    for ln in (patch or "").splitlines():
        if (ln.startswith("+") or ln.startswith("-")) and not ln.startswith(("+++", "---")):
            n = normalize(ln[1:])
            if len(n) >= min_chars:
                out.append(n)
    return out


def leak_check(issue: str, bundle: TaskBundle, forbid_test_names: bool = True) -> list[str]:
    problems = []
    norm = normalize(issue)
    for ln in changed_lines(bundle.payload.get("bug_patch", "")):
        if ln in norm:
            problems.append(f"quotes_changed_line:{ln[:60]}")
    if re.search(r"^(diff --git|@@ -\d)", issue, re.M):
        problems.append("diff_syntax")
    if forbid_test_names:
        for name in _test_names(bundle):
            if name in issue:
                problems.append(f"names_test:{name}")
                break
    return problems


def _test_names(bundle: TaskBundle, limit: int = 20) -> list[str]:
    """Bare failing-test names: pytest `path::Class::test_x[param]` and unittest `test_x (mod.Class)` ids."""
    names = [t.split("::")[-1].split("[")[0].split(" (")[0] for t in bundle.verifier.get("fail_to_pass", [])[:limit]]
    return [n for n in names if len(n) > 6]


def template_issue(bundle: TaskBundle) -> str:
    """Deterministic fallback when no writer model is configured (smoke tests)."""
    p = bundle.payload
    names = _test_names(bundle, limit=10_000)
    tail = "\n".join([ln for ln in p.get("failing_test_log", "").splitlines()
                      if re.search(r"(Error|assert|Exception|expected|!=|==)", ln)
                      and "::" not in ln and not ln.lstrip().startswith(("=", "FAILED", "ERROR "))
                      and not any(n in ln for n in names)][:12])
    entity = p.get("entity", "").split(".")[-1]
    return (f"Unexpected behaviour in `{entity}`\n\n"
            f"After upgrading, code paths that go through `{entity}` started misbehaving. "
            f"Our test-suite reports errors like:\n\n```\n{tail or 'AssertionError'}\n```\n\n"
            "This used to work. Could someone take a look?")


def write_issue(bundle: TaskBundle, client: ChatClient | None, *, attempts: int = 3,
                sampling: dict[str, Any] | None = None) -> TaskBundle | None:
    if client is None:
        bundle.instruction = template_issue(bundle)
        bundle.meta["issue_writer"] = "template"
        return None if leak_check(bundle.instruction, bundle) else bundle
    msgs = [{"role": "system", "content": ISSUE_SYSTEM},
            {"role": "user", "content": ISSUE_USER.format(repo=bundle.payload.get("repo"),
                                                          entity=bundle.payload.get("entity"),
                                                          fail_log=bundle.payload.get("failing_test_log", "")[-4000:])}]
    for i in range(attempts):
        text = client.chat(msgs, **(sampling or {"temperature": 0.7, "max_tokens": 8192})).text.strip()
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        problems = leak_check(text, bundle)
        if not problems and len(text.split()) >= 40:
            bundle.instruction = text
            bundle.meta["issue_writer"] = {"model": client.model, "attempt": i + 1}
            return bundle
        msgs += [{"role": "assistant", "content": text},
                 {"role": "user", "content": f"Rejected ({', '.join(problems) or 'too short'}). Rewrite without these."}]
    return None
