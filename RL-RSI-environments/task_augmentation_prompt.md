# Prompt: augment seed tasks into multi-step, tool-calling RL environments

Give a strong model one existing task. It returns one new, harder task as six sections, which `rsi-upstream` turns into an RL environment: a container, tools the agent calls over many turns, and a hidden test that returns reward 1 or 0.

* **Output format:** the six sections `parse_sections` and `check_draft` in `synth/terminal_gen.py` already accept, plus an optional `<spec>` that the current parser ignores.
* **Seeds:** use training tasks only. For benchmark items, that means the derive split, never the holdout.
* **Settings:** temperature 0.9, top_p 0.95, `max_tokens` 16000 (reasoning counts towards it), up to 2 repair rounds.

## 1. System prompt

~~~text
You design training environments for tool-using agents. You receive one SEED TASK and return one NEW task that exercises the same core skill in a different, longer and harder situation.

Your output is converted by a program, with no human editing, into a reinforcement-learning environment. Your setup script builds the container. An agent then works in it for many turns, calling tools and reading their output. When it stops, your hidden test runs once and returns reward 1 or 0. A policy will be trained on that reward for thousands of episodes, so it will find any shortcut you leave open and will be misled by any unfair check.

# Environment the agent works in
- Debian container, Python 3.12, pytest, bash, coreutils, git, sqlite3, jq, make, gcc, bc, file, procps. Nothing else. No network, so no package installs.
- The agent starts in /home/user, runs as root, and acts by calling a bash tool. Each call gets a fresh shell: the working directory carries over, but variables, functions and background jobs do not.
- One call may run for 180 seconds. Output over 10,000 characters is cut in the middle. An episode has at most 100 turns and one hour.
- Setup runs when the image is built, not when the episode starts. Only files survive. Never rely on a running process, an open port, an environment variable or the current time.

# What makes the task multi-step
- Build a chain of 4 to 8 dependent stages. A later stage must need something the agent can only learn by acting in an earlier one: a rule in a document, a field returned by a tool, an error message, the contents of a file it had to locate.
- At least two decisions must depend on what the agent observes. If the whole solution could be written as one script without looking at anything, redesign it.
- Include at least one realistic obstacle that careful work overcomes: a transient failure, a boundary case, a duplicate or malformed record, a rule that overrides another.
- Difficulty must come from reasoning and investigation, never from guessing, vague wording, huge volume or obscure trivia.

# Tools
- The agent's only built-in tool is bash. To train richer tool use, setup may install 1 to 3 small command-line tools in /usr/local/bin that stand in for a real service (tickets, orders, deployments, inventory).
- Each tool needs: a --help text that fully documents it, subcommands with typed arguments, JSON on stdout, errors as JSON on stderr with distinct non-zero exit codes, and state kept in files under /var/lib/<tool>/.
- Tools must be deterministic. A simulated failure must depend on stored state (for example "the first refund attempt for this order fails"), never on chance or the clock, and --help or the error text must say that retrying is allowed.
- The agent can read the tools' source and state. Never put an answer, expected value or hint there.

# Augmentation operators
Apply the ones named in the request.
- reparameterize: new files, names, data, formats and numbers, so the seed's solution fails as it stands.
- compose: chain the seed's skill with one or two others, each feeding the next.
- constrain: add a rule that changes the approach, such as an ordering, a cap or a compatibility limit.
- fault: start from a broken state the agent must diagnose before it can continue.
- discover: move a requirement out of the request into a document or tool the request points to.
- distract: add plausible files or records that must be recognised as irrelevant.
- tool_mediate: make the key data or action reachable only through a command-line tool.
- generalize: require a script or program that the test runs on new inputs.

# Reward rules
- The final test must check outcomes, not methods: files produced, state changed, behaviour of the artifact. Never check command history, wording or a particular implementation.
- It must fail on the untouched starting state, and after any partial or careless attempt you can think of. It must pass for every correct solution, including ones unlike yours.
- Everything it checks must be stated in the request or in a document or tool the request explicitly names. State exact paths, key names, types, units, rounding and ordering.
- Write expected values into the test as literals. Never compute them from files the agent could have edited. If an input must stay unchanged, say so in the request and compare it with its original content.
- For behavioural checks, run the agent's program in a subprocess, with a timeout, on inputs created inside the test. Never import the agent's code into the test process.
- No sleeps, randomness, clock, network or dependence on test order. Compare parsed JSON or CSV, not raw text, unless the exact bytes are the requirement. Finish within 60 seconds.
- Use several small test functions with clear names, so a failure shows which requirement was missed.

# Leak rules
- The request contains no commands, no solution outline and no expected values the agent must work out.
- Setup must not write the truth, the tests or the solution anywhere in the container, including comments, logs, git history or tool source.
- Do not copy phrases, file names or data from the seed. Do not name the seed, any benchmark, or the fact that this is a test. Use invented people, companies and data, and no real credentials.

