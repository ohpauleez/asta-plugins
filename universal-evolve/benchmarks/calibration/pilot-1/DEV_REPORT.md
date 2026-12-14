# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T03:30:43.521183+00:00. Recorded cells: 19/21.

**Campaign interrupted (campaign_signalled). No automatic rerun. This is partial evidence, not acceptance.**

Recorded-cell reported cost: $8.398933; outside-matrix probes (2 recorded in phase3-calibration-v2-ledger.json): $0.662267; known reported total: $9.061200. Unknown usage: true. Missing/unpriced calls are unknown, never free. Matrix threshold: $12; operator total threshold: $30.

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
| prompt-classification-12 | native-message | 0 | completed | 0.2432 | 0.9222222222 | 0.2378 | 0.8 | 5 | 0 | 4598 | not applicable | not applicable | 1 (theoretical) |
| prompt-classification-12 | openevolve | 0 | completed | 0.1111 | 0.9333333333 | 0.05926 | 0.8 | 5 | 0 | 4475 | not applicable | not applicable | 1 (theoretical) |
| prompt-classification-12 | shinkaevolve | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| k-module-6x6 | native-message | 0 | completed | 0.6 | 0.6666666667 | 0.42 | 1 | 5 | 0 | 2045 | not applicable | not applicable | 1 (theoretical) |
| k-module-6x6 | openevolve | 0 | completed | 0.2 | 0.3333333333 | 0.2 | 1 | 10 | 0 | 2689 | not applicable | not applicable | 1 (theoretical) |
| k-module-6x6 | shinkaevolve | 0 | completed | 0.4 | 0.5 | 0.26 | 0.9 | 5 | 0 | 2727 | not applicable | not applicable | 1 (theoretical) |
| symbolic-regression-extrapolation | native-message | 0 | completed | 0.9662 | -0.01777351822 | 0.8218 | 1 | 3.333 | 0 | 4760 | not applicable | not applicable | 0 (theoretical) |
| symbolic-regression-extrapolation | openevolve | 0 | completed | 0.9848 | -0.008022713506 | 0.9848 | 1 | 10 | 0 | 5368 | not applicable | not applicable | 0 (theoretical) |
| symbolic-regression-extrapolation | shinkaevolve | 0 | completed | 0.983 | -0.008941980784 | 0.8847 | 1 | 10 | 0 | 8668 | not applicable | not applicable | 0 (theoretical) |
| function-minimization-10d | native-message | 0 | completed | 0.7048 | -0.08217575532 | 0.6441 | 1 | 2.5 | 0 | 1.188e+04 | not applicable | not applicable | 0 (theoretical) |
| function-minimization-10d | openevolve | 0 | completed | 0.6606 | -0.09447853648 | 0.6142 | 1 | 5 | 0 | 1.007e+04 | not applicable | not applicable | 0 (theoretical) |
| function-minimization-10d | shinkaevolve | 0 | completed | 0.7857 | -0.05965523377 | 0.6796 | 1 | 2.5 | 0 | 1.044e+04 | not applicable | not applicable | 0 (theoretical) |
| parsimonious-regression-extrapolation | native-message | 0 | completed | 0.1698 | 0.6722974652 | 0.1359 | 1 | 10 | 0 | 4079 | 0.6316 | 0.6723 | 1 (theoretical) |
| parsimonious-regression-extrapolation | openevolve | 0 | completed | 0.363 | 0.7485712159 | 0.2688 | 1 | 5 | 0 | 4727 | 0.6982 | 0.7486 | 1 (theoretical) |
| parsimonious-regression-extrapolation | shinkaevolve | 0 | completed | 0.384 | 0.7568343811 | 0.2892 | 1 | 3.333 | 0 | 5407 | 0.697 | 0.7568 | 1 (theoretical) |
| budgeted-minimization-10d | native-message | 0 | completed | 0.8569 | 0.8569306803 | 0.8385 | 1 | 1.667 | 0 | 1.024e+04 | 0.7481 | 0.8569 | 1 (theoretical) |
| budgeted-minimization-10d | openevolve | 0 | completed | 0.8434 | 0.8433665975 | 0.8363 | 1 | 5 | 0 | 8462 | 0.7529 | 0.8434 | 1 (theoretical) |
| budgeted-minimization-10d | shinkaevolve | 0 | completed | 0.9052 | 0.9051955941 | 0.8565 | 1 | 2.5 | 0 | 9941 | 0.8259 | 0.9052 | 1 (theoretical) |
| circle-packing-rect-32 | native-message | 0 | completed | 1 | 4.1472387 | 0.8914 | 0.9 | 5 | 0 | 1.359e+04 | not applicable | not applicable | 4.147238688 (best-known) |
| circle-packing-rect-32 | openevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| circle-packing-rect-32 | shinkaevolve | 0 | not_run | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |

## References exceeded

