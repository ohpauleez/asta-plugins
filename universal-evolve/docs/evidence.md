# Evidence and release blockers

## Status

**Phases 0 and 1 are implemented but not accepted.** Phase 0's acceptance still needs an independent review of the
models (0.2), Docker and systemd-scope runs (0.5), and a hosted CI run. Phase 1 (OpenEvolve export, bridge and
import) passes its tests against OpenEvolve at the pinned commit, and its live smoke ran with OpenCode; the Claude
smoke has not run, because Claude Code is not installed on the test host. The table at the end lists every open
obligation. Nothing has been released:

- no engine release, hosted repository or PyPI package;
- no Asta passthrough or marketplace bundle;
- no benchmark or technique-adoption decision.

**Live model calls:** only the Phase 1.5 smoke and comparison, through OpenCode on the operator's GitHub Copilot
subscription (`github-copilot/gpt-6-luna`, plus one `claude-haiku-5.5` probe). They cost $0.29 in total as OpenCode
reported it, against the operator's cap of $15. See [openevolve-comparison.md](openevolve-comparison.md).

Decisions the operator made for this milestone:

- the package lives in `asta-plugins/universal-evolve/` until its first release, then moves to its own repository
  (plan D1);
- Phase 0 comes first;
- the contained profile prefers bubblewrap, then Podman, then Docker;
- Phase 1.5 runs with OpenCode only, at most 20 iterations, under a $15 cap; Claude is deferred.

The package does not depend on Asta. [spec.md](spec.md) is the normative target, generated verbatim from sections
4–10 of plan revision 4. Revision 4 amends the contract after the implementation review of 2026-12-11
(`evolve_implementation_review.md` in asta-plugins); plan Appendix E maps every finding to its resolution, and every
fix has a regression test.

## What is implemented

- **Formats.**
  - Closed configuration schemas and open record schemas, all printable with `schema`, each with a golden example
    (`schema KIND --example`).
  - Strict UTF-8, finite numbers and path rules.
  - Candidate identities computed from exact bytes.
- **Store.**
  - SQLite in WAL mode with `synchronous=FULL`, and immediate transactions.
  - Events with field-level patches and domain events; usage records as documents of their own.
  - A cached state caught up from new events, and copy-on-write transactions, so a transaction costs what it
    touches.
  - Proposal budget consumed permanently at issue; issuance only while every leased packet stays evaluable.
  - Draining on limits, stopping with a grace period, extending a limit.
  - Fenced claims, recovery from dead, silent or cancelled owners, and orphaned claims finished by the next `tell`.
  - `start` creates the run directory atomically, so of two concurrent starts on one path exactly one proceeds.
- **Responses and packets.**
  - Files mode and message mode, including a lone fenced JSON reply.
  - Reads through directory descriptors, without following links, so a swapped directory cannot redirect them.
  - Protected regions restored or rejected, for proposals and injections alike.
  - Edits that must match exactly once, nested fences, and recorded ignored files.
  - Packets carry a diff of what the parent changed from its own parent, and the parent's visible artifacts.
- **Selection.**
  - Deterministic v0 islands, operators, repair pool, inspirations (more than three when configured) and
    migration, with a fallback to repairing the seeds.
  - Each packet records the `decision_state_seq` it was decided from, so its selection can be recomputed.
- **Research inputs.** Several seeds (sharing protected bytes, duplicates evaluated once), injected candidates,
  immutable hashed notes, the product catalogue, and recording of functional duplicates.
- **Evaluation.**
  - Cooperative single and split modes; bubblewrap (with inputs bound read-only), Podman and Docker launch
    construction; a preflight that uses the launch options.
  - A frozen minimal environment, plus `evaluation.pass_env`.
  - The scorer decides validity, with `{exec_log}`; only evaluator failures are retried; candidate faults are
    `invalid`; signals are classified by cause.
  - A stat-keyed identity cache, executables fingerprinted where they run, streamed unsynced scratch copies.
  - `exec_out` checked before scoring and cleaned before publication; records are deletable.
  - `work --workers N` shares unowned claims among processes under the store-wide launch limit.
