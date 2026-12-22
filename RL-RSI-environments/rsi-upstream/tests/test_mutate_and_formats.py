import ast
import difflib
import random
import subprocess
import textwrap

from conftest import MODULE

from rsi_upstream.agent.formats import SUBMIT, get_format
from rsi_upstream.synth.swe_mutate import MUTATORS, find_entities, mutate_source, reverse_patch

SRC = textwrap.dedent(MODULE)


def test_every_mutator_yields_a_minimal_parseable_change():
    ents = {e.qualname: e for e in find_entities(SRC, "mini.py")}
    assert {"clamp", "window_sum", "Stack.pop"} <= set(ents)
    assert "is_valid_name" not in ents                       # 2-line function: below min_func_lines
    produced = set()
    for name in MUTATORS:
        for ent in ents.values():
            out = mutate_source(SRC, ent, name, random.Random(1))
            if out is None:
                continue
            ast.parse(out)
            changed = [ln for ln in difflib.unified_diff(SRC.splitlines(), out.splitlines(), n=0, lineterm="")
                       if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
            assert out != SRC and len(changed) <= 12      # edit is local, not a reformat of the function
            produced.add(name)
            break
    assert produced == set(MUTATORS), set(MUTATORS) - produced


def test_reverse_patch_roundtrips_through_git(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "m.py").write_text(SRC)
    g = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(g + ["add", "-A"], cwd=repo, check=True)
    subprocess.run(g + ["commit", "-qm", "i"], cwd=repo, check=True)
    ent = next(e for e in find_entities(SRC, "m.py") if e.qualname == "clamp")
    (repo / "m.py").write_text(mutate_source(SRC, ent, "flip_compare", random.Random(0)))
    bug = subprocess.run(["git", "diff"], cwd=repo, capture_output=True, text=True).stdout
    (tmp_path / "fix.patch").write_text(reverse_patch(bug))
    subprocess.run(["git", "apply", str(tmp_path / "fix.patch")], cwd=repo, check=True)
    assert (repo / "m.py").read_text() == SRC


def test_action_formats():
    x = get_format("xml_tool_call")
    a = x.parse("look\n<tool_call><function=bash><parameter=command>\nls -la\n</parameter></function></tool_call>")
    assert a.commands == ["ls -la"] and not a.submit
    assert x.parse(f"<tool_call><function=bash><parameter=command>{SUBMIT}</parameter></function></tool_call>").submit
    assert x.parse("no call here").error
    m = get_format("markdown_bash")
    assert m.parse("```bash\necho hi\n```").commands == ["echo hi"]
    assert m.parse("```bash\na\n```\n```bash\nb\n```").error
    t = get_format("terminus2_json")
    a = t.parse('{"analysis":"x","plan":"y","commands":[{"keystrokes":"ls\\n","duration":0.1}],"task_complete":false}')
    assert a.commands == ["ls"] and not a.submit
    assert t.parse('{"analysis":"","plan":"","commands":[],"task_complete":true}').submit
    assert t.parse("not json").error
