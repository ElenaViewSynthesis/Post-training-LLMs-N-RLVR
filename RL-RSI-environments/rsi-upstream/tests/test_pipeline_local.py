"""End-to-end on a real (tiny) git repo with real pytest runs, using the local sandbox and a scripted policy."""

import json
import importlib.util

import pytest
from scripted import oracle_client

from rsi_upstream.agent.llm import ScriptedClient
from rsi_upstream.agent.loop import LoopConfig
from rsi_upstream.export import SFTFilter, build_sft_records, export_harbor, to_prime_rl, validate_records
from rsi_upstream.pipeline import RolloutConfig, pass_rates, rollout_one
from rsi_upstream.sandbox import LocalSandbox, make_factory
from rsi_upstream.sandbox.base import LocalSandbox as _LS
from rsi_upstream.synth.swe_issue import leak_check, write_issue
from rsi_upstream.synth.swe_mutate import MutationConfig, SweMutationSynth
from rsi_upstream.synth.terminal_gen import TerminalGenConfig, TerminalTaskSynth
from rsi_upstream.verify import verify_swe


def _synth(mini_repo, py):
    sb = LocalSandbox(mini_repo, allow_unsafe=True)
    cfg = MutationConfig(n_candidates=60, seed=3, test_cmd=f"{py} -m pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider")
    env = {"image": "example/mini:latest", "workdir": "/testbed", "setup": []}
    try:
        bundles = list(SweMutationSynth(sb, repo="example/mini", base_commit="0" * 40, environment=env, cfg=cfg).run())
    finally:
        sb.close()
    for b in bundles:
        b.environment["local_dir"] = str(mini_repo)
        b.meta["python"] = py
        write_issue(b, None)
    return bundles


def test_local_sandbox_requires_opt_in():
    with pytest.raises(PermissionError):
        _LS()


def test_mutation_tasks_are_execution_validated(mini_repo, py):
    bundles = _synth(mini_repo, py)
    assert len(bundles) >= 3
    fac = make_factory("local", allow_unsafe=True)
    for b in bundles:
        assert b.verifier["fail_to_pass"] and b.verifier["pass_to_pass"]
        assert set(b.verifier["fail_to_pass"]).isdisjoint(b.verifier["pass_to_pass"])
        assert not leak_check(b.instruction, b) or b.meta["issue_writer"] == "template"
        assert verify_swe(b, b.solution["patch"], fac)["reward"] == 1.0      # gold fix solves it
        assert verify_swe(b, "", fac)["reward"] == 0.0


def test_rollout_verify_export_roundtrip(mini_repo, py, tmp_path):
    bundles = _synth(mini_repo, py)[:3]
    fac = make_factory("local", allow_unsafe=True)
    trajs = [rollout_one(b, oracle_client(b), fac, RolloutConfig(k=1, loop=LoopConfig(step_limit=8))) for b in bundles]
    assert all(t.exit_reason == "submitted" and t.reward == 1.0 for t in trajs)
    # every observation came from the sandbox: the reproduce step shows a real pytest failure
    assert any("failed" in m["content"] for m in trajs[0].messages if m["role"] == "user")
    by_id = {b.task_id: b for b in bundles}
    recs, stats = build_sft_records(trajs, by_id, SFTFilter())
    assert recs == [] and stats == {"scripted": 3}                          # scripted demos are refused
    recs, stats = build_sft_records(trajs, by_id, SFTFilter(allow_scripted=True))
    assert stats["kept"] == 3 and validate_records(recs) == []
    assert "message_loss_mask" not in to_prime_rl(recs[0])
    assert pass_rates(trajs)[bundles[0].task_id]["pass_rate"] == 1.0
    out = export_harbor(bundles, tmp_path / "harbor", image_registry="ghcr.io/x/y")
    reg = json.loads((out / "registry.json").read_text())
    assert len(reg[0]["tasks"]) == 3
    if importlib.util.find_spec("harbor"):
        from harbor.models.task.task import Task
        for d in (out / b.task_id for b in bundles):
            assert Task(d).config.environment.docker_image.startswith("ghcr.io/x/y/")


