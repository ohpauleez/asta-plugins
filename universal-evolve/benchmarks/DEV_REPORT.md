# Phase 3 development evidence snapshot

Snapshot: 2026-12-13T19:53:20.455720+00:00. Recorded cells: 28/28.

**Exploratory 1-replicate campaign; adoption decisions are in adoption.json.**

Recorded-cell reported cost: $9.278477; outside-matrix probes (1 recorded in phase3-probes-v2.json): $0.077847; known reported total: $9.356324. Unknown usage: false. Missing/unpriced calls are unknown, never free. Matrix threshold: $28.5; operator total threshold: $30.

No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.

References:

- circle-packing-26: 2.635983099011548 (best-known; ShinkaEvolve examples/circle_packing/viz_circles.ipynb at 9de6a24: sum of radii before shrinking each radius by 1e-8 (2.6359828390115476 after, feasible with tolerance 0))
- function-minimization: 0 (theoretical; zero normalized regret (fitness is the negated regret))
- symbolic-regression: 0 (theoretical; zero NMSE (fitness is the negated NMSE; unreachable with 1% noise))
- prompt-classification: 1 (theoretical; accuracy 1)
- k-module: 1 (theoretical; all four modules right)
- budgeted-minimization: 1 (theoretical; upper bound of the combined score)
- parsimonious-regression: 1 (theoretical; upper bound of the combined score)

# Exploratory development matrix

Campaign: complete. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.

## Measures (§17.3)

π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.

| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| circle-packing-26 | native-message | 0 | completed | 1 | 2.63598308 | 0.7 | 0.5 | 5 | 0.2 | 1.187e+04 | not applicable | not applicable | 2.635983099 (best-known) |
| circle-packing-26 | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| circle-packing-26 | openevolve | 0 | completed | 1 | 2.63598308 | 1 | 0.7 | 5 | 0 | 1.047e+04 | not applicable | not applicable | 2.635983099 (best-known) |
| circle-packing-26 | shinkaevolve | 0 | completed | 1 | 2.63598308 | 0.9969 | 0.7 | 5 | 0.1 | 1.113e+04 | not applicable | not applicable | 2.635983099 (best-known) |
| function-minimization | native-message | 0 | completed | 1 | -7.225629855e-17 | 1 | 1 | 10 | 0 | 8567 | not applicable | not applicable | 0 (theoretical) |
| function-minimization | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| function-minimization | openevolve | 0 | completed | 1 | -2.468374143e-15 | 0.9713 | 1 | 2 | 0 | 9075 | not applicable | not applicable | 0 (theoretical) |
| function-minimization | shinkaevolve | 0 | completed | 1 | -1.03276382e-14 | 1 | 1 | 1.667 | 0 | 9308 | not applicable | not applicable | 0 (theoretical) |
| symbolic-regression | native-message | 0 | completed | 0.9992 | -0.0003845591581 | 0.9992 | 0.9 | 5 | 0 | 2930 | not applicable | not applicable | 0 (theoretical) |
| symbolic-regression | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| symbolic-regression | openevolve | 0 | completed | 0.9992 | -0.0003710661501 | 0.9992 | 1 | 3.333 | 0 | 4644 | not applicable | not applicable | 0 (theoretical) |
| symbolic-regression | shinkaevolve | 0 | completed | 0.9992 | -0.0003730461586 | 0.9992 | 1 | 2.5 | 0 | 4576 | not applicable | not applicable | 0 (theoretical) |
| prompt-classification | native-message | 0 | completed | seed at reference | 1 | not available | 0.9 | not available | 0 | 2553 | not applicable | not applicable | 1 (theoretical) |
| prompt-classification | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| prompt-classification | openevolve | 0 | completed | seed at reference | 1 | not available | 1 | not available | 0 | 2179 | not applicable | not applicable | 1 (theoretical) |
| prompt-classification | shinkaevolve | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| k-module | native-message | 0 | completed | 0.3333 | 0.5 | 0.06667 | 0.8 | 10 | 0 | 1604 | not applicable | not applicable | 1 (theoretical) |
| k-module | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| k-module | openevolve | 0 | completed | 0.3333 | 0.5 | 0.03333 | 0.8 | 10 | 0 | 2349 | not applicable | not applicable | 1 (theoretical) |
| k-module | shinkaevolve | 0 | completed | 0.6667 | 0.75 | 0.2 | 0.8 | 10 | 0 | 2053 | not applicable | not applicable | 1 (theoretical) |
| budgeted-minimization | native-message | 0 | completed | 0.971 | 0.971023125 | 0.9669 | 1 | 2.5 | 0 | 8280 | 0.9799 | 0.971 | 1 (theoretical) |
| budgeted-minimization | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| budgeted-minimization | openevolve | 0 | completed | 0.9764 | 0.9763642063 | 0.9721 | 1 | 5 | 0 | 7397 | 0.9786 | 0.9764 | 1 (theoretical) |
| budgeted-minimization | shinkaevolve | 0 | completed | 0.9846 | 0.9846492986 | 0.9792 | 1 | 3.333 | 0 | 8954 | 0.9812 | 0.9846 | 1 (theoretical) |
| parsimonious-regression | native-message | 0 | completed | 0.868 | 0.9488884288 | 0.7618 | 1 | 1.429 | 0 | 3336 | 0.8172 | 0.9489 | 1 (theoretical) |
| parsimonious-regression | native-files | 0 | skipped | not available | not available | not available | not available | not available | not available | not available | not applicable | not applicable | not available |
| parsimonious-regression | openevolve | 0 | completed | 0.7646 | 0.9088021066 | 0.6945 | 1 | 3.333 | 0 | 4612 | 0.7351 | 0.9088 | 1 (theoretical) |
| parsimonious-regression | shinkaevolve | 0 | completed | 0.8232 | 0.9315262582 | 0.7587 | 1 | 2.5 | 0 | 4064 | 0.7765 | 0.9315 | 1 (theoretical) |

