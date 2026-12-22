from rsi_upstream.decontam import DecontamGate, DecontamIndex, EvalItem, build_index
from rsi_upstream.decontam.build_index import canonical_keys
from rsi_upstream.schema import Provenance, TaskBundle
from rsi_upstream.textnorm import Shingler

SH = Shingler("words", 10)
ISSUE = ("QuerySet.only() after select_related() crashes on proxy models because the concrete model "
         "options are not used when building the related populators, raising a ValueError about the "
         "primary key not being in the field list for the proxy model")
SCAFFOLD = ("You are given a repository checkout. Read the problem statement carefully and make the "
            "minimal change to non test files so that the failing behaviour is fixed")


def _index():
    items = [
        EvalItem("swe-bench-verified", "django__django-15814", canonical_keys("django__django-15814", "django/django", "5eb6a2b33d"),
                 "django/django", {"django/db/models/sql/query.py"}, [ISSUE, SCAFFOLD]),
        EvalItem("swe-bench-verified", "psf__requests-2317", canonical_keys("psf__requests-2317", "psf/requests"),
                 "psf/requests", {"requests/sessions.py"}, ["method = builtin_str(method) breaks binary methods in python3 " * 2, SCAFFOLD]),
        # the same Django item again under another id (as RSIBench-Data's subset vs RSIGym's full set)
        EvalItem("swe-bench-verified", "harbor-copy-15814", set(), "django/django", set(), [ISSUE + " extra harbor wrapper"]),
    ]
    return build_index(items, SH)


def _bundle(text, repo="someone/else", files=("pkg/x.py",), source_id=None):
    return TaskBundle(task_id="t", family="swe", instruction=text, environment={}, verifier={},
                      provenance=Provenance(source="test", source_id=source_id),
                      payload={"repo": repo, "files_touched": list(files)})


def test_canonical_keys_survive_reformatting():
    a = canonical_keys("swe-bench/django__django-15814")
    b = canonical_keys("instance_django__django-15814")
    assert "pr:django/django#15814" in a & b


def test_near_duplicates_fold_and_are_not_masked_as_generic():
    idx = _index()
    assert len(idx.items) == 2                     # the harbor copy folded into the original
    gate = DecontamGate(idx, repo_policy="allow")
    rep = gate.check_bundle(_bundle("Please fix: " + ISSUE))
    assert not rep.passed and "ngram_overlap" in rep.reasons


def test_generic_scaffolding_is_ignored():
    gate = DecontamGate(_index(), repo_policy="allow", max_shared_ngrams=0)
    rep = gate.check_bundle(_bundle(SCAFFOLD + " in the parser module"))
    assert rep.passed and rep.generic_ngrams_ignored > 0


def test_repo_policies():
    idx = _index()
    assert "eval_repo_excluded" in DecontamGate(idx).check_bundle(_bundle("unrelated", repo="django/django")).reasons
    fg = DecontamGate(idx, repo_policy="file_guard")
    assert fg.check_bundle(_bundle("unrelated", repo="django/django", files=["django/utils/text.py"])).passed
    assert "eval_file_overlap" in fg.check_bundle(_bundle("unrelated", repo="django/django",
                                                          files=["django/db/models/sql/query.py"])).reasons


def test_canonical_id_hit_and_clean_pass(tmp_path):
    idx = _index()
    idx.save(tmp_path / "idx")
    gate = DecontamGate(DecontamIndex.load(tmp_path / "idx"), repo_policy="allow")
    assert "canonical_id_overlap" in gate.check_bundle(_bundle("x", source_id="django__django-15814")).reasons
    clean = gate.check_bundle(_bundle("The tokenizer drops trailing whitespace inside quoted identifiers"))
    assert clean.passed and not clean.ngram_hits
