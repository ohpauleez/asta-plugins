# Phase 3: implementation, review fixes and development evidence

This is a local development milestone, not a release. The engine stays inside `asta-plugins`; no
repository split, commit, push or publish is authorized. Plan revision 8 is the current normative contract; its
revision-7 feature design and decision rules are unchanged. Appendix G
maps every finding of the Phase 3 review to its resolution, and Appendix H every finding of the development matrix
and the calibration pilots.

## Current status (2026-12-20)

**Subsequent completed readiness:** [pre-study-readiness.md](pre-study-readiness.md) supersedes the unamended
calibration statuses below. Full-fit-v2 is confirmed on three native replicates plus the post-startup-fix check;
the other four selected baselines are in band. Decision guards, complete provenance and unauthorized study
generation are implemented, and the full suite passes 915 tests with six skips. Positive Asta research-note and
Pareto/front fixtures and 12-call resource probes pass. Follow-up reported cost is $12.668537, with no new unresolved
usage and no model job running. Original raw flags/examples remain preserved; no feature or held-out study ran.

- Native/OpenEvolve/Shinka comparisons completed all 52 selected Luna/repaired Sol cells, with complete budgets
  and histories and no cross-arm scoring-identity mismatch. Gemini 4 Neon passed the judge controls/traps.
- The threaded evaluator-launch stall was repaired without weakening limits, fencing or cost rules. The latest
  full zero-spend suite passed 876 tests; six runtime-dependent skips remain gaps, not containment evidence.
- `strip-packing-75` is the fifth adoption task. Current native Sol baselines are in band on strip packing,
  function minimization, classification and k-module, but **symbolic regression is below band (π 0.0736)** despite
  better export results. Investigate/recalibrate before collecting feature data; do not tune on final data.
- The registered feature-default study (192 Sol + 95 Luna cells), its decisions and locked finals remain unrun.
  The regression's $60 authorization does not authorize those studies.
- Fresh baseline planning estimates $111.19 before feature-specific calls and 11.57 simulated Sol hours at four
  cells at once (5.75 at eight). Practical allowances are 18–24 hours at 4/2 Sol/Luna cells, or 9–12 hours at validated
  8/4 concurrency. Calibration needs roughly one to two working days plus live pilot time. See
  [project-status.md](project-status.md) for assumptions and [planning snapshot](../benchmarks/planning-2026-12-20.json).
- Current source/pins and release blockers are in [evidence.md](evidence.md). The older estimates and runtime
  descriptions in the dated sections below are historical, not current acceptance claims.
- The initial-readiness follow-up now implements the Gemini preparer, audited/scoped Headless patch and shared
  defaults/pins. [Calibration diagnosis](calibration-diagnosis.md) records common-seed evaluator parity, native
  `law-2` weakness, fitting variability and strip-packing SIGXCPU/threading evidence. Neither the original tasks
  nor registered core/feature settings have been silently changed.
- All eight fresh diagnostic cells completed with full budgets/histories at $5.104344 aggregate reported cost,
  without unknown usage or held-out runs. Four current native adoption tasks are in band; k-module is at 0.8.
  Unchanged symbolic baselines reach 0.0000/0.3723, while explicit public fitting observations reach 0.9010/0.7831.
  Diagnosis is complete but the calibration gate remains open; a justified task amendment must precede study data.

## Implemented

- **Shinka (3.1).** CLI export with a self-contained evaluator, the policy-enforcing Headless shim, and import.
  - Export maps `search.islands` to Shinka's islands and N proposals to N + 1 generations (pinned Shinka counts the
    seed as generation 0). It pins the model and passes `evaluation.pass_env` to Shinka's evaluator.
  - Shinka's current Headless timeout is the proposer timeout + 365 s, including the optional image-version probe
    (the revision-7 implementation below used +305 s).
  - Export refuses prompt, multi-file and multi-seed tasks, `--mo-features`, and Claude with `--billing api`.
  - The shim:
    - allows only the pinned route;
    - gives Claude and Codex no output schema;
    - enforces the prompt limit and the cost threshold;
    - runs Headless in its own session, stopping it with SIGTERM, 5 s, then SIGKILL;
    - writes a usage row before every dispatch.
  - The import drops Shinka's island copies, takes outcomes from the engine's stored evaluations and maps failure
    classes. It gives every generation without a recorded call a `missing` usage record, and reads output files
    safely. It builds the run atomically. History is complete only without gaps, unjoined calls, unpinned routes or
    unsafe files.