## Seeds at the reference

- prompt-classification: the seed already scores the reference, so π is undefined and the task cannot discriminate arms or techniques for this model.

## Skips, failures and incomplete cells

- circle-packing-26 / native-files / 0: skipped: contained_proposer_runtime_unavailable
- function-minimization / native-files / 0: skipped: contained_proposer_runtime_unavailable
- symbolic-regression / native-files / 0: skipped: contained_proposer_runtime_unavailable
- prompt-classification / native-files / 0: skipped: contained_proposer_runtime_unavailable
- prompt-classification / shinkaevolve / 0: skipped: unsupported_by_engine: shinka_rejects_kind_prompt: shinka_run takes one program file
- k-module / native-files / 0: skipped: contained_proposer_runtime_unavailable
- budgeted-minimization / native-files / 0: skipped: contained_proposer_runtime_unavailable
- parsimonious-regression / native-files / 0: skipped: contained_proposer_runtime_unavailable

## Physical effort and cost provenance

Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.

| Task / Arm / Replicate | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |
|---|---:|---:|---:|---|---|---|---|---|---|
| circle-packing-26 / native-message / 0 | 10 | 10 | 10 | 30 / 0 / 48182 / 28769 / 41743 / 118724 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":48182,"input_tokens":30,"output_tokens":28769,"reasoning_tokens":41743,"records":10}} | not available / not available / not available | {} | {"native-reported":0.825635} | {"reported":10} |
| circle-packing-26 / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| circle-packing-26 / openevolve / 0 | 10 | 10 | 11 | 30 / 0 / 38322 / 18372 / 48007 / 104731 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":38322,"input_tokens":30,"output_tokens":18372,"reasoning_tokens":48007,"records":10}} | not available / not available / not available | {} | {"native-reported":0.759655} | {"reported":10} |
| circle-packing-26 / shinkaevolve / 0 | 10 | 10 | 11 | 30 / 0 / 29929 / 23706 / 57657 / 111322 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":29929,"input_tokens":30,"output_tokens":23706,"reasoning_tokens":57657,"records":10}} | not available / not available / not available | {} | {"native-reported":0.8885125} | {"reported":10} |
| function-minimization / native-message / 0 | 10 | 10 | 33 | 30 / 0 / 44190 / 16906 / 24541 / 85667 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":44190,"input_tokens":30,"output_tokens":16906,"reasoning_tokens":24541,"records":10}} | not available / not available / not available | {} | {"native-reported":0.5250049999999999} | {"reported":10} |
| function-minimization / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| function-minimization / openevolve / 0 | 10 | 10 | 33 | 30 / 0 / 37028 / 16173 / 37516 / 90747 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":37028,"input_tokens":30,"output_tokens":16173,"reasoning_tokens":37516,"records":10}} | not available / not available / not available | {} | {"native-reported":0.62952} | {"reported":10} |
| function-minimization / shinkaevolve / 0 | 10 | 10 | 33 | 30 / 0 / 32231 / 18396 / 42423 / 93080 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":32231,"input_tokens":30,"output_tokens":18396,"reasoning_tokens":42423,"records":10}} | not available / not available / not available | {} | {"native-reported":0.6888275} | {"reported":10} |
| symbolic-regression / native-message / 0 | 10 | 10 | 10 | 30 / 0 / 17357 / 2794 / 9122 / 29303 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":17357,"input_tokens":30,"output_tokens":2794,"reasoning_tokens":9122,"records":10}} | not available / not available / not available | {} | {"native-reported":0.1626125} | {"reported":10} |
| symbolic-regression / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| symbolic-regression / openevolve / 0 | 10 | 10 | 11 | 30 / 0 / 20267 / 4568 / 21576 / 46441 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":20267,"input_tokens":30,"output_tokens":4568,"reasoning_tokens":21576,"records":10}} | not available / not available / not available | {} | {"native-reported":0.3121675} | {"reported":10} |
| symbolic-regression / shinkaevolve / 0 | 10 | 12 | 11 | 36 / 0 / 21994 / 3767 / 19966 / 45763 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":21994,"input_tokens":36,"output_tokens":3767,"reasoning_tokens":19966,"records":12}} | not available / not available / not available | {} | {"native-reported":0.292387} | {"reported":12} |
| prompt-classification / native-message / 0 | 10 | 10 | 30 | 3090 / 0 / 14239 / 4451 / 3748 / 25528 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":14239,"input_tokens":3090,"output_tokens":4451,"reasoning_tokens":3748,"records":10}} | 90 / 22715 / 172654 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":143496,"input_tokens":90,"output_tokens":22715,"reasoning_tokens":6353,"records":30}} | {"native-reported":0.7733675} | {"reported":40} |
| prompt-classification / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| prompt-classification / openevolve / 0 | 10 | 10 | 33 | 30 / 0 / 15425 / 2920 / 3417 / 21792 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":15425,"input_tokens":30,"output_tokens":2920,"reasoning_tokens":3417,"records":10}} | 99 / 24936 / 185048 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":153807,"input_tokens":99,"output_tokens":24936,"reasoning_tokens":6206,"records":33}} | {"native-reported":0.798128} | {"reported":43} |
| prompt-classification / shinkaevolve / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| k-module / native-message / 0 | 10 | 10 | 9 | 30 / 0 / 12875 / 1118 / 2016 / 16039 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":12875,"input_tokens":30,"output_tokens":1118,"reasoning_tokens":2016,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0635875} | {"reported":10} |
| k-module / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| k-module / openevolve / 0 | 10 | 10 | 11 | 30 / 0 / 16145 / 2048 / 5264 / 23487 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":16145,"input_tokens":30,"output_tokens":2048,"reasoning_tokens":5264,"records":10}} | not available / not available / not available | {} | {"native-reported":0.11354249999999999} | {"reported":10} |
| k-module / shinkaevolve / 0 | 10 | 10 | 11 | 30 / 0 / 15845 / 1472 / 3184 / 20531 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":15845,"input_tokens":30,"output_tokens":1472,"reasoning_tokens":3184,"records":10}} | not available / not available / not available | {} | {"native-reported":0.0862325} | {"reported":10} |
| budgeted-minimization / native-message / 0 | 10 | 10 | 33 | 30 / 0 / 47286 / 14157 / 21327 / 82800 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":47286,"input_tokens":30,"output_tokens":14157,"reasoning_tokens":21327,"records":10}} | not available / not available / not available | {} | {"native-reported":0.473115} | {"reported":10} |
| budgeted-minimization / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| budgeted-minimization / openevolve / 0 | 10 | 10 | 33 | 30 / 0 / 33775 / 13104 / 27059 / 73968 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":33775,"input_tokens":30,"output_tokens":13104,"reasoning_tokens":27059,"records":10}} | not available / not available / not available | {} | {"native-reported":0.4861275} | {"reported":10} |
| budgeted-minimization / shinkaevolve / 0 | 10 | 10 | 33 | 30 / 0 / 30171 / 18136 / 41199 / 89536 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":30171,"input_tokens":30,"output_tokens":18136,"reasoning_tokens":41199,"records":10}} | not available / not available / not available | {} | {"native-reported":0.6688375} | {"reported":10} |
| parsimonious-regression / native-message / 0 | 10 | 10 | 11 | 30 / 0 / 19392 / 2238 / 11702 / 33362 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":19392,"input_tokens":30,"output_tokens":2238,"reasoning_tokens":11702,"records":10}} | not available / not available / not available | {} | {"native-reported":0.18794} | {"reported":10} |
| parsimonious-regression / native-files / 0 | not available | not available | not available | not available / not available / not available / not available / not available / not available | not available | not available / not available / not available | not available | {} | {} |
| parsimonious-regression / openevolve / 0 | 10 | 10 | 11 | 30 / 0 / 23385 / 4489 / 18216 / 46120 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":23385,"input_tokens":30,"output_tokens":4489,"reasoning_tokens":18216,"records":10}} | not available / not available / not available | {} | {"native-reported":0.2855725} | {"reported":10} |
| parsimonious-regression / shinkaevolve / 0 | 10 | 10 | 11 | 30 / 0 / 19794 / 3018 / 17798 / 40640 | {"native-reported":{"cache_read_tokens":0,"cache_write_tokens":19794,"input_tokens":30,"output_tokens":3018,"reasoning_tokens":17798,"records":10}} | not available / not available / not available | {} | {"native-reported":0.257705} | {"reported":10} |
