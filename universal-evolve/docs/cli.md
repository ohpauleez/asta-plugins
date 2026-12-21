# CLI reference

This reference covers the commands in the current Phases 0–3 build. Plan §11 lists the full target surface; the
differences are at the end.

## Conventions

- **Output.** Every command prints JSON on stdout, whether or not `--json` is given. The exceptions are:
  - `lineage` and `products`, which print JSONL or CSV;
  - `--version` and `--help`.
- **Errors.** With `--json`, an error prints `{"code": N, "reason": "…"}` on stdout. Without it, the error goes to
  stderr as `Error: …`. Either way the process exits with the code.
- **Arguments.** `RUN` is a run directory, and `TASK` is a task directory or its `evolve.toml`. Durations are
  written `<int><unit>`, with unit `ms`, `s`, `m` or `h`.
- **Recovery and projections.** Every command that opens a run first recovers it: it expires leases, reclaims
  stale claims and moves orphaned content aside. It then appends any new events and changed documents to the
  projections.

## Commands

### Tasks

| Command | Purpose |
|---|---|
| `--version` | Print the version (needed by the Asta passthrough) |
| `doctor [--task TASK]` | Report the Python version, platform, runtime paths and authoritative bundled reference pins. Phase 3 functionality is reported with acceptance still pending. It does not test containment or invoke agents; `start` runs the real preflight. With `--task`, it also reports whether the literature command of `search.research` is on `PATH` and, for Asta, logged in (`asta auth status`); it makes no search |
| `schema KIND [--example]` | Print a self-contained JSON Schema, or with `--example` a valid example document. `KIND` is one of: `task`, `run-config`, `proposer-config`, `export-options`, `result`, `response`, `usage`, `packet`, `candidate`, `packet-row`, `event`, `product`, `note`, `run`, `best`, `final`, `validation`, `export-manifest`, `import-manifest`, `doctor` |
| `init DIR [--template T] [--language L]` | Write a synthetic scaffold with a seed and a negative control. `T` is `python-function` (default), `external` (`L` is `c`, the default, `rust`, `go` or `java`), `prompt` or `model-discovery` |
| `validate TASK [--negative DIR]… [--trap LABEL=DIR]… [--repeats N] [--max-launches N] [--profile P] [--adversarial]` | Evaluate the seeds, controls and traps without a run, and check the `[final]` configuration without running it. `--adversarial` adds six canned attacks, through a hook for the candidate's language (Python, C, Rust, Go or Java; prompt tasks have no code to attack, and other tasks report `unsupported_task`). Writes `TASK/validation.json` and exits 3 on failure |
| `eval-once TASK CANDIDATE_DIR --out DIR [--set KEY=VALUE]… [--restore-protected] [--expect-identity HASH] [--rng-seed N] [--candidate-id ID]` | Run the full development plan for one candidate (`DIR` must be empty; relative output paths are resolved before subprocess launch). `--restore-protected` restores (or rejects, as `out_of_region`) edits outside the editable regions, as `tell` does. `--expect-identity` exits 6 if the evaluation identity is any other. Explicit fitting-seed controls support matched native/exported replays; defaults remain RNG basis 0 and candidate ID `c-000001`. The output includes `candidate_identity` and `evaluation_seed_basis`. Versioned symbolic tasks explicitly use their own fixed per-law fitter schedule; engine seed semantics for other tasks are unchanged |

### Runs

