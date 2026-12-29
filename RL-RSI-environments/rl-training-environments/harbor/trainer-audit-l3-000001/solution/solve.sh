#!/bin/bash
set -euo pipefail
cd /home/user/millhouse
cat docs/accounting.md prices.json
tail -3 server.log
head -2 bills.jsonl
cat > /tmp/count.py <<'PY'
import json, re, sqlite3
from collections import defaultdict

db = sqlite3.connect('trainer.db')
db.row_factory = sqlite3.Row
rows = [dict(x) for x in db.execute('SELECT * FROM runs')]
prices = sorted(json.load(open('prices.json')), key=lambda p: p['from'])
restart = [line.split()[0] for line in open('server.log') if line.rstrip().endswith('server started')][-1]

steps = []
for row in rows:
    row['config'] = json.loads(row['config'])
    steps += [(step['finished_at'], row['run_id'], step['step'], step, row) for step in json.loads(row['step_metrics'])]
steps.sort(key=lambda s: s[:3])
due, total, free = {}, defaultdict(int), defaultdict(int)
for _, run_id, number, step, row in steps:
    longest = row['config']['max_length']
    lengths = [min(n, longest or n) for n in step['sequence_lengths']]
    tokens = sum(lengths)
    if row['config']['loss'] == 'own':
        tokens *= 2
    when = row['started_at']
    holds = [p for p in prices if p['model'] == row['config']['base_model'] and p['from'] <= when]
    if not holds:
        continue
    used = free[row['key']]
    gift = max(0, min(tokens, 50000 - used))
    free[row['key']] = used + gift
    tokens -= gift
    cost = tokens * round(holds[-1]['usd_per_million_tokens'] * 1000)
    total[run_id] += cost
    if cost:
        due[f'{run_id} step {number}'] = cost, row['key']

known = {p['model'] for p in prices}
costs = {row['run_id']: total[row['run_id']] if row['started_at'] and row['config']['base_model'] in known else None for row in rows}
paid = [json.loads(line) for line in open('bills.jsonl')]
refs = [b['ref'] for b in paid]
balance = defaultdict(int)
for b in paid:
    balance[b['key']] += b['nano_usd']
for cost, key in due.values():
    balance[key] -= cost
report = {'costs': costs, 'twice': sorted({x for x in refs if refs.count(x) > 1}), 'missing': sorted(set(due) - set(refs)), 'nothing_behind': sorted(set(refs) - set(due)), 'refunds': {k: v for k, v in balance.items() if v}}
json.dump(report, open('audit.json', 'w'), indent=1)
for row in rows:
    db.execute('UPDATE runs SET cost_nano_usd = ? WHERE run_id = ?', (costs[row['run_id']], row['run_id']))
    if row['status'] in ('queued', 'running'):
        db.execute('UPDATE runs SET status = ?, error = ?, finished_at = ? WHERE run_id = ?', ('interrupted', 'the server stopped during this run', restart, row['run_id']))
db.commit()
PY
python3 /tmp/count.py
python3 - <<'PY'
import json
prices = json.load(open('prices.json')) + [{'model': 'cedar-32b', 'from': '2026-05-05T01:00:00Z', 'usd_per_million_tokens': 2.95}]
json.dump(prices, open('prices.json', 'w'), indent=1)
PY
python3 /tmp/count.py # again
python3 - <<'PY'
import json
refunds = json.load(open('audit.json'))['refunds']
cents = {k: (abs(v) + 5_000_000) // 10_000_000 * (1 if v > 0 else -1) for k, v in refunds.items()}
with open('refunds.csv', 'w') as f:
    f.write('key,dollars\n')
    for key, c in sorted(cents.items(), key=lambda x: (-x[1], x[0])):
        if c:
            f.write(f"{key},{'-' if c < 0 else ''}{abs(c) // 100}.{abs(c) % 100:02}\n")
PY
cat refunds.csv
cat audit.json | tail -20
