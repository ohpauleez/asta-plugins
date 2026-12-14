# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T02:31:28.700378+00:00. Recorded cells: 5/5.

**Exploratory 5-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $0.331703; outside-matrix probes (0 recorded): $0.000000; known reported total: $0.331703. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $1; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- k-module: 1 (theoretical; all four modules right)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| k-module | native-message-prefix | 0 | completed | 0.3333 | 0.5 | 0.3333 | 0.9 | 10 | 0 | 1665 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message-prefix | 1 | completed | 0 | 0.25 | 0 | 1 | not available | 0 | 1637 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message-prefix | 2 | completed | 0 | 0.75 | 0 | 0.8 | not available | 0 | 1578 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message-prefix | 3 | completed | 0.25 | 0.25 | 0.225 | 0.8 | 10 | 0 | 1600 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-message-prefix | 4 | completed | 0 | 0.25 | 0 | 1 | not available | 0 | 1640 | not applicable | not applicable | 1 (theoretical) |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| k-module | native-message-prefix | 5 | 0 | 0 | below band |

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| k-module / native-message-prefix / 0 | 0.891 | 10 | 10 | 10 | 30 / 0 / 12895 / 1107 / 2615 / 16647 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":12895,"input_tokens":30,"output_tokens":1107,"reasoning_tokens":2615,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0695175} | {"reported":10} |
| k-module / native-message-prefix / 1 | 0.776 | 10 | 10 | 11 | 30 / 0 / 12858 / 1171 / 2311 / 16370 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":12858,"input_tokens":30,"output_tokens":1171,"reasoning_tokens":2311,"records":10}} | not available / not available / not available | {} | {"native-reported":0.067025} | {"reported":10} |
| k-module / native-message-prefix / 2 | 0.828 | 10 | 10 | 9 | 30 / 0 / 12507 / 1030 / 2214 / 15781 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":12507,"input_tokens":30,"output_tokens":1030,"reasoning_tokens":2214,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0637675} | {"reported":10} |
| k-module / native-message-prefix / 3 | 0.822 | 10 | 10 | 9 | 30 / 0 / 12750 / 1046 / 2174 / 16000 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":12750,"input_tokens":30,"output_tokens":1046,"reasoning_tokens":2174,"records":10}} | not available / not available / not available | {} | {"native-reported":0.064135} | {"reported":10} |
| k-module / native-message-prefix / 4 | 0.82 | 10 | 10 | 11 | 30 / 0 / 12867 / 1120 / 2383 / 16400 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":12867,"input_tokens":30,"output_tokens":1120,"reasoning_tokens":2383,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0672575} | {"reported":10} |