| Command | Purpose |
|---|---|
| `start TASK [--run DIR] [--rng-seed N] [--seed-candidate DIR]… [--set KEY=VALUE]… [--evaluation-profile cooperative\|contained] [--runtime bwrap\|podman\|docker] [--work-root DIR] [--allow-project-work-root] [--headless BIN]` | Freeze the task and the launch environment, and evaluate every seed. `--set` values are TOML, so quote strings: `--set 'evaluation.profile="contained"'`. Exits 5 with `seed_error` if the evaluator itself failed on a seed. With `search.init.diverse_seeds` (Headless with `budget.cost_usd > 0`), it preflights the proposer before the run exists, prints the route on stderr, then makes the diverse-seed calls through `--headless`; a failed call is recorded (`auxiliary_failed`) and skipped |
| `ask RUN [--n K] [--mode files\|message]` | Issue up to `K` leased packets. If only some can be issued, the output lists them plus an `unfilled` error. A drained run refuses with exit 4 and a reason such as `proposals_limit` |
| `tell RUN PACKET [--message-file FILE] [--usage FILE] [--proposer JSON] [--no-wait]` | Submit a workspace response, or the message in `FILE`, then evaluate it and commit the outcome. Afterwards, also evaluates claims a crashed command left behind. `--usage` takes a `universal-evolve/usage/1` file. `--proposer` takes metadata only (`kind`, `agent`, `model`, `effort`, `mode`, `harness_version`). `--no-wait` leaves the evaluation to `work` |
| `renew RUN PACKET [--by DURATION]` | Keep a lease until at least `DURATION` from now (default `30m`). Renewal never shortens a lease and never stacks, so a retried `renew` is harmless; also while draining |
| `abandon RUN PACKET` | Give up a leased packet. Its proposal is not refunded |
| `inject RUN DIR [--island N] [--note-file FILE] [--no-wait]` | Evaluate an external candidate. `DIR` must hold exactly the candidate paths. Uses one proposal |
| `note add RUN FILE [--author TEXT] [--usage FILE] [--research-step]` | Add an immutable research note (UTF-8, at most 64 KiB). `--research-step` records the note as completing a stagnation research step (updating `research_steps`, clearing `research_due` for the current episode, refusing a second step in the same episode, and enforcing `search.research.max_steps`) |
| `note list RUN` | List the notes, with their content |
| `work RUN [--follow] [--workers N]` | Evaluate claims that have no owner: `--no-wait` tells, claims reclaimed after a crash, and unfinished seeds. `--follow` repeats until the run is stopped, sealed or failed. `--workers N` shares the work among N processes; launches still never exceed `evaluate.workers` across all of them |
| `run RUN [--proposer headless\|command] [--agent A] [--model M] [--effort E] [--mode files\|message] [--profile cooperative\|contained] [--billing subscription\|api\|auto] [--concurrency N] [--trust-local] [--no-cost-limit] [--headless BIN]` | Unattended loop with preflight, one run lock, lease renewal, bounded permanently counted physical attempts and durable usage. A run started in-session needs `--proposer`; nothing is chosen for you. A Headless run needs `budget.cost_usd > 0` (set it with `start --set` or `extend --cost-usd`) or `--no-cost-limit`. Headless defaults: message mode, concurrency 2; the SDK when installed, the CLI otherwise. Prints the agent, resolved model and limits on stderr before the first call. Writes the effective proposer to `proposer.toml`; `run.toml` stays as frozen. A packet too large for the prompt is skipped; after 10 in a row the runner exits 12. Resumes managed leases after a crash, including a draining run. Runner failures other than limits, cost and operator stops cancel the running calls (still counted), leave the run as a crash would and exit non-zero, so a later `run` resumes it. The command proposer's argv and optional usage_file are configured in the task. Never implicitly permits paid fallback or host files-mode tools. With `search.research`, a Headless run first checks the literature command (on `PATH`; for Asta, logged in; exit 7 otherwise), then makes a research step when progress stalls: a query call, a literature search (an attempt of kind `literature`, usage `not_applicable`) and a note call, which adds a note with author `research`. A failed step is a `research_failed` event, and the run carries on |
| `self-check RUN PACKET` | Run the task's explicitly public self_check command in the leased workspace, for cooperative packets only (the packet's own proposer profile decides). `{candidate}` refers to response/files and `{workspace}` to the workspace. Uses no ranking launches and never changes fitness |
| `stop RUN [--wait]` | Stop the run, also from `draining`. `--wait` blocks until it is `stopped`; leased packets and running evaluations are cancelled after `budget.stop_grace` |
| `extend RUN [--proposals [+]N] [--evaluations [+]N] [--wall [+]DURATION] [--cost-usd X]` | Raise limits; `+` adds to the current value. Lowering a limit is refused. A run drained or stopped by the limit that was raised becomes `active` again |

