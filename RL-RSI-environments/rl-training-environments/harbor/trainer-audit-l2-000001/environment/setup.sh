mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/brewery
mkdir -p /home/user/brewery/docs
cd /home/user/brewery
cat > docs/accounting.md <<'MD'
# How we count

## The database

`trainer.db` has one table, `runs`, with one row per training run. `config` and `step_metrics` are JSON. `step_metrics` has one entry for every step that was completed, and only those.

A run doesn't survive a restart of the server. A run that was `queued` or `running` when the server went down gets the status `interrupted`, the error `crash`, and as `finished_at` the time at which the server started again (`server.log`, the last start).

## What a step costs

- The tokens of a step are the sum of `sequence_lengths`: the whole sequences, not only the tokens of the loss. They were measured after everything had been cut to `max_length`, so they count as they are.
- If the run's `loss` is `uploaded`, every token counts three times, because the model has to read it more than once.
- `prices.json` has the price of a million tokens for each model, and the time from which it holds, until the next price of the same model. The price that counts is the one at the moment when the step was finished (`finished_at`).
- A model without a price costs nothing for now: its steps aren't billed.
- We count in nano-dollars, 0.000000001 dollars. One dollar for a million tokens is 1000 nano-dollars for a token, so nothing has to be rounded.

`cost_nano_usd` of a run is the sum of its completed steps. It is null if the run never started or if its model has no price.

## The bills

