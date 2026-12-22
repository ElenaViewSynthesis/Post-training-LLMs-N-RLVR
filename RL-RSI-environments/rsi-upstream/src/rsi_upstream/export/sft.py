"""SFT export from verified trajectories.

Output rows: {"messages": [{"role", "content", "loss"?}], "meta": {...}}. This is the format
RSIBench-Data's runner validates (roles system/user/assistant/tool, non-empty string content,
optional boolean `loss`, >= 1 user and >= 1 trainable assistant message) and RSIGym's
`dataset=custom`. `to_prime_rl` converts to prime-rl's SFT columns (`messages` +
`message_loss_mask`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from ..decontam import DecontamGate
from ..schema import TaskBundle, Trajectory

VALID_ROLES = {"system", "user", "assistant", "tool"}
SCRIPTED_MODELS = {"scripted", "scripted-oracle"}


@dataclass
class SFTFilter:
    min_reward: float = 1.0               # keep only rollouts the verifier scored as solved
    require_submitted: bool = True
    max_per_task: int = 2                 # cap near-duplicate solutions of one task
    min_assistant_turns: int = 2
    max_chars: int = 400_000
    allow_scripted: bool = False          # scripted demos are pipeline tests, not policy samples
    require_decontam_pass: bool = True
    mask_format_error_turns: bool = True  # assistant turns that triggered a format error: loss=false
    strip_think: bool = False


def _commands_signature(t: Trajectory) -> str:
    acts = [m["content"] for m in t.messages if m["role"] == "assistant"]
    cmds = []
    for a in acts:
        cmds += re.findall(r"<parameter=command>(.*?)</parameter>|```bash\n(.*?)```|\"keystrokes\":\s*\"(.*?)\"", a, re.S)
    return "\x1e".join("".join(c).strip() for c in cmds)


def build_sft_records(trajs: Iterable[Trajectory], bundles: dict[str, TaskBundle], flt: SFTFilter | None = None,
                      gate: DecontamGate | None = None) -> tuple[list[dict[str, Any]], dict[str, int]]:
    flt = flt or SFTFilter()
    stats: dict[str, int] = {}

    def drop(reason: str) -> None:
        stats[reason] = stats.get(reason, 0) + 1

    per_task: dict[str, int] = {}
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for t in sorted(trajs, key=lambda t: (t.task_id, t.steps)):    # prefer shorter solutions per task
        b = bundles.get(t.task_id)
        if b is None:
            drop("unknown_task"); continue
        if t.model in SCRIPTED_MODELS and not flt.allow_scripted:
            drop("scripted"); continue
        if not t.verified or t.reward is None or t.reward < flt.min_reward:
            drop("not_solved"); continue
        if flt.require_submitted and t.exit_reason != "submitted":
            drop("not_submitted"); continue
        if flt.require_decontam_pass:
            dc = b.meta.get("decontam")
            if dc is None and gate is not None:
                rep = gate.check_bundle(b)
                dc = b.meta["decontam"] = {"passed": rep.passed, "reasons": rep.reasons, "flags": rep.flags}
            if dc is not None and not dc.get("passed", False):
                drop("task_failed_decontam"); continue
        if flt.require_decontam_pass and t.meta.get("decontam") and not t.meta["decontam"]["passed"]:
            drop("trajectory_failed_decontam"); continue
        n_asst = sum(m["role"] == "assistant" for m in t.messages)
        if n_asst < flt.min_assistant_turns:
            drop("too_short"); continue
        if sum(len(m["content"]) for m in t.messages) > flt.max_chars:
            drop("too_long"); continue
        sig = (t.task_id, _commands_signature(t))
        if sig in seen:
            drop("duplicate_actions"); continue
        if per_task.get(t.task_id, 0) >= flt.max_per_task:
            drop("per_task_cap"); continue
        if gate is not None and not t.meta.get("decontam"):
            rep = gate.check_trajectory(t, b)
            if not rep.passed:
                drop("trajectory_failed_decontam"); continue
        msgs = []
        for i, m in enumerate(t.messages):
            content = m["content"]
            if flt.strip_think and m["role"] == "assistant":
                content = re.sub(r"<think>.*?</think>\s*", "", content, flags=re.S)
            row: dict[str, Any] = {"role": m["role"], "content": content}
            if m["role"] == "assistant" and flt.mask_format_error_turns and i + 1 < len(t.messages) \
                    and t.messages[i + 1]["role"] == "user" and t.messages[i + 1]["content"].startswith("Format error:"):
                row["loss"] = False
            msgs.append(row)
        seen.add(sig)
        per_task[t.task_id] = per_task.get(t.task_id, 0) + 1
        out.append({"messages": msgs, "meta": {
            "task_id": t.task_id, "family": t.family, "action_format": t.action_format, "model": t.model,
            "reward": t.reward, "steps": t.steps, "source": b.provenance.source,
            "source_id": b.provenance.source_id, "upstream_license": b.provenance.upstream_license,
            "decontam": (t.meta.get("decontam") or {}).get("flags", []),
            **({"benchmark_derived": True, "derivation": b.meta.get("derivation"), "parents": b.provenance.parents,
                "canary": b.meta.get("canary", [])} if b.meta.get("benchmark_derived") else {})}})
        stats["kept"] = stats.get("kept", 0) + 1
    return out, stats


def validate_records(records: Iterable[dict[str, Any]]) -> list[str]:
    """Same rules as RSIBench-Data runner/lib/validate_tinker_messages.py."""
    errors = []
    for n, rec in enumerate(records, 1):
        msgs = rec.get("messages")
        if not isinstance(msgs, list) or not msgs:
            errors.append(f"{n}: messages must be a non-empty list"); continue
        has_user = has_train = False
        for j, m in enumerate(msgs):
            if m.get("role") not in VALID_ROLES:
                errors.append(f"{n}:{j}: bad role {m.get('role')!r}")
            if not isinstance(m.get("content"), str) or not m["content"].strip():
                errors.append(f"{n}:{j}: content must be a non-empty string")
            if "loss" in m and not isinstance(m["loss"], bool):
                errors.append(f"{n}:{j}: loss must be bool")
            has_user |= m.get("role") == "user"
            has_train |= m.get("role") == "assistant" and m.get("loss", True) is not False
        if not has_user:
            errors.append(f"{n}: needs a user message")
        if not has_train:
            errors.append(f"{n}: needs a trainable assistant message")
    return errors


def to_prime_rl(rec: dict[str, Any]) -> dict[str, Any]:
    """prime-rl SFT row (trainer/sft/data.py HFSource): `messages`, plus `message_loss_mask` only when
    some assistant turn is masked (True = message contributes to the loss)."""
    msgs = [{"role": m["role"], "content": m["content"]} for m in rec["messages"]]
    out: dict[str, Any] = {"messages": msgs}
    if any(m.get("loss") is False for m in rec["messages"]):
        out["message_loss_mask"] = [m["role"] == "assistant" and m.get("loss", True) is not False for m in rec["messages"]]
    return out