### Results

| Command | Purpose |
|---|---|
| `status RUN [--brief]` | The `run.json` view: status and stop reason, budgets, funnel (including `research_steps`, `literature_calls` and `research_notes`), best, stagnation, `research_due` (once per stagnation episode, at most `search.research.max_steps` times), `pending_evaluations`, usage, `warnings` (for example cost reported under bases that `budget.cost_bases` does not count), verification of the best candidate |
| `best RUN [--k N \| --front] [--distinct-fingerprints] [--out DIR]` | The top `N` ranked candidates, or the Pareto front of a multi-objective task. `--distinct-fingerprints` keeps at most one candidate per non-null behaviour fingerprint. `--out` copies the files of exactly one candidate to a new `DIR`. Conflicting selectors exit 2 |
| `lineage RUN [--format jsonl\|csv] [--include-private] [--spreadsheet-safe]` | Every candidate row, current state (seeds, injections, and proposals that reached candidate creation). `private` metrics only with `--include-private` |
| `packets RUN [--format jsonl\|csv] [--include-private] [--include-auxiliary] [--spreadsheet-safe]` | Every issued packet, left-joined with candidate outcomes and packet usage/attempts — including pre-candidate failures (`parse_failed`, `out_of_region`, `unsafe_response`, `lease_expired`, `abandoned`, `cancelled`) so proposal-level analyses have an unbiased denominator. Unknown in-session attempts, partial token totals, and mixed-basis costs remain `null` (with `proposer_cost_by_basis` and per-component token columns preserved). `--include-auxiliary` appends non-packet auxiliary attempts (`search.research`, periodic notes, diverse seeds) and unattached usage records (evaluator model calls, note usage) so costs reconcile 100% with `run.json.usage.cost_by_basis` |
| `products RUN [--key PREFIX] [--format jsonl\|csv]` | The product catalogue |
| `report RUN [--plot]` | Write `report.md` (best and worst instances of the best candidate, the best-so-far curve in commit order, timing and environment), `curve.json`, `index.md` and `manifest.json`. `--plot` also draws `best-so-far.png`; it needs matplotlib (`pip install 'universal-evolve[plot]'`) and exits 2 without it |
| `record sync RUN [--rebuild]` | Catch the projections up. `--rebuild` rewrites them from the event log, one row per key, and records a `projection_rebuilt` event |

### Other engines

