# Calibration diagnosis: native symbolic regression and related tasks

**2026-12-20. Diagnostic evidence only.** No feature-default design, search default, original task, generating-law
reference or locked-final decision was changed. No held-out evaluation ran. Model calls are governed by the new
$20 aggregate observed-cost threshold, not historical regression/study approvals.

**Historical diagnosis, subsequently resolved for the selected prepared suite:** the
[completed readiness follow-up](pre-study-readiness.md) records the chosen full-fit-v2/fixed-fitting/threading
amendment and three in-band replicates (0.5309/0.5814/0.5634), plus the post-startup-fix check (0.4339). All five
selected baselines are now confirmed in band. The original unamended tasks and findings below remain unchanged;
these diagnostics are not retroactively feature/adoption data or full-release evidence.

## Offline findings

The completed repaired Sol regression is the source cohort. `scripts/diagnose-calibration.py` reads its immutable
candidate/packet records and replays all **33 symbolic programs under five common fitting-seed bases**: 165
development evaluations, all valid. Every replay uses `candidate_id = c-000001` and RNG bases 0–4. These are
five restart schedules, **not five independent search replicates or confidence intervals**.

Two earlier offline attempts failed: one had a diagnostic-script TOML construction error, and the next exposed
a product bug resolving relative `eval-once` output paths twice inside scratch. The script and product were fixed;
neither failed attempt is included as candidate/calibration evidence. Existing historical records are unchanged.

### 1. Native weakness is not an exported-evaluator scoring bug

The three recorded best programs were also run through the real freshly generated OpenEvolve and Shinka evaluator
entrypoints and native `eval-once`, with the same fitting-seed basis. All three routes give exactly matching
fitness, including valid negative raw scores. There is no sign reversal, restoration or aggregation discrepancy
in this controlled comparison. Common seed 0 reproduces the historical exported scores exactly.

| Recorded program source | Common-seed-0 raw score, minimize | Mean NMSE | Worst-law NMSE |
|---|---:|---:|---:|
| Native `c-000010` | -0.522613 | 0.300184 | 0.599526 |
| OpenEvolve `c-000009` | -1.819167 | 0.015165 | 0.025987 |
| Shinka `c-000011` | -1.652812 | 0.022243 | 0.041886 |

Native's best predicts `law-1` well (log10 NMSE about -3.075) but fails to extrapolate `law-2` (about -0.222).
The latter dominates the mean. This is a model-family/extrapolation failure, not an invalid candidate or runner
failure.

### 2. Fitting randomness matters, but does not explain native's gap

Native seed derivation uses **run RNG seed, candidate ID, stage and repeat**, not the timestamp/run ID. Exported
`eval-once` historically uses RNG basis 0 and candidate ID `c-000001` for every program. The new explicit
`--rng-seed`/`--candidate-id` controls preserve that default and make controlled replays possible. No existing
native/export policy was silently changed.

| Recorded best program | Raw-score range over five common fitting bases | Progress π range for that program |
|---|---:|---:|
| Native | -0.522613 to -0.402751 | **0.0374–0.0736**, below band throughout |
| OpenEvolve | -1.966533 to +0.141255 | -0.1267–0.5093, materially unstable |
| Shinka | -1.706896 to -1.575031 | **0.3912–0.4309**, in band throughout |

The native best remains the best native program at every tested fitting basis. Nine of ten native proposals
are worse than the constant seed in the historical run, and none becomes an improvement in the common-seed
replays. OpenEvolve's historical best is not always its best under another restart schedule; negative progress
in the table is left visible rather than clipped. These ranges concern fixed programs, not full re-run search
performance.

`scripts/diagnose-fitting.py` logs convergence without changing the fitter/score algorithm in a fresh
development-only diagnostic task. Nine best-program evaluations produce **72 fit starts**:

- All 72 report SciPy success; none exhausts the 2,400-evaluation limit for 12 parameters. Largest observed
  `nfev`: native 2,026, OpenEvolve 2,087, Shinka 1,549.
- Boundary-active starts occur in all families: 11/24 native, 14/24 OpenEvolve, 9/24 Shinka.
- Training costs can be very similar while extrapolation differs greatly. Successful local convergence is
  not proof of an identifiable extrapolating family. Simply increasing timeouts or accepting unsuccessful
  fits is not a supported remedy.

Before adoption data, choose and record any justified common fitting-seed/repeat policy or task-version amendment;
apply it consistently to all arms and revalidate the derived parsimonious task. Do not select a restart schedule
because it gives a preferred progress value.

### 3. Proposal information and short-budget selection deserve investigation

The task describes fitting ranges but does not include the public fitting observations in the default proposer
context. All arms receive task text and scored feedback, not hidden scored-range answers or generating laws.
This can encourage unsupported functional-form guesses. Public observations are legitimate diagnostic context,
but adding them to the actual study task requires an explicit recorded version/amendment, not silent leakage.

