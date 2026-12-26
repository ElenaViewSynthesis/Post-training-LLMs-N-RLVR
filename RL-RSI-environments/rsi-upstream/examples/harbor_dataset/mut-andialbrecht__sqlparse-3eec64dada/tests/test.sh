#!/bin/bash
# Verifier for mut-andialbrecht__sqlparse-3eec64dada. Grades only the agent's non-test source changes, SWE-bench style.
# Runs in a fresh container; the agent's container only supplied a diff.
set -u
mkdir -p /logs/verifier
cd /testbed
if [ -f /opt/miniconda3/bin/activate ]; then source /opt/miniconda3/bin/activate; conda activate testbed 2>/dev/null; fi
PY=$(command -v python3 || command -v python)
zero() { echo '{"reward": 0.0}' > /logs/verifier/reward.json; echo "grader: $1" >&2; exit 0; }
if [ ! -f /logs/artifacts/agent.patch ]; then echo "grader: no patch was collected" >&2; exit 1; fi   # not the agent's fault: no reward
"$PY" /tests/grade.py strip /logs/artifacts/agent.patch /tmp/agent_src.patch /tests/expected.json || zero "strip step failed"
if [ -s /tmp/agent_src.patch ]; then
  # The patch is untrusted text, so let git say which files it really changes before it touches the working tree.
  git apply --cached --whitespace=nowarn /tmp/agent_src.patch || zero "patch does not apply"
  git diff --cached --name-only --no-renames -z HEAD > /tmp/changed || zero "can't list the changed files"
  "$PY" /tests/grade.py check /tmp/changed /tests/expected.json || zero "patch changes test files"
  git apply --whitespace=nowarn /tmp/agent_src.patch || zero "patch does not apply"
fi
if [ -f /tests/eval.patch ]; then git apply --whitespace=nowarn /tests/eval.patch; fi
python -m pytest --disable-warnings --color=no --tb=no --verbose -p no:cacheprovider tests/test_cli.py tests/test_format.py tests/test_grouping.py tests/test_keywords.py tests/test_parse.py tests/test_regressions.py tests/test_split.py tests/test_tokenize.py tests/test_utils.py > /logs/verifier/test_output.txt 2>&1
"$PY" /tests/grade.py grade /logs/verifier/test_output.txt /tests/expected.json /logs/verifier/reward.json
