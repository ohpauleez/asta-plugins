# Phase 3 development evidence snapshot

Snapshot: 2026-12-14T16:55:33.006874+00:00. Recorded cells: 23/23.

**Exploratory 1-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $1.026825; outside-matrix probes (0 recorded): $0.000000; known reported total: $1.026825. Unknown usage: true. Missing/unpriced calls are unknown, never free. Matrix threshold: $3; operator total threshold: not recorded.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- circle-packing-rect-32: 4.147238687725 (best-known; examples/circle-packing-rect-32/reference.py, an offline deterministic search without models: a multistart over numpy seeds 0-19999 (L-BFGS-B penalty continuation, then an SLSQP polish), then 40 monotonic basin-hopping chains of 2,000 hops (seeds 1000000-1000039) from the 40 best distinct optima. Best polished sum 4.147238716; 4.147238688 after shrinking every radius by the largest violation plus 1e-11 onto the 1e-12 grid, verified exactly by final/eval/judge.py. Nine of the ten best chains reach the same 4.1472387 structure; optimality is not proven.)
- strip-packing-50: -5.075830343988 (best-known; examples/strip-packing-50/reference.py, an offline deterministic search without models: 600 seeded bottom-left multistarts (numpy seeds 0-599, 300 local-search steps each), then 40 chains of 10,000 steps (seeds 1000000-1000039) from the 40 best distinct starts. A step either squeezes the strip to a shorter fixed length (L-BFGS-B on the overlap energy, after a swap, a move or a jiggle) or hops (swap, re-insert, shake), and is followed by an SLSQP compaction; every optimizer used radii enlarged by 1e-10, so no radius needs shrinking. The best packing, with centres rounded to the 1e-12 grid, has length 5.075830343988, verified exactly by final/eval/judge.py (57 min on 20 workers). The best chain is 0.017 shorter than the next, so optimality is not proven. The radii were drawn for this task, so the value is not published. Fitness is minus the length.)
- function-minimization-10d: 0 (theoretical; zero normalized regret (fitness is the negated regret))
- symbolic-regression-extrapolation: 3.5926922873202183 (best-known; the generating laws with their true parameters (examples/symbolic-regression-extrapolation/generate.py): mean NMSE 0.000255451, the 1% noise alone; fitness is minus the score, log10 of the mean NMSE)
- k-module-6x6: 1 (theoretical; all six modules right)
- budgeted-minimization-10d: 1 (theoretical; upper bound of the combined score)
- parsimonious-regression-extrapolation: 1 (theoretical; upper bound of the combined score)
- prompt-classification-12: 1 (theoretical; accuracy 1)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| circle-packing-rect-32 | native-message | 0 | completed | 0.917 | 4.135014445 | 0.916 | 0.9 | 5 | 0.1 | 1.18e+04 | not applicable | not applicable | 4.147238688 (best-known) |
| circle-packing-rect-32 | openevolve | 0 | completed | 0.8847 | 4.130258629 | 0.7945 | 0.9 | 5 | 0.2 | 9671 | not applicable | not applicable | 4.147238688 (best-known) |
| circle-packing-rect-32 | shinkaevolve | 0 | completed | 0.9706 | 4.142907513 | 0.9066 | 1 | 1.667 | 0 | 8655 | not applicable | not applicable | 4.147238688 (best-known) |
| strip-packing-50 | native-message | 0 | completed | 0.4686 | -5.170775578 | 0.4046 | 1 | 3.333 | 0.1 | 1.392e+04 | not applicable | not applicable | -5.075830344 (best-known) |
| strip-packing-50 | openevolve | 0 | completed | 0.1689 | -5.224319005 | 0.163 | 1 | 5 | 0.4 | 7568 | not applicable | not applicable | -5.075830344 (best-known) |
| strip-packing-50 | shinkaevolve | 0 | completed | 0.7302 | -5.124032682 | 0.5015 | 0.9 | 5 | 0.6 | 7544 | not applicable | not applicable | -5.075830344 (best-known) |
| function-minimization-10d | native-message | 0 | completed | 0.4931 | -0.1411231298 | 0.4423 | 1 | 2.5 | 0 | 1.301e+04 | not applicable | not applicable | 0 (theoretical) |
| function-minimization-10d | openevolve | 0 | completed | 0.4407 | -0.155695553 | 0.3335 | 1 | 3.333 | 0 | 7096 | not applicable | not applicable | 0 (theoretical) |
| function-minimization-10d | shinkaevolve | 0 | completed | 0.364 | -0.1770437184 | 0.3392 | 1 | 5 | 0 | 6960 | not applicable | not applicable | 0 (theoretical) |
| symbolic-regression-extrapolation | native-message | 0 | completed | 0.06445 | 0.4923238716 | 0.02035 | 0.7 | 5 | 0 | 6523 | not applicable | not applicable | 3.592692287 (best-known) |
| symbolic-regression-extrapolation | openevolve | 0 | completed | 0 | 0.2787547847 | 0 | 0.3 | not available | 0 | 5972 | not applicable | not applicable | 3.592692287 (best-known) |
| symbolic-regression-extrapolation | shinkaevolve | 0 | completed | 0.09148 | 0.5819242078 | 0.04112 | 1 | 5 | 0 | 1.007e+04 | not applicable | not applicable | 3.592692287 (best-known) |
| k-module-6x6 | native-message | 0 | completed | 0.6 | 0.6666666667 | 0.26 | 1 | 3.333 | 0 | 3523 | not applicable | not applicable | 1 (theoretical) |
| k-module-6x6 | openevolve | 0 | completed | 0.2 | 0.3333333333 | 0.1 | 0.8 | 10 | 0 | 3105 | not applicable | not applicable | 1 (theoretical) |
| k-module-6x6 | shinkaevolve | 0 | completed | 0.2 | 0.3333333333 | 0.12 | 0.9 | 10 | 0.2 | 4079 | not applicable | not applicable | 1 (theoretical) |
| budgeted-minimization-10d | native-message | 0 | completed | 0.804 | 0.804040404 | 0.7901 | 1 | 2 | 0 | 1.031e+04 | 0.709 | 0.804 | 1 (theoretical) |
| budgeted-minimization-10d | openevolve | 0 | completed | 0.7737 | 0.7737373737 | 0.5975 | 0.8 | 2.5 | 0 | 7600 | 0.6246 | 0.7737 | 1 (theoretical) |
| budgeted-minimization-10d | shinkaevolve | 0 | completed | 0.8176 | 0.8176013069 | 0.7809 | 1 | 2.5 | 0 | 7958 | 0.7168 | 0.8176 | 1 (theoretical) |
| parsimonious-regression-extrapolation | native-message | 0 | completed | 0 | 0.3022665221 | 0 | 0.9 | not available | 0 | 5535 | 0.1367 | 0.3023 | 1 (theoretical) |
| parsimonious-regression-extrapolation | openevolve | 0 | completed | 0 | 0.3022665221 | 0 | 0.4 | not available | 0 | 5116 | 0.1162 | 0.3023 | 1 (theoretical) |
| parsimonious-regression-extrapolation | shinkaevolve | 0 | completed | 0 | 0.3022665221 | 0 | 0.9 | not available | 0 | 1.24e+04 | 0.1277 | 0.3023 | 1 (theoretical) |
| prompt-classification-12 | native-message | 0 | completed | 0.09901 | 0.8736111111 | 0.0198 | 1 | 10 | 0 | 4119 | not applicable | not applicable | 1 (theoretical) |
| prompt-classification-12 | openevolve | 0 | completed | 0.217 | 0.8847222222 | 0.1906 | 1 | 2.5 | 0 | 3661 | not applicable | not applicable | 1 (theoretical) |

