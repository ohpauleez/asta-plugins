# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T16:55:32.865416+00:00. Recorded cells: 2/4.

**Exploratory 1-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $2.176322; outside-matrix probes (0 recorded): $0.000000; known reported total: $2.176322. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $3.5; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- strip-packing-50: -5.075830343988 (best-known; examples/strip-packing-50/reference.py, an offline deterministic search without models: 600 seeded bottom-left multistarts (numpy seeds 0-599, 300 local-search steps each), then 40 chains of 10,000 steps (seeds 1000000-1000039) from the 40 best distinct starts. A step either squeezes the strip to a shorter fixed length (L-BFGS-B on the overlap energy, after a swap, a move or a jiggle) or hops (swap, re-insert, shake), and is followed by an SLSQP compaction; every optimizer used radii enlarged by 1e-10, so no radius needs shrinking. The best packing, with centres rounded to the 1e-12 grid, has length 5.075830343988, verified exactly by final/eval/judge.py (57 min on 20 workers). The best chain is 0.017 shorter than the next, so optimality is not proven. The radii were drawn for this task, so the value is not published. Fitness is minus the length.)
- prompt-classification-12: 1 (theoretical; accuracy 1)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| strip-packing-50 | native-message | 0 | completed | 0.9721 | -5.080814858 | 0.7559 | 0.9 | 3.333 | 0.1 | 1.754e+04 | not applicable | not applicable | -5.075830344 (best-known) |
| strip-packing-50 | openevolve | 0 | completed | 0.8395 | -5.10450779 | 0.5136 | 0.4 | 3.333 | 0 | 1.32e+04 | not applicable | not applicable | -5.075830344 (best-known) |
| strip-packing-50 | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| prompt-classification-12 | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| strip-packing-50 | native-message | 1 | 0.9721 | 0.7559 | above band |
| strip-packing-50 | openevolve | 1 | 0.8395 | 0.5136 | above band |
| strip-packing-50 | shinkaevolve | 0 | not available | not available | not available |
| prompt-classification-12 | native-message | 0 | not available | not available | not available |

## Skips, failures and incomplete cells

- strip-packing-50 / shinkaevolve / 0: not_run: total_cost_threshold_or_unknown_usage
- prompt-classification-12 / native-message / 0: not_run: total_cost_threshold_or_unknown_usage

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| strip-packing-50 / native-message / 0 | 23.7 | 10 | 10 | 11 | 30 / 0 / 72060 / 37001 / 66305 / 175396 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":72060,"input_tokens":30,"output_tokens":37001,"reasoning_tokens":66305,"records":10}} | not available / not available / not available | {} | {"native-reported":1.21327} | {"reported":10} |
| strip-packing-50 / openevolve / 0 | 20.5 | 10 | 10 | 11 | 30 / 0 / 47613 / 17824 / 66572 / 132039 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":47613,"input_tokens":30,"output_tokens":17824,"reasoning_tokens":66572,"records":10}} | not available / not available / not available | {} | {"native-reported":0.9630525} | {"reported":10} |
| strip-packing-50 / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| prompt-classification-12 / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