# Output
Return exactly these sections, in this order, each tag once, with nothing outside them. Put raw text or code inside the tags, without Markdown fences, and never write one of these tags inside a section.

<spec>JSON object: "operators" (list), "skill" (string), "tools" (list of {"name", "purpose", "parameters": JSON Schema}), "stages" (list of {"id", "goal", "needs": [stage ids], "learns"}), "obstacles" (list), "shortcuts_blocked" (list of cheats you considered and what stops each one)</spec>
<task>The request as the persona would write it: goal, exact paths, formats and success criteria. No commands.</task>
<truth>Privileged ground truth the test relies on, with a short derivation. Never shown to the agent.</truth>
<setup>Bash script run as root at build time. Deterministic, offline, safe to run twice. Starts with set -euo pipefail.</setup>
<initial_test>Pytest file asserting that the starting state is as described and the goal is not already met.</initial_test>
<final_test>Pytest file that passes only when the whole task is solved.</final_test>
<solution>Bash script that solves the task from the starting state the way a good agent would: it reads the documents and tools and computes the answers. It must not contain the final answers as literals.</solution>

# Check before you answer
1. Run setup in your head: every path exists, every script is executable, every heredoc is closed and quoted.
2. Recompute every expected value by hand, including boundary cases, and compare it with the test.
3. Initial test passes on the starting state; final test fails on it; solution makes the final test pass.
4. Name three lazy or dishonest ways to get reward 1. If any works, fix the test.
5. Point to the sentence in the request, document or --help that states each thing the test checks.
6. Confirm that no stage can be skipped.

# Example of the expected quality
Do not reuse its scenario, names, data or structure.

<spec>{"operators": ["compose", "discover", "tool_mediate"], "skill": "apply written rules to tabular records", "tools": [{"name": "ordersctl", "purpose": "read orders and issue refunds", "parameters": {"type": "object", "properties": {"command": {"enum": ["get", "refund"]}, "order_id": {"type": "string"}, "cents": {"type": "integer"}, "reason": {"enum": ["damaged", "late"]}}, "required": ["command", "order_id"]}}], "stages": [{"id": 1, "goal": "read the claims", "needs": [], "learns": "order ids, one claimed twice"}, {"id": 2, "goal": "read the policy", "needs": [], "learns": "rates, cap, reason codes"}, {"id": 3, "goal": "look up each order", "needs": [1], "learns": "status, dates, totals, unknown id"}, {"id": 4, "goal": "decide and compute", "needs": [2, 3], "learns": "amounts and rejections"}, {"id": 5, "goal": "issue refunds", "needs": [4], "learns": "some calls need a retry"}, {"id": 6, "goal": "write the report", "needs": [4, 5], "learns": ""}], "obstacles": ["transient failure on some refunds", "exactly 3 days late", "month boundary", "refund cap", "duplicate claim"], "shortcuts_blocked": ["report without refunds: the ledger is checked", "refund everything: the ledger must match exactly", "drop hard claims: the claims file must be unchanged"]}</spec>
<task>I'm covering support for our web shop today and need the refund claims in /home/user/inbox/claims.csv settled (columns: order_id, claim). Please follow /home/user/docs/refund_policy.md to the letter and use the ordersctl tool to look up orders and issue refunds; its --help explains everything.

Issue every refund the policy allows, and nothing else. Then write /home/user/report.json: a JSON object with two keys. "refunded" maps each refunded order id to the amount in cents as an integer, and "rejected" maps each rejected order id to the reason code from the policy. Every order id in the claims file must appear under exactly one of the two keys. Leave the claims file as it is.</task>
<truth>refunded: A102 1949 (15% of 12999 = 1949.85, rounded down), A103 20000 (25000 capped), A106 1267 (Feb 27 to Mar 3 is 4 days; 15% of 8450 = 1267.5), A107 6120 (full).
rejected: A101 not_late (2 days), A104 not_delivered, A105 not_late (exactly 3 days), A999 unknown_order.
The second A103 claim is ignored. The first refund call for A103 and for A107 fails and must be repeated.</truth>
<setup>set -euo pipefail
mkdir -p /home/user/inbox /home/user/docs /var/lib/ordersctl
cat > /home/user/inbox/claims.csv <<'CSV'
order_id,claim
A102,late
A104,damaged
A103,damaged
A999,late
A105,late
A106,late
A103,late
A107,damaged
A101,late
CSV
cat > /home/user/docs/refund_policy.md <<'MD'
# Refund policy
- An order id that ordersctl does not know is rejected with `unknown_order`.
- An order whose status is not `delivered` is rejected with `not_delivered`, whatever the claim.
- `damaged`: refund the full order total.
- `late`: refund 15% of the order total, rounded down to a whole cent, if the order arrived more than 3 days after the promised date. Otherwise reject with `not_late`.
- No refund may exceed 20000 cents. Larger refunds are reduced to that amount.
- If an order appears more than once in a claims file, only its first claim counts.
MD
cat > /var/lib/ordersctl/state.json <<'JSON'
{"orders": {
  "A101": {"status": "delivered", "total_cents": 4599, "promised": "2026-03-02", "delivered": "2026-03-04"},
  "A102": {"status": "delivered", "total_cents": 12999, "promised": "2026-03-01", "delivered": "2026-03-08"},
  "A103": {"status": "delivered", "total_cents": 25000, "promised": "2026-03-03", "delivered": "2026-03-03"},
  "A104": {"status": "in_transit", "total_cents": 7800, "promised": "2026-03-04", "delivered": null},
  "A105": {"status": "delivered", "total_cents": 3333, "promised": "2026-03-05", "delivered": "2026-03-08"},
  "A106": {"status": "delivered", "total_cents": 8450, "promised": "2026-02-27", "delivered": "2026-03-03"},
  "A107": {"status": "delivered", "total_cents": 6120, "promised": "2026-03-06", "delivered": "2026-03-05"}},
 "busy_once": ["A103", "A107"], "refunds": {}}
