# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T16:55:33.168958+00:00. Recorded cells: 1/1.

**Exploratory 1-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $0.470834; outside-matrix probes (0 recorded): $0.000000; known reported total: $0.470834. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $1.0; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- prompt-classification-12: 1 (theoretical; accuracy 1)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| prompt-classification-12 | native-message | 0 | completed | 0.3214 | 0.8944444444 | 0.2607 | 1 | 1.667 | 0 | 5071 | not applicable | not applicable | 1 (theoretical) |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| prompt-classification-12 | native-message | 1 | 0.3214 | 0.2607 | in band |

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| prompt-classification-12 / native-message / 0 | 27.4 | 10 | 10 | 66 | 30 / 0 / 34183 / 9224 / 7273 / 50710 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":34183,"input_tokens":30,"output_tokens":9224,"reasoning_tokens":7273,"records":10}} | 198 / 161555 / 755214 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":419149,"input_tokens":198,"output_tokens":161555,"reasoning_tokens":174312,"records":66}} | {"native-reported":0.470834425} | {"reported":76} |
