# CLI reference

This reference covers the commands in the current Phase 0 build. Plan §11 lists the full target surface; the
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
| `doctor` | Report the Python version, platform and which runtimes are on `PATH`. It does not test containment; `start` runs the real preflight |
| `schema KIND [--example]` | Print a self-contained JSON Schema, or with `--example` a valid example document. `KIND` is one of: `task`, `run-config`, `proposer-config`, `export-options`, `result`, `response`, `usage`, `packet`, `candidate`, `packet-row`, `event`, `product`, `note`, `run`, `best`, `final`, `validation`, `export-manifest`, `import-manifest`, `doctor` |
| `init DIR [--template T] [--language L]` | Write a synthetic scaffold with a seed and a negative control. `T` is `python-function` (default), `external` (`L` is `c`, the default, `rust`, `go` or `java`), `prompt` or `model-discovery` |
| `validate TASK [--negative DIR]… [--trap LABEL=DIR]… [--repeats N] [--max-launches N] [--profile P] [--adversarial]` | Evaluate the seeds, controls and traps without a run, and check the `[final]` configuration without running it. `--adversarial` adds six canned attacks, through a hook for the candidate's language (Python, C, Rust, Go or Java; prompt tasks have no code to attack, and other tasks report `unsupported_task`). Writes `TASK/validation.json` and exits 3 on failure |
| `eval-once TASK CANDIDATE_DIR --out DIR [--set KEY=VALUE]… [--restore-protected] [--expect-identity HASH]` | Run the full development plan for one candidate (`DIR` must be empty). `--restore-protected` restores (or rejects, as `out_of_region`) edits outside the editable regions, as `tell` does. `--expect-identity` exits 6 if the evaluation identity is any other. The output includes the evaluated `candidate_identity` |

### Runs

| Command | Purpose |
|---|---|
| `start TASK [--run DIR] [--rng-seed N] [--seed-candidate DIR]… [--set KEY=VALUE]… [--evaluation-profile cooperative\|contained] [--runtime bwrap\|podman\|docker] [--work-root DIR] [--allow-project-work-root]` | Freeze the task and the launch environment, and evaluate every seed. `--set` values are TOML, so quote strings: `--set 'evaluation.profile="contained"'`. Exits 5 with `seed_error` if the evaluator itself failed on a seed |
| `ask RUN [--n K] [--mode files\|message]` | Issue up to `K` leased packets. If only some can be issued, the output lists them plus an `unfilled` error. A drained run refuses with exit 4 and a reason such as `proposals_limit` |
| `tell RUN PACKET [--message-file FILE] [--usage FILE] [--proposer JSON] [--no-wait]` | Submit a workspace response, or the message in `FILE`, then evaluate it and commit the outcome. Afterwards, also evaluates claims a crashed command left behind. `--usage` takes a `universal-evolve/usage/1` file. `--proposer` takes metadata only (`kind`, `agent`, `model`, `effort`, `mode`, `harness_version`). `--no-wait` leaves the evaluation to `work` |
| `renew RUN PACKET [--by DURATION]` | Extend a lease (default `30m`, added to the current expiry); also while draining |
| `abandon RUN PACKET` | Give up a leased packet. Its proposal is not refunded |
| `inject RUN DIR [--island N] [--note-file FILE] [--no-wait]` | Evaluate an external candidate. `DIR` must hold exactly the candidate paths. Uses one proposal |
| `note add RUN FILE [--author TEXT] [--usage FILE]` | Add an immutable research note (UTF-8, at most 64 KiB) |
| `note list RUN` | List the notes, with their content |
| `work RUN [--follow] [--workers N]` | Evaluate claims that have no owner: `--no-wait` tells, claims reclaimed after a crash, and unfinished seeds. `--follow` repeats until the run is stopped, sealed or failed. `--workers N` shares the work among N processes; launches still never exceed `evaluate.workers` across all of them |
| `stop RUN [--wait]` | Stop the run, also from `draining`. `--wait` blocks until it is `stopped`; leased packets and running evaluations are cancelled after `budget.stop_grace` |
| `extend RUN [--proposals [+]N] [--evaluations [+]N] [--wall [+]DURATION] [--cost-usd X]` | Raise limits; `+` adds to the current value. Lowering a limit is refused. A run drained or stopped by the limit that was raised becomes `active` again |