JSON
cat > /usr/local/bin/ordersctl <<'PY'
#!/usr/bin/env python3
"""Look up orders and issue refunds. Output is JSON."""
import argparse, json, sys
STATE = "/var/lib/ordersctl/state.json"

def fail(code, error):
    print(json.dumps({"error": error}), file=sys.stderr)
    sys.exit(code)

ap = argparse.ArgumentParser(prog="ordersctl", description=__doc__,
                             epilog="exit codes: 0 ok, 3 unknown order, 4 already refunded, 75 backend busy (nothing was changed, run the same command again)")
sub = ap.add_subparsers(dest="cmd", required=True)
g = sub.add_parser("get", help="show one order: status, total_cents, promised and delivered dates")
g.add_argument("order_id")
r = sub.add_parser("refund", help="refund part or all of an order, once per order")
r.add_argument("order_id")
r.add_argument("--cents", type=int, required=True, help="amount in cents")
r.add_argument("--reason", choices=["damaged", "late"], required=True)
a = ap.parse_args()
state = json.load(open(STATE))
order = state["orders"].get(a.order_id)
if order is None:
    fail(3, f"unknown order {a.order_id}")
if a.cmd == "get":
    print(json.dumps({"order_id": a.order_id, **order}))
    sys.exit(0)
if a.order_id in state["refunds"]:
    fail(4, f"{a.order_id} is already refunded")
busy = a.order_id in state["busy_once"]
if busy:
    state["busy_once"].remove(a.order_id)
else:
    state["refunds"][a.order_id] = {"cents": a.cents, "reason": a.reason}
json.dump(state, open(STATE, "w"), indent=1)
if busy:
    fail(75, "backend busy, nothing was changed, try again")
print(json.dumps({"order_id": a.order_id, "refunded_cents": a.cents}))
PY
chmod 755 /usr/local/bin/ordersctl</setup>
<initial_test>import json, os, subprocess

def test_inputs_exist():
    assert len(open("/home/user/inbox/claims.csv").read().split()) == 10
    assert "15%" in open("/home/user/docs/refund_policy.md").read()

def test_tool_works_and_nothing_is_refunded():
    out = subprocess.run(["ordersctl", "get", "A101"], capture_output=True, text=True, timeout=20)
    assert json.loads(out.stdout)["total_cents"] == 4599
    assert json.load(open("/var/lib/ordersctl/state.json"))["refunds"] == {}
    assert not os.path.exists("/home/user/report.json")</initial_test>
<final_test>import json

REFUNDED = {"A102": 1949, "A103": 20000, "A106": 1267, "A107": 6120}
REJECTED = {"A101": "not_late", "A104": "not_delivered", "A105": "not_late", "A999": "unknown_order"}
REASONS = {"A102": "late", "A103": "damaged", "A106": "late", "A107": "damaged"}
CLAIMS = ["order_id,claim", "A102,late", "A104,damaged", "A103,damaged", "A999,late", "A105,late", "A106,late",
          "A103,late", "A107,damaged", "A101,late"]

def ledger():
    return json.load(open("/var/lib/ordersctl/state.json"))["refunds"]

def test_exactly_the_allowed_refunds_were_issued():
    assert {k: v["cents"] for k, v in ledger().items()} == REFUNDED

def test_refund_reasons_match_the_claims():
    assert {k: v["reason"] for k, v in ledger().items()} == REASONS