The native lineage shows five packets primarily using worse-than-seed parents, including crossovers. Three
islands and rank-weighted admission intentionally permit this; migration every 25 admissions never runs in a
ten-proposal cell. The improving `c-000010` came from `p-000007`, but its evaluation committed at event sequence
150, after the last packet's decision state (137). **No subsequent packet could use it.** This is a documented
short-budget/latency interaction, not evidence that the selector ignored an already available best candidate.

Do not change the registered core defaults or test the registered exploit factor to force calibration. Fresh
baseline replicates and a single public-fit-context diagnostic comparison are the next controlled evidence.

## Fresh live diagnostic comparison

A fresh two-replicate, ten-proposal native comparison is registered separately in
`.asta/evolve/cleanup-20261220/symbolic-diagnostic-registration.json`:

- `symbolic-diagnostic-baseline-v1`: original development problem, no additional proposer context.
- `symbolic-diagnostic-public-fit-v1`: same fitter/scorer/seed/core defaults, with only `eval/data/fit.json`
  observations supplied through frozen `context.files`.
- Both use Sol/high, the same locally patched Headless/OpenCode runtime and RNG replicate bases 0/1.
- No scored-range answers or generating-law source are supplied, no finals are copied/evaluated for these
  diagnostic tasks, and no registered feature setting changes. The two variant names are not adoption task
  replacements. The manifest is capped at $10 within the aggregate $20 authorization.

All four cells completed with ten proposals, complete budgets/histories, valid rates of 1.0 and no unknown usage.
The intervention's initial packets include the complete 44.3 KB public fitting context without truncation;
baseline packets contain no such context (about 2.5 KB). Both variants use the same development scoring identity.

| Diagnostic variant | Replicate 0 π | Replicate 1 π | Observed campaign cost | Cell wall minutes, 0 / 1 |
|---|---:|---:|---:|---:|
| Unchanged baseline | **0.0000** | **0.3723** | $0.625395 | 5.74 / 6.96 |
| Public fit observations | **0.9010** | **0.7831** | $2.150823 | 10.41 / 16.31 |

The public-context variant reaches much stronger extrapolation on both laws: its best `law-2` log-NMSE is
-3.477/-4.174, versus the unchanged baseline's -0.464/-1.426. The unchanged replicate 0 never beats the constant
seed; replicate 1 finds a useful twelve-parameter family. Public data changes the problem from mostly blind
functional-form guessing to evidence-based model discovery, while asynchronous latency/selection and fitting
remain possible sources of variance. Two replicates do **not** establish a statistical context effect, and their
different token/time costs must be retained.

**Decision:** the diagnosis supports fixing the public-information contract before trying to make the laws
easier or changing core search defaults. However, **do not adopt the full-data variant as calibrated**: one of its
two replicates exceeds 0.8, and the original baseline still fails on one replicate. Any actual amendment should
state a principled public-fitting-data/context policy for every arm, version the task and derived task, and
revalidate references and fresh baseline calibration before feature data. A compact/structured public fit summary
is a candidate design to pre-register and test, not an already selected default. Do not choose restart seeds or
change the registered feature generators/decision rules to make the band pass.

The four cells cost **$2.776218**. A fresh native-only recheck of the other four adoption tasks completed after this
campaign, within the same aggregate $20 authorization and without a joint high-concurrency claim. It uses unchanged
development data/core defaults and refreshed runtime fingerprints; a successful single-call Luna classifier health
check precedes its batch. No held-out data was copied/evaluated for these rechecks.

### Remaining adoption-task rechecks

| Task | Fresh native Sol π | Proposal valid rate | Cell wall minutes | Observed cost |
|---|---:|---:|---:|---:|
| strip-packing-75 | **0.6081** | 0.90 | 20.96 | $0.950208 |
| function-minimization-10d | **0.5388** | 1.00 | 11.85 | $0.653400 |
| k-module-6x6 | **0.8000** | 1.00 | 1.67 | $0.102465 |
| prompt-classification-12 | **0.3238** | 1.00 | 25.01 | $0.498547 |

All four cells completed ten proposals with full budgets/histories and no unknown usage. They are in the inclusive
0.2–0.8 band; k-module is exactly at the upper boundary and merits replication rather than a silent task change.
Together with the two fresh unchanged symbolic cells, every original adoption baseline was rechecked on the
current runtime. These are diagnostic pilots, not registered feature data or statistical adoption evidence.