def test_format_errors_are_masked_in_sft(mini_repo, py):
    b = _synth(mini_repo, py)[0]
    client = oracle_client(b)
    client.script.insert(0, "I will think without acting.")                # malformed turn
    t = rollout_one(b, client, make_factory("local", allow_unsafe=True), RolloutConfig(k=1, loop=LoopConfig(step_limit=10)))
    assert t.reward == 1.0
    recs, _ = build_sft_records([t], {b.task_id: b}, SFTFilter(allow_scripted=True))
    masked = [m for m in recs[0]["messages"] if m.get("loss") is False]
    assert len(masked) == 1 and masked[0]["content"].startswith("I will think")
    assert to_prime_rl(recs[0])["message_loss_mask"].count(True) == sum(
        m["role"] == "assistant" for m in recs[0]["messages"]) - 1


TERMINAL_DRAFT = """<task>In /home/user/data/visits.csv (columns: user,page) count the distinct users and write the
number, followed by a newline, to /home/user/report/unique_users.txt. Create the report directory if needed.</task>
<truth>The CSV has 6 rows from users alice, bob, carol, bob, alice, dave; the answer is 4.</truth>
<setup>mkdir -p /home/user/data
printf 'user,page\\nalice,/a\\nbob,/b\\ncarol,/a\\nbob,/c\\nalice,/b\\ndave,/a\\n' > /home/user/data/visits.csv</setup>
<initial_test>
import os
def test_input_exists():
    assert os.path.isfile("/home/user/data/visits.csv")
</initial_test>
<final_test>
def test_report():
    assert open("/home/user/report/unique_users.txt").read() == "4\\n"
</final_test>
<solution>mkdir -p /home/user/report
tail -n +2 /home/user/data/visits.csv | cut -d, -f1 | sort -u | wc -l | tr -d ' ' > /home/user/report/unique_users.txt</solution>"""


def test_terminal_task_synthesis_and_rollout():
    fac = make_factory("local", allow_unsafe=True)
    synth = TerminalTaskSynth(ScriptedClient([TERMINAL_DRAFT]), fac, TerminalGenConfig(seed=0))
    b = synth.generate_one()
    assert b is not None and b.family == "terminal" and "4" not in b.instruction.split("unique_users")[0][-3:]
    cmds = '{"analysis":"start","plan":"count","commands":[{"keystrokes":"mkdir -p /home/user/report && tail -n +2 /home/user/data/visits.csv | cut -d, -f1 | sort -u | wc -l | tr -d \' \' > /home/user/report/unique_users.txt\\n"}],"task_complete":false}'
    done = '{"analysis":"written","plan":"finish","commands":[],"task_complete":true}'
    t = rollout_one(b, ScriptedClient([cmds, done], model="scripted"), fac, RolloutConfig(k=1, loop=LoopConfig(step_limit=4)))
    assert t.exit_reason == "submitted" and t.reward == 1.0
    wrong = '{"analysis":"x","plan":"y","commands":[{"keystrokes":"mkdir -p /home/user/report && echo 6 > /home/user/report/unique_users.txt\\n"}],"task_complete":false}'
    t2 = rollout_one(b, ScriptedClient([wrong, done], model="scripted"), fac, RolloutConfig(k=1, loop=LoopConfig(step_limit=4)))
    assert t2.reward == 0.0


def test_terminal_draft_rejected_when_trivially_satisfied():
    target = 'open("/home/user/report/unique_users.txt").read() == "4\\n"'
    assert target in TERMINAL_DRAFT
    trivial = TERMINAL_DRAFT.replace(target, "True")
    synth = TerminalTaskSynth(ScriptedClient([trivial]), make_factory("local", allow_unsafe=True),
                              TerminalGenConfig(repair_rounds=0))
    assert synth.generate_one() is None