| Command | Purpose |
|---|---|
| `export TASK --to openevolve --out DIR [--llm L] [--agent A] [--model M] [--effort E] [--billing B] [--profile P] [--rng-seed N] [--set KEY=VALUE]… [--mo-features] [--no-cost-limit]` | Write a directory OpenEvolve (pinned commit `e833158b`) runs as is: seeds, an evaluator that calls `eval-once`, `config.yaml`, `run.sh` and `export.json`. `L` is `headless` (the default: OpenEvolve's manual mode, answered by the bridge), `claude_code`, `copilot_cli`, `codex_app_server` or `openai`. With `--llm headless`, a task without `budget.cost_usd > 0` exits 7 unless `--no-cost-limit`. `--mo-features` makes a multi-objective task's objectives MAP-Elites feature dimensions; a child that is not ranked then carries each objective's worst bound, which `import` ignores. Every evaluation, including a failed one, appends its evaluator usage to `evaluation-usage.jsonl`. Exits 3 for tasks it cannot export (`kind = "files"`), and 7 for a Headless combination §7.3 forbids |
| `export TASK --to shinkaevolve --out DIR --model M [--agent A] [--effort E] [--billing B] [--profile P] [--set KEY=VALUE]… [--headless BIN] [--shinka-max-api-costs X] [--no-cost-limit]` | Write a pinned Shinka (`9de6a246`) CLI task: `initial.<ext>`, a self-contained `evaluate.py`, `shinka.yaml`, the shim policy `shim.toml`, `run.sh` and `export.json`. N proposals become N + 1 generations (Shinka counts the seed); `search.islands` becomes `db.num_islands`; `evaluation.pass_env` becomes `job.eval_env_passthrough`; Shinka's Headless timeout is the proposer timeout + 305 s. The model must be pinned (exit 2). Without `budget.cost_usd > 0` it exits 7 unless `--no-cost-limit`. Exits 3 for prompt, multi-file and multi-seed candidates, unsupported extensions, `--mo-features`, and Claude with `--billing api`. `--shinka-max-api-costs` is Shinka's own cap, not the engine threshold |
| `bridge openevolve OUTPUT [--export DIR] [--agent …] [--model …] [--effort …] [--profile …] [--billing …] [--timeout D] [--concurrency N] [--attempts N] [--max-prompt-bytes N] [--cost-usd X] [--cost-bases LIST] [--pid PID] [--idle D] [--work-root DIR] [--headless BIN] [--trust-local] [--no-cost-limit] [--check]` | Answer OpenEvolve's manual-mode queue in `OUTPUT` through Headless. Settings default to the export's. Refuses to spend (exit 7) without a cost threshold or `--no-cost-limit`. `--check` runs only the preflight (exit 7 on failure). Writes `bridge.json`, `bridge-usage.jsonl` and `bridge-events.jsonl` into `OUTPUT`. Stops on SIGTERM or SIGINT, when `--pid` exits (checked before each dispatch) or after `--idle`: it dispatches nothing more and cancels the calls in flight (SIGTERM, then SIGKILL after 3 s). A cancelled call keeps its usage row (`missing` unless Headless reported usage) and gets no answer. The final `stopped` event names the `reason`: `signal`, `watched_process_exited` or `idle` |
| `import --from openevolve\|shinkaevolve DIR --run RUN [--task TASK]` | Turn an OpenEvolve or Shinka run of an export into a run record that can be inspected, finalized or verified, and forked, but not resumed. Writes `RUN/import.json`. Exits 3 if `DIR` is not an export, `--task` names another task, or a multi-objective import lacks objectives; a failed import leaves nothing behind. The Shinka import drops island copies, takes outcomes from the stored evaluations, gives every generation without a recorded call a `missing` usage record, and marks history incomplete on gaps, unjoined calls, unpinned routes or unsafe files |
| `shim headless --policy FILE -- ARGV…` | Run one Shinka Headless call under the export's policy: the pinned route only (exit 7), a fresh workspace, billing, the prompt limit (exit 12) and the cost threshold (exit 4), Headless in its own session (exit 124 on its deadline, 128 + signal when cancelled, 75 when too little of Shinka's timeout is left). Writes `usage-sidecar.jsonl` |

### Finalization

| Command | Purpose |
|---|---|
| `finalize RUN [--k N \| --front] [--distinct-fingerprints]` | Seal the run, then evaluate the top `N`, or the Pareto front, with `[final]`; the selection is made inside the sealing transaction. `--distinct-fingerprints` skips functional duplicates during top-`N` selection. Needs a stopped, quiescent run. Exits 3 if no candidate is ranked, 2 for conflicting selectors |
| `verify RUN [--k N \| --front \| --candidate ID… \| --products] [--distinct-fingerprints]` | Only for `final.kind = "verify"`. Re-verify candidates without sealing and without changing the ranking. `--distinct-fingerprints` skips functional duplicates during top-`N` selection. Exits 2 for conflicting selectors |
| `fork RUN --run DIR [--k N] [--rng-seed N] [--set KEY=VALUE]…` | Start a new run seeded with the top `N`, carrying held-out exposure forward. `--set` applies must-understand TOML overrides (for example, pointing `[final]` at a new `dataset_version`) and validates inherited seed files against the effective `candidate` contract before creating `DIR` |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK, including a replayed `tell` |
| 1 | Unexpected error, or an operating-system error |
| 2 | Usage error |
| 3 | Validation failed, invalid configuration, or a path that is not a run |
| 4 | A budget or limit was reached (the reason names it: `proposals_limit`, `evaluations_limit`, `wall_limit`, …) |
| 5 | Evaluator infrastructure error, or a runtime unavailable (including `seed_error` at `start`) |
| 6 | The evaluation identity changed |
| 7 | Proposer or capability preflight failed, an in-session run without `--proposer`, or a Headless run without a cost threshold or `--no-cost-limit` |
| 8 | Another `run` process holds the run lock |
| 9 | Packet in progress, or a claim owned elsewhere |
| 10 | The run is in the wrong state for the operation (stopping, stopped, sealed or failed), or no parent could be chosen |
| 11 | Unknown packet, or the lease is not held |
| 12 | Packet too large (`run`: 10 consecutive packets) |

