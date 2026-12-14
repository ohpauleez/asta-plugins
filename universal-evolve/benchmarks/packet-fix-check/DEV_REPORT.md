# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T02:31:28.567042+00:00. Recorded cells: 15/15.

**Exploratory 5-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $1.327369; outside-matrix probes (0 recorded): $0.000000; known reported total: $1.327369. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $3; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- k-module: 1 (theoretical; all four modules right)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| k-module | native-message | 0 | completed | 1 | 1 | 0.5333 | 1 | 3.333 | 0 | 1794 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message | 1 | completed | 0.3333 | 0.5 | 0.1333 | 1 | 10 | 0 | 1811 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message | 2 | completed | 1 | 1 | 0.8 | 0.75 | 4 | 0 | 1470 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message | 3 | completed | 0.75 | 0.75 | 0.4 | 0.9 | 3.333 | 0 | 1690 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message | 4 | completed | 0.3333 | 0.5 | 0.06667 | 0.9 | 10 | 0 | 1846 | not applicable | not applicable | 1 (theoretical) |
| k-module | openevolve | 0 | completed | 0.6667 | 0.75 | 0.3667 | 0.8 | 5 | 0 | 2396 | not applicable | not applicable | 1 (theoretical) |
| k-module | openevolve | 1 | completed | 0 | 0.25 | 0 | 0.7 | not available | 0 | 2260 | not applicable | not applicable | 1 (theoretical) |
| k-module | openevolve | 2 | completed | 0 | 0.75 | 0 | 0.5 | not available | 0 | 2102 | not applicable | not applicable | 1 (theoretical) |
| k-module | openevolve | 3 | completed | 0.5 | 0.5 | 0.2 | 0.5 | 10 | 0 | 1999 | not applicable | not applicable | 1 (theoretical) |
| k-module | openevolve | 4 | completed | 0 | 0.25 | 0 | 0.7 | not available | 0 | 2433 | not applicable | not applicable | 1 (theoretical) |
| k-module | shinkaevolve | 0 | completed | 0.6667 | 0.75 | 0.3 | 0.9 | 5 | 0 | 2140 | not applicable | not applicable | 1 (theoretical) |
| k-module | shinkaevolve | 1 | completed | 0.6667 | 0.75 | 0.1333 | 0.7 | 5 | 0 | 2498 | not applicable | not applicable | 1 (theoretical) |
| k-module | shinkaevolve | 2 | completed | 0 | 0.75 | 0 | 0.6 | not available | 0 | 2129 | not applicable | not applicable | 1 (theoretical) |
| k-module | shinkaevolve | 3 | completed | 0.25 | 0.25 | 0.025 | 0.3 | 10 | 0 | 1905 | not applicable | not applicable | 1 (theoretical) |
| k-module | shinkaevolve | 4 | completed | 0.3333 | 0.5 | 0.06667 | 0.9 | 10 | 0 | 2368 | not applicable | not applicable | 1 (theoretical) |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| k-module | native-message | 5 | 0.75 | 0.4 | in band |
| k-module | openevolve | 5 | 0 | 0 | below band |
| k-module | shinkaevolve | 5 | 0.3333 | 0.06667 | in band |

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| k-module / native-message / 0 | 1.56 | 10 | 10 | 11 | 30 / 0 / 13968 / 1078 / 2862 / 17938 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":13968,"input_tokens":30,"output_tokens":1078,"reasoning_tokens":2862,"records":10}} | not available / not available / not available | {} | {"native-reported":0.07438} | {"reported":10} |
| k-module / native-message / 1 | 1.33 | 10 | 10 | 11 | 30 / 0 / 14034 / 1191 / 2856 / 18111 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":14034,"input_tokens":30,"output_tokens":1191,"reasoning_tokens":2856,"records":10}} | not available / not available / not available | {} | {"native-reported":0.075615} | {"reported":10} |
| k-module / native-message / 2 | 0.248 | 4 | 4 | 4 | 12 / 0 / 4943 / 388 / 537 / 5880 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":4943,"input_tokens":12,"output_tokens":388,"reasoning_tokens":537,"records":4}} | not available / not available / not available | {} | {"native-reported":0.0216315} | {"reported":4} |
| k-module / native-message / 3 | 1.12 | 10 | 10 | 10 | 30 / 0 / 13659 / 1035 / 2179 / 16903 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":13659,"input_tokens":30,"output_tokens":1035,"reasoning_tokens":2179,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0663475} | {"reported":10} |
| k-module / native-message / 4 | 1.89 | 10 | 10 | 10 | 30 / 0 / 13936 / 1153 / 3337 / 18456 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":13936,"input_tokens":30,"output_tokens":1153,"reasoning_tokens":3337,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0798} | {"reported":10} |
| k-module / openevolve / 0 | 2.38 | 10 | 10 | 11 | 30 / 0 / 16186 / 1470 / 6277 / 23963 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16186,"input_tokens":30,"output_tokens":1470,"reasoning_tokens":6277,"records":10}} | not available / not available / not available | {} | {"native-reported":0.117995} | {"reported":10} |
| k-module / openevolve / 1 | 2.07 | 10 | 10 | 11 | 30 / 0 / 16144 / 1474 / 4947 / 22595 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16144,"input_tokens":30,"output_tokens":1474,"reasoning_tokens":4947,"records":10}} | not available / not available / not available | {} | {"native-reported":0.10463} | {"reported":10} |
| k-module / openevolve / 2 | 1.94 | 10 | 10 | 11 | 30 / 0 / 16145 / 1515 / 3327 / 21017 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16145,"input_tokens":30,"output_tokens":1515,"reasoning_tokens":3327,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0888425} | {"reported":10} |
| k-module / openevolve / 3 | 1.93 | 10 | 10 | 11 | 30 / 0 / 16151 / 1468 / 2339 / 19988 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16151,"input_tokens":30,"output_tokens":1468,"reasoning_tokens":2339,"records":10}} | not available / not available / not available | {} | {"native-reported":0.07850750000000001} | {"reported":10} |
| k-module / openevolve / 4 | 2.5 | 10 | 10 | 11 | 30 / 0 / 16188 / 1545 / 6566 / 24329 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16188,"input_tokens":30,"output_tokens":1545,"reasoning_tokens":6566,"records":10}} | not available / not available / not available | {} | {"native-reported":0.12164} | {"reported":10} |
| k-module / shinkaevolve / 0 | 5.07 | 10 | 10 | 11 | 30 / 0 / 16170 / 1432 / 3771 / 21403 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16170,"input_tokens":30,"output_tokens":1432,"reasoning_tokens":3771,"records":10}} | not available / not available / not available | {} | {"native-reported":0.092515} | {"reported":10} |
| k-module / shinkaevolve / 1 | 6.1 | 10 | 10 | 11 | 30 / 0 / 16231 / 1975 / 6742 / 24978 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16231,"input_tokens":30,"output_tokens":1975,"reasoning_tokens":6742,"records":10}} | not available / not available / not available | {} | {"native-reported":0.1278075} | {"reported":10} |
| k-module / shinkaevolve / 2 | 4.15 | 10 | 10 | 11 | 30 / 0 / 15667 / 1771 / 3823 / 21291 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":15667,"input_tokens":30,"output_tokens":1771,"reasoning_tokens":3823,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0951675} | {"reported":10} |
| k-module / shinkaevolve / 3 | 1.4 | 10 | 10 | 11 | 30 / 0 / 16357 / 1411 / 1256 / 19054 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16357,"input_tokens":30,"output_tokens":1411,"reasoning_tokens":1256,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0676225} | {"reported":10} |
| k-module / shinkaevolve / 4 | 3.2 | 10 | 10 | 11 | 30 / 0 / 16227 / 1876 / 5548 / 23681 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16227,"input_tokens":30,"output_tokens":1876,"reasoning_tokens":5548,"records":10}} | not available / not available / not available | {} | {"native-reported":0.11486750000000001} | {"reported":10} |
