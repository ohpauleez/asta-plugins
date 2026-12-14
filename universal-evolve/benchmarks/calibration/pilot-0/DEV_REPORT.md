# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T03:30:33.706455+00:00. Recorded cells: 1/21.

**Campaign interrupted (campaign_signalled). No automatic rerun. This is partial evidence, not acceptance.**

Recorded-cell reported cost: $0.425953; outside-matrix probes (0 recorded): $0.000000; known reported total: $0.425953. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $12; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- prompt-classification-12: 1 (theoretical; accuracy 1)
- k-module-6x6: 1 (theoretical; all six modules right)
- symbolic-regression-extrapolation: 0 (theoretical; zero NMSE (fitness is the negated NMSE; unreachable with 1% noise, which alone gives about 0.00026))
- function-minimization-10d: 0 (theoretical; zero normalized regret (fitness is the negated regret))
- parsimonious-regression-extrapolation: 1 (theoretical; upper bound of the combined score)
- budgeted-minimization-10d: 1 (theoretical; upper bound of the combined score)
- circle-packing-rect-32: 4.147238687725 (best-known; examples/circle-packing-rect-32/reference.py, an offline deterministic search without models: a multistart over numpy seeds 0-19999 (L-BFGS-B penalty continuation, then an SLSQP polish), then 40 monotonic basin-hopping chains of 2,000 hops (seeds 1000000-1000039) from the 40 best distinct optima. Best polished sum 4.147238716; 4.147238688 after shrinking every radius by the largest violation plus 1e-11 onto the 1e-12 grid, verified exactly by final/eval/judge.py. Nine of the ten best chains reach the same 4.1472387 structure; optimality is not proven.)

# Exploratory development matrix

Campaign: in progress. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| prompt-classification-12 | native-message | 0 | completed | not available | 0.9444444444 | not available | 0.5 | 3.333 | 0 | 6108 | not applicable | not applicable | 1 (theoretical) |
| prompt-classification-12 | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| prompt-classification-12 | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| k-module-6x6 | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| k-module-6x6 | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| k-module-6x6 | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| symbolic-regression-extrapolation | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| symbolic-regression-extrapolation | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| symbolic-regression-extrapolation | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| function-minimization-10d | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| function-minimization-10d | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| function-minimization-10d | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| parsimonious-regression-extrapolation | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| parsimonious-regression-extrapolation | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| parsimonious-regression-extrapolation | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| budgeted-minimization-10d | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| budgeted-minimization-10d | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| budgeted-minimization-10d | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| circle-packing-rect-32 | native-message | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| circle-packing-rect-32 | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| circle-packing-rect-32 | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| prompt-classification-12 | native-message | 0 | not available | not available | not available |
| prompt-classification-12 | openevolve | 0 | not available | not available | not available |
| prompt-classification-12 | shinkaevolve | 0 | not available | not available | not available |
| k-module-6x6 | native-message | 0 | not available | not available | not available |
| k-module-6x6 | openevolve | 0 | not available | not available | not available |
| k-module-6x6 | shinkaevolve | 0 | not available | not available | not available |
| symbolic-regression-extrapolation | native-message | 0 | not available | not available | not available |
| symbolic-regression-extrapolation | openevolve | 0 | not available | not available | not available |
| symbolic-regression-extrapolation | shinkaevolve | 0 | not available | not available | not available |
| function-minimization-10d | native-message | 0 | not available | not available | not available |
| function-minimization-10d | openevolve | 0 | not available | not available | not available |
| function-minimization-10d | shinkaevolve | 0 | not available | not available | not available |
| parsimonious-regression-extrapolation | native-message | 0 | not available | not available | not available |
| parsimonious-regression-extrapolation | openevolve | 0 | not available | not available | not available |
| parsimonious-regression-extrapolation | shinkaevolve | 0 | not available | not available | not available |
| budgeted-minimization-10d | native-message | 0 | not available | not available | not available |
| budgeted-minimization-10d | openevolve | 0 | not available | not available | not available |
| budgeted-minimization-10d | shinkaevolve | 0 | not available | not available | not available |
| circle-packing-rect-32 | native-message | 0 | not available | not available | not available |
| circle-packing-rect-32 | openevolve | 0 | not available | not available | not available |
| circle-packing-rect-32 | shinkaevolve | 0 | not available | not available | not available |

## Skips, failures and incomplete cells

- prompt-classification-12 / openevolve / 0: not_run: campaign_interrupted_not_run
- prompt-classification-12 / shinkaevolve / 0: not_run: campaign_interrupted_not_run
- k-module-6x6 / native-message / 0: not_run: campaign_interrupted_not_run
- k-module-6x6 / openevolve / 0: not_run: campaign_interrupted_not_run
- k-module-6x6 / shinkaevolve / 0: not_run: campaign_interrupted_not_run
- symbolic-regression-extrapolation / native-message / 0: not_run: campaign_interrupted_not_run
- symbolic-regression-extrapolation / openevolve / 0: not_run: campaign_interrupted_not_run
- symbolic-regression-extrapolation / shinkaevolve / 0: not_run: campaign_interrupted_not_run
- function-minimization-10d / native-message / 0: not_run: campaign_interrupted_not_run
- function-minimization-10d / openevolve / 0: not_run: campaign_interrupted_not_run
- function-minimization-10d / shinkaevolve / 0: not_run: campaign_interrupted_not_run
- parsimonious-regression-extrapolation / native-message / 0: not_run: campaign_interrupted_not_run
- parsimonious-regression-extrapolation / openevolve / 0: not_run: campaign_interrupted_not_run
- parsimonious-regression-extrapolation / shinkaevolve / 0: not_run: campaign_interrupted_not_run
- budgeted-minimization-10d / native-message / 0: not_run: campaign_interrupted_not_run
- budgeted-minimization-10d / openevolve / 0: not_run: campaign_interrupted_not_run
- budgeted-minimization-10d / shinkaevolve / 0: not_run: campaign_interrupted_not_run
- circle-packing-rect-32 / native-message / 0: not_run: campaign_interrupted_not_run
- circle-packing-rect-32 / openevolve / 0: not_run: campaign_interrupted_not_run
- circle-packing-rect-32 / shinkaevolve / 0: not_run: campaign_interrupted_not_run

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| prompt-classification-12 / native-message / 0 | 11.6 | 10 | 10 | 33 | 30 / 0 / 37252 / 14369 / 9430 / 61081 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":37252,"input_tokens":30,"output_tokens":14369,"reasoning_tokens":9430,"records":10}} | 99 / 23475 / 336080 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":195274,"input_tokens":99,"output_tokens":23475,"reasoning_tokens":117232,"records":33}} | {"native-reported":0.42595265} | {"reported":43} |
| prompt-classification-12 / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| prompt-classification-12 / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| k-module-6x6 / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| k-module-6x6 / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| k-module-6x6 / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| symbolic-regression-extrapolation / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| symbolic-regression-extrapolation / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| symbolic-regression-extrapolation / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| function-minimization-10d / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| function-minimization-10d / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| function-minimization-10d / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| parsimonious-regression-extrapolation / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| parsimonious-regression-extrapolation / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| parsimonious-regression-extrapolation / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| budgeted-minimization-10d / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| budgeted-minimization-10d / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| budgeted-minimization-10d / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| circle-packing-rect-32 / native-message / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| circle-packing-rect-32 / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| circle-packing-rect-32 / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