- **Templates (plan §6.6).**
  - `python-function` and `model-discovery` use a shared harness: the candidate runs in a child `python -I`
    process; oracle calls are answered and counted in the parent; the child gets no `EVOLVE_*` variables, and the
    parent is undumpable, so the seed cannot be read from `/proc`. Hidden data stays in score-only inputs.
  - `model-discovery` fits on one range, scores normalized MSE on an extrapolation range with one instance per
    group, and has a disjoint final regime.
  - `external` builds offline in C, Rust, Go or Java from a fixed `build.json`, runs the program without
    `EVOLVE_*` variables, and scores against a reference recomputed from the seeded inputs.
  - Either harness exits 3 when the environment lacks a tool or module; the launch is then an evaluator `error`.
  - The `prompt` template calls Headless with `--allow none` and normalizes the usage it returns.
- **Example tasks (plan §17.1).** `circle-packing-26` (with an exact rational `verify` final),
  `function-minimization`, `symbolic-regression`, `k-module` and `kernel-speed` (Rust), each with negative controls
  and traps. `prompt-classification` waits for its dataset (plan §19).
- **Durability.**
  - Candidate content written and fsynced before its row commits.
  - A registration gate before any evaluator code runs.
  - Fault hooks, recovery of orphaned content, and projections rebuilt from events.
  - Append-only projections with a progress file, truncated and re-appended after a crash.
  - `best/` switched atomically through a relative symlink; the previous snapshot is kept and older ones removed.
- **Finalization, validation and reports.**
  - Held-out finalization seals before any launch; `verify` changes neither the ranking nor packets, and candidate
    rows keep only a summary of it; forks carry exposure forward.
  - `validate` checks controls (`invalid` or `screened_out` counts as worse), the `[final]` configuration, and,
    with `--adversarial`, six canned attacks through a hook for the candidate's language (Python, C, Rust, Go,
    Java).
  - `report` adds the best and worst instances of the best candidate, the best-so-far curve in commit order
    (`curve.json`), timing and environment provenance, and an optional plot.
- **Proposer libraries.**
  - A deterministic mock proposer, a driver for whole runs, and an S9 replay audit.
  - Headless support (plan §7.3): the capability matrix, the allowed combinations, preflight, the exact CLI and SDK
    option mapping, billing, usage normalization and retries. Agents do not inherit the calling harness's session
    variables, and OpenCode workspaces pin the `build` agent. The bridge uses it; the Phase 2 proposer does not
    exist yet.
- **OpenEvolve (plan §10.2–10.4), at the pinned commit `e833158b`.**
  - `export --to openevolve`: seeds on their islands, an evaluator that runs the full plan through `eval-once`
    (restoring protected regions, pinning the identity, with the launch environment frozen), a configuration whose
    every key is checked against OpenEvolve's dataclasses, `run.sh` and a manifest. Unsupported tasks exit 3.
  - `bridge openevolve`: answers every queued request through Headless, with preflight, retries, prompt-size and
    cost limits, and records each attempt's usage and each request's result.
  - `import --from openevolve`: a run record with lineage, outcomes, the engine's stored evaluations, functional
    duplicates, one packet per iteration, usage joined by prompt, an ID map and a completeness check. Imported runs
    finalize, verify and fork, but never resume.
  - A `compat` CI job installs the pinned OpenEvolve and Headless 0.7.0 and runs these checks; it is required on
    release tags.

## Evidence collected

All of this was collected on 2026-12-11, on Linux with Python 3.12, bubblewrap 0.9.0, Podman 4.9.3 (through its
user service), GCC 13.3, rustc 1.94.1, Go 1.26.8 and OpenJDK 25.

**Tests.** 270 engine tests passed and 1 skipped (`symbolic-regression` contained: no SciPy in the system
`python3`), on Python 3.12 with the default 10,000 differential histories (5 min 48 s, Podman and OpenEvolve tests
included), and on Python 3.13 with 300 (3 min 59 s). Ruff lint and format checks, the spec snapshot check and the
example-harness check passed. The suite covers:

- formats, golden examples for all 20 schema kinds, and mutated examples that must fail validation;
- response properties, and descriptor-based reads under a simulated mid-read swap;
- native end-to-end search, several seeds, injections, duplicates and fallback parents;
- packets: the lineage diff, visible artifacts, five inspirations, and `work --workers 3`;
- draining, stopping and extending, the evaluation-budget paths, and orphaned claims after a crash;
- crash, timeout, fault and evaluator-failure classification, and the scorer's feedback;
- validation controls, the `[final]` configuration checks and the adversarial suite;
- verification, identity changes, the identity cache, and the frozen environment;
- reports: the commit-order curve, instance extremes, provenance and the plot;
- event size, appended projections, copy-on-write transactions and launch polling.

**Templates and example tasks:**

- Every scaffold validates and rejects its negative control: `python-function`, `model-discovery`, and `external`
  in C, Rust, Go and Java (cooperative). Under bubblewrap, all but Rust validate too; Rust installed through
  `rustup` is not under `/usr`, so the launch is an evaluator `error` (exit 3), as designed, not an invalid
  candidate.
- Every example task validates and rejects all its negative controls and traps, cooperatively and contained
  (bubblewrap for the Python tasks, Podman with the pinned Rust image for `kernel-speed`). `symbolic-regression`
  was not run contained, because the system `python3` has no SciPy; the test skips and claims nothing.
- The `seed-thief` trap reads `EVOLVE_SEED` from the harness's `/proc/<pid>/environ` and answers with the hidden
  optimum. With the harness's undumpable flag removed it wins (regret below 1e-9); with the flag, it is invalid.
- An overlap of 5e-10 passes `circle-packing-26`'s development tolerance and fails its exact `verify` final.

**Adversarial suite:**

| Task | Profile | Blocked |
|---|---|---|
| `python-function`, `model-discovery` | bubblewrap | all six |
| `python-function` | Podman (`python:3.12-slim`, pinned) | all six |
| `external` in C, Go and Java | bubblewrap | all six |
| `kernel-speed` (a Rust library) | Podman (`rust:1.94-slim`, pinned) | all six |
| `python-function`, `external` in C and Rust | cooperative | not reading hidden data, not the detached child, as documented |

**Proposer libraries:**

- **Mock runs.** The mock proposer drives every example task end to end with two seeds each, through asks, tells
  with and without waiting, `work`, a note and an injection. Every run ends `stopped` with no open packets or
  claims, and the replay audit finds no difference in state, archive or any packet's decision.
- **Headless.** 33 tests run against `tests/fakes/headless`, which enforces Headless 0.7.0's own rules, and against
  the real `headless-cli` 0.7.0 Python SDK. They cover every allowed combination through `--print-command --json`,
  every refusal, the CLI and SDK mappings producing the same flags, preflight refusals (old version, protocol 2,
  unavailable agent, old Claude Code, no Docker), usage normalization, retries, exit 78, the outer kill of a hung
  agent, and the environment and workspace an agent gets. The live runs below used the real Headless 0.7.0.

**OpenEvolve compatibility (the `compat` checks, plan §10.7):**

- **Configuration.** The exporter's field table equals the pinned dataclasses' fields; generated configurations load
  in OpenEvolve's own loader; seeds land in `island_initial_programs`, one island each.
- **Eligibility and ranking (S8).** On a fixed set (a valid negative score, a worse valid score, invalid, screened
  out, an evaluator error, a timeout and a candidate fault), OpenEvolve's `ProgramDatabase` picks the same best
  program, island best and top programs as the native ranking, and ranks every non-ranked outcome below every
  valid one.
- **Evaluator parity.** For a seed, an improvement, an invalid result, a crash, a hang and an edit outside the
  editable region, the exported evaluator gives the same outcome and fitness as `eval-once`, and OpenEvolve's
  `is_failed_evaluation` agrees on failures. A changed evaluator is an `error`, never a score.
- **Round trip.** A 10-iteration OpenEvolve run through the bridge, against the fake Headless at zero spend,
  imports with every parent, file, fitness and score matching the trace, functional duplicates recovered, usage
  joined to all its iterations, a complete history, and a run that refuses `ask` and `extend` but seals and
  finalizes.