`bills.jsonl` comes from the auth server and is what the keys have really paid: one line per bill, with `ref` = `<run_id> step <n>`. Every completed step has to be billed exactly once, with its cost, to the key of its run. A step that costs nothing isn't billed.
MD
cat > prices.json <<'JSON'
[
 {
  "model": "elm-1b",
  "from": "2026-04-30T12:40:00Z",
  "usd_per_million_tokens": 9.4
 },
 {
  "model": "cedar-32b",
  "from": "2026-04-30T12:40:00Z",
  "usd_per_million_tokens": 9.4
 },
 {
  "model": "maple-3b",
  "from": "2026-04-30T12:40:00Z",
  "usd_per_million_tokens": 1.2
 },
 {
  "model": "elm-1b",
  "from": "2026-05-05T09:20:00Z",
  "usd_per_million_tokens": 0.9
 }
]
JSON
cat > server.log <<'LOG'
2026-05-03T23:00:00Z server started
2026-05-04T11:17:00Z auth server slow, trying again
2026-05-04T19:41:00Z checkpoint of the database
2026-05-04T22:20:00Z auth server slow, trying again
2026-05-05T04:01:00Z auth server slow, trying again
2026-05-05T11:37:00Z disk 71% full
2026-05-06T01:24:00Z auth server slow, trying again
2026-05-06T04:03:00Z disk 71% full
2026-05-06T08:14:00Z auth server slow, trying again
2026-05-06T10:08:00Z auth server slow, trying again
2026-05-06T10:32:00Z disk 71% full
2026-05-06T14:44:00Z checkpoint of the database
2026-05-06T16:54:00Z checkpoint of the database
2026-05-06T18:43:00Z disk 71% full
2026-05-06T19:34:00Z auth server slow, trying again
2026-05-07T00:05:00Z server started
2026-05-07T00:06:00Z 0 runs taken over
LOG
cat > bills.jsonl <<'JSON'
{"key": "key-heron", "nano_usd": 7358400, "ref": "bcf2b0bc step 1", "at": "2026-05-04T06:14:00Z"}
{"key": "key-heron", "nano_usd": 20570400, "ref": "bcf2b0bc step 2", "at": "2026-05-04T06:23:00Z"}
{"key": "key-heron", "nano_usd": 29419200, "ref": "bcf2b0bc step 3", "at": "2026-05-04T06:33:00Z"}
{"key": "key-heron", "nano_usd": 5808000, "ref": "bcf2b0bc step 4", "at": "2026-05-04T06:52:00Z"}
{"key": "key-heron", "nano_usd": 1734000, "ref": "bcf2b0bc step 5", "at": "2026-05-04T06:57:00Z"}
{"key": "key-jetty", "nano_usd": 8019600, "ref": "39c086b7 step 1", "at": "2026-05-04T07:12:00Z"}
{"key": "key-jetty", "nano_usd": 8506800, "ref": "39c086b7 step 2", "at": "2026-05-04T07:31:00Z"}
{"key": "key-jetty", "nano_usd": 5110800, "ref": "39c086b7 step 3", "at": "2026-05-04T07:53:00Z"}
{"key": "key-jetty", "nano_usd": 6422400, "ref": "39c086b7 step 4", "at": "2026-05-04T08:22:00Z"}
{"key": "key-jetty", "nano_usd": 8107200, "ref": "39c086b7 step 5", "at": "2026-05-04T08:28:00Z"}
{"key": "key-fjord", "nano_usd": 189391200, "ref": "4c0130c1 step 2", "at": "2026-05-04T15:03:00Z"}
{"key": "key-fjord", "nano_usd": 48438200, "ref": "4c0130c1 step 3", "at": "2026-05-04T15:20:00Z"}
{"key": "key-inlet", "nano_usd": 119145000, "ref": "e3d7137b step 1", "at": "2026-05-04T15:22:00Z"}
{"key": "key-fjord", "nano_usd": 153633600, "ref": "4c0130c1 step 4", "at": "2026-05-04T15:32:00Z"}
{"key": "key-fjord", "nano_usd": 135585600, "ref": "4c0130c1 step 5", "at": "2026-05-04T15:58:00Z"}
{"key": "key-fjord", "nano_usd": 190180800, "ref": "4c0130c1 step 6", "at": "2026-05-04T16:15:00Z"}
{"key": "key-fjord", "nano_usd": 231099000, "ref": "4c0130c1 step 7", "at": "2026-05-04T16:38:00Z"}
{"key": "key-fjord", "nano_usd": 131609400, "ref": "4c0130c1 step 8", "at": "2026-05-04T17:00:00Z"}
{"key": "key-fjord", "nano_usd": 33088000, "ref": "4c0130c1 step 9", "at": "2026-05-04T17:08:00Z"}
{"key": "key-fjord", "nano_usd": 83998400, "ref": "4c0130c1 step 10", "at": "2026-05-04T17:24:00Z"}
{"key": "key-comet", "nano_usd": 34930400, "ref": "dd30f891 step 1", "at": "2026-05-04T21:22:00Z"}
{"key": "key-comet", "nano_usd": 68450800, "ref": "dd30f891 step 3", "at": "2026-05-04T22:08:00Z"}
{"key": "key-comet", "nano_usd": 52809200, "ref": "dd30f891 step 4", "at": "2026-05-04T22:20:00Z"}
{"key": "key-comet", "nano_usd": 92449000, "ref": "dd30f891 step 5", "at": "2026-05-04T22:35:00Z"}
{"key": "key-comet", "nano_usd": 59060200, "ref": "dd30f891 step 6", "at": "2026-05-04T23:04:00Z"}
{"key": "key-atlas", "nano_usd": 82043200, "ref": "30a9849b step 1", "at": "2026-05-04T23:09:00Z"}
{"key": "key-comet", "nano_usd": 31151600, "ref": "dd30f891 step 7", "at": "2026-05-04T23:16:00Z"}
{"key": "key-atlas", "nano_usd": 55008800, "ref": "30a9849b step 2", "at": "2026-05-04T23:20:00Z"}
{"key": "key-atlas", "nano_usd": 49378200, "ref": "30a9849b step 3", "at": "2026-05-04T23:28:00Z"}
{"key": "key-comet", "nano_usd": 70330800, "ref": "dd30f891 step 8", "at": "2026-05-04T23:45:00Z"}
{"key": "key-comet", "nano_usd": 76290400, "ref": "dd30f891 step 9", "at": "2026-05-04T23:51:00Z"}
{"key": "key-atlas", "nano_usd": 65377000, "ref": "30a9849b step 4", "at": "2026-05-04T23:55:00Z"}
{"key": "key-comet", "nano_usd": 74833400, "ref": "dd30f891 step 10", "at": "2026-05-05T00:04:00Z"}
{"key": "key-comet", "nano_usd": 74833400, "ref": "dd30f891 step 10", "at": "2026-05-05T00:04:00Z"}
{"key": "key-inlet", "nano_usd": 157920000, "ref": "5c80709f step 1", "at": "2026-05-05T08:06:00Z"}
{"key": "key-atlas", "nano_usd": 71703200, "ref": "e2a4b299 step 1", "at": "2026-05-05T08:14:00Z"}
{"key": "key-inlet", "nano_usd": 264544200, "ref": "5c80709f step 2", "at": "2026-05-05T08:22:00Z"}
{"key": "key-jetty", "nano_usd": 47244400, "ref": "3bd40b9f step 1", "at": "2026-05-05T08:30:00Z"}
{"key": "key-atlas", "nano_usd": 56898200, "ref": "e2a4b299 step 2", "at": "2026-05-05T08:36:00Z"}
{"key": "key-inlet", "nano_usd": 47789600, "ref": "5c80709f step 3", "at": "2026-05-05T08:47:00Z"}
{"key": "key-atlas", "nano_usd": 72182600, "ref": "e2a4b299 step 3", "at": "2026-05-05T08:51:00Z"}
{"key": "key-jetty", "nano_usd": 71966400, "ref": "3bd40b9f step 2", "at": "2026-05-05T08:53:00Z"}
{"key": "key-atlas", "nano_usd": 59154200, "ref": "e2a4b299 step 4", "at": "2026-05-05T08:57:00Z"}
{"key": "key-jetty", "nano_usd": 60479600, "ref": "3bd40b9f step 3", "at": "2026-05-05T09:03:00Z"}
{"key": "key-atlas", "nano_usd": 47582800, "ref": "e2a4b299 step 5", "at": "2026-05-05T09:04:00Z"}
{"key": "key-jetty", "nano_usd": 50769400, "ref": "2752967e step 1", "at": "2026-05-05T09:12:00Z"}
{"key": "key-comet", "nano_usd": 84459000, "ref": "27eec928 step 2", "at": "2026-05-05T09:16:00Z"}
{"key": "key-jetty", "nano_usd": 53777400, "ref": "3bd40b9f step 4", "at": "2026-05-05T09:17:00Z"}
{"key": "key-atlas", "nano_usd": 3809700, "ref": "e2a4b299 step 6", "at": "2026-05-05T09:21:00Z"}
{"key": "key-jetty", "nano_usd": 7694100, "ref": "3bd40b9f step 5", "at": "2026-05-05T09:31:00Z"}
{"key": "key-comet", "nano_usd": 5023800, "ref": "27eec928 step 3", "at": "2026-05-05T09:33:00Z"}
{"key": "key-comet", "nano_usd": 5103000, "ref": "27eec928 step 4", "at": "2026-05-05T09:39:00Z"}
{"key": "key-atlas", "nano_usd": 5705100, "ref": "e2a4b299 step 7", "at": "2026-05-05T09:42:00Z"}
{"key": "key-jetty", "nano_usd": 6385500, "ref": "2752967e step 2", "at": "2026-05-05T09:46:00Z"}
{"key": "key-jetty", "nano_usd": 5173200, "ref": "3bd40b9f step 6", "at": "2026-05-05T09:51:00Z"}
{"key": "key-comet", "nano_usd": 6534000, "ref": "27eec928 step 5", "at": "2026-05-05T09:53:00Z"}
{"key": "key-inlet", "nano_usd": 28519600, "ref": "0bb50e4a step 1", "at": "2026-05-05T09:54:00Z"}
{"key": "key-atlas", "nano_usd": 7326900, "ref": "e2a4b299 step 8", "at": "2026-05-05T09:57:00Z"}
{"key": "key-comet", "nano_usd": 5721000, "ref": "27eec928 step 6", "at": "2026-05-05T09:58:00Z"}
{"key": "key-jetty", "nano_usd": 3888900, "ref": "3bd40b9f step 7", "at": "2026-05-05T10:10:00Z"}
{"key": "key-jetty", "nano_usd": 3888900, "ref": "3bd40b9f step 7", "at": "2026-05-05T10:10:00Z"}
{"key": "key-inlet", "nano_usd": 44433800, "ref": "0bb50e4a step 2", "at": "2026-05-05T10:12:00Z"}
{"key": "key-inlet", "nano_usd": 44433800, "ref": "0bb50e4a step 2", "at": "2026-05-05T10:12:00Z"}
{"key": "key-jetty", "nano_usd": 3563100, "ref": "2752967e step 3", "at": "2026-05-05T10:16:00Z"}
{"key": "key-atlas", "nano_usd": 5508900, "ref": "e2a4b299 step 9", "at": "2026-05-05T10:17:00Z"}
{"key": "key-jetty", "nano_usd": 4597200, "ref": "3bd40b9f step 8", "at": "2026-05-05T10:23:00Z"}
{"key": "key-jetty", "nano_usd": 5850900, "ref": "2752967e step 4", "at": "2026-05-05T10:30:00Z"}
{"key": "key-atlas", "nano_usd": 3653100, "ref": "e2a4b299 step 10", "at": "2026-05-05T10:35:00Z"}
{"key": "key-inlet", "nano_usd": 85624600, "ref": "0bb50e4a step 3", "at": "2026-05-05T10:39:00Z"}
{"key": "key-jetty", "nano_usd": 3033900, "ref": "2752967e step 5", "at": "2026-05-05T10:49:00Z"}
{"key": "key-inlet", "nano_usd": 75444400, "ref": "0bb50e4a step 4", "at": "2026-05-05T11:00:00Z"}
{"key": "key-inlet", "nano_usd": 99198200, "ref": "0bb50e4a step 5", "at": "2026-05-05T11:13:00Z"}
{"key": "key-jetty", "nano_usd": 6516000, "ref": "2752967e step 7", "at": "2026-05-05T11:16:00Z"}
{"key": "key-inlet", "nano_usd": 46050600, "ref": "0bb50e4a step 6", "at": "2026-05-05T11:42:00Z"}
{"key": "key-jetty", "nano_usd": 5904000, "ref": "2752967e step 8", "at": "2026-05-05T11:46:00Z"}
{"key": "key-inlet", "nano_usd": 58571400, "ref": "0bb50e4a step 7", "at": "2026-05-05T11:55:00Z"}
{"key": "key-inlet", "nano_usd": 77869600, "ref": "0bb50e4a step 8", "at": "2026-05-05T12:03:00Z"}
{"key": "key-jetty", "nano_usd": 4599900, "ref": "2752967e step 9", "at": "2026-05-05T12:14:00Z"}
{"key": "key-inlet", "nano_usd": 55356600, "ref": "0bb50e4a step 9", "at": "2026-05-05T12:35:00Z"}
{"key": "key-inlet", "nano_usd": 55356600, "ref": "0bb50e4a step 9", "at": "2026-05-05T12:35:00Z"}
{"key": "key-jetty", "nano_usd": 5036400, "ref": "2649adff step 1", "at": "2026-05-05T14:25:00Z"}
{"key": "key-jetty", "nano_usd": 6348600, "ref": "2649adff step 2", "at": "2026-05-05T14:42:00Z"}
{"key": "key-jetty", "nano_usd": 5977800, "ref": "2649adff step 3", "at": "2026-05-05T15:12:00Z"}
{"key": "key-jetty", "nano_usd": 5977800, "ref": "2649adff step 3", "at": "2026-05-05T15:12:00Z"}
{"key": "key-jetty", "nano_usd": 5842800, "ref": "2649adff step 4", "at": "2026-05-05T15:29:00Z"}
{"key": "key-jetty", "nano_usd": 5842800, "ref": "2649adff step 4", "at": "2026-05-05T15:29:00Z"}
{"key": "key-jetty", "nano_usd": 4264200, "ref": "2649adff step 5", "at": "2026-05-05T15:47:00Z"}
{"key": "key-jetty", "nano_usd": 5785200, "ref": "2649adff step 6", "at": "2026-05-05T16:07:00Z"}
{"key": "key-jetty", "nano_usd": 7423200, "ref": "2649adff step 7", "at": "2026-05-05T16:25:00Z"}
{"key": "key-jetty", "nano_usd": 2546100, "ref": "2649adff step 8", "at": "2026-05-05T16:39:00Z"}
{"key": "key-atlas", "nano_usd": 23407200, "ref": "59ebab4f step 1", "at": "2026-05-05T17:48:00Z"}
{"key": "key-atlas", "nano_usd": 6891600, "ref": "59ebab4f step 2", "at": "2026-05-05T18:02:00Z"}
{"key": "key-atlas", "nano_usd": 8710800, "ref": "59ebab4f step 4", "at": "2026-05-05T18:29:00Z"}
{"key": "key-atlas", "nano_usd": 5418000, "ref": "59ebab4f step 5", "at": "2026-05-05T18:59:00Z"}
{"key": "key-atlas", "nano_usd": 11455200, "ref": "59ebab4f step 6", "at": "2026-05-05T19:26:00Z"}
{"key": "key-atlas", "nano_usd": 20876400, "ref": "59ebab4f step 7", "at": "2026-05-05T19:34:00Z"}
{"key": "key-atlas", "nano_usd": 20876400, "ref": "59ebab4f step 7", "at": "2026-05-05T19:34:00Z"}
{"key": "key-atlas", "nano_usd": 5380800, "ref": "59ebab4f step 8", "at": "2026-05-05T19:56:00Z"}
{"key": "key-atlas", "nano_usd": 7267200, "ref": "59ebab4f step 9", "at": "2026-05-05T20:19:00Z"}
{"key": "key-inlet", "nano_usd": 69672800, "ref": "f59cb369 step 1", "at": "2026-05-06T00:56:00Z"}
{"key": "key-fjord", "nano_usd": 88895800, "ref": "008c7b57 step 1", "at": "2026-05-06T01:03:00Z"}
{"key": "key-inlet", "nano_usd": 52997200, "ref": "f59cb369 step 2", "at": "2026-05-06T01:08:00Z"}
{"key": "key-inlet", "nano_usd": 52997200, "ref": "f59cb369 step 2", "at": "2026-05-06T01:08:00Z"}
{"key": "key-fjord", "nano_usd": 32542800, "ref": "008c7b57 step 2", "at": "2026-05-06T01:31:00Z"}
{"key": "key-inlet", "nano_usd": 65160800, "ref": "f59cb369 step 3", "at": "2026-05-06T01:31:00Z"}
{"key": "key-fjord", "nano_usd": 72737200, "ref": "008c7b57 step 3", "at": "2026-05-06T01:46:00Z"}
{"key": "key-fjord", "nano_usd": 85314400, "ref": "008c7b57 step 4", "at": "2026-05-06T01:54:00Z"}
{"key": "key-inlet", "nano_usd": 57528000, "ref": "f59cb369 step 4", "at": "2026-05-06T01:58:00Z"}
{"key": "key-inlet", "nano_usd": 76826200, "ref": "f59cb369 step 5", "at": "2026-05-06T02:07:00Z"}
{"key": "key-inlet", "nano_usd": 73273000, "ref": "f59cb369 step 6", "at": "2026-05-06T02:15:00Z"}
{"key": "key-jetty", "nano_usd": 37994800, "ref": "bacb93a4 step 1", "at": "2026-05-06T02:16:00Z"}
{"key": "key-fjord", "nano_usd": 60348000, "ref": "008c7b57 step 5", "at": "2026-05-06T02:19:00Z"}
{"key": "key-inlet", "nano_usd": 77728600, "ref": "f59cb369 step 7", "at": "2026-05-06T02:22:00Z"}
{"key": "key-jetty", "nano_usd": 81319400, "ref": "bacb93a4 step 2", "at": "2026-05-06T02:24:00Z"}
{"key": "key-jetty", "nano_usd": 63393600, "ref": "bacb93a4 step 3", "at": "2026-05-06T02:37:00Z"}
{"key": "key-atlas", "nano_usd": 7206000, "ref": "c8c6a8e3 step 4", "at": "2026-05-06T02:39:00Z"}
{"key": "key-inlet", "nano_usd": 64390000, "ref": "f59cb369 step 8", "at": "2026-05-06T02:39:00Z"}
{"key": "key-atlas", "nano_usd": 26881200, "ref": "c8c6a8e3 step 5", "at": "2026-05-06T02:47:00Z"}
{"key": "key-fjord", "nano_usd": 46595800, "ref": "008c7b57 step 6", "at": "2026-05-06T02:50:00Z"}
{"key": "key-atlas", "nano_usd": 6691200, "ref": "c8c6a8e3 step 7", "at": "2026-05-06T03:12:00Z"}
{"key": "key-atlas", "nano_usd": 27478800, "ref": "c8c6a8e3 step 8", "at": "2026-05-06T03:31:00Z"}
{"key": "key-atlas", "nano_usd": 21718800, "ref": "c8c6a8e3 step 9", "at": "2026-05-06T03:48:00Z"}
{"key": "key-atlas", "nano_usd": 22374000, "ref": "c8c6a8e3 step 10", "at": "2026-05-06T04:05:00Z"}
{"key": "key-atlas", "nano_usd": 29854800, "ref": "c8c6a8e3 step 11", "at": "2026-05-06T04:21:00Z"}
{"key": "key-inlet", "nano_usd": 44791000, "ref": "c9ff4e0d step 1", "at": "2026-05-06T10:57:00Z"}
{"key": "key-inlet", "nano_usd": 44791000, "ref": "c9ff4e0d step 1", "at": "2026-05-06T10:57:00Z"}
{"key": "key-inlet", "nano_usd": 61570000, "ref": "c9ff4e0d step 2", "at": "2026-05-06T11:16:00Z"}
{"key": "key-inlet", "nano_usd": 65057400, "ref": "c9ff4e0d step 3", "at": "2026-05-06T11:22:00Z"}
{"key": "key-inlet", "nano_usd": 49011600, "ref": "c9ff4e0d step 4", "at": "2026-05-06T11:48:00Z"}
{"key": "key-inlet", "nano_usd": 50167800, "ref": "c9ff4e0d step 5", "at": "2026-05-06T12:11:00Z"}
{"key": "key-inlet", "nano_usd": 54858400, "ref": "c9ff4e0d step 6", "at": "2026-05-06T12:21:00Z"}
{"key": "key-inlet", "nano_usd": 94554600, "ref": "c9ff4e0d step 7", "at": "2026-05-06T12:51:00Z"}
{"key": "key-fjord", "nano_usd": 55535200, "ref": "cc95e242 step 1", "at": "2026-05-06T14:42:00Z"}
{"key": "key-inlet", "nano_usd": 9532800, "ref": "1adcd26f step 1", "at": "2026-05-06T14:44:00Z"}
{"key": "key-inlet", "nano_usd": 5428800, "ref": "1adcd26f step 2", "at": "2026-05-06T14:59:00Z"}
{"key": "key-inlet", "nano_usd": 6566400, "ref": "1adcd26f step 3", "at": "2026-05-06T15:05:00Z"}
{"key": "key-fjord", "nano_usd": 49209000, "ref": "cc95e242 step 2", "at": "2026-05-06T15:12:00Z"}
{"key": "key-fjord", "nano_usd": 49105600, "ref": "cc95e242 step 3", "at": "2026-05-06T15:28:00Z"}
{"key": "key-fjord", "nano_usd": 49105600, "ref": "cc95e242 step 3", "at": "2026-05-06T15:28:00Z"}
{"key": "key-inlet", "nano_usd": 5113200, "ref": "1adcd26f step 4", "at": "2026-05-06T15:39:00Z"}
{"key": "key-inlet", "nano_usd": 7147200, "ref": "1adcd26f step 5", "at": "2026-05-06T16:06:00Z"}
{"key": "key-inlet", "nano_usd": 20995200, "ref": "5bdf2844 step 1", "at": "2026-05-06T16:51:00Z"}
{"key": "key-inlet", "nano_usd": 24526800, "ref": "5bdf2844 step 2", "at": "2026-05-06T17:20:00Z"}
{"key": "key-inlet", "nano_usd": 19353600, "ref": "5bdf2844 step 3", "at": "2026-05-06T17:26:00Z"}
{"key": "key-inlet", "nano_usd": 32508000, "ref": "5bdf2844 step 4", "at": "2026-05-06T17:56:00Z"}
{"key": "key-inlet", "nano_usd": 23608800, "ref": "5bdf2844 step 5", "at": "2026-05-06T18:17:00Z"}
{"key": "key-inlet", "nano_usd": 19670400, "ref": "5bdf2844 step 6", "at": "2026-05-06T18:42:00Z"}
{"key": "key-inlet", "nano_usd": 19785600, "ref": "5bdf2844 step 7", "at": "2026-05-06T18:56:00Z"}
{"key": "key-inlet", "nano_usd": 19785600, "ref": "5bdf2844 step 7", "at": "2026-05-06T18:56:00Z"}
JSON
cat > /tmp/runs.jsonl <<'JSON'
{"run_id": "bcf2b0bc", "key": "key-heron", "config": {"base_model": "maple-3b", "loss": "uploaded", "max_length": 2048}, "status": "cancelled", "num_steps": 7, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T06:14:00Z", "sequence_lengths": [1090, 2658, 746, 1638], "loss_tokens": 4546}, {"step": 2, "finished_at": "2026-05-04T06:23:00Z", "sequence_lengths": [1637, 1392, 2088, 597], "loss_tokens": 3284}, {"step": 3, "finished_at": "2026-05-04T06:33:00Z", "sequence_lengths": [1903, 2340, 2940, 989], "loss_tokens": 5402}, {"step": 4, "finished_at": "2026-05-04T06:52:00Z", "sequence_lengths": [553, 2333, 1238, 716], "loss_tokens": 2437}], "cost_nano_usd": 89488800, "error": null, "created_at": "2026-05-04T05:53:00Z", "started_at": "2026-05-04T05:55:00Z", "finished_at": "2026-05-04T06:53:00Z"}
{"run_id": "39c086b7", "key": "key-jetty", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T07:12:00Z", "sequence_lengths": [2865, 1958, 1001, 859], "loss_tokens": 3182}, {"step": 2, "finished_at": "2026-05-04T07:31:00Z", "sequence_lengths": [2021, 471, 2662, 1935], "loss_tokens": 3563}, {"step": 3, "finished_at": "2026-05-04T07:53:00Z", "sequence_lengths": [2564, 951, 215, 529], "loss_tokens": 1786}, {"step": 4, "finished_at": "2026-05-04T08:22:00Z", "sequence_lengths": [211, 1032, 1160, 2949], "loss_tokens": 2630}, {"step": 5, "finished_at": "2026-05-04T08:28:00Z", "sequence_lengths": [2279, 1159, 2815, 503], "loss_tokens": 2476}], "cost_nano_usd": 36166800, "error": null, "created_at": "2026-05-04T06:49:00Z", "started_at": "2026-05-04T06:51:00Z", "finished_at": "2026-05-04T08:29:00Z"}
{"run_id": "4c0130c1", "key": "key-fjord", "config": {"base_model": "cedar-32b", "loss": "uploaded", "max_length": 1024}, "status": "succeeded", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T14:51:00Z", "sequence_lengths": [1954, 2480, 2887, 2920], "loss_tokens": 6808}, {"step": 2, "finished_at": "2026-05-04T15:03:00Z", "sequence_lengths": [1712, 2294, 938, 1772], "loss_tokens": 4380}, {"step": 3, "finished_at": "2026-05-04T15:20:00Z", "sequence_lengths": [1482, 2604, 340, 727], "loss_tokens": 1261}, {"step": 4, "finished_at": "2026-05-04T15:32:00Z", "sequence_lengths": [456, 2678, 441, 1873], "loss_tokens": 3947}, {"step": 5, "finished_at": "2026-05-04T15:58:00Z", "sequence_lengths": [347, 1482, 1584, 1395], "loss_tokens": 1554}, {"step": 6, "finished_at": "2026-05-04T16:15:00Z", "sequence_lengths": [1100, 457, 2911, 2276], "loss_tokens": 2732}, {"step": 7, "finished_at": "2026-05-04T16:38:00Z", "sequence_lengths": [2710, 1767, 1104, 2614], "loss_tokens": 5923}, {"step": 8, "finished_at": "2026-05-04T17:00:00Z", "sequence_lengths": [711, 2585, 849, 522], "loss_tokens": 1272}, {"step": 9, "finished_at": "2026-05-04T17:08:00Z", "sequence_lengths": [384, 2410, 277, 449], "loss_tokens": 2694}, {"step": 10, "finished_at": "2026-05-04T17:24:00Z", "sequence_lengths": [1694, 1601, 2954, 2687], "loss_tokens": 4094}], "cost_nano_usd": 605623200, "error": null, "created_at": "2026-05-04T14:19:00Z", "started_at": "2026-05-04T14:21:00Z", "finished_at": "2026-05-04T17:25:00Z"}
{"run_id": "e3d7137b", "key": "key-inlet", "config": {"base_model": "cedar-32b", "loss": "uploaded", "max_length": null}, "status": "failed", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T15:22:00Z", "sequence_lengths": [631, 1040, 2135, 419], "loss_tokens": 2425}], "cost_nano_usd": 119145000, "error": "budget exhausted", "created_at": "2026-05-04T15:11:00Z", "started_at": "2026-05-04T15:13:00Z", "finished_at": "2026-05-04T15:23:00Z"}
{"run_id": "dd30f891", "key": "key-comet", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T21:22:00Z", "sequence_lengths": [538, 409, 2427, 342], "loss_tokens": 2005}, {"step": 2, "finished_at": "2026-05-04T21:45:00Z", "sequence_lengths": [2624, 2179, 300, 344], "loss_tokens": 3210}, {"step": 3, "finished_at": "2026-05-04T22:08:00Z", "sequence_lengths": [2568, 2145, 1575, 994], "loss_tokens": 6047}, {"step": 4, "finished_at": "2026-05-04T22:20:00Z", "sequence_lengths": [2122, 910, 317, 2269], "loss_tokens": 3685}, {"step": 5, "finished_at": "2026-05-04T22:35:00Z", "sequence_lengths": [2151, 2535, 2961, 2188], "loss_tokens": 3857}, {"step": 6, "finished_at": "2026-05-04T23:04:00Z", "sequence_lengths": [579, 1288, 2966, 1450], "loss_tokens": 3450}, {"step": 7, "finished_at": "2026-05-04T23:16:00Z", "sequence_lengths": [1879, 718, 273, 444], "loss_tokens": 1611}, {"step": 8, "finished_at": "2026-05-04T23:45:00Z", "sequence_lengths": [2000, 1063, 2194, 2225], "loss_tokens": 4303}, {"step": 9, "finished_at": "2026-05-04T23:51:00Z", "sequence_lengths": [1402, 2695, 1078, 2941], "loss_tokens": 2966}, {"step": 10, "finished_at": "2026-05-05T00:04:00Z", "sequence_lengths": [2718, 2749, 1291, 1203], "loss_tokens": 5740}], "cost_nano_usd": 611507600, "error": null, "created_at": "2026-05-04T21:03:00Z", "started_at": "2026-05-04T21:04:00Z", "finished_at": "2026-05-05T00:05:00Z"}
{"run_id": "30a9849b", "key": "key-atlas", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": null}, "status": "succeeded", "num_steps": 4, "step_metrics": [{"step": 1, "finished_at": "2026-05-04T23:09:00Z", "sequence_lengths": [2395, 2032, 2119, 2182], "loss_tokens": 6551}, {"step": 2, "finished_at": "2026-05-04T23:20:00Z", "sequence_lengths": [1871, 2083, 599, 1299], "loss_tokens": 3806}, {"step": 3, "finished_at": "2026-05-04T23:28:00Z", "sequence_lengths": [1727, 304, 1643, 1579], "loss_tokens": 2657}, {"step": 4, "finished_at": "2026-05-04T23:55:00Z", "sequence_lengths": [641, 2278, 2670, 1366], "loss_tokens": 2489}], "cost_nano_usd": 145728200, "error": null, "created_at": "2026-05-04T22:52:00Z", "started_at": "2026-05-04T22:56:00Z", "finished_at": "2026-05-04T23:56:00Z"}
{"run_id": "5c80709f", "key": "key-inlet", "config": {"base_model": "elm-1b", "loss": "uploaded", "max_length": 1024}, "status": "cancelled", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T08:06:00Z", "sequence_lengths": [859, 1643, 566, 2532], "loss_tokens": 3630}, {"step": 2, "finished_at": "2026-05-05T08:22:00Z", "sequence_lengths": [2864, 2158, 2687, 1672], "loss_tokens": 3745}, {"step": 3, "finished_at": "2026-05-05T08:47:00Z", "sequence_lengths": [623, 1881, 527, 2053], "loss_tokens": 1401}, {"step": 4, "finished_at": "2026-05-05T08:59:00Z", "sequence_lengths": [1123, 960, 1945, 1563], "loss_tokens": 2425}], "cost_nano_usd": 315868200, "error": null, "created_at": "2026-05-05T07:41:00Z", "started_at": "2026-05-05T07:45:00Z", "finished_at": "2026-05-05T09:00:00Z"}
{"run_id": "e2a4b299", "key": "key-atlas", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T08:14:00Z", "sequence_lengths": [1681, 2666, 2822, 459], "loss_tokens": 5702}, {"step": 2, "finished_at": "2026-05-05T08:36:00Z", "sequence_lengths": [1905, 359, 903, 2886], "loss_tokens": 2533}, {"step": 3, "finished_at": "2026-05-05T08:51:00Z", "sequence_lengths": [2574, 1358, 833, 2914], "loss_tokens": 5665}, {"step": 4, "finished_at": "2026-05-05T08:57:00Z", "sequence_lengths": [1675, 426, 2247, 1945], "loss_tokens": 3740}, {"step": 5, "finished_at": "2026-05-05T09:04:00Z", "sequence_lengths": [395, 2159, 716, 1792], "loss_tokens": 3038}, {"step": 6, "finished_at": "2026-05-05T09:21:00Z", "sequence_lengths": [1033, 526, 1933, 741], "loss_tokens": 3354}, {"step": 7, "finished_at": "2026-05-05T09:42:00Z", "sequence_lengths": [1174, 806, 2386, 1973], "loss_tokens": 3863}, {"step": 8, "finished_at": "2026-05-05T09:57:00Z", "sequence_lengths": [2837, 2005, 372, 2927], "loss_tokens": 2581}, {"step": 9, "finished_at": "2026-05-05T10:17:00Z", "sequence_lengths": [683, 1750, 1560, 2128], "loss_tokens": 3484}, {"step": 10, "finished_at": "2026-05-05T10:35:00Z", "sequence_lengths": [1998, 1366, 283, 412], "loss_tokens": 2211}], "cost_nano_usd": 333524700, "error": null, "created_at": "2026-05-05T07:49:00Z", "started_at": "2026-05-05T07:53:00Z", "finished_at": "2026-05-05T10:36:00Z"}
{"run_id": "3bd40b9f", "key": "key-jetty", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": null}, "status": "succeeded", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T08:30:00Z", "sequence_lengths": [730, 1153, 2689, 454], "loss_tokens": 1912}, {"step": 2, "finished_at": "2026-05-05T08:53:00Z", "sequence_lengths": [2794, 2996, 860, 1006], "loss_tokens": 2247}, {"step": 3, "finished_at": "2026-05-05T09:03:00Z", "sequence_lengths": [2218, 2108, 743, 1365], "loss_tokens": 2355}, {"step": 4, "finished_at": "2026-05-05T09:17:00Z", "sequence_lengths": [2777, 208, 904, 1832], "loss_tokens": 3260}, {"step": 5, "finished_at": "2026-05-05T09:31:00Z", "sequence_lengths": [2264, 2017, 2888, 1380], "loss_tokens": 3300}, {"step": 6, "finished_at": "2026-05-05T09:51:00Z", "sequence_lengths": [1516, 270, 2260, 1702], "loss_tokens": 2418}, {"step": 7, "finished_at": "2026-05-05T10:10:00Z", "sequence_lengths": [1078, 499, 1457, 1287], "loss_tokens": 1769}, {"step": 8, "finished_at": "2026-05-05T10:23:00Z", "sequence_lengths": [2037, 620, 2016, 435], "loss_tokens": 1759}], "cost_nano_usd": 100197000, "error": null, "created_at": "2026-05-05T08:13:00Z", "started_at": "2026-05-05T08:14:00Z", "finished_at": "2026-05-05T10:24:00Z"}
{"run_id": "27eec928", "key": "key-comet", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 1024}, "status": "cancelled", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T09:03:00Z", "sequence_lengths": [380, 557, 1433, 207], "loss_tokens": 934}, {"step": 2, "finished_at": "2026-05-05T09:16:00Z", "sequence_lengths": [2517, 2376, 1605, 2487], "loss_tokens": 3874}, {"step": 3, "finished_at": "2026-05-05T09:33:00Z", "sequence_lengths": [1579, 950, 1762, 1291], "loss_tokens": 3200}, {"step": 4, "finished_at": "2026-05-05T09:39:00Z", "sequence_lengths": [1704, 2556, 912, 498], "loss_tokens": 2789}, {"step": 5, "finished_at": "2026-05-05T09:53:00Z", "sequence_lengths": [805, 2291, 1264, 2900], "loss_tokens": 3935}], "cost_nano_usd": 125343600, "error": null, "created_at": "2026-05-05T08:39:00Z", "started_at": "2026-05-05T08:41:00Z", "finished_at": "2026-05-05T09:54:00Z"}
{"run_id": "2752967e", "key": "key-jetty", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T09:12:00Z", "sequence_lengths": [223, 1925, 2268, 985], "loss_tokens": 1105}, {"step": 2, "finished_at": "2026-05-05T09:46:00Z", "sequence_lengths": [1541, 2802, 2513, 239], "loss_tokens": 2355}, {"step": 3, "finished_at": "2026-05-05T10:16:00Z", "sequence_lengths": [1219, 1312, 216, 1212], "loss_tokens": 1855}, {"step": 4, "finished_at": "2026-05-05T10:30:00Z", "sequence_lengths": [641, 1883, 1073, 2904], "loss_tokens": 4681}, {"step": 5, "finished_at": "2026-05-05T10:49:00Z", "sequence_lengths": [822, 254, 1350, 945], "loss_tokens": 1487}, {"step": 6, "finished_at": "2026-05-05T11:00:00Z", "sequence_lengths": [592, 2457, 239, 1991], "loss_tokens": 1926}, {"step": 7, "finished_at": "2026-05-05T11:16:00Z", "sequence_lengths": [606, 2338, 1768, 2528], "loss_tokens": 1778}, {"step": 8, "finished_at": "2026-05-05T11:46:00Z", "sequence_lengths": [1630, 2456, 2082, 392], "loss_tokens": 2269}, {"step": 9, "finished_at": "2026-05-05T12:14:00Z", "sequence_lengths": [489, 2304, 840, 1478], "loss_tokens": 1257}], "cost_nano_usd": 91373800, "error": null, "created_at": "2026-05-05T08:56:00Z", "started_at": "2026-05-05T09:00:00Z", "finished_at": "2026-05-05T12:15:00Z"}
{"run_id": "0bb50e4a", "key": "key-inlet", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T09:54:00Z", "sequence_lengths": [547, 397, 326, 1764], "loss_tokens": 2239}, {"step": 2, "finished_at": "2026-05-05T10:12:00Z", "sequence_lengths": [1936, 1406, 1162, 223], "loss_tokens": 3197}, {"step": 3, "finished_at": "2026-05-05T10:39:00Z", "sequence_lengths": [2135, 2239, 2569, 2166], "loss_tokens": 4297}, {"step": 4, "finished_at": "2026-05-05T11:00:00Z", "sequence_lengths": [1290, 1994, 2242, 2500], "loss_tokens": 4645}, {"step": 5, "finished_at": "2026-05-05T11:13:00Z", "sequence_lengths": [2766, 2813, 2460, 2514], "loss_tokens": 6635}, {"step": 6, "finished_at": "2026-05-05T11:42:00Z", "sequence_lengths": [1430, 311, 1768, 1390], "loss_tokens": 1872}, {"step": 7, "finished_at": "2026-05-05T11:55:00Z", "sequence_lengths": [1446, 1360, 670, 2755], "loss_tokens": 3352}, {"step": 8, "finished_at": "2026-05-05T12:03:00Z", "sequence_lengths": [827, 2266, 2268, 2923], "loss_tokens": 5136}, {"step": 9, "finished_at": "2026-05-05T12:35:00Z", "sequence_lengths": [1928, 1164, 2232, 565], "loss_tokens": 4005}], "cost_nano_usd": 571068800, "error": null, "created_at": "2026-05-05T09:31:00Z", "started_at": "2026-05-05T09:33:00Z", "finished_at": "2026-05-05T12:36:00Z"}
{"run_id": "773e7bb5", "key": "key-jetty", "config": {"base_model": "aspen-14b", "loss": "nll", "max_length": null}, "status": "succeeded", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T11:56:00Z", "sequence_lengths": [1886, 826, 2270, 2470], "loss_tokens": 2721}, {"step": 2, "finished_at": "2026-05-05T12:02:00Z", "sequence_lengths": [213, 2151, 629, 837], "loss_tokens": 1229}, {"step": 3, "finished_at": "2026-05-05T12:25:00Z", "sequence_lengths": [562, 948, 344, 1465], "loss_tokens": 1722}, {"step": 4, "finished_at": "2026-05-05T12:36:00Z", "sequence_lengths": [281, 1025, 1935, 1083], "loss_tokens": 2578}, {"step": 5, "finished_at": "2026-05-05T12:54:00Z", "sequence_lengths": [1770, 1475, 2743, 1676], "loss_tokens": 5384}, {"step": 6, "finished_at": "2026-05-05T13:10:00Z", "sequence_lengths": [2466, 1275, 2920, 1719], "loss_tokens": 4696}, {"step": 7, "finished_at": "2026-05-05T13:18:00Z", "sequence_lengths": [1756, 2571, 2641, 1684], "loss_tokens": 6003}, {"step": 8, "finished_at": "2026-05-05T13:30:00Z", "sequence_lengths": [818, 247, 255, 2817], "loss_tokens": 975}, {"step": 9, "finished_at": "2026-05-05T13:38:00Z", "sequence_lengths": [826, 1784, 714, 293], "loss_tokens": 1876}, {"step": 10, "finished_at": "2026-05-05T13:55:00Z", "sequence_lengths": [1258, 1985, 370, 475], "loss_tokens": 2462}], "cost_nano_usd": null, "error": null, "created_at": "2026-05-05T11:30:00Z", "started_at": "2026-05-05T11:34:00Z", "finished_at": "2026-05-05T13:56:00Z"}
{"run_id": "2649adff", "key": "key-jetty", "config": {"base_model": "elm-1b", "loss": "nll", "max_length": null}, "status": "succeeded", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T14:25:00Z", "sequence_lengths": [2849, 831, 358, 1558], "loss_tokens": 2048}, {"step": 2, "finished_at": "2026-05-05T14:42:00Z", "sequence_lengths": [2466, 2366, 1326, 896], "loss_tokens": 3742}, {"step": 3, "finished_at": "2026-05-05T15:12:00Z", "sequence_lengths": [875, 426, 2895, 2446], "loss_tokens": 2987}, {"step": 4, "finished_at": "2026-05-05T15:29:00Z", "sequence_lengths": [2687, 1683, 1761, 361], "loss_tokens": 3011}, {"step": 5, "finished_at": "2026-05-05T15:47:00Z", "sequence_lengths": [2150, 894, 747, 947], "loss_tokens": 3591}, {"step": 6, "finished_at": "2026-05-05T16:07:00Z", "sequence_lengths": [2375, 1597, 1261, 1195], "loss_tokens": 3370}, {"step": 7, "finished_at": "2026-05-05T16:25:00Z", "sequence_lengths": [1597, 2465, 1188, 2998], "loss_tokens": 3926}, {"step": 8, "finished_at": "2026-05-05T16:39:00Z", "sequence_lengths": [877, 400, 882, 670], "loss_tokens": 2037}], "cost_nano_usd": 43224300, "error": null, "created_at": "2026-05-05T14:06:00Z", "started_at": "2026-05-05T14:10:00Z", "finished_at": "2026-05-05T16:40:00Z"}
{"run_id": "59ebab4f", "key": "key-atlas", "config": {"base_model": "maple-3b", "loss": "uploaded", "max_length": 2048}, "status": "succeeded", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T17:48:00Z", "sequence_lengths": [1904, 769, 2137, 1692], "loss_tokens": 4603}, {"step": 2, "finished_at": "2026-05-05T18:02:00Z", "sequence_lengths": [2613, 291, 704, 2135], "loss_tokens": 2540}, {"step": 3, "finished_at": "2026-05-05T18:21:00Z", "sequence_lengths": [358, 1803, 812, 1805], "loss_tokens": 3208}, {"step": 4, "finished_at": "2026-05-05T18:29:00Z", "sequence_lengths": [2231, 2541, 1016, 1471], "loss_tokens": 3968}, {"step": 5, "finished_at": "2026-05-05T18:59:00Z", "sequence_lengths": [1633, 1221, 523, 1138], "loss_tokens": 1835}, {"step": 6, "finished_at": "2026-05-05T19:26:00Z", "sequence_lengths": [1882, 2751, 2531, 2382], "loss_tokens": 5320}, {"step": 7, "finished_at": "2026-05-05T19:34:00Z", "sequence_lengths": [2715, 2141, 618, 325], "loss_tokens": 3647}, {"step": 8, "finished_at": "2026-05-05T19:56:00Z", "sequence_lengths": [1562, 1017, 441, 1464], "loss_tokens": 2690}, {"step": 9, "finished_at": "2026-05-05T20:19:00Z", "sequence_lengths": [1219, 1468, 1489, 1880], "loss_tokens": 2458}], "cost_nano_usd": 196855200, "error": null, "created_at": "2026-05-05T17:16:00Z", "started_at": "2026-05-05T17:19:00Z", "finished_at": "2026-05-05T20:20:00Z"}
{"run_id": "3fa50b8c", "key": "key-inlet", "config": {"base_model": "aspen-14b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-05T18:58:00Z", "sequence_lengths": [1076, 1349, 1139, 2705], "loss_tokens": 2965}, {"step": 2, "finished_at": "2026-05-05T19:24:00Z", "sequence_lengths": [2815, 2672, 665, 420], "loss_tokens": 2743}, {"step": 3, "finished_at": "2026-05-05T19:42:00Z", "sequence_lengths": [539, 2141, 2706, 354], "loss_tokens": 4633}, {"step": 4, "finished_at": "2026-05-05T19:53:00Z", "sequence_lengths": [2379, 393, 671, 796], "loss_tokens": 3478}, {"step": 5, "finished_at": "2026-05-05T20:18:00Z", "sequence_lengths": [1166, 2248, 694, 913], "loss_tokens": 2678}, {"step": 6, "finished_at": "2026-05-05T20:52:00Z", "sequence_lengths": [391, 2932, 888, 2160], "loss_tokens": 3248}, {"step": 7, "finished_at": "2026-05-05T21:21:00Z", "sequence_lengths": [1221, 2058, 1303, 2481], "loss_tokens": 3954}, {"step": 8, "finished_at": "2026-05-05T21:52:00Z", "sequence_lengths": [2452, 2185, 631, 361], "loss_tokens": 1538}, {"step": 9, "finished_at": "2026-05-05T22:00:00Z", "sequence_lengths": [629, 644, 1199, 1517], "loss_tokens": 2428}], "cost_nano_usd": null, "error": null, "created_at": "2026-05-05T18:23:00Z", "started_at": "2026-05-05T18:26:00Z", "finished_at": "2026-05-05T22:01:00Z"}
{"run_id": "008c7b57", "key": "key-fjord", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 6, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T01:03:00Z", "sequence_lengths": [1873, 2310, 2496, 2778], "loss_tokens": 6883}, {"step": 2, "finished_at": "2026-05-06T01:31:00Z", "sequence_lengths": [825, 240, 1666, 731], "loss_tokens": 2164}, {"step": 3, "finished_at": "2026-05-06T01:46:00Z", "sequence_lengths": [2692, 1793, 329, 2924], "loss_tokens": 4168}, {"step": 4, "finished_at": "2026-05-06T01:54:00Z", "sequence_lengths": [2193, 2958, 1861, 2064], "loss_tokens": 6042}, {"step": 5, "finished_at": "2026-05-06T02:19:00Z", "sequence_lengths": [336, 998, 2352, 2734], "loss_tokens": 2808}, {"step": 6, "finished_at": "2026-05-06T02:50:00Z", "sequence_lengths": [1295, 794, 2554, 314], "loss_tokens": 1794}], "cost_nano_usd": 386434000, "error": null, "created_at": "2026-05-06T00:37:00Z", "started_at": "2026-05-06T00:40:00Z", "finished_at": "2026-05-06T02:51:00Z"}
{"run_id": "f59cb369", "key": "key-inlet", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 8, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T00:56:00Z", "sequence_lengths": [1689, 860, 2710, 2153], "loss_tokens": 3899}, {"step": 2, "finished_at": "2026-05-06T01:08:00Z", "sequence_lengths": [376, 2476, 392, 2394], "loss_tokens": 2728}, {"step": 3, "finished_at": "2026-05-06T01:31:00Z", "sequence_lengths": [2624, 618, 2468, 1222], "loss_tokens": 4398}, {"step": 4, "finished_at": "2026-05-06T01:58:00Z", "sequence_lengths": [2576, 246, 2640, 658], "loss_tokens": 1441}, {"step": 5, "finished_at": "2026-05-06T02:07:00Z", "sequence_lengths": [2883, 2166, 1737, 1387], "loss_tokens": 2005}, {"step": 6, "finished_at": "2026-05-06T02:15:00Z", "sequence_lengths": [2842, 813, 1450, 2690], "loss_tokens": 3408}, {"step": 7, "finished_at": "2026-05-06T02:22:00Z", "sequence_lengths": [2035, 2838, 1503, 1893], "loss_tokens": 3833}, {"step": 8, "finished_at": "2026-05-06T02:39:00Z", "sequence_lengths": [2338, 456, 1418, 2638], "loss_tokens": 2488}], "cost_nano_usd": 537576600, "error": null, "created_at": "2026-05-06T00:47:00Z", "started_at": "2026-05-06T00:48:00Z", "finished_at": "2026-05-06T02:40:00Z"}
{"run_id": "c8c6a8e3", "key": "key-atlas", "config": {"base_model": "maple-3b", "loss": "uploaded", "max_length": null}, "status": "succeeded", "num_steps": 11, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T01:41:00Z", "sequence_lengths": [2475, 1413, 967, 2511], "loss_tokens": 2974}, {"step": 2, "finished_at": "2026-05-06T01:53:00Z", "sequence_lengths": [2351, 1272, 752, 2989], "loss_tokens": 3535}, {"step": 3, "finished_at": "2026-05-06T02:10:00Z", "sequence_lengths": [2643, 2826, 2398, 2990], "loss_tokens": 6595}, {"step": 4, "finished_at": "2026-05-06T02:39:00Z", "sequence_lengths": [2093, 1490, 1671, 751], "loss_tokens": 1988}, {"step": 5, "finished_at": "2026-05-06T02:47:00Z", "sequence_lengths": [1694, 2614, 2435, 724], "loss_tokens": 4343}, {"step": 6, "finished_at": "2026-05-06T03:02:00Z", "sequence_lengths": [833, 2201, 1284, 2335], "loss_tokens": 4419}, {"step": 7, "finished_at": "2026-05-06T03:12:00Z", "sequence_lengths": [2054, 239, 343, 2940], "loss_tokens": 2379}, {"step": 8, "finished_at": "2026-05-06T03:31:00Z", "sequence_lengths": [2707, 1722, 414, 2790], "loss_tokens": 6156}, {"step": 9, "finished_at": "2026-05-06T03:48:00Z", "sequence_lengths": [2233, 2216, 592, 992], "loss_tokens": 1602}, {"step": 10, "finished_at": "2026-05-06T04:05:00Z", "sequence_lengths": [1657, 2272, 811, 1475], "loss_tokens": 3329}, {"step": 11, "finished_at": "2026-05-06T04:21:00Z", "sequence_lengths": [953, 2448, 2450, 2442], "loss_tokens": 3695}], "cost_nano_usd": 286063200, "error": null, "created_at": "2026-05-06T01:24:00Z", "started_at": "2026-05-06T01:27:00Z", "finished_at": "2026-05-06T04:22:00Z"}
{"run_id": "bacb93a4", "key": "key-jetty", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 4, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T02:16:00Z", "sequence_lengths": [1282, 1273, 793, 694], "loss_tokens": 2749}, {"step": 2, "finished_at": "2026-05-06T02:24:00Z", "sequence_lengths": [2506, 1553, 2691, 1901], "loss_tokens": 4420}, {"step": 3, "finished_at": "2026-05-06T02:37:00Z", "sequence_lengths": [690, 2706, 719, 2629], "loss_tokens": 2466}, {"step": 4, "finished_at": "2026-05-06T03:04:00Z", "sequence_lengths": [2628, 911, 2633, 1790], "loss_tokens": 3339}], "cost_nano_usd": 257550600, "error": null, "created_at": "2026-05-06T02:08:00Z", "started_at": "2026-05-06T02:09:00Z", "finished_at": "2026-05-06T03:05:00Z"}
{"run_id": "c9ff4e0d", "key": "key-inlet", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": 2048}, "status": "succeeded", "num_steps": 7, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T10:57:00Z", "sequence_lengths": [270, 976, 1649, 1870], "loss_tokens": 1783}, {"step": 2, "finished_at": "2026-05-06T11:16:00Z", "sequence_lengths": [2056, 853, 2654, 987], "loss_tokens": 2526}, {"step": 3, "finished_at": "2026-05-06T11:22:00Z", "sequence_lengths": [1448, 2728, 879, 1866], "loss_tokens": 4091}, {"step": 4, "finished_at": "2026-05-06T11:48:00Z", "sequence_lengths": [1117, 1048, 1702, 1347], "loss_tokens": 1942}, {"step": 5, "finished_at": "2026-05-06T12:11:00Z", "sequence_lengths": [1088, 2113, 1200, 936], "loss_tokens": 1145}, {"step": 6, "finished_at": "2026-05-06T12:21:00Z", "sequence_lengths": [500, 2155, 2768, 413], "loss_tokens": 2989}, {"step": 7, "finished_at": "2026-05-06T12:51:00Z", "sequence_lengths": [2583, 1906, 2938, 2632], "loss_tokens": 4988}], "cost_nano_usd": 420010800, "error": null, "created_at": "2026-05-06T10:35:00Z", "started_at": "2026-05-06T10:37:00Z", "finished_at": "2026-05-06T12:52:00Z"}
{"run_id": "cc95e242", "key": "key-fjord", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": null}, "status": "cancelled", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T14:42:00Z", "sequence_lengths": [2017, 374, 1726, 1791], "loss_tokens": 3510}, {"step": 2, "finished_at": "2026-05-06T15:12:00Z", "sequence_lengths": [2388, 1578, 989, 280], "loss_tokens": 2234}, {"step": 3, "finished_at": "2026-05-06T15:28:00Z", "sequence_lengths": [1005, 1827, 1873, 519], "loss_tokens": 2595}], "cost_nano_usd": 153849800, "error": null, "created_at": "2026-05-06T14:14:00Z", "started_at": "2026-05-06T14:15:00Z", "finished_at": "2026-05-06T15:29:00Z"}
{"run_id": "1adcd26f", "key": "key-inlet", "config": {"base_model": "maple-3b", "loss": "nll", "max_length": null}, "status": "succeeded", "num_steps": 5, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T14:44:00Z", "sequence_lengths": [2072, 1038, 2050, 2784], "loss_tokens": 5484}, {"step": 2, "finished_at": "2026-05-06T14:59:00Z", "sequence_lengths": [1076, 886, 1000, 1562], "loss_tokens": 2356}, {"step": 3, "finished_at": "2026-05-06T15:05:00Z", "sequence_lengths": [1985, 1980, 1293, 214], "loss_tokens": 2594}, {"step": 4, "finished_at": "2026-05-06T15:39:00Z", "sequence_lengths": [1079, 1448, 1166, 568], "loss_tokens": 2305}, {"step": 5, "finished_at": "2026-05-06T16:06:00Z", "sequence_lengths": [1401, 2889, 876, 790], "loss_tokens": 1840}], "cost_nano_usd": 33788400, "error": null, "created_at": "2026-05-06T14:29:00Z", "started_at": "2026-05-06T14:30:00Z", "finished_at": "2026-05-06T16:07:00Z"}
{"run_id": "5bdf2844", "key": "key-inlet", "config": {"base_model": "maple-3b", "loss": "uploaded", "max_length": 2048}, "status": "failed", "num_steps": 9, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T16:51:00Z", "sequence_lengths": [1510, 2949, 1153, 220], "loss_tokens": 2345}, {"step": 2, "finished_at": "2026-05-06T17:20:00Z", "sequence_lengths": [1978, 1723, 2447, 665], "loss_tokens": 5067}, {"step": 3, "finished_at": "2026-05-06T17:26:00Z", "sequence_lengths": [307, 1767, 423, 2879], "loss_tokens": 3428}, {"step": 4, "finished_at": "2026-05-06T17:56:00Z", "sequence_lengths": [2786, 2021, 2028, 2195], "loss_tokens": 4131}, {"step": 5, "finished_at": "2026-05-06T18:17:00Z", "sequence_lengths": [1962, 300, 2227, 2069], "loss_tokens": 3516}, {"step": 6, "finished_at": "2026-05-06T18:42:00Z", "sequence_lengths": [1487, 2907, 292, 778], "loss_tokens": 4048}, {"step": 7, "finished_at": "2026-05-06T18:56:00Z", "sequence_lengths": [2359, 821, 866, 1450], "loss_tokens": 2494}], "cost_nano_usd": 160448400, "error": "budget exhausted", "created_at": "2026-05-06T16:18:00Z", "started_at": "2026-05-06T16:21:00Z", "finished_at": "2026-05-06T18:57:00Z"}
{"run_id": "324a69f2", "key": "key-fjord", "config": {"base_model": "aspen-14b", "loss": "nll", "max_length": 1024}, "status": "succeeded", "num_steps": 6, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T21:22:00Z", "sequence_lengths": [2482, 2498, 2210, 1984], "loss_tokens": 3533}, {"step": 2, "finished_at": "2026-05-06T21:47:00Z", "sequence_lengths": [1594, 2242, 2983, 606], "loss_tokens": 4436}, {"step": 3, "finished_at": "2026-05-06T22:18:00Z", "sequence_lengths": [2655, 2591, 1910, 805], "loss_tokens": 4588}, {"step": 4, "finished_at": "2026-05-06T22:36:00Z", "sequence_lengths": [1315, 1121, 2385, 603], "loss_tokens": 3976}, {"step": 5, "finished_at": "2026-05-06T22:51:00Z", "sequence_lengths": [2529, 893, 2104, 1714], "loss_tokens": 3894}, {"step": 6, "finished_at": "2026-05-06T23:06:00Z", "sequence_lengths": [2477, 2104, 502, 445], "loss_tokens": 2279}], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T21:06:00Z", "started_at": "2026-05-06T21:10:00Z", "finished_at": "2026-05-06T23:07:00Z"}
{"run_id": "9ae6ceb7", "key": "key-atlas", "config": {"base_model": "aspen-14b", "loss": "nll", "max_length": null}, "status": "running", "num_steps": 10, "step_metrics": [{"step": 1, "finished_at": "2026-05-06T22:06:00Z", "sequence_lengths": [1127, 2922, 2245, 865], "loss_tokens": 2382}, {"step": 2, "finished_at": "2026-05-06T22:28:00Z", "sequence_lengths": [550, 2829, 1380, 1644], "loss_tokens": 4553}, {"step": 3, "finished_at": "2026-05-06T23:00:00Z", "sequence_lengths": [2843, 587, 360, 259], "loss_tokens": 738}, {"step": 4, "finished_at": "2026-05-06T23:09:00Z", "sequence_lengths": [1162, 1502, 587, 1692], "loss_tokens": 2329}, {"step": 5, "finished_at": "2026-05-06T23:37:00Z", "sequence_lengths": [2614, 2749, 644, 1839], "loss_tokens": 4928}], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T21:58:00Z", "started_at": "2026-05-06T22:00:00Z", "finished_at": null}
{"run_id": "fcdcba5c", "key": "key-comet", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": null}, "status": "queued", "num_steps": null, "step_metrics": [], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T23:35:00Z", "started_at": null, "finished_at": null}
{"run_id": "d9342abb", "key": "key-fjord", "config": {"base_model": "cedar-32b", "loss": "nll", "max_length": null}, "status": "queued", "num_steps": null, "step_metrics": [], "cost_nano_usd": null, "error": null, "created_at": "2026-05-06T23:37:00Z", "started_at": null, "finished_at": null}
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