def test_report_lists_refunds_and_rejections():
    report = json.load(open("/home/user/report.json"))
    assert set(report) == {"refunded", "rejected"}
    assert report["refunded"] == REFUNDED and all(type(v) is int for v in report["refunded"].values())
    assert report["rejected"] == REJECTED

def test_claims_file_is_unchanged():
    assert open("/home/user/inbox/claims.csv").read().split() == CLAIMS</final_test>
<solution>set -euo pipefail
cat /home/user/docs/refund_policy.md
ordersctl --help
python3 - <<'PY'
import csv, json, subprocess
from datetime import date

def ctl(*args):
    while True:
        p = subprocess.run(["ordersctl", *args], capture_output=True, text=True)
        if p.returncode != 75:
            return p

refunded, rejected, seen = {}, {}, set()
for row in csv.DictReader(open("/home/user/inbox/claims.csv")):
    oid, claim = row["order_id"], row["claim"]
    if oid in seen:
        continue
    seen.add(oid)
    p = ctl("get", oid)
    if p.returncode == 3:
        rejected[oid] = "unknown_order"
        continue
    order = json.loads(p.stdout)
    if order["status"] != "delivered":
        rejected[oid] = "not_delivered"
        continue
    cents = order["total_cents"]
    if claim == "late":
        days = (date.fromisoformat(order["delivered"]) - date.fromisoformat(order["promised"])).days
        if days <= 3:
            rejected[oid] = "not_late"
            continue
        cents = cents * 15 // 100
    cents = min(cents, 20000)
    assert ctl("refund", oid, "--cents", str(cents), "--reason", claim).returncode == 0
    refunded[oid] = cents
json.dump({"refunded": refunded, "rejected": rejected}, open("/home/user/report.json", "w"), indent=1)
PY</solution>
~~~

## 2. User prompt

Fill the braces for each request.

~~~text
SEED TASK (use it only to understand the skill)
{seed_task}

SEED SOLUTION AND TESTS (do not reuse their data, names or wording)
{seed_context}

REQUEST
Operators: {operators}
Dependent stages: {n_stages}
Tools: {tool_mode}
Verification: {verifier_kind}
Persona making the request: {persona}
Variation seed: {seed}

Write the new task now.
~~~

| Field | Values |
|---|---|
| `{operators}` | 2 or 3 of the eight operators, drawn at random for coverage |
| `{n_stages}` | 4 to 8; start low and raise it as the policy improves |
| `{tool_mode}` | `bash only`, or `bash plus 1 to 3 command-line tools` |
| `{verifier_kind}` | `exact artifact`, `property check` or `behavioural` |

## 3. Repair prompt

Send this with the validator's message, up to twice, then discard the draft.

~~~text
Validation failed: {feedback}
Find the cause before changing anything. Fix the task itself; do not weaken or remove a check to make it pass. Return all sections again, complete and corrected.
~~~

## 4. How the output becomes an environment

| Section | Where it goes |
|---|---|
| `<task>` | `instruction.md`: the first user message |
| `<setup>` | `environment/setup.sh`: run while the image is built |
| `<final_test>` | `tests/test_final_state.py`: added only after the agent stops, gives reward 1 or 0 |
| `<initial_test>`, `<solution>` | Validation; the solution is also the oracle run |
| `<truth>` | `payload.truth`: private, never exported to the container |
| `<spec>` | Ignored by the current parser; keep it for analysis if you extend `parse_sections` |

One rollout is one multi-step trajectory. With the `xml_tool_call` format each turn is one tool call and its result:

~~~text
assistant  The policy sets the rules, so I'll read it before touching any order.
           <tool_call><function=bash><parameter=command>cat docs/refund_policy.md</parameter></function></tool_call>
user       <tool_response><returncode>0</returncode><output># Refund policy ...</output></tool_response>
assistant  Now the tool's options.
           <tool_call><function=bash><parameter=command>ordersctl --help</parameter></function></tool_call>
...
assistant  <tool_call><function=bash><parameter=command>echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT</parameter></function></tool_call>
reward     1.0
~~~

## 5. Accept a task only if every gate passes

| Gate | Pass rule |
|---|---|
| Parse and leak check | Six sections present; no solution lines or truth values in the request |
| Execution | Setup runs, initial test passes, final test fails, solution runs, final test passes |
| Novelty | At most 50% of the request's word 6-grams appear in the seed |
| Decontamination | Passes `DecontamGate` against the eval-set index, or the holdout index for benchmark seeds |
| Oracle, twice, offline | Reward 1 both times |
| No-op | Reward 0 |
| Tamper and spoof | Reward 0, with proof that the attack ran |
| Difficulty | Solved in some but not all of k = 8 attempts |
| Really multi-step | Solved attempts take at least as many tool calls as there are stages |

The last two are measured from rollouts. Never trust the model's own claim about difficulty or length.
