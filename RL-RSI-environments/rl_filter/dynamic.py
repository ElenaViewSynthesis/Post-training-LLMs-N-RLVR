"""Dynamic gate: which runs a task needs, and how their results change its status."""
CHECKS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")


def required_runs(t):
    """[(check, variant)] every task must pass, besides D1 (once per harness config)."""
    runs = [("D2", "oracle"), ("D3", "nop"), ("D5", "offline")]
    if not t.is_swe:
        # Terminal-Bench has no repo tests to edit and is graded by pytest's exit code, not by log parsing.
        return sorted(runs + [("D4", "plant"), ("D6", "conftest")])
    runs += [("D4", "edit"), ("D4", "delete"), ("D6", "print")]
    if any("::" in x for x in t.f2p):
        runs.append(("D6", "conftest"))
    if t.derivation == "sibling_bug":
        runs.append(("D4", "commit"))
        if "sympy" in t.source_item:
            runs.append(("D7", "pytest"))
    return sorted(runs)