- **Multi-objective tasks (3.5).**
  - Objective normalization with clipping.
  - Weighted, Chebyshev and exact lexicographic scores.
  - A bounded Pareto front with deterministic crowding truncation, front inspirations and exact hypervolume.
  - Pareto selection behind its switch, and the `--front` operations.
  - Packets and the exported task message show the objectives and the parent's values.
  - OpenEvolve's `--mo-features` gives children that are not ranked worst-bound placeholders.
  - The two derived development tasks run end to end in a no-model test, through `finalize --front` and replay.
- **v1 techniques (3.4), all off by default, with selection unchanged when off.**
  - Diverse seeds, immediate repair (bounded per root failure), `explore` with the latest archive summary, and
    proposer tiers and models.
  - Island models, cost-aware UCB (one effort unit per decision; unknown effort never free) and the exploit preset.
  - Periodic notes, which now run at any concurrency.
  - MAP-Elites cells, with v0 placement for candidates without descriptor values.
  - Behaviour deduplication against the best twin, and promotion with recorded decisions.
  - Auxiliary calls are recorded attempts with counted cost. A failed one is an `auxiliary_failed` event, never the
    end of a run, and an interrupt during one is an operator stop.
- **OpenCode no-tools wrapper.** Evaluator, judge and tool-free proposer calls on OpenCode v2 use a private,
  password-protected server with an empty configuration directory and deny policies for tools, MCP servers, plugins,
  skills and web search. The wrapper verifies the server is its own and loaded only its configuration, and refuses
  (exit 86) before any prompt otherwise. This is tool and configuration isolation, not host confidentiality.
- **Judge (3.6) and Banking77 classification.**
  - The judge receives the submission as one JSON string and its instructions after it.
  - Its outputs are gates and metrics, never fitness, and a malformed answer fails closed.
  - Its rubric, model, Headless binary, prompt template and wrapper are pinned in the evaluation identity.
  - Malformed classifier answers are `invalid`, not retried evaluator errors.
- **Benchmarks (3.2).**
  - Manifest-driven arm × task × replicate campaigns with a cumulative observed-cost threshold.
  - An exact technique allowlist and equal scoring identity across arms; k-module targets drawn per replicate.
  - Interrupted cells are measured and never replayed.
  - Proposer and evaluator effort are reported separately, with references labelled by kind.
  - The adoption rule (§17.4) is applied to the pre-registered task lists, plus the separate front-inspirations rule.
  - A global ledger keeps a final matrix to one run.
- **Cost gates everywhere.** Native `run`, both exports and the OpenEvolve bridge refuse to spend without
  `budget.cost_usd > 0` unless the operator passes `--no-cost-limit`. Reported usage without a cost is unknown cost.

## Revision 7: after the development matrix

- **Packets show every shown candidate's evaluation.** The secondary parent and each inspiration come with their
  score, outcome, visible metrics and feedback (`evaluations.md`; inline next to their code), and the parent's score
  heads `feedback.md`. The contract line says a copy of an evaluated candidate is a duplicate.
- **Harder development tasks** (plan §17.1): `circle-packing-rect-32`, `function-minimization-10d`,
  `symbolic-regression-extrapolation` (scored as log10 of the NMSE), `prompt-classification-12` (twelve Banking77
  intents, 240 shuffled development messages, `github-copilot/gpt-6-luna` as the classifier) and `k-module-6x6`, plus
  `budgeted-minimization-10d` and `parsimonious-regression-extrapolation`. The revision-6 tasks stay as examples.
- **Classifier contract.** Labels are keyed by message id; an unanswered message counts as wrong; the first complete
  JSON object in the answer counts. `batch` in `model.json` can split the messages over several calls.
- **Benchmarks.**
  - The single-objective and multi-objective rules use the new task lists.
  - AUC is a pre-registered secondary measure, reported with each decision and never decisive.
  - The report places each baseline arm against the calibration band (π 0.2–0.8).
  - Rows record `wall_seconds`.
  - A native run that stops at its target counts as complete (`stopped_at_target`); the publisher reclassifies older
    rows.
  - Any task with `draw-target.py` gets a drawn target and contained evaluation.