- circle-packing-rect-32 / native-message / 0: π = 1.000000085 > 1; the reference (best-known: examples/circle-packing-rect-32/reference.py, an offline deterministic search without models: a multistart over numpy seeds 0-19999 (L-BFGS-B penalty continuation, then an SLSQP polish), then 40 monotonic basin-hopping chains of 2,000 hops (seeds 1000000-1000039) from the 40 best distinct optima. Best polished sum 4.147238716; 4.147238688 after shrinking every radius by the largest violation plus 1e-11 onto the 1e-12 grid, verified exactly by final/eval/judge.py. Nine of the ten best chains reach the same 4.1472387 structure; optimality is not proven.) is below the observed best.

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| prompt-classification-12 | native-message | 1 | 0.2432 | 0.2378 | in band |
| prompt-classification-12 | openevolve | 1 | 0.1111 | 0.05926 | below band |
| prompt-classification-12 | shinkaevolve | 0 | not available | not available | not available |
| k-module-6x6 | native-message | 1 | 0.6 | 0.42 | in band |
| k-module-6x6 | openevolve | 1 | 0.2 | 0.2 | below band |
| k-module-6x6 | shinkaevolve | 1 | 0.4 | 0.26 | in band |
| symbolic-regression-extrapolation | native-message | 1 | 0.9662 | 0.8218 | above band |
| symbolic-regression-extrapolation | openevolve | 1 | 0.9848 | 0.9848 | above band |
| symbolic-regression-extrapolation | shinkaevolve | 1 | 0.983 | 0.8847 | above band |
| function-minimization-10d | native-message | 1 | 0.7048 | 0.6441 | in band |
| function-minimization-10d | openevolve | 1 | 0.6606 | 0.6142 | in band |
| function-minimization-10d | shinkaevolve | 1 | 0.7857 | 0.6796 | in band |
| parsimonious-regression-extrapolation | native-message | 1 | 0.1698 | 0.1359 | below band |
| parsimonious-regression-extrapolation | openevolve | 1 | 0.363 | 0.2688 | in band |
| parsimonious-regression-extrapolation | shinkaevolve | 1 | 0.384 | 0.2892 | in band |
| budgeted-minimization-10d | native-message | 1 | 0.8569 | 0.8385 | above band |
| budgeted-minimization-10d | openevolve | 1 | 0.8434 | 0.8363 | above band |
| budgeted-minimization-10d | shinkaevolve | 1 | 0.9052 | 0.8565 | above band |
| circle-packing-rect-32 | native-message | 1 | 1 | 0.8914 | above band |
| circle-packing-rect-32 | openevolve | 0 | not available | not available | not available |
| circle-packing-rect-32 | shinkaevolve | 0 | not available | not available | not available |

## Skips, failures and incomplete cells

