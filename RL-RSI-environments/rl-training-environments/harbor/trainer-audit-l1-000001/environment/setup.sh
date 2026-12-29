mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/dairy
mkdir -p /home/user/dairy/docs
cd /home/user/dairy
cat > docs/accounting.md <<'MD'
# How we count

## The database

`trainer.db` has one table, `runs`, with one row per training run. `config` and `step_metrics` are JSON. `step_metrics` has one entry for every step that was completed, and only those.

A run doesn't survive a restart of the server. A run that was `queued` or `running` when the server went down gets the status `lost`, the error `server restarted`, and as `finished_at` the time at which the server started again (`server.log`, the last start).

## What a step costs

- The tokens of a step are the sum of `sequence_lengths`: the whole sequences, not only the tokens of the loss. They were measured after everything had been cut to `max_length`, so they count as they are.
- If the run's `loss` is `custom`, every token counts twice, because the model has to read it more than once.
- `prices.json` has the price of a million tokens for each model, and the time from which it holds, until the next price of the same model. The price that counts is the one at the moment when the run was started (`started_at`), for all of its steps.
- A model without a price costs nothing for now: its steps aren't billed.
- We count in nano-dollars, 0.000000001 dollars. One dollar for a million tokens is 1000 nano-dollars for a token, so nothing has to be rounded.

`cost_nano_usd` of a run is the sum of its completed steps. It is null if the run never started or if its model has no price.

## The bills