### Results

| Command | Purpose |
|---|---|
| `status RUN [--brief]` | The `run.json` view: status and stop reason, budgets, funnel, best, stagnation, `research_due`, `pending_evaluations`, usage, verification of the best candidate |
| `best RUN [--k N] [--out DIR]` | The top `N` ranked candidates. `--out` copies the files of exactly one candidate to a new `DIR` |
| `lineage RUN [--format jsonl\|csv] [--include-private] [--spreadsheet-safe]` | Every candidate row, current state. `private` metrics only with `--include-private` |
| `products RUN [--key PREFIX] [--format jsonl\|csv]` | The product catalogue |
| `report RUN [--plot]` | Write `report.md` (best and worst instances of the best candidate, the best-so-far curve in commit order, timing and environment), `curve.json`, `index.md` and `manifest.json`. `--plot` also draws `best-so-far.png`; it needs matplotlib (`pip install 'universal-evolve[plot]'`) and exits 2 without it |
| `record sync RUN [--rebuild]` | Catch the projections up. `--rebuild` rewrites them from the event log, one row per key, and records a `projection_rebuilt` event |

### Other engines

| Command | Purpose |
|---|---|
| `export TASK --to openevolve --out DIR [--llm L] [--agent A] [--model M] [--effort E] [--billing B] [--profile P] [--rng-seed N] [--set KEY=VALUE]…` | Write a directory OpenEvolve (pinned commit `e833158b`) runs as is: seeds, an evaluator that calls `eval-once`, `config.yaml`, `run.sh` and `export.json`. `L` is `headless` (the default: OpenEvolve's manual mode, answered by the bridge), `claude_code`, `copilot_cli`, `codex_app_server` or `openai`. Exits 3 for tasks it cannot export (`kind = "files"`, multi-objective), and 7 for a Headless combination §7.3 forbids |
| `bridge openevolve OUTPUT [--export DIR] [--agent …] [--model …] [--effort …] [--profile …] [--billing …] [--timeout D] [--concurrency N] [--attempts N] [--max-prompt-bytes N] [--cost-usd X] [--cost-bases LIST] [--pid PID] [--idle D] [--work-root DIR] [--headless BIN] [--trust-local] [--check]` | Answer OpenEvolve's manual-mode queue in `OUTPUT` through Headless. Settings default to the export's. `--check` runs only the preflight (exit 7 on failure). Writes `bridge.json`, `bridge-usage.jsonl` and `bridge-events.jsonl` into `OUTPUT` |
| `import --from openevolve DIR --run RUN [--task TASK]` | Turn an OpenEvolve run of an export (`DIR` is the export or its `openevolve_output`) into a run record that can be inspected, finalized or verified, and forked, but not resumed. Writes `RUN/import.json`. Exits 3 if `DIR` is not an export |

### Finalization

| Command | Purpose |
|---|---|
| `finalize RUN [--k N]` | Seal the run, then evaluate the top `N` with `[final]`. Needs a stopped, quiescent run. Exits 3 if no candidate is ranked |
| `verify RUN [--k N] [--candidate ID]… [--products]` | Only for `final.kind = "verify"`. Re-verify candidates without sealing and without changing the ranking |
| `fork RUN --run DIR [--k N] [--rng-seed N]` | Start a new run seeded with the top `N`, carrying held-out exposure forward |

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
| 7 | Proposer or capability preflight failed (any proposer other than in-session) |
| 8 | Run locked (reserved for `run`, which does not exist yet) |
| 9 | Packet in progress, or a claim owned elsewhere |
| 10 | The run is in the wrong state for the operation (stopping, stopped, sealed or failed), or no parent could be chosen |
| 11 | Unknown packet, or the lease is not held |
| 12 | Packet too large |

## Differences from plan §11

**Not implemented yet:**

- `run` and `self-check`;
- `export --to shinkaevolve`, `import --from shinkaevolve` and `shim`;
- the `--front` flags of `best`, `finalize` and `verify`;
- `init --objectives`.

**Implemented differently:**

- `tell --usage` and `note add --usage` take a file rather than inline JSON.
- Output is always JSON.