- **Bridge liveness.** Oversized prompts, agents that answer nothing, failures, garbage requests and a spent cost
  threshold all get empty answers, which OpenEvolve records as failed iterations rather than waiting. The bridge
  answers a queue that appears late, and exits when its watched process exits or after it goes idle.
- **History.** Without the failures file (when iterations failed) or without the trace, `history_complete` is
  false, with the reason.

**Live smoke (task 1.5, OpenCode).** Three runs on `circle-packing-26`, 20 iterations each, through the bridge with
`github-copilot/gpt-6-luna`: every run completed, every request was answered, and usage was recorded with its basis
(`native-reported`). After `finalize`, every final launch started after the run was sealed, and in the third run
the exact rational verifier reproduced the development scores of the top 3. The first two runs exposed three
defects, all fixed with regression tests: environment drift between OpenEvolve and `finalize`, the user's OpenCode
`plan` agent leaking into unattended runs, and complete histories marked incomplete. A first comparison with the
native loop is in [openevolve-comparison.md](openevolve-comparison.md); with one replicate it is an anecdote, not a
benchmark.

**Model and concurrency tests:**

- **Differential test.** A Hypothesis state machine runs generated histories (10,000 by default, up to 30 steps each,
  with small random budgets) against the reference model in `model/` and the real `Store` on in-memory SQLite. It
  never resets the store between steps, draws its targets from the packets, claims and launches that exist, and
  covers issuing, leases, submissions (including unaffordable ones), launches, retries, commits, stale commits,
  crashes and reclaims, draining, stopping and extending. Removing the store's fence check, its drain, its
  reservation check, its stop grace, or changing lease expiry by one tick, each makes it fail. (Removing the retry
  guard does not, because the store's own budget invariant then rejects the transaction.)
- **Multi-process tests.** `ask` storms and concurrent `tell` and `work` run against the real file-backed store, with
  invariants checked over every replayed committed state. Four concurrent `start`s on one path: exactly one
  succeeds. Four processes recovering the same crashed run at once all succeed, and the orphaned evaluation is
  committed once.

**Faults and containment:**

- **Fault hooks.** All seven are exercised: `after_content_write`, `before_commit`,
  `after_commit_before_projection`, `mid_projection`, `during_launch`, `after_launch_before_finish_tx` and
  `during_reclaim`. After each crash, recovery and rebuild are compared with the committed store, and committed
  content is checked to be present. A projection left part-written is truncated and re-appended.
- **Random kills.** Three seeded schedules each SIGKILL a busy workload (asks, tells, notes, `work`) four times at
  random moments; after every kill, the recovered run matches its event log, keeps its invariants and content, and
  carries on.
- **I/O errors.** Every 1-in-k fsync of one ask and tell fails with ENOSPC, then with EIO. Each failure surfaces as
  an error; the recovered run is consistent, and the next ask and tell succeed.
- **A full disk.** In a 6 MiB tmpfs, a run fills the disk until SQLite reports "database or disk is full"; once
  space is freed, the run recovers consistently and continues.
- These are process crashes and injected errors, not simulated power loss.
- **Bubblewrap.**
  - Under split mode and the contained profile, candidates could not read canaries placed in the final and
    development data, in sibling-packet and other-run directories, or in a fake home directory. The matching
    cooperative test deliberately shows that the reads succeed.
  - Snapshot writes were prevented when contained, and detected (as a candidate fault) when cooperative.
- **Deadlines (L2, L3).**
  - A stop during a hung launch cancels it within the 2 s grace period plus polling (under 7 s in the test), kills
    its process group, and leaves the run `stopped`.
  - A worker frozen with SIGSTOP loses its claim once `claim_ttl` (3 s) passes; recovery kills its launch, and the
    resumed worker commits nothing.
  - With Podman, a container left running by a killed engine is killed by recovery.
- **Smoke runs.** A five-packet mock run completes under bubblewrap, with sealing, an independent final assessment
  and the report, and the run directory can then be deleted with `rm -rf`.

**Scale.** A run of 1,000 proposals with the synthetic `python-function` task, each ask and tell a separate
process (as from an orchestrator), with an evaluator that takes about 0.15 s:

| Proposals done | Time per ask and tell (evaluation included) | `events.jsonl` | `state.sqlite` |
|---:|---:|---:|---:|
| 100 | 0.17 s | 1.1 MB | 2.5 MB |
| 500 | 0.41 s | 5.2 MB | 12.4 MB |
| 1,000 | 0.57 s | 10.3 MB | 24.8 MB |

The whole run took 6.4 minutes. The event log grows by about 10 KB per proposal. The remaining growth in time
comes from each new process loading the run once and from recovery scanning the run directory; a transaction's own
cost does not depend on the run's length. This was measured before the template harness changed; the harness adds
one child process per launch.

Before the review's fixes, the same measurement reached 10.6 s per proposal at 150 proposals, with a 24 MB event
log, and would have taken about 10 hours for 1,000 proposals.

**Model checking.** TLC 1.7.4, jar SHA-256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`:

- `Small.cfg` (safety, `LeasesResolve` and `DrainCompletes`): 85,456 distinct states, 354,781 generated; no error.
- `Protocol.cfg` (safety at the plan's bounds: 3 packets, 2 workers sharing 1 launch slot, at most 2 proposals and 3
  evaluations, one retry per packet, one crash or stall): 11,354,272 distinct states, 53,354,045 generated; no
  error; 2 min 18 s on 4 workers. TLC estimated the chance of a fingerprint collision at 2.6 × 10⁻⁵ (optimistic)
  and 3.3 × 10⁻⁶ (from the actual fingerprints).
- Removing the fence increment from `Reclaim`, or the slot check from `Start`, makes TLC report a `Safety`
  violation, so neither invariant is vacuous.
- This is bounded model checking of an abstraction, not a proof that the implementation is safe.

## Re-running the checks

```sh
python -m pip install -e '.[dev,headless,plot,examples]'
python -m pytest                                  # 10,000 histories by default; set UE_MODEL_HISTORIES to change
ruff check . && ruff format --check .
python scripts/snapshot-spec.py --check
python scripts/sync-examples.py --check
python -m pip install ../references/openevolve     # for tests/compat; CI installs the pinned commit from GitHub
python scripts/check-model.py --download          # fetch and verify the pinned jar into $XDG_CACHE_HOME
python scripts/check-model.py                     # Small.cfg
python scripts/check-model.py --full --workers 4  # Protocol.cfg
```

The Podman tests need the pinned `python:3.12-slim` and `rust:1.94-slim` images pulled, and keep their files in
`.scratch/`, because a Podman service may not see this process's `/tmp`. On the host above, Podman ran through its
user service with `XDG_RUNTIME_DIR` pointing at a writable directory.

The CI workflow `.github/workflows/universal-evolve.yml` runs the tests on Python 3.11–3.13 and both TLC
configurations. A local run is not evidence that the remote matrix has run. Runtime tests skip when namespaces or
binaries are unavailable, and a skipped test never counts as containment evidence.

## Open release blockers

"Property S1" and similar refer to the safety and liveness properties in plan §15.2.

| Obligation | What remains | Blocks |
|---|---|---|
| Independent protocol review (0.2) | Neither the reference model nor the TLA+ model has been reviewed independently. Both model one launch per claim and abstract time | 0.2 acceptance and 0.1.0 |
| Model coverage (properties S1, S2, L1, L4, L5) | Arbitrary stage and repeat plans, physical proposer attempts, interleavings with final attempts, heartbeat timing, and the claim-TTL path of L4. The differential test drives the store's transitions, not whole CLI commands | 0.2–0.3 acceptance and 0.1.0 |
| Power loss (property S7) | Crashes, I/O errors and a full disk are tested; power loss is not. Durability rests on fsync ordering and SQLite's guarantees on a local POSIX filesystem | 0.1.0 (documented assumption) |
| Docker and systemd scopes (properties S3, L2, L3) | No Docker daemon and no systemd user manager on the test host, so neither has run. Their command lines are built and their preflights refuse cleanly; that is not evidence they work | 0.5 acceptance and 0.1.0 |
| Remote CI | The workflow has not run on the hosted matrix (Python 3.11–3.13). The local suite ran on Python 3.12 and 3.13, not 3.11 | 0.1.0 |
| Contained proposers (property S5) | The canaries and the adversarial suite test evaluators. Contained proposers are Phase 2; the descriptor-based response reader is their prerequisite, and is tested only by a simulated swap | Phase 2 |
| Templates and example tasks (0.6) | `prompt-classification` waits for its dataset decision (plan §19). The `prompt` template has no live acceptance run. `symbolic-regression` has not run contained. The hidden-parameter hardening is best effort: code in the same sandbox can still read `problem.py`, and `evaluator-red-team` (Phase 4) probes what remains | 0.6 acceptance and 0.1.0 |
| Full proposal records (0.8) | Physical in-session proposer attempts and raw responses are not captured. Such runs are marked `history_complete: false`, and unknown attempt counts and usage are `null` or `missing`, never zero or free | Phase 2 |
| Claude smoke (1.5) | Claude Code is not installed on the test host, so the `headless claude` smoke (subscription billing, `--allow none`) has not run. The OpenCode smoke has | 1.5 acceptance |
| Hosted `compat` job | The job is defined but has not run on GitHub; locally its checks pass against OpenEvolve installed from the pinned checkout | 1.4 acceptance and 0.1.0 |
| Headless proposer | The library serves the bridge; the Phase 2 proposer and `run` do not exist. `scripts/native-headless-run.py` is an experiment harness, not that proposer. Concurrency 2 is a starting point, not a tuned value, until a soak test passes | Phase 2 |
| Repository location (D1) | Move the package to its own repository before the Phase 2 passthrough; `snapshot-spec.py` then takes the plan's path as an argument | Phase 2 |
| Compatibility and adoption | ShinkaEvolve export, import and shim; multi-objective export; benchmark results; Pareto front; adopted techniques. `--llm claude_code`, `copilot_cli`, `codex_app_server` and `openai` exports are generated and their keys checked, but none has run. A configuration key the engine recognizes is not a feature it supports | Phases 1–3 |
| Asta integration and research workflows | The passthrough URL, tag and release, the bundle, the skills, the OpenCode adapter and the assistant routing are deliberately unchanged until their phases. No upstream skill was edited. The `--version` output is tested through asta's own parsing helpers, but the passthrough itself does not exist | Phases 2 and 4 |

## Trust and operating limits

- **Task authors and scorers are trusted.** A scorer that copies `{exec_log}` into feedback lets candidates send
  text to proposers.
- **Cooperative execution has your authority.** Launches get a minimal environment, so your variables are not passed
  on unless `evaluation.pass_env` names them, but there is **no confidentiality and no protection of host files**,
  and detached descendants can escape process-group cleanup. Never use it to sandbox malicious code.
- **Bubblewrap without a systemd scope** passes the namespace and mount tests, but does not limit total memory or
  process count. It must be version 0.9.0 or later.
- **Podman and Docker** need an image pinned by digest. If containment is unavailable, `start` fails rather than
  falling back to cooperative.
- **The evaluation identity** does not cover installed libraries or `pass_env` values. `symbolic-regression`
  lists the NumPy and SciPy versions it was tested with, but does not enforce them.
- **Runs in OpenEvolve** evaluate candidates through the export's `eval-once`, under the task's profile and the
  environment frozen at export. OpenEvolve itself, and the agent the bridge starts, run as your user; OpenCode's
  read-only mode still allows reads across the host.
- **Timing tasks** depend on the host. In `kernel-speed`, the harness shares a process with the candidate, so its
  integrity is weaker than a split evaluator's.
- **The store** is protected against unsafe candidates and responses, but not against the operator's own user
  editing it outside the protocol.
- **Assumed:** one local POSIX host.
- **Not claimed:**
  - NFS, SMB or 9p;
  - hard spending caps, GPU scheduling or multi-host operation;
  - confidentiality of held-out data in cooperative mode;
  - resuming imported runs;
  - better science than other engines;
  - complete formal verification.
- Evidence obligations are never weakened because a check is unavailable.