## Calibration (§17.4)

On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between 0.2 and 0.8 at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.

| Task | Arm | Replicates | Median π | Median AUC | Status |
|---|---|---:|---:|---:|---|
| circle-packing-rect-32 | native-message | 1 | 0.917 | 0.916 | above band |
| circle-packing-rect-32 | openevolve | 1 | 0.8847 | 0.7945 | above band |
| circle-packing-rect-32 | shinkaevolve | 1 | 0.9706 | 0.9066 | above band |
| strip-packing-50 | native-message | 1 | 0.4686 | 0.4046 | in band |
| strip-packing-50 | openevolve | 1 | 0.1689 | 0.163 | below band |
| strip-packing-50 | shinkaevolve | 1 | 0.7302 | 0.5015 | in band |
| function-minimization-10d | native-message | 1 | 0.4931 | 0.4423 | in band |
| function-minimization-10d | openevolve | 1 | 0.4407 | 0.3335 | in band |
| function-minimization-10d | shinkaevolve | 1 | 0.364 | 0.3392 | in band |
| symbolic-regression-extrapolation | native-message | 1 | 0.06445 | 0.02035 | below band |
| symbolic-regression-extrapolation | openevolve | 1 | 0 | 0 | below band |
| symbolic-regression-extrapolation | shinkaevolve | 1 | 0.09148 | 0.04112 | below band |
| k-module-6x6 | native-message | 1 | 0.6 | 0.26 | in band |
| k-module-6x6 | openevolve | 1 | 0.2 | 0.1 | below band |
| k-module-6x6 | shinkaevolve | 1 | 0.2 | 0.12 | below band |
| budgeted-minimization-10d | native-message | 1 | 0.804 | 0.7901 | above band |
| budgeted-minimization-10d | openevolve | 1 | 0.7737 | 0.5975 | in band |
| budgeted-minimization-10d | shinkaevolve | 1 | 0.8176 | 0.7809 | above band |
| parsimonious-regression-extrapolation | native-message | 1 | 0 | 0 | below band |
| parsimonious-regression-extrapolation | openevolve | 1 | 0 | 0 | below band |
| parsimonious-regression-extrapolation | shinkaevolve | 1 | 0 | 0 | below band |
| prompt-classification-12 | native-message | 1 | 0.09901 | 0.0198 | below band |
| prompt-classification-12 | openevolve | 1 | 0.217 | 0.1906 | in band |

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---:|---|---|---|---|---|---|
| circle-packing-rect-32 / native-message / 0 | 4.53 | 10 | 10 | 12 | 30 / 0 / 56724 / 18620 / 42594 / 117968 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":56724,"input_tokens":30,"output_tokens":18620,"reasoning_tokens":42594,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0377005} | {"reported":10} |
| circle-packing-rect-32 / openevolve / 0 | 4.64 | 10 | 10 | 11 | 30 / 0 / 32976 / 11942 / 51764 / 96712 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":32976,"input_tokens":30,"output_tokens":11942,"reasoning_tokens":51764,"records":10}} | not available / not available / not available | {} | {"native-reported":0.035978} | {"reported":10} |
| circle-packing-rect-32 / shinkaevolve / 0 | 9.07 | 10 | 10 | 11 | 30 / 0 / 21582 / 13926 / 51013 / 86551 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":21582,"input_tokens":30,"output_tokens":13926,"reasoning_tokens":51013,"records":10}} | not available / not available / not available | {} | {"native-reported":0.03517025} | {"reported":10} |
| strip-packing-50 / native-message / 0 | 7.57 | 10 | 10 | 12 | 30 / 0 / 71903 / 24908 / 42401 / 139242 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":71903,"input_tokens":30,"output_tokens":24908,"reasoning_tokens":42401,"records":10}} | not available / not available / not available | {} | {"native-reported":0.042645375} | {"reported":10} |
| strip-packing-50 / openevolve / 0 | 2.84 | 10 | 10 | 11 | 30 / 0 / 41859 / 9325 / 24465 / 75679 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":41859,"input_tokens":30,"output_tokens":9325,"reasoning_tokens":24465,"records":10}} | not available / not available / not available | {} | {"native-reported":0.022130375} | {"reported":10} |
| strip-packing-50 / shinkaevolve / 0 | 6.53 | 10 | 10 | 11 | 30 / 0 / 31571 / 12247 / 31589 / 75437 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":31571,"input_tokens":30,"output_tokens":12247,"reasoning_tokens":31589,"records":10}} | not available / not available / not available | {} | {"native-reported":0.025867375} | {"reported":10} |
| function-minimization-10d / native-message / 0 | 4.37 | 10 | 10 | 33 | 30 / 0 / 69648 / 23997 / 36472 / 130147 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":69648,"input_tokens":30,"output_tokens":23997,"reasoning_tokens":36472,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0389435} | {"reported":10} |
| function-minimization-10d / openevolve / 0 | 2.94 | 10 | 10 | 33 | 30 / 0 / 30272 / 9143 / 31510 / 70955 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":30272,"input_tokens":30,"output_tokens":9143,"reasoning_tokens":31510,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0241135} | {"reported":10} |
| function-minimization-10d / shinkaevolve / 0 | 5.42 | 10 | 10 | 33 | 30 / 0 / 33423 / 9628 / 26522 / 69603 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":33423,"input_tokens":30,"output_tokens":9628,"reasoning_tokens":26522,"records":10}} | not available / not available / not available | {} | {"native-reported":0.022255875} | {"reported":10} |
| symbolic-regression-extrapolation / native-message / 0 | 3.81 | 10 | 10 | 8 | 30 / 0 / 18769 / 3156 / 43271 / 65226 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":18769,"input_tokens":30,"output_tokens":3156,"reasoning_tokens":43271,"records":10}} | not available / not available / not available | {} | {"native-reported":0.025562625} | {"reported":10} |
| symbolic-regression-extrapolation / openevolve / 0 | 2.8 | 10 | 10 | 11 | 30 / 0 / 22412 / 2520 / 34755 / 59717 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":22412,"input_tokens":30,"output_tokens":2520,"reasoning_tokens":34755,"records":10}} | not available / not available / not available | {} | {"native-reported":0.021442} | {"reported":10} |
| symbolic-regression-extrapolation / shinkaevolve / 0 | 10.4 | 10 | 15 | 11 | 45 / 0 / 30332 / 4638 / 65679 / 100694 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":30332,"input_tokens":45,"output_tokens":4638,"reasoning_tokens":65679,"records":15}} | not available / not available / not available | {} | {"native-reported":0.0389545} | {"reported":15} |
| k-module-6x6 / native-message / 0 | 1.67 | 10 | 10 | 11 | 30 / 0 / 15115 / 1646 / 18443 / 35234 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":15115,"input_tokens":30,"output_tokens":1646,"reasoning_tokens":18443,"records":10}} | not available / not available / not available | {} | {"native-reported":0.011936875} | {"reported":10} |
| k-module-6x6 / openevolve / 0 | 1.35 | 10 | 10 | 11 | 30 / 0 / 17472 / 1522 / 12026 / 31050 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":17472,"input_tokens":30,"output_tokens":1522,"reasoning_tokens":12026,"records":10}} | not available / not available / not available | {} | {"native-reported":0.008961} | {"reported":10} |
| k-module-6x6 / shinkaevolve / 0 | 4.3 | 10 | 10 | 11 | 30 / 0 / 17010 / 2055 / 21697 / 40792 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":17010,"input_tokens":30,"output_tokens":2055,"reasoning_tokens":21697,"records":10}} | not available / not available / not available | {} | {"native-reported":0.01400525} | {"reported":10} |
| budgeted-minimization-10d / native-message / 0 | 4.11 | 10 | 10 | 33 | 30 / 0 / 46974 / 12986 / 43080 / 103070 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":46974,"input_tokens":30,"output_tokens":12986,"reasoning_tokens":43080,"records":10}} | not available / not available / not available | {} | {"native-reported":0.03390775} | {"reported":10} |
| budgeted-minimization-10d / openevolve / 0 | 3.37 | 10 | 10 | 30 | 30 / 0 / 34154 / 6910 / 34908 / 76002 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":34154,"input_tokens":30,"output_tokens":6910,"reasoning_tokens":34908,"records":10}} | not available / not available / not available | {} | {"native-reported":0.02518125} | {"reported":10} |
| budgeted-minimization-10d / shinkaevolve / 0 | 7.94 | 10 | 10 | 33 | 30 / 0 / 26715 / 13903 / 38937 / 79585 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":26715,"input_tokens":30,"output_tokens":13903,"reasoning_tokens":38937,"records":10}} | not available / not available / not available | {} | {"native-reported":0.029762375} | {"reported":10} |
| parsimonious-regression-extrapolation / native-message / 0 | 3.01 | 10 | 10 | 11 | 30 / 0 / 21880 / 2389 / 31049 / 55348 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":21880,"input_tokens":30,"output_tokens":2389,"reasoning_tokens":31049,"records":10}} | not available / not available / not available | {} | {"native-reported":0.019457} | {"reported":10} |
| parsimonious-regression-extrapolation / openevolve / 0 | 2.55 | 10 | 10 | 11 | 30 / 0 / 25101 / 1880 / 24148 / 51159 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":25101,"input_tokens":30,"output_tokens":1880,"reasoning_tokens":24148,"records":10}} | not available / not available / not available | {} | {"native-reported":0.016154625} | {"reported":10} |
| parsimonious-regression-extrapolation / shinkaevolve / 0 | 12.1 | 10 | 21 | 11 | 63 / 0 / 48522 / 4924 / 70454 / 123963 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":48522,"input_tokens":63,"output_tokens":4924,"reasoning_tokens":70454,"records":21}} | not available / not available / not available | {} | {"native-reported":0.04376055} | {"reported":21} |
| prompt-classification-12 / native-message / 0 | 24.8 | 10 | 10 | 66 | 30 / 0 / 24356 / 5668 / 11133 / 41187 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":24356,"input_tokens":30,"output_tokens":5668,"reasoning_tokens":11133,"records":10}} | 198 / 160533 / 734470 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":397181,"input_tokens":198,"output_tokens":160533,"reasoning_tokens":176558,"records":66}} | {"native-reported":0.229660925} | {"reported":76} |
| prompt-classification-12 / openevolve / 0 | 16.9 | 10 | 10 | 67 | 30 / 0 / 20692 / 6078 / 9812 / 36612 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":20692,"input_tokens":30,"output_tokens":6078,"reasoning_tokens":9812,"records":10}} | not available / not available / not available | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":404305,"input_tokens":198,"output_tokens":161371,"reasoning_tokens":162992,"records":66},"none":{"cache_read_tokens":null,"cache_write_tokens":null,"input_tokens":null,"output_tokens":null,"reasoning_tokens":null,"records":1}} | {"native-reported":0.223273925} | {"missing":1,"reported":76} |
