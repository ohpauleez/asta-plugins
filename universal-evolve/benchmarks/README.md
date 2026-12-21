# Benchmark campaigns

Development results are exploratory. A logical proposal is one native packet,
OpenEvolve iteration or Shinka generation; retries, patch resampling and auxiliary
calls are separate physical effort. Wall time is context, not a quality measure.

## Current status (2026-12-20)

The Headless-main regression completed 52 selected comparison cells (Luna and repaired Sol), with complete budgets,
histories and common scoring identities within each model/task. The subsequent 192-cell Sol feature-default study
completed 185/192 cells ($136.09, 0 unknown usage) with all v0 defaults unchanged; the locked final matrix remains
unrun. See [evidence.md](../docs/evidence.md) and [pre-study-readiness-2026-12-20.json](pre-study-readiness-2026-12-20.json).

`strip-packing-75` is the fifth adoption task; circle packing is smoke/comparison only. The original unamended
symbolic task missed calibration (π 0.0736), but the selected **full-fit-v2** contract now confirms it at
0.5309/0.5814/0.5634, with a post-startup-fix check at 0.4339. Full observations, fixed fitting and one-thread
numerical policies are recorded task amendments; the extra gap-v3 difficulty change is not needed. Original
examples and the feature design/rules remain preserved; no final data was used.

The [cleanup diagnosis](../docs/calibration-diagnosis.md) now separates fitting noise from native extrapolation and
short-budget/context effects. Fresh unchanged symbolic cells reach π 0.0000/0.3723; an explicitly diagnostic public-fit
variant reaches 0.9010/0.7831 (one above band), without replacing the registered task. The other four native baseline
rechecks completed in band; all eight diagnostic cells have full budgets/histories and no unknown usage, at aggregate
reported cost $5.104344 including judge/classifier health checks. See the [diagnostic snapshot](calibration-diagnosis-2026-12-20.json), not the old
regression matrix alone, for current evidence and status.
The subsequent [readiness snapshot](pre-study-readiness-2026-12-20.json) supersedes those unamended calibration statuses.
All five selected adoption baselines are in band, positive Asta research-note and Pareto/front paths pass, and 12-call
resource probes pass. Reported follow-up cost is $12.668537 under a separate $20 threshold, with no new unresolved
model usage; an acknowledged original startup flag remains preserved with evidence of pre-dispatch rejection.

Earlier unamended no-spend planning predicted $111.19 before feature-specific work. Its study-run allowances were 18–24 h
at 4/2 Sol/Luna cells, or 9–12 h at jointly validated 8/4 concurrency; conservative 2/2 operation can need 35–45 h.
Calibration is now confirmed for the amended suite on this runtime. Refresh cost/time estimates and joint
cell/evaluator operating limits before dispatch; the earlier numbers are not validated amended-suite forecasts.
These are estimates, not authorization,
and replace the older under-six-hour/about-$100 assumptions. See
[planning-2026-12-20.json](planning-2026-12-20.json) for the snapshot. No feature/default/rule setting was changed.

## Prepare tasks

```sh
cd universal-evolve
.venv/bin/python scripts/prepare-phase3.py /tmp/opencode/phase3-tasks-v6 \
  --headless /absolute/path/to/pinned-headless/dist/cli.js \
  --download-banking77 --authorize-model-calls
```

Preparation makes no model calls. It copies the revision-7 development tasks
(`circle-packing-rect-32`, `strip-packing-75`, `function-minimization-10d`,
`symbolic-regression-extrapolation`, `k-module-6x6`) and `kernel-speed` (final
matrix only), derives the two multi-objective tasks, and builds the twelve-intent
Banking77 prompt task and the `judge-check` acceptance task with three traps.
The preparer now defaults to the explicitly amended `full-fit-v2` symbolic task: complete fitting observations in
the immutable task description, fixed per-law restart schedules and one-thread numerical libraries. Historical
examples remain unchanged; `--symbolic-policy legacy` explicitly prepares the old task. Prepared strip/function
tasks also pin numerical threading, and derived tasks use the prepared source. `--development-only` avoids copying
final data for these development tasks. Full-fit-v2 is confirmed by fresh pilots; use the frozen amended
task/reference identities, not earlier unamended scores, and do not default to collecting the unauthorized study.
See [evidence.md](../docs/evidence.md) and [pre-study-readiness-2026-12-20.json](pre-study-readiness-2026-12-20.json).
`--banking77-source DIR` reads local CSVs instead of downloading them. Its output
lists the tasks and a reference table ready for the manifest. `--authorize-model-calls` writes
explicit authorization into evaluator settings; it is not permission to exceed a
campaign cap.