The fresh classifier seed's three main-stage scores are 0.8667/0.8375/0.8583 (spread 0.02917, sample SD 0.01502);
the best prompt's are 0.9083/0.8917/0.9042 (spread 0.01667, SD 0.00867). One of 66 evaluator responses omits one of
240 input IDs and names one non-input ID; the missing label is correctly counted wrong, not treated as a complete
answer or a fatal evaluator error. The remaining responses have zero unanswered inputs. This is a small but real
completeness issue and stronger evidence of classifier noise than the historical candidate-level metrics alone.
Retain repeat/completeness accounting and do not switch models merely to obtain a preferred progress value.

The fresh best strip length is 7.582042793 with positive minimum gap about 4e-10. The improved length is not explained
by the 1e-9 tolerance, but this development result is **not** an exact-final certification; no final verifier was run.

The additional campaign cost **$2.204620**, and the single-call classifier health check **$0.004808**. Including
the Gemini controls, aggregate new reported spend is **$5.104344** under the authorized $20 threshold, with **no new
unknown usage** and no held-out runs. There are **159 recorded Headless/model invocations**: 80 Sol proposal calls,
67 Luna classifier calls and 12 Gemini judge calls. Internal provider HTTP retries are not inferred from those
counts; the seven historical missing-usage attempts remain unknown and separate. No additional model job is running.

## Other calibration findings

| Task | Investigation and conclusion |
|---|---|
| Prompt classification | Historical native main-stage seed scores are 0.8625/0.8500/0.8583 (spread 0.0125, sample SD 0.00636); best scores are 0.9042/0.9125/0.9042 (spread 0.00833, SD 0.00481). The 0.05 mean gain exceeds those observed within-prompt spreads, but one search cell does not establish statistical significance. Recorded candidate metrics show zero unanswered messages; retain Luna, the deterministic shuffled 240-message development selection and three repeats. No model/dataset retune is justified solely by these records. |
| Strip packing | Native π 0.4498 is in band, with 7/10 valid proposals. All three invalid programs reproduce **SIGXCPU (exit -24)** under default numerical-library threading, using about 114 CPU seconds within 11–39 wall seconds. Under explicit one-thread OpenBLAS/OMP/MKL settings, unchanged limits and candidate bytes, all three complete validly in 48–50 wall seconds using about 46–47 CPU seconds. Their lengths (7.7547/7.6847/7.6736) remain worse than the historical best 7.6307. Thus unbounded library parallelism distorts valid rates and timing, but does not explain the best score or require a weaker limit. Pin threading through a recorded evaluator/task-version amendment before study data and recheck references/pilots; do not silently apply it to existing runs. The best packing's positive gap about 2e-8 exceeds the development tolerance 1e-9; no evidence that its 0.1383 length gain is tolerance exploitation. No locked exact final was run. |
| Parsimonious regression | Scalar progress 0.0293 looks weak, but its relevant development hypervolume rose from the seed's 0.069689 to 0.161010 (about 131% gain). The best scalar candidate trades nine parameters for log-NMSE -1.3575; the one-parameter seed preserves an objective extreme. This is not a single-objective calibration failure or an adoption result. Recheck fitting sensitivity with the source task before the MO study. |
| Budgeted minimization | Seed hypervolume is zero because its call-effort coordinate is at the worst bound. Do not divide by zero or apply the single-objective band to its π 0.8689; retain the registered MO decision rule and report absolute HV where a relative gain is undefined. |
| Function minimization / k-module | Existing native Sol π 0.6366/0.4000 remain in band; the regression has no indicated runner/calibration defect on them. Fresh all-five-task confirmation remains necessary after any actual task/runtime amendment. |
| Circle packing / kernel speed | Circle π 0.9976 is the known smoke-only saturation, not an adoption-task problem. Kernel timings are host-specific, and one proposal failed CRC; do not tune the adoption suite using them or infer portable contained performance. |

## Evidence locations and remaining gate

Raw local artifacts: `.asta/evolve/cleanup-20261220/offline-sol3/diagnosis.json`, `fitting/fitting.json`,
`scientific-parity/parity.json`, `strip-diagnostic/strip.json`, `symbolic-diagnostic-matrix/` and the diagnostic
accounting ledger. These are separate from the original regression and the still-unrun registered feature study.
The [compact diagnostic snapshot](../benchmarks/calibration-diagnosis-2026-12-20.json) contains completed offline,
judge, symbolic and other native baseline evidence and aggregate accounting. Strip diagnostics completed six
development-only evaluations with no model calls or changes to the registered task.

The original native symbolic baseline is **not reliably within the required 0.2–0.8 band**: the latest fresh cells
range from 0 to 0.3723, following the repaired regression at 0.0736. Do not mark calibration
complete on evaluator parity, a stronger export arm, an injected program or a specially helped diagnostic task.
Any adopted task-version/fitting/context amendment must precede technique data and be followed by fresh baseline
confirmation and planner estimates. No held-out data may be used for that choice.