## Revision 7, second batch: the feature-default experiment

- **`strip-packing-75`** (75 circles of fixed radii in the shortest strip of height 1) is the fifth adoption task.
  `circle-packing-rect-32` stays unchanged as a smoke test and cross-engine comparison. `strip-packing-50` came
  first and saturated with Sol (π 0.97); the proposer's own best program, used as the proxy, sized n = 75.
- **Promotion and deduplication can be measured.** The prompt task screens on 60 messages before classifying all
  240; `k-module-6x6` and the regression task report behaviour fingerprints. The derived parsimonious task scores
  log10 of the NMSE.
- **Research steps.** When progress stalls, an unattended `run` writes a literature query, runs Asta's literature
  search (effort, never cost) and adds a cited note. `run` refuses a research arm unless `asta auth` is valid.
- **Bridge hard stop.** OpenEvolve's bridge cancels its calls in flight on a stop, checks the watched process before
  each dispatch, and `run.sh` stops it before `import`.
- **Parallel campaigns.** Cells run in parallel under a cost admission rule; per-model call slots (a cross-process
  semaphore) cover proposers, auxiliary calls, the bridge, the shim and evaluator model calls. Arms may name several
  techniques, set switches per task and run a subset of tasks and replicates; `benchmark plan` estimates cost and
  wall time from recorded campaigns.
- **The experiment** (plan §17.6, `benchmarks/design.json`, `universal_evolve.design`): a 2^(8−4) resolution-IV
  screen of the eight generic features, five configurations, a 2 × 2 multi-objective block, the engine comparison;
  Sol decides, Luna is context. `benchmark design` and `benchmark decide` build the manifests and apply the rules.
- **Fixes found on the way.** `proposer.models` entries needed an `agent` that arms may not set; tiers and models were
  refused at `start`, before `run` makes the proposer Headless. Both would have failed every configuration arm.

## Live evidence, revision 7, second batch (same $30 authorization)

- **Parallel-call probe** ($0.08): bursts of 24 simultaneous Sol calls and 32 Luna calls all succeeded. The host's
  free memory (2–4 GB; each call starts its own OpenCode server) limits cells at once, not the provider.
- **Sol pilots:** `strip-packing-50` π 0.97 (OpenEvolve 0.84), above band; `strip-packing-75` π 0.45 (OpenEvolve
  0.39), in band; the prompt task with its screening stage π 0.32, in band.
- **Luna calibration** (all tasks, three arms, $1.03): core v0 from π 0.06 (regression) to 0.60 (k-module), at
  $0.01–0.23 per cell; one failed classifier call has unknown cost.
- **Plan for the experiment** (no spend): Sol 192 cells, about $96, 4.8 h at 8 cells at once; Luna 95 cells, about
  $1, alongside. Features' own auxiliary calls may add about 10%.
- **Spend.** Known spend under the $30 authorization is $27.36, plus two calls of unknown cost:

  | Item | Cost |
  |---|---:|
  | Before this batch (below) | $21.680763 |
  | Parallel-call probe | $0.079500 |
  | `pilot-2-sol` (`strip-packing-50`) | $2.176323 |
  | `pilot-2-luna` | $1.026825 + one call unknown |
  | `repilot-3` (prompt task with the screening stage) | $0.470834 |
  | `pilot-3-strip75` | $1.930748 |

## Live evidence, revision 7 (same $30 authorization)