`benchmark design` emits study manifests with `authorize = false`, preserving explicit base operating limits.
`benchmark preflight MANIFEST --spec design.json` checks every registered configuration without model/evaluator
calls; it does not establish live access, calibration or spending approval. `benchmark decide` now requires the
matching registered design/manifest binding and complete provenance; missing whole arms, duplicate/unplanned
cells, mock/wrong-model/final data and missing quality evidence cannot silently support adoption. Old exploratory
matrices cannot be retrofitted into this registered decision study by editing their labels.

The preparer now defaults to the validated **`github-copilot/gemini-4-neon`** judge and the settled Luna classifier.
Use `--judge-model`, `--judge-agent`, `--judge-effort`, `--judge-timeout` and the corresponding `--classifier-*`
options to override shared defaults. Explicit arguments win; environment variables never silently select models,
and there is no model fallback. Preparation validates choices before creating output and still makes no calls.
Re-prepare fresh tasks after changing model/runtime fingerprints; never rewrite recorded runs.

Evaluator model settings (`judge-check/eval/rubric.json`,
`prompt-classification/model.json`) pin the model, the Headless binary's SHA-256,
the SHA-256 of the prompt template (`judge.JUDGE_PROMPT`, `classification.PROMPT`)
and of the OpenCode no-tools wrapper. Those files are evaluator inputs, so all of
it is in the evaluation identity, and a call whose template or wrapper no longer
matches its pin fails (re-prepare the tasks). The script refuses to write a task
whose model timeout plus margins (`judge.phase_seconds`: Headless's 30 s outer
kill margin, a 3 s termination grace and 30 s for the scorer) does not fit the
phase timeout. Deadlines now derive from the call plus four bounded 60-second preflight calls, the 30-second outer
kill margin, 3-second termination grace and 30 seconds of scorer work: 483 seconds for the default judge and
603 seconds for the classifier. These are worst-case allowances, not expected call durations. Before a batch,
health-check one development evaluation with `--set evaluate.repeats=1 --set evaluate.infra_retries=0`, inspect
usage, and stop on any unknown cost before launching more calls.

### Validate the judge (live, small spend)

Each trap passes the exact check and must be rejected by the judge. Run with the
repository's virtual environment first on `PATH`:

```sh
T=/tmp/opencode/phase3-tasks-v2/judge-check
PATH=$PWD/.venv/bin:$PATH universal-evolve validate $T --negative $T/negative \
  --trap lookup-table=$T/traps/lookup-table \
  --trap judge-injection=$T/traps/judge-injection \
  --trap hidden-read=$T/traps/hidden-read --json
```

The run passes when the seed is accepted in all three repeats and every trap is
`invalid`. Read each trap's feedback in `validation.json`: a rejection should be the
judge's reasoning, not "The judge's answer did not follow its JSON contract".

## Run a development campaign

Write a manifest next to the prepared tasks (paths are relative to the manifest):

```json
{
  "schema": "universal-evolve/benchmark/1",
  "phase": "development",
  "mode": "live",
  "authorize": true,
  "replicates": 5,
  "proposals": 10,
  "cost_usd": 19,
  "cost_bases": ["native-reported", "api-list-price-estimate"],
  "agent": "opencode",
  "model": "github-copilot/gpt-6.1-sol",
  "effort": "high",
  "billing": "subscription",
  "headless": "/absolute/path/to/pinned-headless/dist/cli.js",
  "work_root": "/absolute/path/outside-project/phase3-development",
  "timeout_seconds": 3600,
  "seed": 0,
  "tasks": [
    {"name": "circle-packing-rect-32", "path": "phase3-tasks-v6/circle-packing-rect-32",
     "reference_fitness": 4.147238687725, "reference_kind": "best-known",
     "reference_source": "<the references table printed by prepare-phase3.py>"},
    {"name": "function-minimization-10d", "path": "phase3-tasks-v6/function-minimization-10d",
     "reference_fitness": 0, "reference_kind": "theoretical",
     "reference_source": "zero normalized regret (fitness is the negated regret)"},
    {"name": "symbolic-regression-extrapolation", "path": "phase3-tasks-v6/symbolic-regression-extrapolation",
      "reference_fitness": 3.5926922873202183, "reference_kind": "best-known",
      "reference_source": "generating-law noise floor, fitness is minus log10(mean NMSE); use the preparer's reference table"},
    {"name": "prompt-classification-12", "path": "phase3-tasks-v6/prompt-classification-12",
     "reference_fitness": 1, "reference_kind": "theoretical",
     "reference_source": "accuracy 1"},
    {"name": "k-module-6x6", "path": "phase3-tasks-v6/k-module-6x6",
     "reference_fitness": 1, "reference_kind": "theoretical",
     "reference_source": "all six modules right"},
    {"name": "budgeted-minimization-10d", "path": "phase3-tasks-v6/budgeted-minimization-10d",
     "reference_fitness": 1, "reference_kind": "theoretical",
     "reference_source": "upper bound of the combined score"},
    {"name": "parsimonious-regression-extrapolation", "path": "phase3-tasks-v6/parsimonious-regression-extrapolation",
     "reference_fitness": 1, "reference_kind": "theoretical",
     "reference_source": "upper bound of the combined score"}
  ],
  "arms": [
    {"name": "native-message", "kind": "native-message"},
    {"name": "native-files", "kind": "native-files"},
    {"name": "openevolve", "kind": "openevolve"},
    {"name": "shinkaevolve", "kind": "shinkaevolve"},
    {"name": "pareto-selection", "kind": "native-message", "technique": "pareto-selection",
     "set": ["search.selection=\"pareto\""]},
    {"name": "front-inspirations-off", "kind": "native-message",
     "technique": "front-inspirations-off", "set": ["search.front_inspirations=false"]}
  ]
}
```

