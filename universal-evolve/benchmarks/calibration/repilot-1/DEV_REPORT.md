# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T03:30:33.928588+00:00. Recorded cells: 2/2.

**Exploratory 1-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $0.714729; outside-matrix probes (0 recorded): $0.000000; known reported total: $0.714729. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $2; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- symbolic-regression-extrapolation: 3.5926922873202183 (best-known; the generating laws with their true parameters (examples/symbolic-regression-extrapolation/generate.py): mean NMSE 0.000255451, the 1% noise alone; fitness is minus the score, log10 of the mean NMSE)
- prompt-classification-12: 1 (theoretical; accuracy 1)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| symbolic-regression-extrapolation | native-message | 0 | completed | 0.5602 | 2.135259007 | 0.2241 | 1 | 10 | 0 | 4901 | not applicable | not applicable | 3.592692287 (best-known) |
| prompt-classification-12 | native-message | 0 | completed | 0.01887 | 0.9277777778 | 0.009434 | 0.4 | 10 | 0 | 4282 | not applicable | not applicable | 1 (theoretical) |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| symbolic-regression-extrapolation | native-message | 1 | 0.5602 | 0.2241 | in band |
| prompt-classification-12 | native-message | 1 | 0.01887 | 0.009434 | below band |

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| symbolic-regression-extrapolation / native-message / 0 | 5.75 | 10 | 10 | 11 | 30 / 0 / 22772 / 4323 / 21887 / 49012 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":22772,"input_tokens":30,"output_tokens":4323,"reasoning_tokens":21887,"records":10}} | not available / not available / not available | {} | {"native-reported":0.31909} | {"reported":10} |
| prompt-classification-12 / native-message / 0 | 17.6 | 10 | 10 | 33 | 30 / 0 / 24300 / 9192 / 9297 / 42819 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":24300,"input_tokens":30,"output_tokens":9192,"reasoning_tokens":9297,"records":10}} | 99 / 129612 / 527262 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":303074,"input_tokens":99,"output_tokens":129612,"reasoning_tokens":94477,"records":33}} | {"native-reported":0.39563865} | {"reported":43} |