## Differences from plan §11

**Phase 3 additions** (the export, import, shim, `--front` and `--no-cost-limit` rows are above):

- `init DIR --objectives N` scaffolds 2–4 distinct declared objectives for the `python-function` and
  `model-discovery` templates (exit 3, writing nothing, for `external` and `prompt`). Ranking is computed by the
  engine.
- `benchmark run MANIFEST --out DIR [--allow-final]` runs an arm × task × replicate campaign. Live calls require
  `authorize: true`; mock mode is a zero-dispatch planning matrix. Arms may set only registered technique switches,
  and every arm of a task must share the scoring identity. Existing cells are measured and never replayed; missing
  usage or the cumulative threshold stops further spending. `--allow-final` additionally requires a final manifest
  with five replicates and frozen decisions; a global ledger refuses a second run of the same final data.
- Manifest keys for parallel campaigns (`benchmarks/README.md`):
  - `concurrency` cells at once, each capped at `cell_cost_usd` (required above 1). A cell starts only if observed
    cost, the running cells' caps and its own cap fit under `cost_usd`.
  - `max_model_calls` call slots, one pool or one per model, shared by proposers and evaluators.
  - `cell_model_calls` (a native cell's `run --concurrency` and the OpenEvolve bridge's), and `order:
    "longest_first"` with an `estimates` file.
  - A signal stops, measures and records every running cell.
- Arms may name several techniques (`techniques`), add per-task switches (`set_by_task`) and run a subset of the
  tasks and replicates (`tasks`, `replicates`). Rows record `features`, `model` and `effort`.
- `benchmark plan MANIFEST [--estimates FILE]` lists the cells in start order and checks that their configurations
  load. With estimates, it simulates the schedule: cost, wall time, the binding constraint, call minutes by model and
  the critical path. It makes no model call.
- `benchmark estimates MATRIX… [--manifest FILE]… [--out FILE]` derives per task × arm kind × model estimates of
  cost, wall minutes and model-call minutes per logical proposal from recorded campaigns.
- `benchmark design SPEC --campaign NAME --base MANIFEST --out FILE` writes one campaign's manifest from the
  pre-registered feature-default experiment (§17.6, `benchmarks/design.json`); the base supplies tasks, Headless,
  work root and authorization.
- `benchmark decide MATRIX --spec SPEC --manifest FILE` applies the §17.6 rules to the deciding campaign's records:
  per-task least squares on the active features with 90% Student-t intervals. A task whose planned cells did not
  all complete makes the decisions that need it `insufficient_evidence`.
- `benchmark adopt MATRIX --baseline ARM --technique ARM [--multiobjective | --capability-default]` applies the
  pre-registered §17.4 rule to the pre-registered task lists: the single-objective rule, the multi-objective rule
  (Pareto selection), or the either-task switch-off rule for a capability that is on by default (front
  inspirations). Fewer than five complete paired replicates per required task are `insufficient_evidence`.
  Single-objective decisions also report the AUC difference as a secondary measure that never decides. A task that
  either arm does not run by design is `not_in_design`.
- The benchmark report places each baseline arm against the calibration band (median π 0.2–0.8) and records each
  cell's wall time.
- `scripts/publish-phase3-evidence.py MANIFEST MATRIX [--probe-ledger FILE] [--interrupted REASON]` writes
  `DEV_REPORT.md`, `DEV_RESULTS.json` and `adoption.json` from the campaign's own records, without model calls.

**Implemented differently:**

- `tell --usage` and `note add --usage` take a file rather than inline JSON.
- Output is always JSON.