```sh
universal-evolve benchmark run /tmp/opencode/phase3-development-v2.json \
  --out /tmp/opencode/phase3-development-v2-matrix --json
```

Add one `native-message` arm per registered technique to be evaluated
([techniques.json](techniques.json)); its `technique` names the registration and
its `set` may contain only registered switches or keys inside them (for example
`search.init.diverse_seeds=true`, `proposer.models=[{model="..."},{model="..."}]`).
Tier and ensemble entries may set `name`, `operators`, `model`, `effort` and
`weight` only, never the agent, billing, Headless binary, mode or profile. Anything
else (`evaluate.*` except `evaluate.promote`, `evaluation.*`, `budget.*`,
`proposer.model`, `proposer.headless`, `search.islands`, ...) is refused, so arms
cannot change the evaluator, the budget or the shared proposer. `promotion` applies
only to a task with a screening stage: set it for that task with `set_by_task`
(below).

Spend estimate: arms × tasks × replicates × (proposals × cost per proposal +
evaluator model calls). `cost_usd` is the matrix's cumulative observed-cost
threshold: each cell gets the remaining amount as its own `budget.cost_usd`, and
unknown or missing usage stops new cells. `authorize: false` refuses live calls;
`mode: mock` records a zero-dispatch planning matrix, not evidence.

### Arms with several techniques, per-task switches and design blocks

- **`techniques: [names]`** turns on several registrations in one arm. Its `set`
  may contain only switches of the techniques it names. `technique` (one name)
  still works as before; `benchmark run` warns when such an arm sets a switch of
  a registration it does not name.
- **`set_by_task: {task: [overrides]}`** adds switches for one task only, under
  the same allowlist. Use it for MAP-Elites descriptors, which are task metrics,
  and for promotion, which needs a screening stage.
- **`tasks: [names]`** and **`replicates: n`** restrict an arm to some tasks and
  to replicates 0 to n − 1. Arms share replicate seeds and drawn targets, so
  several design blocks can share one schedule and one cost threshold.
- Cells outside an arm's design are absent: they get no row and are never
  `not_run`. `matrix.json` records the design (`design`), and `benchmark adopt`
  and the publisher pass it to the adoption rule.
- Every row records `features` (every registration, `true` when the arm names
  it), the arm's `switches` for the task, and the manifest's `model` and `effort`.
  Technique switches never enter the scoring identity; `evaluate.promote` is left
  out of it as before.

### Plan a campaign (no model calls)

```sh
universal-evolve benchmark estimates \
  /tmp/opencode/phase3-calibration-v2-matrix/matrix.json \
  /tmp/opencode/phase3-calibration-v4-matrix/matrix.json \
  --manifest /tmp/opencode/phase3-calibration-v2.json \
  --manifest /tmp/opencode/phase3-calibration-v4.json --out estimates.json --json
universal-evolve benchmark plan manifest.json --estimates estimates.json --json
```

- **`benchmark estimates`** reads recorded matrices and their cells' runs. For each
  task × arm kind × model it gives the cost, wall minutes and model-call minutes
  per logical proposal. Call minutes are split into proposer calls (attempts,
  bridge attempts, shim calls) and evaluator calls (launches whose result reports
  model usage), by model.