`bills.jsonl` comes from the auth server and is what the keys have really paid: one line per bill, with `ref` = `<run_id> step <n>`. Every completed step has to be billed exactly once, with its cost, to the key of its run. A step that costs nothing isn't billed.
MD
cat > prices.json <<'JSON'
[
 {
  "model": "maple-3b",
  "from": "2026-04-30T12:40:00Z",
  "usd_per_million_tokens": 6.75
 },
 {
  "model": "elm-1b",
  "from": "2026-04-30T12:40:00Z",
  "usd_per_million_tokens": 4.5
 },
 {
  "model": "cedar-32b",
  "from": "2026-04-30T12:40:00Z",
  "usd_per_million_tokens": 1.2
 }
]
JSON
cat > server.log <<'LOG'
2026-05-03T23:00:00Z server started
2026-05-04T07:37:00Z disk 71% full
2026-05-04T07:56:00Z auth server slow, trying again
2026-05-04T19:50:00Z auth server slow, trying again
2026-05-05T02:07:00Z auth server slow, trying again
2026-05-05T05:28:00Z disk 71% full
2026-05-05T07:26:00Z auth server slow, trying again
2026-05-05T10:26:00Z checkpoint of the database
2026-05-05T10:35:00Z auth server slow, trying again
2026-05-05T16:04:00Z auth server slow, trying again
2026-05-05T17:19:00Z checkpoint of the database
2026-05-05T19:30:00Z disk 71% full
2026-05-06T01:54:00Z checkpoint of the database
2026-05-06T09:39:00Z auth server slow, trying again
2026-05-06T20:43:00Z auth server slow, trying again
2026-05-07T00:05:00Z server started
2026-05-07T00:06:00Z 0 runs taken over
LOG
cat > bills.jsonl <<'JSON'
{"key": "key-comet", "nano_usd": 4363200, "ref": "4fb0628c step 1", "at": "2026-05-04T03:11:00Z"}
{"key": "key-comet", "nano_usd": 6930000, "ref": "4fb0628c step 2", "at": "2026-05-04T03:36:00Z"}
{"key": "key-comet", "nano_usd": 6734400, "ref": "4fb0628c step 3", "at": "2026-05-04T03:53:00Z"}
{"key": "key-comet", "nano_usd": 5976000, "ref": "4fb0628c step 4", "at": "2026-05-04T04:07:00Z"}
{"key": "key-comet", "nano_usd": 6238800, "ref": "4fb0628c step 5", "at": "2026-05-04T04:25:00Z"}
{"key": "key-comet", "nano_usd": 5540400, "ref": "4fb0628c step 6", "at": "2026-05-04T04:56:00Z"}
{"key": "key-heron", "nano_usd": 28831500, "ref": "3ed433fe step 1", "at": "2026-05-04T09:31:00Z"}
{"key": "key-grove", "nano_usd": 77373000, "ref": "c244722b step 1", "at": "2026-05-04T09:40:00Z"}
{"key": "key-grove", "nano_usd": 28786500, "ref": "c244722b step 2", "at": "2026-05-04T09:56:00Z"}
{"key": "key-heron", "nano_usd": 57105000, "ref": "3ed433fe step 2", "at": "2026-05-04T10:03:00Z"}
{"key": "key-heron", "nano_usd": 3015000, "ref": "3ed433fe step 3", "at": "2026-05-04T10:08:00Z"}
{"key": "key-grove", "nano_usd": 71820000, "ref": "c244722b step 3", "at": "2026-05-04T10:23:00Z"}
{"key": "key-grove", "nano_usd": 87273000, "ref": "c244722b step 4", "at": "2026-05-04T10:38:00Z"}
{"key": "key-grove", "nano_usd": 87273000, "ref": "c244722b step 4", "at": "2026-05-04T10:38:00Z"}
{"key": "key-grove", "nano_usd": 19129500, "ref": "c244722b step 5", "at": "2026-05-04T10:46:00Z"}
{"key": "key-grove", "nano_usd": 41436000, "ref": "c244722b step 6", "at": "2026-05-04T11:05:00Z"}
{"key": "key-grove", "nano_usd": 29925000, "ref": "c244722b step 7", "at": "2026-05-04T11:31:00Z"}
{"key": "key-grove", "nano_usd": 27036000, "ref": "c244722b step 8", "at": "2026-05-04T11:58:00Z"}
{"key": "key-grove", "nano_usd": 55917000, "ref": "c244722b step 9", "at": "2026-05-04T12:13:00Z"}
{"key": "key-grove", "nano_usd": 52191000, "ref": "c244722b step 10", "at": "2026-05-04T12:24:00Z"}
{"key": "key-grove", "nano_usd": 27643500, "ref": "c244722b step 11", "at": "2026-05-04T12:41:00Z"}
{"key": "key-grove", "nano_usd": 6808800, "ref": "28e05e10 step 1", "at": "2026-05-04T17:51:00Z"}
{"key": "key-grove", "nano_usd": 9388800, "ref": "28e05e10 step 2", "at": "2026-05-04T18:07:00Z"}
{"key": "key-grove", "nano_usd": 14774400, "ref": "28e05e10 step 3", "at": "2026-05-04T18:18:00Z"}
{"key": "key-grove", "nano_usd": 16478400, "ref": "28e05e10 step 4", "at": "2026-05-04T18:46:00Z"}
{"key": "key-grove", "nano_usd": 20095200, "ref": "28e05e10 step 5", "at": "2026-05-04T19:18:00Z"}
{"key": "key-grove", "nano_usd": 48609000, "ref": "2a0f5d2e step 1", "at": "2026-05-04T21:44:00Z"}
{"key": "key-grove", "nano_usd": 53460000, "ref": "2a0f5d2e step 2", "at": "2026-05-04T21:51:00Z"}
{"key": "key-grove", "nano_usd": 28660500, "ref": "2a0f5d2e step 3", "at": "2026-05-04T22:05:00Z"}
{"key": "key-grove", "nano_usd": 69588000, "ref": "2a0f5d2e step 4", "at": "2026-05-04T22:31:00Z"}
{"key": "key-grove", "nano_usd": 5721000, "ref": "2a0f5d2e step 6", "at": "2026-05-04T22:51:00Z"}
{"key": "key-grove", "nano_usd": 25245000, "ref": "c743964a step 1", "at": "2026-05-04T23:13:00Z"}
{"key": "key-grove", "nano_usd": 26608500, "ref": "c743964a step 2", "at": "2026-05-04T23:24:00Z"}
{"key": "key-grove", "nano_usd": 26608500, "ref": "c743964a step 2", "at": "2026-05-04T23:24:00Z"}
{"key": "key-grove", "nano_usd": 18625500, "ref": "c743964a step 3", "at": "2026-05-04T23:45:00Z"}
{"key": "key-grove", "nano_usd": 21204000, "ref": "c743964a step 4", "at": "2026-05-05T00:13:00Z"}
{"key": "key-grove", "nano_usd": 28134000, "ref": "c743964a step 5", "at": "2026-05-05T00:32:00Z"}
{"key": "key-grove", "nano_usd": 32323500, "ref": "c743964a step 6", "at": "2026-05-05T00:56:00Z"}
{"key": "key-grove", "nano_usd": 15534000, "ref": "c743964a step 7", "at": "2026-05-05T01:17:00Z"}
{"key": "key-grove", "nano_usd": 41652000, "ref": "c743964a step 8", "at": "2026-05-05T01:49:00Z"}
{"key": "key-grove", "nano_usd": 26388000, "ref": "c743964a step 9", "at": "2026-05-05T01:56:00Z"}
{"key": "key-grove", "nano_usd": 40257000, "ref": "c743964a step 10", "at": "2026-05-05T02:04:00Z"}
{"key": "key-comet", "nano_usd": 50294250, "ref": "5ae8e5ed step 1", "at": "2026-05-05T08:09:00Z"}
{"key": "key-grove", "nano_usd": 57186000, "ref": "45a09f30 step 1", "at": "2026-05-05T08:43:00Z"}
{"key": "key-grove", "nano_usd": 50341500, "ref": "1bb98dcc step 1", "at": "2026-05-05T08:56:00Z"}
{"key": "key-comet", "nano_usd": 59811750, "ref": "02a94416 step 1", "at": "2026-05-05T09:08:00Z"}
{"key": "key-grove", "nano_usd": 65718000, "ref": "45a09f30 step 2", "at": "2026-05-05T09:10:00Z"}
{"key": "key-comet", "nano_usd": 34155000, "ref": "88d96b5b step 1", "at": "2026-05-05T09:13:00Z"}
{"key": "key-comet", "nano_usd": 32899500, "ref": "02a94416 step 2", "at": "2026-05-05T09:20:00Z"}
{"key": "key-comet", "nano_usd": 33999750, "ref": "88d96b5b step 2", "at": "2026-05-05T09:22:00Z"}
{"key": "key-grove", "nano_usd": 62829000, "ref": "1bb98dcc step 2", "at": "2026-05-05T09:24:00Z"}
{"key": "key-grove", "nano_usd": 49484250, "ref": "45a09f30 step 3", "at": "2026-05-05T09:25:00Z"}
{"key": "key-grove", "nano_usd": 56774250, "ref": "45a09f30 step 4", "at": "2026-05-05T09:44:00Z"}
{"key": "key-comet", "nano_usd": 31002750, "ref": "02a94416 step 3", "at": "2026-05-05T09:48:00Z"}
{"key": "key-comet", "nano_usd": 52845750, "ref": "88d96b5b step 3", "at": "2026-05-05T09:50:00Z"}
{"key": "key-grove", "nano_usd": 35687250, "ref": "1bb98dcc step 3", "at": "2026-05-05T09:51:00Z"}
{"key": "key-comet", "nano_usd": 32339250, "ref": "02a94416 step 4", "at": "2026-05-05T09:56:00Z"}
{"key": "key-grove", "nano_usd": 35302500, "ref": "45a09f30 step 5", "at": "2026-05-05T09:56:00Z"}
{"key": "key-grove", "nano_usd": 42120000, "ref": "1bb98dcc step 4", "at": "2026-05-05T10:06:00Z"}
{"key": "key-grove", "nano_usd": 42120000, "ref": "1bb98dcc step 4", "at": "2026-05-05T10:06:00Z"}
{"key": "key-comet", "nano_usd": 20425500, "ref": "02a94416 step 5", "at": "2026-05-05T10:09:00Z"}
{"key": "key-grove", "nano_usd": 64489500, "ref": "45a09f30 step 6", "at": "2026-05-05T10:14:00Z"}
{"key": "key-comet", "nano_usd": 35633250, "ref": "88d96b5b step 4", "at": "2026-05-05T10:18:00Z"}
{"key": "key-comet", "nano_usd": 42531750, "ref": "88d96b5b step 5", "at": "2026-05-05T10:26:00Z"}
{"key": "key-comet", "nano_usd": 53757000, "ref": "02a94416 step 6", "at": "2026-05-05T10:28:00Z"}
{"key": "key-grove", "nano_usd": 44610750, "ref": "1bb98dcc step 5", "at": "2026-05-05T10:30:00Z"}
{"key": "key-grove", "nano_usd": 29349000, "ref": "45a09f30 step 7", "at": "2026-05-05T10:37:00Z"}
{"key": "key-comet", "nano_usd": 49403250, "ref": "02a94416 step 7", "at": "2026-05-05T10:44:00Z"}
{"key": "key-grove", "nano_usd": 43935750, "ref": "1bb98dcc step 6", "at": "2026-05-05T10:47:00Z"}
{"key": "key-grove", "nano_usd": 22092750, "ref": "1bb98dcc step 7", "at": "2026-05-05T10:56:00Z"}
{"key": "key-comet", "nano_usd": 31968000, "ref": "88d96b5b step 6", "at": "2026-05-05T10:59:00Z"}
{"key": "key-grove", "nano_usd": 38414250, "ref": "45a09f30 step 8", "at": "2026-05-05T11:07:00Z"}
{"key": "key-comet", "nano_usd": 55626750, "ref": "88d96b5b step 7", "at": "2026-05-05T11:10:00Z"}
{"key": "key-comet", "nano_usd": 48708000, "ref": "02a94416 step 8", "at": "2026-05-05T11:11:00Z"}
{"key": "key-grove", "nano_usd": 55998000, "ref": "1bb98dcc step 8", "at": "2026-05-05T11:13:00Z"}
{"key": "key-comet", "nano_usd": 40392000, "ref": "02a94416 step 9", "at": "2026-05-05T11:26:00Z"}
{"key": "key-comet", "nano_usd": 40392000, "ref": "02a94416 step 9", "at": "2026-05-05T11:26:00Z"}
{"key": "key-grove", "nano_usd": 36585000, "ref": "1bb98dcc step 9", "at": "2026-05-05T11:29:00Z"}
{"key": "key-grove", "nano_usd": 45312750, "ref": "1bb98dcc step 10", "at": "2026-05-05T11:37:00Z"}
{"key": "key-comet", "nano_usd": 50179500, "ref": "88d96b5b step 8", "at": "2026-05-05T11:42:00Z"}
{"key": "key-comet", "nano_usd": 50179500, "ref": "88d96b5b step 8", "at": "2026-05-05T11:42:00Z"}
{"key": "key-grove", "nano_usd": 49801500, "ref": "1bb98dcc step 11", "at": "2026-05-05T11:58:00Z"}
{"key": "key-grove", "nano_usd": 5490000, "ref": "0a402777 step 1", "at": "2026-05-05T22:35:00Z"}
{"key": "key-grove", "nano_usd": 6834000, "ref": "0a402777 step 2", "at": "2026-05-05T22:56:00Z"}
{"key": "key-grove", "nano_usd": 8608800, "ref": "0a402777 step 3", "at": "2026-05-05T23:09:00Z"}
{"key": "key-inlet", "nano_usd": 32242500, "ref": "e6e61aa3 step 1", "at": "2026-05-06T01:50:00Z"}
{"key": "key-inlet", "nano_usd": 27355500, "ref": "e6e61aa3 step 2", "at": "2026-05-06T01:57:00Z"}
{"key": "key-inlet", "nano_usd": 27355500, "ref": "e6e61aa3 step 2", "at": "2026-05-06T01:57:00Z"}
{"key": "key-inlet", "nano_usd": 36166500, "ref": "e6e61aa3 step 3", "at": "2026-05-06T02:05:00Z"}
{"key": "key-inlet", "nano_usd": 15606000, "ref": "e6e61aa3 step 4", "at": "2026-05-06T02:19:00Z"}
{"key": "key-inlet", "nano_usd": 31914000, "ref": "e6e61aa3 step 5", "at": "2026-05-06T02:35:00Z"}
{"key": "key-ember", "nano_usd": 29484000, "ref": "fed464d8 step 1", "at": "2026-05-06T02:53:00Z"}
{"key": "key-inlet", "nano_usd": 30424500, "ref": "e6e61aa3 step 6", "at": "2026-05-06T03:09:00Z"}
{"key": "key-ember", "nano_usd": 28611000, "ref": "fed464d8 step 2", "at": "2026-05-06T03:22:00Z"}
{"key": "key-inlet", "nano_usd": 28035000, "ref": "e6e61aa3 step 8", "at": "2026-05-06T03:38:00Z"}
{"key": "key-ember", "nano_usd": 75681000, "ref": "fed464d8 step 3", "at": "2026-05-06T03:53:00Z"}
{"key": "key-inlet", "nano_usd": 26662500, "ref": "e6e61aa3 step 9", "at": "2026-05-06T03:58:00Z"}
{"key": "key-inlet", "nano_usd": 32854500, "ref": "e6e61aa3 step 10", "at": "2026-05-06T04:14:00Z"}
{"key": "key-ember", "nano_usd": 37962000, "ref": "fed464d8 step 4", "at": "2026-05-06T04:19:00Z"}
{"key": "key-inlet", "nano_usd": 19224000, "ref": "e6e61aa3 step 11", "at": "2026-05-06T04:37:00Z"}
{"key": "key-ember", "nano_usd": 25285500, "ref": "fed464d8 step 5", "at": "2026-05-06T04:48:00Z"}
{"key": "key-ember", "nano_usd": 42615000, "ref": "fed464d8 step 6", "at": "2026-05-06T04:55:00Z"}
{"key": "key-ember", "nano_usd": 31828500, "ref": "fed464d8 step 7", "at": "2026-05-06T05:17:00Z"}
{"key": "key-ember", "nano_usd": 35842500, "ref": "061e8da9 step 1", "at": "2026-05-06T05:46:00Z"}
{"key": "key-ember", "nano_usd": 26217000, "ref": "061e8da9 step 2", "at": "2026-05-06T05:56:00Z"}
{"key": "key-ember", "nano_usd": 24124500, "ref": "061e8da9 step 3", "at": "2026-05-06T06:20:00Z"}
{"key": "key-ember", "nano_usd": 37273500, "ref": "061e8da9 step 4", "at": "2026-05-06T06:50:00Z"}
{"key": "key-heron", "nano_usd": 8028000, "ref": "36d14214 step 1", "at": "2026-05-06T14:06:00Z"}
{"key": "key-heron", "nano_usd": 19209600, "ref": "36d14214 step 2", "at": "2026-05-06T14:37:00Z"}
{"key": "key-heron", "nano_usd": 12525600, "ref": "36d14214 step 3", "at": "2026-05-06T15:04:00Z"}
{"key": "key-heron", "nano_usd": 14853600, "ref": "36d14214 step 4", "at": "2026-05-06T15:29:00Z"}
{"key": "key-heron", "nano_usd": 14853600, "ref": "36d14214 step 4", "at": "2026-05-06T15:29:00Z"}
{"key": "key-heron", "nano_usd": 4364400, "ref": "36d14214 step 5", "at": "2026-05-06T15:58:00Z"}
{"key": "key-heron", "nano_usd": 9242400, "ref": "36d14214 step 6", "at": "2026-05-06T16:24:00Z"}
{"key": "key-heron", "nano_usd": 16077600, "ref": "36d14214 step 7", "at": "2026-05-06T16:35:00Z"}
{"key": "key-grove", "nano_usd": 100710000, "ref": "34de0ffb step 1", "at": "2026-05-06T18:21:00Z"}
{"key": "key-comet", "nano_usd": 38479500, "ref": "d12abbcb step 1", "at": "2026-05-06T18:31:00Z"}
{"key": "key-ember", "nano_usd": 54918000, "ref": "f145b806 step 1", "at": "2026-05-06T18:33:00Z"}
{"key": "key-comet", "nano_usd": 34938000, "ref": "d12abbcb step 2", "at": "2026-05-06T18:40:00Z"}
{"key": "key-grove", "nano_usd": 33257250, "ref": "34de0ffb step 2", "at": "2026-05-06T18:44:00Z"}
{"key": "key-grove", "nano_usd": 31779000, "ref": "34de0ffb step 3", "at": "2026-05-06T18:51:00Z"}
{"key": "key-ember", "nano_usd": 77112000, "ref": "f145b806 step 2", "at": "2026-05-06T18:55:00Z"}
{"key": "key-grove", "nano_usd": 106920000, "ref": "34de0ffb step 4", "at": "2026-05-06T19:12:00Z"}
{"key": "key-ember", "nano_usd": 20520000, "ref": "f145b806 step 3", "at": "2026-05-06T19:12:00Z"}
{"key": "key-ember", "nano_usd": 40689000, "ref": "f145b806 step 4", "at": "2026-05-06T19:30:00Z"}
{"key": "key-grove", "nano_usd": 30921750, "ref": "34de0ffb step 5", "at": "2026-05-06T19:33:00Z"}
{"key": "key-ember", "nano_usd": 41004000, "ref": "f145b806 step 5", "at": "2026-05-06T19:47:00Z"}
JSON
cat > /tmp/runs.jsonl <<'JSON'
{"run_id": "4fb0628c", "key": "key-comet", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": null}, "status": "failed", "num_steps": 7, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T03:11:00Z", "sequence_lengths": [549, 919, 1816, 352], "loss_tokens": 2472}, {"step": 2, "finished_at": "2026-05-04T03:36:00Z", "sequence_lengths": [750, 693, 2909, 1423], "loss_tokens": 4037}, {"step": 3, "finished_at": "2026-05-04T03:53:00Z", "sequence_lengths": [547, 2994, 640, 1431], "loss_tokens": 890}, {"step": 4, "finished_at": "2026-05-04T04:07:00Z", "sequence_lengths": [1279, 2177, 356, 1168], "loss_tokens": 2137}, {"step": 5, "finished_at": "2026-05-04T04:25:00Z", "sequence_lengths": [1424, 484, 1236, 2055], "loss_tokens": 1661}, {"step": 6, "finished_at": "2026-05-04T04:56:00Z", "sequence_lengths": [1032, 1544, 1158, 883], "loss_tokens": 2386}], "cost_nano_usd": 35782800, "error": "budget exhausted", "created_at": "2026-05-04T02:36:00Z", "started_at": "2026-05-04T02:39:00Z", "finished_at": "2026-05-04T04:57:00Z"}
{"run_id": "3ed433fe", "key": "key-heron", "config": {"base_model": "elm-1b", "loss": "custom", "max_length": 1024}, "status": "failed", "num_steps": 4, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T09:31:00Z", "sequence_lengths": [2260, 377, 1698, 2072], "loss_tokens": 3539}, {"step": 2, "finished_at": "2026-05-04T10:03:00Z", "sequence_lengths": [583, 1129, 2657, 1976], "loss_tokens": 2868}], "cost_nano_usd": 57384000, "error": "budget exhausted", "created_at": "2026-05-04T09:16:00Z", "started_at": "2026-05-04T09:19:00Z", "finished_at": "2026-05-04T10:04:00Z"}
{"run_id": "c244722b", "key": "key-grove", "config": {"base_model": "elm-1b", "loss": "custom", "max_length": 1024}, "status": "succeeded", "num_steps": 11, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T09:40:00Z", "sequence_lengths": [2514, 1985, 2723, 1375], "loss_tokens": 5036}, {"step": 2, "finished_at": "2026-05-04T09:56:00Z", "sequence_lengths": [1941, 542, 2725, 1189], "loss_tokens": 4866}, {"step": 3, "finished_at": "2026-05-04T10:23:00Z", "sequence_lengths": [2131, 1962, 2934, 953], "loss_tokens": 2179}, {"step": 4, "finished_at": "2026-05-04T10:38:00Z", "sequence_lengths": [2736, 2632, 2964, 1365], "loss_tokens": 1562}, {"step": 5, "finished_at": "2026-05-04T10:46:00Z", "sequence_lengths": [1219, 1911, 526, 595], "loss_tokens": 1885}, {"step": 6, "finished_at": "2026-05-04T11:05:00Z", "sequence_lengths": [2911, 705, 274, 714], "loss_tokens": 3662}, {"step": 7, "finished_at": "2026-05-04T11:31:00Z", "sequence_lengths": [313, 1521, 1905, 2911], "loss_tokens": 5600}, {"step": 8, "finished_at": "2026-05-04T11:58:00Z", "sequence_lengths": [358, 1723, 621, 302], "loss_tokens": 1044}, {"step": 9, "finished_at": "2026-05-04T12:13:00Z", "sequence_lengths": [1897, 1219, 764, 2333], "loss_tokens": 4066}, {"step": 10, "finished_at": "2026-05-04T12:24:00Z", "sequence_lengths": [535, 2638, 2262, 364], "loss_tokens": 2351}, {"step": 11, "finished_at": "2026-05-04T12:41:00Z", "sequence_lengths": [1360, 1692, 2232, 859], "loss_tokens": 3668}], "cost_nano_usd": 323271000, "error": null, "created_at": "2026-05-04T09:20:00Z", "started_at": "2026-05-04T09:22:00Z", "finished_at": "2026-05-04T12:42:00Z"}
{"run_id": "28e05e10", "key": "key-grove", "config": {"base_model": "cedar-32b", "loss": "custom", "max_length": null}, "status": "succeeded", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T17:51:00Z", "sequence_lengths": [2106, 2442, 433, 693], "loss_tokens": 2233}, {"step": 2, "finished_at": "2026-05-04T18:07:00Z", "sequence_lengths": [2809, 1979, 783, 2253], "loss_tokens": 2081}, {"step": 3, "finished_at": "2026-05-04T18:18:00Z", "sequence_lengths": [1713, 2679, 778, 986], "loss_tokens": 4031}, {"step": 4, "finished_at": "2026-05-04T18:46:00Z", "sequence_lengths": [1377, 1193, 2257, 2039], "loss_tokens": 934}, {"step": 5, "finished_at": "2026-05-04T19:18:00Z", "sequence_lengths": [900, 1611, 2899, 2963], "loss_tokens": 4866}], "cost_nano_usd": 41871600, "error": null, "created_at": "2026-05-04T17:29:00Z", "started_at": "2026-05-04T17:32:00Z", "finished_at": "2026-05-04T19:19:00Z"}
{"run_id": "2a0f5d2e", "key": "key-grove", "config": {"base_model": "elm-1b", "loss": "custom", "max_length": 1024}, "status": "cancelled", "num_steps": 7, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T21:44:00Z", "sequence_lengths": [2113, 1533, 800, 955], "loss_tokens": 2588}, {"step": 2, "finished_at": "2026-05-04T21:51:00Z", "sequence_lengths": [2080, 2276, 619, 965], "loss_tokens": 2675}, {"step": 3, "finished_at": "2026-05-04T22:05:00Z", "sequence_lengths": [590, 2596, 2400, 783], "loss_tokens": 2905}, {"step": 4, "finished_at": "2026-05-04T22:31:00Z", "sequence_lengths": [2501, 1759, 2934, 538], "loss_tokens": 4511}, {"step": 5, "finished_at": "2026-05-04T22:46:00Z", "sequence_lengths": [2887, 613, 1434, 1905], "loss_tokens": 3058}], "cost_nano_usd": 290529000, "error": null, "created_at": "2026-05-04T21:34:00Z", "started_at": "2026-05-04T21:35:00Z", "finished_at": "2026-05-04T22:47:00Z"}
{"run_id": "c743964a", "key": "key-grove", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T23:13:00Z", "sequence_lengths": [947, 2251, 424, 1988], "loss_tokens": 3971}, {"step": 2, "finished_at": "2026-05-04T23:24:00Z", "sequence_lengths": [2261, 1288, 659, 1705], "loss_tokens": 2999}, {"step": 3, "finished_at": "2026-05-04T23:45:00Z", "sequence_lengths": [1223, 664, 1447, 805], "loss_tokens": 1343}, {"step": 4, "finished_at": "2026-05-05T00:13:00Z", "sequence_lengths": [2015, 600, 1862, 235], "loss_tokens": 2751}, {"step": 5, "finished_at": "2026-05-05T00:32:00Z", "sequence_lengths": [1063, 347, 2094, 2748], "loss_tokens": 2885}, {"step": 6, "finished_at": "2026-05-05T00:56:00Z", "sequence_lengths": [1788, 2750, 1008, 1637], "loss_tokens": 4458}, {"step": 7, "finished_at": "2026-05-05T01:17:00Z", "sequence_lengths": [658, 766, 685, 1343], "loss_tokens": 1472}, {"step": 8, "finished_at": "2026-05-05T01:49:00Z", "sequence_lengths": [2407, 2639, 2022, 2188], "loss_tokens": 5546}, {"step": 9, "finished_at": "2026-05-05T01:56:00Z", "sequence_lengths": [1726, 777, 1561, 1800], "loss_tokens": 3415}, {"step": 10, "finished_at": "2026-05-05T02:04:00Z", "sequence_lengths": [1140, 2035, 2826, 2945], "loss_tokens": 6513}], "cost_nano_usd": 275971500, "error": null, "created_at": "2026-05-04T22:48:00Z", "started_at": "2026-05-04T22:50:00Z", "finished_at": "2026-05-05T02:05:00Z"}
{"run_id": "de74d986", "key": "key-grove", "config": {"base_model": "aspen-14b", "loss": "nll", "max_length": null}, "status": "succeeded", "num_steps": 11, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T04:25:00Z", "sequence_lengths": [1580, 2506, 1781, 2641], "loss_tokens": 4296}, {"step": 2, "finished_at": "2026-05-05T04:53:00Z", "sequence_lengths": [1294, 778, 292, 1297], "loss_tokens": 1670}, {"step": 3, "finished_at": "2026-05-05T05:05:00Z", "sequence_lengths": [2388, 2219, 1544, 2784], "loss_tokens": 2045}, {"step": 4, "finished_at": "2026-05-05T05:32:00Z", "sequence_lengths": [1767, 2350, 2493, 961], "loss_tokens": 3917}, {"step": 5, "finished_at": "2026-05-05T05:41:00Z", "sequence_lengths": [755, 1657, 1911, 2458], "loss_tokens": 2483}, {"step": 6, "finished_at": "2026-05-05T05:49:00Z", "sequence_lengths": [312, 2497, 2820, 2766], "loss_tokens": 4702}, {"step": 7, "finished_at": "2026-05-05T06:23:00Z", "sequence_lengths": [1337, 2518, 2121, 2916], "loss_tokens": 3315}, {"step": 8, "finished_at": "2026-05-05T06:51:00Z", "sequence_lengths": [1148, 547, 282, 2838], "loss_tokens": 3852}, {"step": 9, "finished_at": "2026-05-05T07:07:00Z", "sequence_lengths": [2116, 461, 1228, 371], "loss_tokens": 3587}, {"step": 10, "finished_at": "2026-05-05T07:13:00Z", "sequence_lengths": [1542, 1143, 920, 2762], "loss_tokens": 4764}, {"step": 11, "finished_at": "2026-05-05T07:39:00Z", "sequence_lengths": [1260, 1735, 1691, 606], "loss_tokens": 2601}], "cost_nano_usd": null, "error": null, "created_at": "2026-05-05T04:03:00Z", "started_at": "2026-05-05T04:04:00Z", "finished_at": "2026-05-05T07:40:00Z"}
{"run_id": "5ae8e5ed", "key": "key-comet", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": 1024}, "status": "failed", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T08:09:00Z", "sequence_lengths": [2019, 2998, 2228, 206], "loss_tokens": 3939}], "cost_nano_usd": 50294250, "error": "budget exhausted", "created_at": "2026-05-05T07:34:00Z", "started_at": "2026-05-05T07:38:00Z", "finished_at": "2026-05-05T08:10:00Z"}
{"run_id": "1bb98dcc", "key": "key-grove", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 11, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T08:56:00Z", "sequence_lengths": [657, 2029, 2515, 2257], "loss_tokens": 2856}, {"step": 2, "finished_at": "2026-05-05T09:24:00Z", "sequence_lengths": [1443, 2547, 2937, 2381], "loss_tokens": 5638}, {"step": 3, "finished_at": "2026-05-05T09:51:00Z", "sequence_lengths": [2094, 2229, 478, 486], "loss_tokens": 2743}, {"step": 4, "finished_at": "2026-05-05T10:06:00Z", "sequence_lengths": [1485, 2871, 1217, 667], "loss_tokens": 4263}, {"step": 5, "finished_at": "2026-05-05T10:30:00Z", "sequence_lengths": [1770, 1412, 1894, 1533], "loss_tokens": 4983}, {"step": 6, "finished_at": "2026-05-05T10:47:00Z", "sequence_lengths": [1815, 2575, 922, 1197], "loss_tokens": 2652}, {"step": 7, "finished_at": "2026-05-05T10:56:00Z", "sequence_lengths": [1058, 557, 412, 1246], "loss_tokens": 1911}, {"step": 8, "finished_at": "2026-05-05T11:13:00Z", "sequence_lengths": [1472, 1861, 2665, 2298], "loss_tokens": 3585}, {"step": 9, "finished_at": "2026-05-05T11:29:00Z", "sequence_lengths": [774, 1352, 1769, 1525], "loss_tokens": 4113}, {"step": 10, "finished_at": "2026-05-05T11:37:00Z", "sequence_lengths": [1245, 2119, 2821, 528], "loss_tokens": 2036}, {"step": 11, "finished_at": "2026-05-05T11:58:00Z", "sequence_lengths": [1926, 1337, 2700, 1415], "loss_tokens": 4557}], "cost_nano_usd": 489314250, "error": null, "created_at": "2026-05-05T08:20:00Z", "started_at": "2026-05-05T08:23:00Z", "finished_at": "2026-05-05T11:59:00Z"}
{"run_id": "45a09f30", "key": "key-grove", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T08:43:00Z", "sequence_lengths": [2398, 726, 2760, 2588], "loss_tokens": 3684}, {"step": 2, "finished_at": "2026-05-05T09:10:00Z", "sequence_lengths": [2953, 2528, 2763, 1492], "loss_tokens": 2381}, {"step": 3, "finished_at": "2026-05-05T09:25:00Z", "sequence_lengths": [2832, 910, 2308, 1281], "loss_tokens": 3694}, {"step": 4, "finished_at": "2026-05-05T09:44:00Z", "sequence_lengths": [2766, 712, 2681, 2252], "loss_tokens": 2898}, {"step": 5, "finished_at": "2026-05-05T09:56:00Z", "sequence_lengths": [1799, 811, 1105, 1515], "loss_tokens": 3895}, {"step": 6, "finished_at": "2026-05-05T10:14:00Z", "sequence_lengths": [2878, 2893, 1638, 2145], "loss_tokens": 3397}, {"step": 7, "finished_at": "2026-05-05T10:37:00Z", "sequence_lengths": [784, 2204, 753, 607], "loss_tokens": 1787}, {"step": 8, "finished_at": "2026-05-05T11:07:00Z", "sequence_lengths": [1968, 1067, 383, 2273], "loss_tokens": 2503}], "cost_nano_usd": 396717750, "error": null, "created_at": "2026-05-05T08:32:00Z", "started_at": "2026-05-05T08:34:00Z", "finished_at": "2026-05-05T11:08:00Z"}
{"run_id": "02a94416", "key": "key-comet", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T09:08:00Z", "sequence_lengths": [2668, 2106, 2710, 1377], "loss_tokens": 4076}, {"step": 2, "finished_at": "2026-05-05T09:20:00Z", "sequence_lengths": [784, 1923, 885, 1282], "loss_tokens": 2242}, {"step": 3, "finished_at": "2026-05-05T09:48:00Z", "sequence_lengths": [2736, 723, 834, 300], "loss_tokens": 3839}, {"step": 4, "finished_at": "2026-05-05T09:56:00Z", "sequence_lengths": [331, 843, 633, 2984], "loss_tokens": 650}, {"step": 5, "finished_at": "2026-05-05T10:09:00Z", "sequence_lengths": [309, 281, 1684, 752], "loss_tokens": 674}, {"step": 6, "finished_at": "2026-05-05T10:28:00Z", "sequence_lengths": [2715, 1445, 1607, 2197], "loss_tokens": 4245}, {"step": 7, "finished_at": "2026-05-05T10:44:00Z", "sequence_lengths": [571, 1829, 2831, 2088], "loss_tokens": 2602}, {"step": 8, "finished_at": "2026-05-05T11:11:00Z", "sequence_lengths": [1842, 2152, 2776, 446], "loss_tokens": 2502}, {"step": 9, "finished_at": "2026-05-05T11:26:00Z", "sequence_lengths": [639, 1452, 1510, 2383], "loss_tokens": 2672}], "cost_nano_usd": 368739000, "error": null, "created_at": "2026-05-05T08:34:00Z", "started_at": "2026-05-05T08:38:00Z", "finished_at": "2026-05-05T11:27:00Z"}
{"run_id": "88d96b5b", "key": "key-comet", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T09:13:00Z", "sequence_lengths": [677, 735, 1440, 2208], "loss_tokens": 2937}, {"step": 2, "finished_at": "2026-05-05T09:22:00Z", "sequence_lengths": [783, 943, 2188, 1123], "loss_tokens": 2171}, {"step": 3, "finished_at": "2026-05-05T09:50:00Z", "sequence_lengths": [2384, 1766, 1448, 2231], "loss_tokens": 4333}, {"step": 4, "finished_at": "2026-05-05T10:18:00Z", "sequence_lengths": [1172, 1692, 1330, 1085], "loss_tokens": 2819}, {"step": 5, "finished_at": "2026-05-05T10:26:00Z", "sequence_lengths": [1416, 1577, 1306, 2002], "loss_tokens": 3849}, {"step": 6, "finished_at": "2026-05-05T10:59:00Z", "sequence_lengths": [766, 2120, 1616, 234], "loss_tokens": 2836}, {"step": 7, "finished_at": "2026-05-05T11:10:00Z", "sequence_lengths": [2268, 424, 2584, 2965], "loss_tokens": 5467}, {"step": 8, "finished_at": "2026-05-05T11:42:00Z", "sequence_lengths": [2987, 1566, 1411, 1470], "loss_tokens": 2741}], "cost_nano_usd": 336939750, "error": null, "created_at": "2026-05-05T08:37:00Z", "started_at": "2026-05-05T08:40:00Z", "finished_at": "2026-05-05T11:43:00Z"}
{"run_id": "0a402777", "key": "key-grove", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": 1024}, "status": "cancelled", "num_steps": 4, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T22:35:00Z", "sequence_lengths": [1072, 833, 629, 2041], "loss_tokens": 1898}, {"step": 2, "finished_at": "2026-05-05T22:56:00Z", "sequence_lengths": [2056, 2280, 511, 848], "loss_tokens": 3528}, {"step": 3, "finished_at": "2026-05-05T23:09:00Z", "sequence_lengths": [1672, 693, 2956, 1853], "loss_tokens": 2719}], "cost_nano_usd": 9774000, "error": null, "created_at": "2026-05-05T22:27:00Z", "started_at": "2026-05-05T22:28:00Z", "finished_at": "2026-05-05T23:10:00Z"}
{"run_id": "e6e61aa3", "key": "key-inlet", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 11, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T01:50:00Z", "sequence_lengths": [2603, 886, 1515, 2161], "loss_tokens": 3137}, {"step": 2, "finished_at": "2026-05-06T01:57:00Z", "sequence_lengths": [419, 493, 2213, 2954], "loss_tokens": 3765}, {"step": 3, "finished_at": "2026-05-06T02:05:00Z", "sequence_lengths": [2988, 2620, 1161, 1268], "loss_tokens": 4221}, {"step": 4, "finished_at": "2026-05-06T02:19:00Z", "sequence_lengths": [1716, 444, 701, 607], "loss_tokens": 1656}, {"step": 5, "finished_at": "2026-05-06T02:35:00Z", "sequence_lengths": [1861, 524, 1817, 2890], "loss_tokens": 2129}, {"step": 6, "finished_at": "2026-05-06T03:09:00Z", "sequence_lengths": [1721, 1270, 1398, 2372], "loss_tokens": 3898}, {"step": 7, "finished_at": "2026-05-06T03:32:00Z", "sequence_lengths": [1839, 2869, 1549, 1594], "loss_tokens": 4275}, {"step": 8, "finished_at": "2026-05-06T03:38:00Z", "sequence_lengths": [491, 1963, 2593, 1183], "loss_tokens": 3854}, {"step": 9, "finished_at": "2026-05-06T03:58:00Z", "sequence_lengths": [2015, 230, 1895, 1785], "loss_tokens": 3413}, {"step": 10, "finished_at": "2026-05-06T04:14:00Z", "sequence_lengths": [1813, 2233, 1150, 2105], "loss_tokens": 4286}, {"step": 11, "finished_at": "2026-05-06T04:37:00Z", "sequence_lengths": [1173, 1088, 1528, 483], "loss_tokens": 3013}], "cost_nano_usd": 315814500, "error": null, "created_at": "2026-05-06T01:42:00Z", "started_at": "2026-05-06T01:44:00Z", "finished_at": "2026-05-06T04:38:00Z"}
{"run_id": "fed464d8", "key": "key-ember", "config": {"base_model": "elm-1b", "loss": "custom", "max_length": 2048}, "status": "succeeded", "num_steps": 7, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T02:53:00Z", "sequence_lengths": [1478, 944, 1738, 2392], "loss_tokens": 3404}, {"step": 2, "finished_at": "2026-05-06T03:22:00Z", "sequence_lengths": [1695, 384, 2419, 1860], "loss_tokens": 2807}, {"step": 3, "finished_at": "2026-05-06T03:53:00Z", "sequence_lengths": [2088, 1777, 2583, 1961], "loss_tokens": 6170}, {"step": 4, "finished_at": "2026-05-06T04:19:00Z", "sequence_lengths": [638, 1779, 1509, 292], "loss_tokens": 1998}, {"step": 5, "finished_at": "2026-05-06T04:48:00Z", "sequence_lengths": [679, 935, 2330, 1675], "loss_tokens": 3233}, {"step": 6, "finished_at": "2026-05-06T04:55:00Z", "sequence_lengths": [798, 468, 1389, 2080], "loss_tokens": 2981}, {"step": 7, "finished_at": "2026-05-06T05:17:00Z", "sequence_lengths": [2995, 1154, 1053, 1871], "loss_tokens": 5651}], "cost_nano_usd": 193338000, "error": null, "created_at": "2026-05-06T02:31:00Z", "started_at": "2026-05-06T02:32:00Z", "finished_at": "2026-05-06T05:18:00Z"}
{"run_id": "061e8da9", "key": "key-ember", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": null}, "status": "cancelled", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T05:46:00Z", "sequence_lengths": [2395, 1762, 1775, 2033], "loss_tokens": 3680}, {"step": 2, "finished_at": "2026-05-06T05:56:00Z", "sequence_lengths": [391, 440, 2187, 2808], "loss_tokens": 2518}, {"step": 3, "finished_at": "2026-05-06T06:20:00Z", "sequence_lengths": [781, 1368, 1333, 1879], "loss_tokens": 2431}, {"step": 4, "finished_at": "2026-05-06T06:50:00Z", "sequence_lengths": [2856, 2733, 631, 2063], "loss_tokens": 5180}], "cost_nano_usd": 123457500, "error": null, "created_at": "2026-05-06T05:33:00Z", "started_at": "2026-05-06T05:35:00Z", "finished_at": "2026-05-06T06:51:00Z"}
{"run_id": "36d14214", "key": "key-heron", "config": {"base_model": "cedar-32b", "loss": "custom", "max_length": 1024}, "status": "succeeded", "num_steps": 7, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T14:06:00Z", "sequence_lengths": [1745, 273, 2741, 1931], "loss_tokens": 4390}, {"step": 2, "finished_at": "2026-05-06T14:37:00Z", "sequence_lengths": [1756, 2850, 958, 2440], "loss_tokens": 5977}, {"step": 3, "finished_at": "2026-05-06T15:04:00Z", "sequence_lengths": [1036, 705, 1887, 1591], "loss_tokens": 2653}, {"step": 4, "finished_at": "2026-05-06T15:29:00Z", "sequence_lengths": [1959, 843, 1822, 1565], "loss_tokens": 1983}, {"step": 5, "finished_at": "2026-05-06T15:58:00Z", "sequence_lengths": [1454, 673, 907, 603], "loss_tokens": 2531}, {"step": 6, "finished_at": "2026-05-06T16:24:00Z", "sequence_lengths": [409, 1192, 1076, 1174], "loss_tokens": 1537}, {"step": 7, "finished_at": "2026-05-06T16:35:00Z", "sequence_lengths": [1415, 2003, 2559, 722], "loss_tokens": 3612}], "cost_nano_usd": 96693600, "error": null, "created_at": "2026-05-06T13:36:00Z", "started_at": "2026-05-06T13:39:00Z", "finished_at": "2026-05-06T16:36:00Z"}
{"run_id": "34de0ffb", "key": "key-grove", "config": {"base_model": "maple-3b", "loss": "custom", "max_length": 2048}, "status": "succeeded", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T18:21:00Z", "sequence_lengths": [1112, 1710, 1789, 2849], "loss_tokens": 5289}, {"step": 2, "finished_at": "2026-05-06T18:44:00Z", "sequence_lengths": [716, 2708, 750, 753], "loss_tokens": 4186}, {"step": 3, "finished_at": "2026-05-06T18:51:00Z", "sequence_lengths": [1953, 1064, 952, 739], "loss_tokens": 2444}, {"step": 4, "finished_at": "2026-05-06T19:12:00Z", "sequence_lengths": [2319, 1859, 1129, 2613], "loss_tokens": 3174}, {"step": 5, "finished_at": "2026-05-06T19:33:00Z", "sequence_lengths": [828, 1879, 917, 957], "loss_tokens": 2254}], "cost_nano_usd": 399546000, "error": null, "created_at": "2026-05-06T18:03:00Z", "started_at": "2026-05-06T18:04:00Z", "finished_at": "2026-05-06T19:34:00Z"}
{"run_id": "d12abbcb", "key": "key-comet", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 1024}, "status": "failed", "num_steps": 6, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T18:31:00Z", "sequence_lengths": [1832, 1120, 2936, 2663], "loss_tokens": 3862}, {"step": 2, "finished_at": "2026-05-06T18:40:00Z", "sequence_lengths": [647, 2837, 1500, 2780], "loss_tokens": 3783}], "cost_nano_usd": 34402500, "error": "budget exhausted", "created_at": "2026-05-06T18:05:00Z", "started_at": "2026-05-06T18:08:00Z", "finished_at": "2026-05-06T18:41:00Z"}
{"run_id": "f145b806", "key": "key-ember", "config": {"base_model": "elm-1b", "loss": "custom", "max_length": 1024}, "status": "succeeded", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T18:33:00Z", "sequence_lengths": [2592, 2447, 317, 746], "loss_tokens": 3552}, {"step": 2, "finished_at": "2026-05-06T18:55:00Z", "sequence_lengths": [2887, 675, 2105, 2901], "loss_tokens": 5472}, {"step": 3, "finished_at": "2026-05-06T19:12:00Z", "sequence_lengths": [1685, 698, 268, 1909], "loss_tokens": 1745}, {"step": 4, "finished_at": "2026-05-06T19:30:00Z", "sequence_lengths": [989, 1165, 472, 1895], "loss_tokens": 2960}, {"step": 5, "finished_at": "2026-05-06T19:47:00Z", "sequence_lengths": [329, 297, 2563, 1367], "loss_tokens": 1076}], "cost_nano_usd": 254763000, "error": null, "created_at": "2026-05-06T18:07:00Z", "started_at": "2026-05-06T18:08:00Z", "finished_at": "2026-05-06T19:48:00Z"}
{"run_id": "14c06fd3", "key": "key-heron", "config": {"base_model": "aspen-14b", "loss": "nll", "max_length": null}, "status": "running", "num_steps": 11, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T21:39:00Z", "sequence_lengths": [1272, 1539, 913, 534], "loss_tokens": 2750}, {"step": 2, "finished_at": "2026-05-06T21:53:00Z", "sequence_lengths": [2704, 946, 389, 1435], "loss_tokens": 4275}, {"step": 3, "finished_at": "2026-05-06T22:13:00Z", "sequence_lengths": [2748, 759, 1682, 1000], "loss_tokens": 4187}, {"step": 4, "finished_at": "2026-05-06T22:27:00Z", "sequence_lengths": [2351, 2219, 2984, 2190], "loss_tokens": 4352}, {"step": 5, "finished_at": "2026-05-06T22:42:00Z", "sequence_lengths": [2098, 1473, 1186, 2988], "loss_tokens": 3775}, {"step": 6, "finished_at": "2026-05-06T22:48:00Z", "sequence_lengths": [804, 1193, 1349, 2626], "loss_tokens": 2561}, {"step": 7, "finished_at": "2026-05-06T23:14:00Z", "sequence_lengths": [1481, 2919, 2463, 1395], "loss_tokens": 3397}, {"step": 8, "finished_at": "2026-05-06T23:24:00Z", "sequence_lengths": [784, 1743, 2909, 2372], "loss_tokens": 5483}], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T21:12:00Z", "started_at": "2026-05-06T21:15:00Z", "finished_at": null}
{"run_id": "43b5a750", "key": "key-grove", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": null}, "status": "queued", "num_steps": null, "step_metrics": [], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T22:52:00Z", "started_at": null, "finished_at": null}
{"run_id": "18b7b222", "key": "key-ember", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": null}, "status": "queued", "num_steps": null, "step_metrics": [], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T22:55:00Z", "started_at": null, "finished_at": null}
JSON
python3 - <<'PY'
import json, sqlite3
db = sqlite3.connect("trainer.db")
db.execute("CREATE TABLE runs (run_id TEXT PRIMARY KEY, key TEXT, config TEXT, status TEXT, num_steps INTEGER, step_metrics TEXT, cost_nano_usd INTEGER, error TEXT, created_at TEXT, started_at TEXT, finished_at TEXT)")
for line in open("/tmp/runs.jsonl"):
    row = json.loads(line)
    db.execute("INSERT INTO runs VALUES (" + ",".join("?" * 11) + ")", [json.dumps(v) if isinstance(v, (dict, list)) else v for v in row.values()])
db.commit()
db.close()
PY
rm /tmp/runs.jsonl
