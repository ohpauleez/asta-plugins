# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T19:01:21.724885+00:00. Recorded cells: 2/2.

**Exploratory 1-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $1.930748; outside-matrix probes (0 recorded): $0.000000; known reported total: $1.930748. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $3.6; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- strip-packing-75: -7.461531680688 (best-known; examples/strip-packing-75/reference.py, an offline deterministic search without models: 96 seeded starts (numpy seeds 0-95) each anneal over bottom-left placement orders for 1,500 decodings, are compacted with SLSQP and run 3,000 steps of fixed-length annealing; then 16 chains of 50,000 steps (seeds 1000000-1000015) from the 16 best distinct starts. A step perturbs an overlapping state at a length 0.006 below the chain's best (a swap of nearby circles of similar radii, a regional shake, or re-placing two to six neighbouring circles by the bottom-left rule), minimizes the overlap energy at that length (L-BFGS-B) and accepts by the Metropolis rule; SLSQP compactions turn low-energy states into shorter packings. Every optimizer used radii enlarged by 1e-10, so no radius needs shrinking. The best packing, with centres rounded to the 1e-12 grid, has length 7.461531680688, verified exactly by final/eval/judge.py (70 min on 16 workers). The best chain is 0.019 shorter than the next, so optimality is not proven. The radii were drawn for this task, so the value is not published. Fitness is minus the length.)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| strip-packing-75 | native-message | 0 | completed | 0.4496 | -7.630781849 | 0.3824 | 0.8 | 2.5 | 0 | 1.453e+04 | not applicable | not applicable | -7.461531681 (best-known) |
| strip-packing-75 | openevolve | 0 | completed | 0.3907 | -7.648890976 | 0.3882 | 0.7 | 5 | 0 | 1.33e+04 | not applicable | not applicable | -7.461531681 (best-known) |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| strip-packing-75 | native-message | 1 | 0.4496 | 0.3824 | in band |
| strip-packing-75 | openevolve | 1 | 0.3907 | 0.3882 | in band |

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| strip-packing-75 / native-message / 0 | 19.6 | 10 | 10 | 11 | 30 / 0 / 65897 / 30135 / 49211 / 145273 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":65897,"input_tokens":30,"output_tokens":30135,"reasoning_tokens":49211,"records":10}} | not available / not available / not available | {} | {"native-reported":0.9582625} | {"reported":10} |
| strip-packing-75 / openevolve / 0 | 19.2 | 10 | 10 | 11 | 30 / 0 / 47590 / 13623 / 71722 / 132965 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":47590,"input_tokens":30,"output_tokens":13623,"reasoning_tokens":71722,"records":10}} | not available / not available / not available | {} | {"native-reported":0.972485} | {"reported":10} |