- prompt-classification-12 / shinkaevolve / 0: skipped: unsupported_by_engine: shinka_rejects_kind_prompt: shinka_run takes one program file
- circle-packing-rect-32 / openevolve / 0: not_run: campaign_interrupted_not_run
- circle-packing-rect-32 / shinkaevolve / 0: not_run: campaign_interrupted_not_run

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| prompt-classification-12 / native-message / 0 | 9.84 | 10 | 10 | 33 | 30 / 0 / 30711 / 9210 / 6034 / 45985 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":30711,"input_tokens":30,"output_tokens":9210,"reasoning_tokens":6034,"records":10}} | 99 / 64886 / 311854 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":180307,"input_tokens":99,"output_tokens":64886,"reasoning_tokens":66562,"records":33}} | {"native-reported":0.317549775} | {"reported":43} |
| prompt-classification-12 / openevolve / 0 | 7.73 | 10 | 10 | 33 | 30 / 0 / 23700 / 8497 / 12526 / 44753 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":23700,"input_tokens":30,"output_tokens":8497,"reasoning_tokens":12526,"records":10}} | 99 / 64911 / 314938 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":180288,"input_tokens":99,"output_tokens":64911,"reasoning_tokens":69640,"records":33}} | {"native-reported":0.3593614} | {"reported":43} |
| prompt-classification-12 / shinkaevolve / 0 | 0.00198 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| k-module-6x6 / native-message / 0 | 1.09 | 10 | 10 | 11 | 30 / 0 / 15542 / 1369 / 3506 / 20447 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":15542,"input_tokens":30,"output_tokens":1369,"reasoning_tokens":3506,"records":10}} | not available / not available / not available | {} | {"native-reported":0.087665} | {"reported":10} |
| k-module-6x6 / openevolve / 0 | 2.15 | 10 | 10 | 11 | 30 / 0 / 17489 / 1631 / 7738 / 26888 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":17489,"input_tokens":30,"output_tokens":1631,"reasoning_tokens":7738,"records":10}} | not available / not available / not available | {} | {"native-reported":0.1374725} | {"reported":10} |
| k-module-6x6 / shinkaevolve / 0 | 3.94 | 10 | 10 | 11 | 30 / 0 / 17280 / 2289 / 7672 / 27271 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":17280,"input_tokens":30,"output_tokens":2289,"reasoning_tokens":7672,"records":10}} | not available / not available / not available | {} | {"native-reported":0.14287} | {"reported":10} |
| symbolic-regression-extrapolation / native-message / 0 | 4.62 | 10 | 10 | 11 | 30 / 0 / 23623 / 4304 / 19639 / 47596 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":23623,"input_tokens":30,"output_tokens":4304,"reasoning_tokens":19639,"records":10}} | not available / not available / not available | {} | {"native-reported":0.2985475} | {"reported":10} |
| symbolic-regression-extrapolation / openevolve / 0 | 5.82 | 10 | 10 | 11 | 30 / 0 / 23319 / 4417 / 25918 / 53684 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":23319,"input_tokens":30,"output_tokens":4417,"reasoning_tokens":25918,"records":10}} | not available / not available / not available | {} | {"native-reported":0.3617075} | {"reported":10} |
| symbolic-regression-extrapolation / shinkaevolve / 0 | 21 | 10 | 16 | 11 | 48 / 0 / 31170 / 7519 / 47939 / 86676 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":31170,"input_tokens":48,"output_tokens":7519,"reasoning_tokens":47939,"records":16}} | not available / not available / not available | {} | {"native-reported":0.632601} | {"reported":16} |
| function-minimization-10d / native-message / 0 | 11.1 | 10 | 10 | 33 | 30 / 0 / 55215 / 21207 / 42360 / 118812 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":55215,"input_tokens":30,"output_tokens":21207,"reasoning_tokens":42360,"records":10}} | not available / not available / not available | {} | {"native-reported":0.7737674999999999} | {"reported":10} |
| function-minimization-10d / openevolve / 0 | 10.9 | 10 | 10 | 33 | 30 / 0 / 36063 / 18401 / 46228 / 100722 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":36063,"input_tokens":30,"output_tokens":18401,"reasoning_tokens":46228,"records":10}} | not available / not available / not available | {} | {"native-reported":0.7365075} | {"reported":10} |
| function-minimization-10d / shinkaevolve / 0 | 24.1 | 10 | 10 | 33 | 30 / 0 / 34717 / 21075 / 48554 / 104376 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":34717,"input_tokens":30,"output_tokens":21075,"reasoning_tokens":48554,"records":10}} | not available / not available / not available | {} | {"native-reported":0.7831425} | {"reported":10} |
| parsimonious-regression-extrapolation / native-message / 0 | 4.2 | 10 | 10 | 11 | 30 / 0 / 21256 / 1969 / 17536 / 40791 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":21256,"input_tokens":30,"output_tokens":1969,"reasoning_tokens":17536,"records":10}} | not available / not available / not available | {} | {"native-reported":0.24825} | {"reported":10} |
| parsimonious-regression-extrapolation / openevolve / 0 | 4.8 | 10 | 10 | 11 | 30 / 0 / 24181 / 3437 / 19626 / 47274 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":24181,"input_tokens":30,"output_tokens":3437,"reasoning_tokens":19626,"records":10}} | not available / not available / not available | {} | {"native-reported":0.29114249999999997} | {"reported":10} |
| parsimonious-regression-extrapolation / shinkaevolve / 0 | 13 | 10 | 11 | 11 | 33 / 0 / 23691 / 3021 / 27322 / 54067 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":23691,"input_tokens":33,"output_tokens":3021,"reasoning_tokens":27322,"records":11}} | not available / not available / not available | {} | {"native-reported":0.3627235} | {"reported":11} |
| budgeted-minimization-10d / native-message / 0 | 8.07 | 10 | 10 | 33 | 30 / 0 / 55540 / 16300 / 30540 / 102410 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":55540,"input_tokens":30,"output_tokens":16300,"reasoning_tokens":30540,"records":10}} | not available / not available / not available | {} | {"native-reported":0.60731} | {"reported":10} |
| budgeted-minimization-10d / openevolve / 0 | 9.5 | 10 | 10 | 33 | 30 / 0 / 36532 / 11620 / 36443 / 84625 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":36532,"input_tokens":30,"output_tokens":11620,"reasoning_tokens":36443,"records":10}} | not available / not available / not available | {} | {"native-reported":0.57202} | {"reported":10} |
| budgeted-minimization-10d / shinkaevolve / 0 | 25.9 | 10 | 10 | 33 | 30 / 0 / 29552 / 15905 / 53920 / 99407 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":29552,"input_tokens":30,"output_tokens":15905,"reasoning_tokens":53920,"records":10}} | not available / not available / not available | {} | {"native-reported":0.77219} | {"reported":10} |
| circle-packing-rect-32 / native-message / 0 | 15.8 | 10 | 10 | 11 | 30 / 0 / 59298 / 31918 / 44662 / 135908 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":59298,"input_tokens":30,"output_tokens":31918,"reasoning_tokens":44662,"records":10}} | not available / not available / not available | {} | {"native-reported":0.9141050000000001} | {"reported":10} |
| circle-packing-rect-32 / openevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| circle-packing-rect-32 / shinkaevolve / 0 | not available | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