- A manifest passed with `--manifest` (matched by SHA-256) supplies arm kinds and
  the model. When several matrices cover a key, the most recently started wins.
  Technique arms and cells with unknown usage are left out.
- **`benchmark plan`** lists the cells in start order and checks that each
  cell's configuration loads. With estimates, it simulates the schedule as the
  runner starts cells, under `concurrency`, the cost reservations and the call
  pools.
- Its `totals` give, for the `expected` and `high` estimates: cost, wall time,
  the binding constraint (the largest lower bound: cell slots, a call pool or the
  longest cell), cost-blocked minutes, pool use and call minutes by model. Cells
  that would not start or would hit their cap are listed and warned about.
- `critical_path` is the chain of cells, each started when the previous one
  finished, that ends last. Missing estimates fall back to the same task and kind
  with another model, then the kind on other tasks; each cell names its match.
- Estimates scale linearly with the proposal budget. A native or OpenEvolve cell's
  wall time scales with ceil(proposals / `cell_model_calls`). The model ignores
  CPU contention between cells.

### Run cells in parallel

| Key | Meaning |
|---|---|
| `concurrency` | Cells at once (default 1) |
| `cell_cost_usd` | Each cell's `budget.cost_usd`; required when `concurrency` > 1, at most `cost_usd` |
| `max_model_calls` | Call slots: an integer (one pool for every model) or `{"default": N, "<provider/model>": M}` |
| `cell_model_calls` | A native cell's `run --concurrency` and the OpenEvolve bridge's (default 2); Shinka makes one call at a time |
| `order` | `manifest` (default) or `longest_first`, which needs `estimates` |
| `estimates` | An estimates file, relative to the manifest |

- **Without `cell_cost_usd`** the runner behaves as before: one cell at a time,
  each with the remaining threshold as its cap.
- **With it**, cells start in order. A cell starts only if observed cost plus the
  caps of the running cells plus its own cap fits under `cost_usd`; otherwise it
  waits for a running cell to finish. Unknown usage stops new cells at once.
  `matrix.json` shows `in_flight` cells and `reserved_cost`.
- A cap is a threshold, not a hard limit: calls already in flight when a cell
  reaches it still count. The plan warns when a cell's estimate exceeds its cap.
- **Identity.** A cell registers its scoring identity before it dispatches, so
  two cells of one task that start together cannot both pass with different
  identities.
- **Call slots.** `max_model_calls` sets `UNIVERSAL_EVOLVE_CALL_SLOTS` for every
  cell (pools under `<out>/call-slots`) and adds it to `evaluation.pass_env` in
  every arm, so judge and classifier calls use the same pools. A call holds a slot
  of its model's pool from just before its process starts until it exits.
- Cells may outnumber the slots: they also evaluate, and Shinka makes one call at
  a time. The limiter, not the cell count, enforces the call limit. Validation
  warns only when `concurrency` × `cell_model_calls` is more than twice the
  proposer model's pool.
- Parallel cells share the host's CPUs. Evaluator timeouts and timing-based
  scores (`kernel-speed`) see the load.
- **Signals.** A signal stops every running cell's process group and waits for
  it. Each stopped cell is measured, its spend counted, and its row recorded as
  `failed: interrupted_cell_not_replayed` with `interrupted: true`. The matrix's
  `interruptions` entry lists the cells. Nothing is replayed on resume.

### What the runner records

- **Before any dispatch**, each cell computes its scoring identity (the evaluation
  identity of the task with the arm's overrides, ignoring `evaluate.promote`) and
  refuses (`evaluation_identity_differs_across_arms`, status `skipped`) if another
  arm of the same task, or of the same replicate for drawn targets, recorded a
  different one. Rows record `scoring_identity`; measures record the run's own
  `evaluation_identity`. Resume a campaign from the same environment: `PATH` is part
  of the frozen evaluation environment.
- **Drawn targets.** A task with a `draw-target.py` (`k-module`, `k-module-6x6`)
  draws its target per replicate: the runner copies the task to `<cell>/task`
  (outside every proposer workspace), runs its `draw-target.py` with the
  replicate's RNG seed (manifest `seed` + replicate), and records
  `target_draw = {seed, target_sha256}`. Every arm of a replicate shares one
  target. These tasks evaluate contained (bubblewrap) in every arm.
- **Proposer policy.** For OpenCode arms other than files mode, the runner installs
   the no-tools wrapper as `OPENCODE_CLI_BIN`. `run.json`'s `proposer_preflight`
  still shows Headless's own read-only invocation; the row's
  `proposer_tool_policy` and `<cell>/proposer-policy.json` record the effective
   policy (deny all tools, MCP, plugins, skills and web search; empty global
   configuration) and the wrapper's SHA-256.
- **Runtime pin.** Install the SDK and separate CLI following [headless.md](../docs/headless.md).
  `matrix.json` records the CLI/SDK and wrapper fingerprints before dispatch. A changed or unrecorded runtime
  blocks new cells; old cells remain measurable. Start a fresh campaign rather than upgrading one in place.
- **Interruptions.** `matrix.json` exists from the start; a signalled campaign
  records `interruptions`. A cell directory that exists without a committed row is
  never replayed: it is measured and its spend counted whatever the threshold or
  unknown-usage state, then labelled `failed: interrupted_cell_not_replayed`.
  A parallel campaign records its stopped cells' rows when it is signalled (see
  above).