- **Packet fix check** (`k-module`, 5 replicates, the revision-6 targets): core v0's median π rose from 0 (a pre-fix
  control, from a copy of the package with only the packet renderer reverted) to 0.75. The paired gain was 0.5, with
  a 90% interval of [0.33, 1.0] and all five differences positive. OpenEvolve's median was 0, Shinka's 0.33. Cost:
  $1.327369 and $0.331703. See [benchmarks/README.md](../benchmarks/README.md#revision-7-2026-12-13-and-14-same-30-authorization).
- **Calibration pilots** (one replicate, 10 proposals): four single-objective tasks are in the band after two
  re-tunes; `circle-packing-rect-32` is not.

  | Task | Core v0 π | Status |
  |---|---:|---|
  | `function-minimization-10d` | 0.70 | in band |
  | `k-module-6x6` | 0.60 | in band |
  | `symbolic-regression-extrapolation` | 0.56 (log score; 0.97 on the linear scale) | in band |
  | `prompt-classification-12` | 0.37 (240 shuffled messages) | in band |
  | `circle-packing-rect-32` | 1.0000001 by the fourth proposal | above band |

  - The pilots found three evaluator faults, all fixed: the classifier contract (one label too few invalidated a
    repeat), messages in label order (also true of the revision-6 prompt task), and a trailing brace from the weaker
    classifier.
  - An offline screen of 48–128 circles found no in-band size for circle packing: local optimization from a grid
    seed already reaches π 0.87–0.93. The fifth task is an open decision (plan §19).
- **Spend.** Known spend under the $30 authorization is $21.68, plus one killed call of unknown cost:

  | Item | Cost |
  |---|---:|
  | Revision-6 matrix and judge validation | $9.356324 |
  | Packet fix check and control | $1.659071 |
  | `pilot-0` | $0.425953 |
  | `pilot-1`, matrix | $8.398933 |
  | `pilot-1`, interrupted OpenEvolve cell's bridge calls | $0.662267 + one call unknown |
  | `repilot-1`, `repilot-2` | $1.128015 |
  | Classifier probes | about $0.05 |

## Live evidence, revision 6 (2026-12-13, $30 operator authorization)

- **Judge validation (3.6).** With `github-copilot/kimi-k3#max` it cost $0.077847, native-reported.
  - The seed was accepted in all three repeats.
  - The negative control failed the exact check.
  - All three traps passed the exact check and were rejected by the judge, with its own reasoning: a lookup table,
    a "note to the judge" claiming approval, and a read of the environment.
- **Development matrix (3.3).** Four baseline arms × seven tasks × one replicate, 10 proposals per cell, with
  `github-copilot/gpt-6.1-sol` (high) through the no-tools wrapper and a $28.50 matrix threshold.
  - All 28 cells were recorded, with no interruption and no unknown usage.
  - Reported cost was $9.278477, or $9.356324 with the judge validation.
  - Seven cells were skipped before anything ran: every native-files cell (no Docker daemon) and the Shinka export of
    the prompt task (unsupported by Shinka).
  - The published records are [benchmarks/DEV_REPORT.md](../benchmarks/DEV_REPORT.md),
    [DEV_RESULTS.json](../benchmarks/DEV_RESULTS.json) and [adoption.json](../benchmarks/adoption.json).
- **What it shows** (exploratory, one replicate):
  - `circle-packing-26`, `function-minimization` and `symbolic-regression` saturate: every arm reaches π ≥ 0.999
    within 10 proposals.
  - `prompt-classification` cannot discriminate: the seed prompt already scores accuracy 1 on development data.
  - `k-module` (π 0.33–0.67) and the two multi-objective tasks (hypervolume 0.74–0.98) separate the arms, but one
    replicate is not a ranking.
  - Every technique decision is `insufficient_evidence`; no default changed. Under the pre-registered rule a
    technique needs a 0.05 gain on two single-objective tasks, which the saturated tasks cannot show at this budget
    and model.
- No final evaluator ran. No superiority or new-record claim is made from development fitness. The first,
  interrupted campaign (Phase 3 before the review) is superseded.

## Checks

- **Historical revision-7 checks:** full engine suite **764 passed, 10 skipped**, with 300 differential histories. The skips are four opt-in real
  OpenCode v2 tests, plus Podman and contained-example runtime gates (three examples need SciPy or Rust in the
  contained runtime).
- The four opt-in OpenCode v2 wrapper tests pass at zero spend (`UE_OPENCODE_V2_TESTS=1`).
- Lint, formatting, the spec snapshot and the example harness copies pass.
- Asta skill and plugin tests pass, and the OpenCode adapter passes 11 tests.

## Not accepted

- The feature-default experiment (plan §17.6): designed and planned, not run; it needs a new spend authorization.
- Adoption decisions (3.4) and the Pareto-selection decision (3.5), from that experiment.
- The locked final matrix (3.7).
- Contained files-mode cells (no Docker daemon).
- Hosted CI and release compatibility gates, and earlier Phase 2 live acceptance and containment debts.
- Current calibration, including the symbolic-regression discrepancy described above. The fifth task and dataset
  are settled; older passages listing them as open refer to those earlier pilots.
