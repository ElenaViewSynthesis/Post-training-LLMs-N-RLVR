"""A scripted 'oracle' policy for pipeline tests: real commands, real observations, gold fix.
Its trajectories are pipeline checks, not training data (the SFT exporter rejects them by default)."""

from __future__ import annotations

from rsi_upstream.agent.formats import SUBMIT
from rsi_upstream.agent.llm import ScriptedClient
from rsi_upstream.schema import TaskBundle


def tool(cmd: str, thought: str) -> str:
    return f"{thought}\n<tool_call><function=bash><parameter=command>\n{cmd}\n</parameter></function></tool_call>"


def oracle_client(bundle: TaskBundle) -> ScriptedClient:
    entity = bundle.payload.get("entity", "").split(".")[-1]
    path = bundle.payload["files_touched"][0]
    test = bundle.verifier["fail_to_pass"][0]
    py = bundle.meta.get("python", "python")
    steps = [
        tool(f"grep -rn 'def {entity}' --include=*.py . | head -20", f"Locate `{entity}`."),
        tool(f"{py} -m pytest -q -p no:cacheprovider '{test}' 2>&1 | tail -15", "Reproduce the failure."),
        tool(f"cat > /tmp/fix.patch <<'EOF'\n{bundle.solution['patch']}\nEOF\ngit apply /tmp/fix.patch && git diff --stat",
             f"The condition in {path} is wrong; apply the fix."),
        tool(f"{py} -m pytest -q -p no:cacheprovider '{test}' 2>&1 | tail -3", "Verify."),
        tool(SUBMIT, "Fixed and verified."),
    ]
    return ScriptedClient(steps, model="scripted-oracle")