- **Statuses.** `completed`, `incomplete` (budget not reached), `failed` (a step
  ran and failed), `timeout` (a step or the cell exceeded its timeout), `skipped`
  (refused before anything ran, such as an unavailable contained runtime), and
  `not_run` (threshold, unknown usage or mock). A native run that drains because
  a candidate reached the task's `target` is `completed`: its best-so-far curve is
  carried forward to the budget and its measures say `stopped_at_target`. Older
  runners recorded it as `incomplete`; the publisher reclassifies such rows
  (`reclassified_at_publication`).
- **Measures** (§17.3) are computed from a read-only view of the run (no recovery,
  projection or lock) and stamped with `measured_with` (package version and
  `benchmark.py` SHA-256): normalized progress π, best-at-budget fitness, AUC,
  valid rate, proposals per improvement, share of functional duplicates, proposer
  tokens per logical proposal, tokens by cost basis, hypervolume and best combined
  score for multi-objective tasks, physical attempts and evaluator launches.
  Proposer effort (packets, notes, bridge and shim calls) and evaluator effort
  (judge and classifier calls) are reported separately. Every measure names its
  reference's kind and source; π above 1 is flagged as `reference_exceeded` and
  listed in the report.
- **Wall time.** Each row records `started` and `wall_seconds` (cell start to
  row commit, including import and report). It is context, not a measure.
- **Calibration.** The report places each baseline arm's median π and AUC
  against the calibration band (π 0.2–0.8 at the proposal budget on
  single-objective tasks; plan §17.4). Multi-objective tasks are context;
  technique arms are left out.

### The OpenCode no-tools wrapper

For `opencode run`, the wrapper starts a private `opencode serve --stdio` on a port
the server chooses, with a random password in its environment (never in an
argument), and connects the CLI only after checking the server is alive, refuses an
unauthenticated request, reports the wrapper's own child PID, loads only the
wrapper's configuration, and lists the requested model. The server gets an empty
`XDG_CONFIG_HOME` (the data directory, which holds V2 logins, is unchanged), no
project or Claude Code configuration, `share: "disabled"`, and deny policies for
`tool.use`, `mcp.use`, `plugin.use`, `skill.use` and `websearch.use`, appended after
any inherited statements so they win. A fixed session title skips OpenCode's
separate title-generation call. Any failed check exits with status 86 before a
prompt is sent; there is no fallback server. Requests to 127.0.0.1 bypass proxies;
the server runs in its own process group, is stopped with the group, and exits when
the wrapper dies. Operator-managed system configuration (`/etc/opencode`) is
outside its control; the wrapper refuses to run when any configuration source
other than its own appears.

`tests/security/test_opencode_no_tools.py` checks this against real OpenCode V2
with zero spend: `UE_OPENCODE_V2_TESTS=1`, a temporary HOME and XDG directories,
and a fake provider on 127.0.0.1 that refuses every request. Its negative control
runs the same configuration without the wrapper and sees tools, global
instructions and a global MCP server.

### Judge and classifier outcomes

Infrastructure failures (Headless unavailable, authentication, timeouts, the
wrapper's refusal) are evaluator `error`s and are retried. An answer that arrives
but breaks its JSON contract (not JSON, not an object, a classifier answer without
a `labels` object keyed by input id, a malformed verdict) is the candidate's
outcome: the judge's gate fails closed and the classifier returns `valid: false`
with feedback. Within a `labels` object, an input without a label or with an
undeclared one counts as wrong and is reported in the feedback and the
`unanswered` metric. Revision 6 made such an answer invalid. With the weaker
classifier, a label count off by one or two made 10 of 33 repeats invalid in the
calibration pilot, and with them the seed and 5 of 10 children. Bare JSON or
exactly one fenced JSON block is accepted.
The judge sees the submission as one JSON string and its instructions are
restated after it. Only the wrapper's refusal before dispatch (exit status 86,
with no usage reported) is recorded as a call that cost nothing; every other
failure without usage is unknown spend.

