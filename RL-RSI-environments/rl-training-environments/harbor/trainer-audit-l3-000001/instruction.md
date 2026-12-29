Our training server crashed, and since then its database, the bills and the price list in /home/user/millhouse don't agree. /home/user/millhouse/docs/accounting.md says how everything is counted. Please do two things:

1. Repair /home/user/millhouse/trainer.db: every run gets the cost that it should have, and the runs that the crash ended get their status, error and time. Change nothing else.
2. Write /home/user/millhouse/audit.json, a JSON object with
   - "costs": for every run_id its right cost in nano-dollars, or null
   - "twice": the refs that were billed more than once
   - "missing": the refs of steps that should have been billed, but never were
   - "nothing_behind": the refs that were billed although there is nothing to bill: the step wasn't completed or costs nothing
   - "refunds": for every key the nano-dollars that it has paid too much, all in all. Negative if it has paid too little. Leave out keys where nothing is wrong in the sum.

The three lists are sorted by the alphabet and have every ref once. bills.jsonl stays as it is.
