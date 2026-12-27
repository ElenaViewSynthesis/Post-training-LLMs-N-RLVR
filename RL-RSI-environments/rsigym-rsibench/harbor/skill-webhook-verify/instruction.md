Our payment gateway accepted a forged webhook last night. The check is done by /home/user/gateway/verify.py, and it doesn't do what /home/user/gateway/docs/signing.md says. I found one difference, but there are surely more.

Please repair verify.py so that it follows signing.md in every respect. Its command line (`python3 verify.py <deliveries.jsonl> <keys.json>`) and its output, one line `<id> <verdict>` per delivery, have to stay as they are, and it should keep using only the standard library.

Then check last night's deliveries again: /home/user/gateway/deliveries.jsonl with the keys in /home/user/gateway/keys.json. Write /home/user/gateway/audit.json, a JSON object with two keys. "verdicts" is a list with one object per line of deliveries.jsonl, in the same order, with the keys "id" and "verdict". "accepted_cents" is the sum of amount_cents over the bodies of all deliveries with the verdict ok.