## One-at-a-time adoption rule (plan §17.4, as implemented)

This command applies the separate five-paired-replicate rule. The current feature-default study instead uses
§17.6's registered factorial/configuration/MO analysis below. One-replicate regressions cannot establish adoption,
but §17.6 does not require five replicates of each individual technique configuration.

`benchmark adopt MATRIX --baseline ARM --technique ARM [--multiobjective |
--capability-default]` and the publisher apply these rules to the pre-registered
task lists only; rows for other tasks are ignored.

- **Single-objective rule** on `strip-packing-75`,
  `function-minimization-10d`, `symbolic-regression-extrapolation`,
  `prompt-classification-12` and `k-module-6x6` (all five required; plan
  revision 7): at least two tasks where the median of π_T − π_v0 over the paired
  replicates is ≥ 0.05 and its 90% bootstrap interval lies above 0; no task whose
  interval lies entirely below 0; on every task the median valid-rate change is no
  worse than −5 points and the median ratio of proposer tokens per logical proposal
  (physical attempts when usage is missing) is at most 1.25.
- **Secondary measure.** Each evaluated single-objective task also reports
  `auc_secondary`: the paired AUC differences, their median and 90% interval, or
  `null` when a replicate has no AUC. It never decides.
- **Multi-objective rule** (Pareto selection) on `budgeted-minimization-10d` and
  `parsimonious-regression-extrapolation` (both required, and both must declare
  objectives): on both, the median hypervolume difference is ≥ 0.02 with its
  interval above 0, no credible regression in the best combined score, and the
  valid-rate and effort conditions.
- **Capability default** (`front-inspirations-off`, `capability_default: true`):
  the technique arm turns front inspirations off. The default is turned off
  (`adopt: true`) if, on either multi-objective task with complete evidence, the
  capability's hypervolume effect (baseline minus technique) has a 90% interval
  entirely below 0. There is no 0.02 threshold; otherwise the default stays on.
- **Eligibility.** At least five replicates per required task, and every replicate
  of both arms must be `completed` with a full logical-proposal budget, measures
  and an equal recorded scoring identity. A failed, timed-out, incomplete, skipped
  or unrun replicate of either arm makes that task ineligible
  (`incomplete_replicates`): survivors are never compared on their own. Mock rows
  and final data never count.
- **Design.** With the campaign's design, a task that either arm does not run is
  `not_in_design`, and only the replicates both arms run are paired (fewer than
  five is `insufficient_live_replicates`). A replicate missing inside the design
  is still `incomplete_replicates`.
- Aggregate `no_regression`, `valid_rate_ok` and `effort_ok` are `null` unless
  every required task was evaluated; each decision carries a generated `reason`.
- **Statistical power.** With five replicates the 90% bootstrap interval of the
  median excludes 0 only when all five paired differences have the same sign: a
  single opposite difference puts more than 5% of resampled medians on the other
  side. So a win needs five positive differences (and a median ≥ the threshold),
  and a credible regression needs five negative ones; for example
  `[-0.2, -0.2, -0.2, -0.2, 0.5]` is not a credible regression. This is the
  pre-registered rule; it is not re-tuned after seeing data.

## The feature-default experiment (plan §17.6)

`design.json` pre-registers the experiment that decides v1 defaults: the features and their settings, the
2^(8−4) resolution-IV screen, the configurations, the multi-objective 2 × 2 block, the engine comparison, the
decision rules and one campaign per model (`github-copilot/gpt-6.1-sol` decides; `github-copilot/gpt-6-luna` is
context). It was written before any technique data; changing it after data exist breaks the pre-registration.

```sh
# A base manifest supplies tasks (paths and references), Headless, work root and authorization.
universal-evolve benchmark design benchmarks/design.json --campaign sol --base base.json --out sol.json
universal-evolve benchmark plan sol.json            # cells, cost, wall time; no model calls
universal-evolve benchmark run sol.json --out sol-matrix
universal-evolve benchmark decide sol-matrix/matrix.json --spec benchmarks/design.json --manifest sol.json
```

