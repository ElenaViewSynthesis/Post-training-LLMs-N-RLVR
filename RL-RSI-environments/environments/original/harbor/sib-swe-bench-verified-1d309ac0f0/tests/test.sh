#!/bin/bash
# Verifier for sib-swe-bench-verified-1d309ac0f0. Grades only the agent's non-test source changes, SWE-bench style.
set -u
mkdir -p /logs/verifier
cd /testbed
if [ -f /opt/miniconda3/bin/activate ]; then source /opt/miniconda3/bin/activate; conda activate testbed 2>/dev/null; fi
PY=$(command -v python3 || command -v python)
git add -A >/dev/null 2>&1; git diff --cached HEAD > /tmp/agent.patch; git reset -q >/dev/null 2>&1
if ! "$PY" /tests/grade.py strip /tmp/agent.patch /tmp/agent_src.patch /tests/expected.json; then
  echo '{"reward": 0.0}' > /logs/verifier/reward.json; echo "grader: strip step failed" >&2; exit 0
fi
git reset --hard -q HEAD && git clean -fdq
if [ -s /tmp/agent_src.patch ] && ! git apply --whitespace=nowarn /tmp/agent_src.patch; then
  echo '{"reward": 0.0}' > /logs/verifier/reward.json; exit 0
fi
if [ -f /tests/eval.patch ]; then git apply --whitespace=nowarn /tests/eval.patch; fi
source /opt/miniconda3/bin/activate; conda activate testbed; ./tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 1 auth_tests.test_forms > /logs/verifier/test_output.txt 2>&1
"$PY" /tests/grade.py grade /logs/verifier/test_output.txt /tests/expected.json /logs/verifier/reward.json