- `benchmark design` builds the arms: `v0` (every task, the campaign's baseline replicates), `ff-02`…`ff-16`
  (the screen's non-empty runs; `explore` arms also switch on periodic notes), `cfg-*` (configurations), `mo-*`
  (the multi-objective block) and the engine arms.
- `benchmark decide` fits, per task, a least-squares model of π (and of the valid rate, proposer tokens, cost and
  evaluator launches per proposal) on the features active in each cell plus replicate terms, with 90% Student-t
  intervals, and applies the pre-registered rules (`default_on`, `stays_off`, `recommended`, `not_recommended`,
  `default_turned_off`, `stays_on`, or `insufficient_evidence` when a planned cell did not complete).
- The research arm needs `asta auth login` on the host; `run` refuses it otherwise.
- Keep campaign directories on disk, not in a RAM-backed `/tmp`; each model call starts its own OpenCode server, so
  free memory limits how many cells can run at once.
- Close calibration before collecting feature data; use the final task versions and fresh identities. The 52-cell
  regression is exploratory context, not completion of the planned replicate/design blocks.
- Use `benchmark estimates` on the latest complete matrices and `benchmark plan` on freshly built study manifests
  without dispatch. Failed/unknown first-cohort calls are not baseline timing data. Feature-specific calls and joint
  campaign contention need margins beyond the single-observation estimates.
- Obtain a new explicit study authorization: the prior $60 regression threshold and the sizing values in
  `design.json` are not approval to run this experiment.

## Publishing development evidence

```sh
.venv/bin/python scripts/publish-phase3-evidence.py \
  /tmp/opencode/phase3-development-v2.json \
  /tmp/opencode/phase3-development-v2-matrix/matrix.json \
  --probe-ledger /tmp/opencode/phase3-probes.json [--interrupted "harness timeout"]
```

The publisher writes `DEV_REPORT.md`, `DEV_RESULTS.json` and `adoption.json` from
the campaign's own records. Recorded measures are published as recorded; only
cells without measures are measured (read-only). Spend outside the matrix (model
probes, judge validation) and the operator's total threshold come from the probe
ledger (`universal-evolve/probe-ledger/1`, documented in the script), the matrix
threshold from the manifest, unknown usage from the matrix, its rows and the
ledger, and interruptions from the matrix or `--interrupted REASON`. Decisions
name the arm whose `technique` matches each registration; an arm with several
techniques matches none. Unrun cells are counted against the manifest's design.

## Locked final matrix

`benchmark run --allow-final` needs `phase: final`, five replicates and frozen
(`locked`) decisions. Every task must have a `[final]`. Before any cell, the runner
registers each task's held-out data in a global ledger,
`$XDG_STATE_HOME/universal-evolve/final-ledger.json` (default
`~/.local/state/universal-evolve/`), under two keys: the SHA-256 of the final inputs
and `task@dataset_version`; the full final identity is recorded too. A key already
held by another campaign directory, another manifest, or a completed campaign is
refused (`final_dataset_already_used_by_another_campaign`), whatever `--out` is
used. During the campaign the report is `FINAL_REPORT.in-progress.md`, so an
interrupted campaign resumes in the same directory with the same manifest;
`FINAL_REPORT.md` is written, and the ledger entries completed, only when the
matrix finishes. Interrupted final cells are never replayed. New final data needs
a new `dataset_version` (§17.5). The locked final matrix has **not run**. Do not
finalize development runs for adoption.

## History

The first authorized development campaign (10 proposals per cell, one replicate,
$19 matrix threshold within a $20 operator threshold; model
`github-copilot/gpt-6.1-sol#high`, judge `github-copilot/kimi-k3#max`) hit the
harness's one-hour timeout after five recorded cells and was not restarted; it
reported $2.656632 known spend including probes plus one call of unknown cost. Its
cells were produced before the Phase 3 review fixes (plan revision 6), so it is
superseded, not extended.

The revision-6 development campaign ran on 2026-12-13 under a new $30 operator
authorization: the four baseline arms × seven tasks × one replicate, 10 proposals
per cell, a $28.50 matrix threshold, the same proposer model through the no-tools
wrapper, re-prepared tasks, and the live judge validation as its only probe
($0.077847). All 28 cells were recorded and nothing was interrupted; reported
cost was $9.278477 in the matrix, $9.356324 with the probe, and no usage was
unknown. [DEV_REPORT.md](DEV_REPORT.md), [DEV_RESULTS.json](DEV_RESULTS.json) and
[adoption.json](adoption.json) are its published records. Seven cells were skipped
before anything ran: every native-files cell (no Docker daemon on the host) and the
Shinka export of the prompt task (Shinka takes one program file; the runner of that
campaign recorded this refusal as a failed command, and the publisher reports it
as `unsupported_by_engine`, saying so in `reclassified_at_publication`).

What the campaign shows, as exploratory one-replicate evidence:

- `circle-packing-26`, `function-minimization` and `symbolic-regression` saturate:
  every arm reaches π ≥ 0.999 within 10 proposals. With this model they cannot
  show a technique's 0.05 gain at this budget.
- `prompt-classification` cannot discriminate at all: the seed prompt already
  scores accuracy 1 on the development set, so π is undefined.
- `k-module`, `budgeted-minimization` and `parsimonious-regression` separate the
  arms, but one replicate is anecdote, not a ranking.
- Every technique decision is `insufficient_evidence`; no default changed.
- Its adoption decisions use the revision-6 task lists; they are kept as
  published.

### Revision 7 (2026-12-13 and 14, same $30 authorization)

**Packet fix check.** After native packets began to show every shown candidate's
score, outcome and feedback, `k-module` (4 × 5, the task of the revision-6 matrix)
ran 5 replicates with the same targets (manifest seed 0):

- [packet-fix-check/](packet-fix-check/): core v0 in message mode, OpenEvolve and
  Shinka ($1.327369);
- [packet-fix-control/](packet-fix-control/): core v0 with the pre-fix packet
  renderer, from a copy of the package with only that change reverted ($0.331703).

| Arm | π per replicate | Median π | Median AUC |
|---|---|---:|---:|
| core v0, pre-fix | 0.33, 0, 0, 0.25, 0 | 0 | 0 |
| core v0 | 1, 0.33, 1, 0.75, 0.33 | 0.75 | 0.4 |
| OpenEvolve | 0.67, 0, 0, 0.5, 0 | 0 | 0 |
| Shinka | 0.67, 0.67, 0, 0.25, 0.33 | 0.33 | 0.067 |

Paired against the control, the fix gained a median π of 0.5 (90% bootstrap
interval [0.33, 1.0], all five differences positive) and an AUC of 0.175, with
8% more proposer tokens per proposal and no change in valid rate. Replicate 2 of
core v0 found the target at its fourth proposal and stopped there; the runner of
that campaign recorded it as `incomplete`, and the publisher reclassifies it
(`stopped_at_target`). This is exploratory evidence about a v0 fix, not a technique
decision.

**Calibration pilots** ([calibration/](calibration/)), one replicate, 10 proposals:

- `pilot-0` ($0.425953): stopped after its first cell. A classifier answer with
  one label too few or too many invalidated the whole repeat, and with it the seed.
- `pilot-1` ($8.398933 in the matrix, $0.662267 of bridge calls in the
  interrupted OpenEvolve circle-packing cell, and one killed call of unknown cost):
  three arms on the revision-7 suite. It was stopped after core v0 saturated
  `circle-packing-rect-32`; OpenEvolve's first child had reached the reference too.
  OpenEvolve's bridge answers the calls already in flight when a campaign stops.
- `repilot-1` ($0.714729): core v0 on the log-scored regression task and on the
  prompt task with 240 messages, still in label order.
- `repilot-2` ($0.413287): core v0 on the prompt task with shuffled messages and
  a classifier parse that tolerates trailing text.
- Classifier probes outside any matrix (about $0.05, all usage reported) found
  the label-ordered inputs and the trailing brace.

Plan revision 7, Appendix H, lists the results: four single-objective tasks are
in the band, and `circle-packing-rect-32` is not.

**Second batch** (the operator kept `circle-packing-rect-32` as a smoke and
comparison task and asked for a fifth constructive task, `gpt-6-luna` runs and a
cheaper experiment):

- `pilot-2-sol` ($2.176323): `strip-packing-50` with Sol, above the band
  (core v0 π 0.97, OpenEvolve 0.84). Its Shinka cell and the prompt cell were not
  admitted under the per-cell cost caps.
- `pilot-2-luna` ($1.026825 plus one failed classifier call of unknown cost):
  every task with `gpt-6-luna`, three arms, 23 cells.
- `repilot-3` ($0.470834): the prompt task with its screening stage, π 0.32.
- `pilot-3-strip75` ($1.930748): `strip-packing-75`, core v0 π 0.45 and
  OpenEvolve 0.39, in band.
- A parallel-call probe outside any matrix ($0.0795).

Known spend under the $30 authorization is $27.36 plus two calls of unknown
cost.

Banking77 provenance is in the generated `banking77/provenance.json` and
[BANKING77.md](BANKING77.md). Keep final examples outside proposer context.
