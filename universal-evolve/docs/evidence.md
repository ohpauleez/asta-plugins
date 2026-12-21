# Evidence and release blockers

**Current status, 2026-12-21:** See [../../universal-evolve.md](../../universal-evolve.md) for the current plan
summary and [../../asta-evolve-workflows_plan.md](../../asta-evolve-workflows_plan.md) for the Phase 4 workflow and
routing plan. The dated implementation and phase evidence below is historical where labelled. Current milestones:
the 192-cell Sol feature-default study completed 185/192 cells ($136.09 observed, 0 unknown usage; all v0 defaults
unchanged, with `start_timeout_seconds` and `_valid_proposal` fixed afterwards); **Phase 4 Workstreams 1–5 are
complete** — all nine §12.4 research workflows, `asta-assistant` routing, post-review engine/workflow fixes (`fork --set`,
`note add --research-step`, unbiased `packets` export), and all §16 Phase 4 end-to-end acceptance runs completed
(25 artifacts indexed under `.asta/evolve/`; 10 live engine runs, 51 model calls, `$0.185414` observed `native-reported`
cost under a `$100` cap, 0 unknown usage, plus 4 `asta literature find`, 2 hosted `asta analyze-data`, and 1 hosted
`asta generate-theories` run using 11 credits); the full engine suite passes **930 tests with 6 host-dependent skips**.
Locked finals, hosted CI, containment/long-harness acceptance, and the repository/release split remain open. No release
or full v0.1.0 acceptance is implied.

## Local-model evaluation and proposer ergonomics (2026-12-21)

End-to-end and benchmark evaluation with a local 4B GGUF model (`lemonade/user.allenai_DR-Tulu2-4B-GGUF-Q8_0`
through OpenCode + Lemonade at `$0.00` cloud spend, `0` unknown usage) motivated and verified the following engine
improvements:

- **Response format (`proposer.response_format = "auto"`):** defaults to CommonMark fenced code blocks (`fenced`)
  for Headless agents without `--output-schema` (OpenCode, Gemini, Pi, Cursor, ACP), keeping schema-enforced JSON
  for Claude/Codex and explicit `"json"`/`"fenced"`/`"search-replace"` overrides.
- **Pre-submission validation & repair (`engine.validate_submission`, `self-check`, `proposer.validation_retries`):**
  `universal-evolve self-check` now validates paths, `EVOLVE-BLOCK` markers, and Python syntax even without a task
  `evaluate.self_check`, and runs the public check when configured. All 10 Python example tasks and both Python
  templates now ship lightweight public `self_check.py` hooks and explicit Python 3.11+ seed type hints. Opt-in
  `proposer.validation_retries` feeds exact parser/marker/syntax/`self_check` errors back within
  `budget.attempts_per_packet` while recording durable `attempt_validation_failed` events.
- **Custom local providers & variant checks ([headless.md](headless.md)):** `opencode_no_tools.py` accepts a
  provider-only JSON file via `--opencode-providers` / `"opencode_providers"` / `UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE`
  without relaxing tool/MCP/config isolation, refuses unsupported `#variant` flags before dispatch (exit `86`), and
  automatically defaults `effort` to `""` for custom provider models without declared variants.
- **Functional-duplicate feedback:** `packets.py` notes `functional_duplicate_of` in candidate assessments.
- **Exploratory local-model evidence (`DR-Tulu2-4B`, not formal adoption confirmation):**
  - On `k-module-6x6` (1 replicate, 10 proposals), switching from JSON to `fenced` + `validation_retries = 1` lifted
    native valid rate from `0.30` to `0.90` and progress π from `0.000` to `0.600` (AUC `0.440`).
  - On `function-minimization-10d` (3 replicates, 15 proposals), typed seeds + `fenced` + `validation_retries = 1` +
    public sphere `self_check` lifted native valid rate from `0.00` to `0.67` across all 3 replicates and median π
    from `0.000` to `0.334`.
  - A paired 3-replicate A/B test on `function-minimization-10d` (`search.repair.immediate = 0` vs `1`, 15 proposals)
    supported keeping `search.repair.immediate = 0`: control beat immediate repair on median π (`0.334` vs `0.112`),
    AUC on 3/3 replicates (`0.185` vs `0.051`), valid rate (`0.67` vs `0.40`), tokens, and wall time.
  - Full-access OpenCode E2E with all 30 Asta skills loaded confirmed `DR-Tulu2-4B` autonomously loaded
    `evolve-inspect`, ran `asta evolve status/best` and `asta literature find`, and produced an accurate grounded
    inspection report in 75.2 s at `$0.00`.
  - Local artifacts: `.asta/evolve/local-tulu2-20261221/REPORT.md`,
    `.asta/evolve/local-tulu2-20261221/stage2/bench-6cell-matrix/matrix.json`,
    `.asta/evolve/local-tulu2-20261221/after-plan-check/comparison.json`, and
    `.asta/evolve/local-tulu2-20261221/ab-immediate-repair/ab-results.json`.

## Phase 4 end-to-end workflow & routing acceptance (2026-12-21)

Under an explicit `$100` spending cap, all §16 Phase 4 acceptance checks completed and indexed 25 documents into
`.asta/evolve/` (`asta documents --root .asta/evolve list`):

- **`evaluator-red-team` (`function-minimization`, `$0.00`, `split/contained` `bwrap`):** 39 launches; seed valid
  (`0.011462`), both negatives, both existing traps (`unlimited-calls`, `seed-thief`), two newly crafted call-counting
  traps (`catch-stopped`, `pipe-hijack`), and all 6 `--adversarial` attacks blocked.
- **`asta-assistant:review-plan` sample check (`$0.00`):** approved complete `asta-evolve` plan (`status: ready`) and
  rejected plan missing negative controls/traps (`status: pending-plan` with Check 7 feedback).
- **`literature-in-the-loop` (`circle-packing-26`, `r-20261221-f5yo53`, `split/contained`, `$0.037855`):** `asta literature find`
  brief + extra staggered seed + automatic and manual research notes (`research_steps: 1`, `research_notes: 2`,
  `literature_calls: 1`) + `inject` (`c-000006`) + exact rational `verify` (`2.541421278237`) + `packets.csv` export.
- **`certify-claim` (`circle-packing-26`):** exact rational verification (`2541421278237/1000000000000`), equivalence /
  functional-duplicate audit (3 functional twins among 7 proposals), and `asta-tools:check-claims` discipline against the
  retrieved `2.635983` reference (`corpusId=282921966`).
- **`falsify` (constructive `verify` task, conjecture `sum(r) <= 2.50`, `r-20261221-2rtzl6`, `split/contained`, `$0.001204`):**
  falsified in 1 proposal (`stop_reason: target`, `task.target = 1e-6`), independently verified with exact rational
  arithmetic (`exact_sum = 12707/5000 = 2.5414`, `exact_violation = +207/5000`, `falsified: true`).
- **`model-discovery` & `explain-with-theorizer` (`symbolic-regression`, `r-20261221-4ojxsv`, `split/cooperative`, `$0.014368`):**
  `asta literature find` + hosted `asta analyze-data` (`ab4f93b8`, `dev-fit-data.csv`) + search (`dev NMSE 0.4558 -> 0.000383`)
  + held-out `finalize` (`damped 0.003235`, `arrhenius 15.614`) + `mission.md` in `data-driven-theory-generation.md` shape
  + hosted `asta generate-theories` (`gen-20261221-4c9a9b08-theory-store-raw`, 5 theories, 11 credits) mapped to candidate IDs.
  *(Caveats: host system Python inside `bwrap` lacks SciPy so `symbolic-regression` ran `split/cooperative`; PyPI
  `asta-theorizer==0.2.0` provides no local `theorize` CLI entrypoint, so hosted `asta generate-theories` with
  `mission_statement` was used.)*
- **`lineage-analysis` (`packets.csv` from `r-20261221-f5yo53`):** hosted `asta analyze-data` (`660e2143`) analyzed the
  unbiased packet-level CSV across operators, diff sizes, functional duplicates, and token/cost efficiency.
- **`reproduce-published` (`function-minimization`, `r-20261221-6evssm`, `split/contained`, `$0.022643`):** multi-start
  Nelder-Mead baseline seed (`dev 0.029436`, `heldout 0.014808`) vs evolved `c-000003` (`dev 0.000068`, `heldout 0.000245`,
  60.5× lower held-out regret on `five-new-functions-v1`).
- **`replicate` (`function-minimization`, 6 runs, `split/contained`, `$0.109344`):** 5 independent replicates from `TASK`'s
  original seed vs equal-budget single-incumbent `(1+1)` baseline finalized on fresh unexposed `five-new-functions-rep-v2`:
  3/5 wins → honest verdict **`not replicated`** (threshold ≥ 4/5).

### Post-improvement Round 2 re-evaluation (2026-12-21; Items 1, 3, 4, 5, 7, 8)

All 10 live workflows plus hosted `asta analyze-data` (`8d00a501`) were re-run after applying Items 1, 3, 4, 5, 7, and 8
(total Round 2 observed cost `$0.206963` = `$0.190856` across 10 completed runs + `$0.016107` on one SIGTERM-interrupted
baseline `r-20261221-s75kl5` that stopped cleanly with `0` unknown usage; combined Round 1 + Round 2 spend `$0.392377`,
`0` unknown usage):

- **Deterministic contract improvements:** `validate` now rejects mismatched shared-seed protected regions before `start`
  (`passed: false`, exit 3); `doctor --json` has no stale `docs/headless.md` link; preflight prompt-size warnings across
  the 10 completed runs dropped from **10 → 0** (`candidate.max_bytes = 65536`); `packets --include-auxiliary` reconciled
  **100%** of `run.json.budgets.observed_cost` (`$0.00` gap vs Round 1's `$0.0013` auxiliary gap); `verify --k 3
  --distinct-fingerprints` eliminated functional-twin verification waste (**2/3 → 3/3** distinct packings on
  `circle-packing-26`); `scripts/index-report.py` verified SHA-256 hashes and indexed every run in one command; and
  DataVoyager's JSON log was synthesized into `lineage-analysis-summary.md`.
- **Live score observations (exploratory, includes LLM stochastic variance):** `circle-packing-26` verified score rose
  from `2.541421` → **`2.634900`** (0 functional duplicates under `search.dedup = "behavior"`); `symbolic-regression`
  held-out NMSE improved from `7.808645` → **`0.248585`**; `falsify` again falsified in 1 proposal (`+0.040000`);
  `reproduce-published` reached `0.004122` held-out regret (vs Nelder-Mead's `0.014808`); `replicate` on fresh
  `five-new-functions-rep-v3` scored **5/5** wins (`replicated`) vs 3/5 on `rep-v2`.

## Completed feature-study readiness follow-up (2026-12-20)

The [compact snapshot](../benchmarks/pre-study-readiness-2026-12-20.json) records the complete follow-up: whole-arm and
duplicate/unplanned-cell decision guards, bound live/deciding-campaign input, required MO quality evidence,
complete code/task/environment provenance, and unauthorized-by-default study manifests preserving operator caps.
Static checks cover all 192/95 registered configurations, and NumPy/SciPy numerical oracles agree on the actual
implied-feature OLS matrices. The full local suite passes **915 tests with six runtime-dependent skips**.

The user chose all fit observations with common fixed per-law fitting schedules and one-thread numerical policies.
Full-fit-v2 confirms symbolic calibration at **0.5309/0.5814/0.5634**, with post-startup-fix **0.4339**; the extra
gap-v3 difficulty amendment is not needed. Other selected baselines recheck in band. Original examples, feature
generators/counts/rules, old comparisons and unknown attempts remain preserved. No held-out data was used.

A technical canary found missing native start-time Headless configuration/binary for diverse seeds. The exact
guard rejected before run publication/models, but the old runner conservatively marked unknown. Recorded source
hash/log evidence and user acknowledgement are preserved separately; the original matrix/ledger flag is not
rewritten. The startup fix and fresh cohort pass; narrow known-refusal accounting retains conservative treatment
for arbitrary failures. Positive real Asta query/literature/note and Pareto/front fixtures subsequently passed,
while empty-result and initially screened-out fixture evidence remain intact. Configured-but-untriggered immediate
repair/promotion-rejection paths are not falsely labelled live-exercised.

Final follow-up reported cost is **$12.668537 under its separate additional $20 threshold**, with **297 recorded
Headless/model invocations**, no new unresolved model usage and no model job running. Short 2/4/8/12-call probes
pass; 12 calls peak at 5.69 GiB against 10.93 GiB available, not a guarantee for full sustained joint cells or 8/4
cell concurrency. The first cleanup's $5.104344 and seven earlier unknown attempts remain separate. Neither the
registered feature-default nor locked-final study has run or received authorization. Hosted CI, applicable
runtime/security/full-harness acceptance, independent human review and release remain distinct gates; TLA+ and
real Claude runs remain excluded.

## Initial-readiness cleanup (2026-12-20)

[cleanup-status.md](cleanup-status.md) records the implementation, exact scope and remaining host/deferred gates.
Shared operational defaults, XDG paths, adapter reference pins, complete multi-file response contracts and
evaluation-plan-derived campaign allowances replace duplicated/arbitrary values without changing registered
feature settings or search defaults. Explicit development fitting-seed controls preserve the default exported
seed basis. A relative `eval-once` output-path defect was found and fixed; failed offline replays remain recorded
as infrastructure failures, not candidate outcomes.

Headless SDK still uses `48168794274a237c040750bd1849cf4d57f23052`. The CLI is now explicitly **upstream plus
`initial-readiness-20261220-v1`**, with exact locked security overrides and a scoped agent-check patch, not
unmodified upstream. Fresh builds and audits succeed with zero findings. Original reference checkouts and
historical builds/records are unchanged. CI installs only OpenCode for evolution checks; no TLA+ execution or real
Claude Code/Headless Claude probe/run is performed. A trusted pipe-owned guardian removes authentication staging
after SIGTERM/SIGKILL without copying host databases/settings. This closes that code/test obligation, not portable
container authentication or unavailable Docker/Podman/systemd acceptance.

Preparation now defaults to Gemini 4 Neon with explicit model/agent/effort/timeout overrides. Fresh serial live
checks accepted the seed three times, rejected each of three traps three times through judge reasoning and
rejected the exact negative without a model call: **12 model calls, 13 checks, $0.118698 reported cost, no unknown
usage**. A one-launch health check preceded the rest. This is under a **new $20 diagnostic threshold**, not the old
regression approval or authorization for the registered feature/final studies. Full local test/calibration results
are linked from the cleanup report; hosted CI and excluded long harness gates remain open.

All eight fresh live diagnostic cells subsequently completed with full budgets/histories and no unknown usage:
two unchanged symbolic baselines (π 0.0000/0.3723), two explicitly public-fit-context diagnostic cells
(0.9010/0.7831), and native strip/function/classification/k-module rechecks (0.6081/0.5388/0.3238/0.8000).
The original study tasks and registered design remain unchanged. Common-seed/real exported evaluator checks agree
exactly; convergence diagnostics show native `law-2` weakness is not solely fitting noise. Three strip programs
reproduce SIGXCPU with default numerical threading and become valid with one-thread settings under unchanged limits,
without beating the original best packing. Full-context symbolic data helps but overcalibrates one replicate, so
neither it nor a new threading/task policy is silently adopted. See [calibration-diagnosis.md](calibration-diagnosis.md).

Final new accounting: **$5.104344**, including judge controls, a Luna health check and both campaigns, under the
new $20 diagnostic threshold; 159 recorded Headless/model invocations, no new unknown usage, no held-out runs and
no additional model job running. The latest full required local suite passes 876 tests with six host-dependent
skips; the final cleanup batch (including an additional doctor regression) passes 15 and root CI workflow checks
pass 99. No release, hosted CI success, TLA+ run, real Claude run or statistical adoption is claimed.

## Live regression and evaluator-launch repair (2026-12-19)

**Completed follow-up:** the user-authorized repaired Sol cohort finished 26/26 cells at 2026-12-20 04:24 UTC, with
no new unknown usage, no native runner failures/reclaimed claims, and complete budgets/histories. Together with
Luna's 26 completed cells, all 52 selected comparison cells completed and share scoring identities within each
model/task. Repaired Sol cost $14.559422; known aggregate cost is $16.897063, including the failed first Sol cohort,
smoke and judge checks. Seven historical missing-usage attempts remain unknown, not free. No held-out matrix or
default-changing experiment ran. See the updated detailed report below for mixed, exploratory performance results.

The first live cohort under an explicit shared $60 threshold completed 26 Luna cells; Sol completed one cell, failed one and did not run 24 after a missing-cost
stop. Gemini 4 Neon passed the judge pilot and full seed/control/trap check, and all three Luna smoke cells passed.
The first-cohort subtotal was $2.337641; the completed follow-up brings the known aggregate to $16.897063. Six
rejected Kimi attempts and one cancelled Sol attempt remain unknown, not free.
No locked held-out final matrix or default-changing study ran. The failed Sol cohort remains unchanged.

The Sol failure lost an evaluator fence after a launch stalled before process registration and emitted no
heartbeats. Python preexec_fn in a threaded Popen path is a documented deadlock hazard. The launch repair applies
the same limits inside the fresh trusted registration gate, with no Python callback after fork and no weakened
fencing, TTL or cost rules. Gate/limits/heartbeat tests run without models; the repaired 26-cell Sol regression
subsequently passed. The separate >=50-proposal/harness/contained acceptance requirements remain open.
New campaign provenance includes engine, runner and evaluator source hashes. The detailed report distinguishes
process exit success from actual matrix completeness. After the repair, the full zero-spend suite passed 860 tests
with six runtime-dependent skips. The user then acknowledged the seven historical missing-usage attempts and
authorized a fresh Sol cohort, within the original aggregate threshold; it completed successfully as recorded above.

## Headless upstream-main update (2026-12-19)

The supported SDK and separate CLI now use upstream main
`48168794274a237c040750bd1849cf4d57f23052` (both still report 0.8.0). Released 0.8.0 is insufficient. The
dependency pin is canonical in `pyproject.toml`; `scripts/install-headless.py` reads it to build the CLI without
changing global tools. Historical records, live reports and calibration data below retain their original runtimes.

Verified during this update:

- a clean editable `[dev,headless,examples]` install and an isolated `uv tool install [headless]` both resolve the
  SDK from the exact Git commit's `python/` subdirectory; wheel building accepts the direct dependency;
- the helper builds the real main CLI with Node.js 22.20.0 and its locked dependencies;
- the real CLI/SDK contract tests use stub native agents, exercise the supported matrix, provider/nested-model
  identity, effort levels, version-probe failure, static title/archival, usage, wrappers and deadlines at zero spend;
- real OpenCode v2.4.5 against a local mock provider passes all four no-tools tests (configuration isolation,
  pre-dispatch model refusal, private-server authentication and cleanup). No real model is called;
- the full engine/reference-engine suite passes **851 tests**, with **6 runtime-dependent skips**, on Python 3.12
  (492 s). The final focused Headless CLI/SDK batch passes **160 tests**. The initial native/Headless/benchmark batch
  passed 188 tests, and a later upstream/benchmark batch passed 155. Skips concern Podman/pinned images and contained
  compiled/scientific examples; none count as containment evidence. Required CLI/SDK/OpenCode/reference checks ran.

The new reusable `.github/workflows/evolve.yml` installs the existing pinned reference engines and the new
Headless pin. It is wired into `tests-ok` and release-tag checks, and fails on missing required Headless, SDK,
OpenCode or reference engines. This is configured CI, not evidence that a hosted run has succeeded.

**Current open obligations:** the completed live regression closes the main SDK/CLI/bridge/shim smoke path, not
the prescribed long/harness/contained acceptance or feature-default study. New live work needs its own explicit
authorization. Docker
stubs are command-contract evidence only. An unspecified container image is unverified; an explicit digest-pinned
image is probed for its own native version, never inferred from the host. Higher-precedence OpenCode policies can
override upstream inline policies; the stricter no-tools wrapper remains in place for judges and benchmarks.
Existing campaigns cannot dispatch new cells under a changed or unrecorded runtime; old cells remain measurable.
Changed evaluator/runtime fingerprints need new task pins and evaluation identities. No locked final was run.

**Historical dependency audit debt (resolved in the locally patched build above):** `npm audit` on the unchanged upstream lockfile reports four affected packages: high
severity `@grpc/grpc-js`, `smol-toml` and `zod`, and moderate severity `protobufjs` (2026-12-19). Fixes are reported
available upstream. They have not been silently substituted here: advancing the pin or applying dependency
overrides needs a separate reviewed change and repeated contract checks. This update is not security-certified.

See [../README.md](../README.md) and `scripts/install-headless.py` for installation and migration. Plan revision 8 changes the Headless integration,
not the revision-7 tasks or technique pre-registration.

## Status

**Phases 0–3 are in local development, not fully accepted.** [phase3.md](phase3.md) records Shinka compatibility,
multi-objective execution, experimental switches, the judge component and the capped exploratory campaign.
The locked final matrix has not been authorized or run; experimental defaults remain off. There is no release,
commit, push or repository split. [phase2.md](phase2.md) records the native loop, local-development
passthrough, new skills, tests and outstanding live acceptance. Phase 0's acceptance still needs an independent review of the
models (0.2), Docker and systemd-scope runs (0.5), and a hosted CI run. Phase 1 (OpenEvolve export, bridge and
import) passes its tests against OpenEvolve at the pinned commit, and its live smoke ran with OpenCode; the Claude
smoke has not run, because Claude Code is not installed on the test host. The table at the end lists every open
obligation. Nothing has been released:

- no engine release, hosted repository or PyPI package;
- no released git passthrough (the fork has a local-development passthrough and marketplace bundle);
- no accepted statistical/default-changing benchmark study; the 52-cell comparison is functional/exploratory
  evidence only.

**Earlier live model calls (Phase 1.5):** the smoke and comparison, through OpenCode on the operator's GitHub Copilot
subscription (`github-copilot/gpt-6-luna`, plus one `claude-haiku-5.5` probe). They cost $0.29 in total as OpenCode
reported it, against the operator's cap of $15. See [openevolve-comparison.md](openevolve-comparison.md).

Decisions the operator made for this milestone:

- the package lives in `asta-plugins/universal-evolve/` until its first release, then moves to its own repository
  (plan D1);
- Phase 0 comes first;
- the contained profile prefers bubblewrap, then Podman, then Docker;
- Phase 1.5 runs with OpenCode only, at most 20 iterations, under a $15 cap; Claude is deferred.

The package does not depend on Asta. [spec.md](spec.md) is the normative target, generated verbatim from sections
4–10 of plan revision 8. Revision 4 amended the contract after the implementation review of 2026-12-11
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
  and traps. These original tasks are superseded examples; the current prompt benchmark uses the settled
  twelve-intent Banking77 dataset and Luna classifier. The standalone prompt scaffold still has a separate live gate.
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
    variables, and OpenCode workspaces pin the `build` agent. The bridge and the Phase 2 native proposer use it.
  - Native `run` with Headless SDK/CLI and command proposers, durable physical-attempt documents, permanently
    consumed attempts, registration-gated workers, named containers, lease renewal and bounded retries.
  - Raw submissions before protected-region restoration; in-session physical attempt counts remain unknown.
  - Local `asta evolve` passthrough and three asta-evolve skills. OpenCode installs them with the rest of Asta
    (`npx skills add allenai/asta-plugins -g -a opencode`); the fork's native OpenCode adapter, and its asta-evolve
    bundle and catalog integration, were removed when the fork synced with upstream `main`.
- **OpenEvolve (plan §10.2–10.4), at the pinned commit `e833158b`.**
  - `export --to openevolve`: seeds on their islands, an evaluator that runs the full plan through `eval-once`
    (restoring protected regions, pinning the identity, with the launch environment frozen), a configuration whose
    every key is checked against OpenEvolve's dataclasses, `run.sh` and a manifest. Unsupported tasks exit 3.
  - `bridge openevolve`: answers every queued request through Headless, with preflight, retries, prompt-size and
    cost limits, and records each attempt's usage and each request's result.
  - `import --from openevolve`: a run record with lineage, outcomes, the engine's stored evaluations, functional
    duplicates, one packet per iteration, usage joined by prompt, an ID map and a completeness check. Imported runs
    finalize, verify and fork, but never resume.
  - The required reusable `.github/workflows/evolve.yml` installs the supported SDK, locally patched/audited CLI
    and immutable OpenEvolve/Shinka references, and runs these checks. It is wired into the main aggregate gate
    and release tags; historical Headless 0.7.0 CI descriptions below retain their dates.

## Evidence collected

**Revision 7, second batch (2026-12-14).** `strip-packing-75` is the fifth adoption task (Sol pilot π 0.45);
`circle-packing-rect-32` stays as a smoke and comparison task. The prompt task gained a screening stage, two tasks
gained behaviour fingerprints, the research trigger runs Asta literature searches, OpenEvolve's bridge cancels its
calls on a stop, and campaigns run cells in parallel under per-model call slots. The feature-default experiment
(plan §17.6) is designed and planned at about $96 and 4.8 hours for Sol, but not run. A `gpt-6-luna` calibration
of every task cost $1.03. Known spend under the $30 authorization is $27.36 plus two calls of unknown cost. The
engine suite passed 764 tests with 10 skips.

**Revision 7 update (2026-12-13 and 14).** Plan revision 7, Appendix H, maps every finding of the development
matrix and the calibration pilots to its resolution. Native packets now show the score, outcome and feedback of
every candidate they show; on `k-module`, 5 replicates paired against a pre-fix control gained a median π of 0.5
(90% interval [0.33, 1.0]). The development tasks were replaced by harder variants before any technique data.
Calibration pilots (one replicate, 10 proposals) put four single-objective tasks in the band (π 0.2–0.8) after two
re-tunes: the regression task is scored on a log scale, and the prompt task's messages are shuffled and doubled.
`circle-packing-rect-32` saturates, and no larger size fixes it (resolved in the second batch). The pilots
also found three classifier faults (an all-or-nothing answer contract, messages in label order, a trailing brace),
all fixed. Known spend under the $30 authorization is $21.68 plus one killed call of unknown cost. The engine suite
passed 624 tests with 10 skips. See [phase3.md](phase3.md).

**Phase 3 update (2026-12-13, after the Phase 3 review).** Plan revision 6, Appendix G, maps every review
finding to its fix. The full engine suite passed 580 tests with 9 skips (four opt-in real OpenCode v2 wrapper
tests, which pass at zero spend when enabled, and the Podman/contained runtime gates). The judge acceptance task
validated live with `github-copilot/kimi-k3#max` ($0.077847): the seed was accepted three times and all three traps
were rejected by the judge's own reasoning. A fresh development matrix under a new $30 operator authorization
(four baseline arms × seven tasks × one replicate, 10 proposals, `github-copilot/gpt-6.1-sol` high through the
no-tools wrapper) recorded all 28 cells with no interruption and no unknown usage, at $9.278477 reported cost
($9.356324 with the judge validation); seven cells were skipped before anything ran (no Docker daemon for
native-files; Shinka cannot take the prompt task). Three single-objective tasks saturate within 10 proposals, and
the prompt task's seed already scores accuracy 1, so the development matrix as specified cannot show the §17.4
single-objective gain; every technique decision is `insufficient_evidence` and no default changed. The first,
interrupted campaign is superseded. No final evaluator ran.

**Phase 2 update (2026-12-12).** The full engine suite passed 316 tests with 5 runtime skips and the default
10,000 differential histories; final focused proposer/response/report tests passed 87. The corrected Asta
plugin suite passed 1,045 tests with 8 skips. OpenCode's package and real native registry/prompt checks passed
11 tests, including the evolve bundle toggle. All 30 skills validate; modern lint, scoped formatting, spec
and example snapshots pass. A 50-proposal zero-model-spend command run on circle-packing-26 completed under
bubblewrap evaluation with replay, sealing, an independent final assessment and reports. Real Headless
container mount-builder canaries pass through Podman; they do not substitute for live agent acceptance.
See [phase2.md](phase2.md) for commands, local CI/environment blockers and the unused live spending cap.

**Phase 2 review fixes (2026-12-12).** A review found contained CLI attempts that always failed, contained agents
that received the operator's other credentials through the SDK, and leases that grew without bound. Plan revision 5,
Appendix F, maps these and the smaller findings to their fixes. The engine suite then passed 333 tests with 5
runtime skips (the default 10,000 differential histories). OpenCode v2 needs the local Headless fork 0.7.1, because v2's shared
background service ignored the read-only permissions upstream Headless supplies; the fork's suite passed 814 of 817
tests (3 platform skips). Live `gpt-6-luna` checks (about $0.022) confirmed v2 read-only enforcement, a
`HEADLESS_AGENT_BIN` bubblewrap wrapper and a 4-proposal native `run`. None of this is 2.7 acceptance.
The Phase 1.5 smoke and comparison runs used upstream Headless with OpenCode v2, so their `--allow read-only` was
**not enforced** (the agent's shell and edit tools were available); their records are otherwise unchanged. The
bridge's preflight now refuses OpenCode v2 without the fork, as `run` does.

The earlier evidence below was collected on 2026-12-11, on Linux with Python 3.12, bubblewrap 0.9.0, Podman 4.9.3 (through its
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

The current CI workflow is `.github/workflows/evolve.yml`, wired into the main `tests-ok` gate and release tags.
It runs the tests on Python 3.11 and 3.14 with the pinned Headless SDK/CLI, reference engines, and real OpenCode
mock-provider checks. The older `universal-evolve.yml` references in historical phase evidence do not describe the
current checkout. TLC remains a separate manual check above. A local run is not evidence that the hosted matrix
has run. Runtime tests skip when namespaces or binaries are unavailable, and a skipped test never counts as
containment evidence; required SDK/OpenCode/reference-engine contract checks cannot skip.

## Open release blockers

"Property S1" and similar refer to the safety and liveness properties in plan §15.2.

| Obligation | What remains | Blocks |
|---|---|---|
| Independent protocol review (0.2) | Neither the reference model nor the TLA+ model has been reviewed independently. Both model one launch per claim and abstract time | 0.2 acceptance and 0.1.0 |
| Model coverage (properties S1, S2, L1, L4, L5) | Arbitrary stage and repeat plans, physical proposer attempts, interleavings with final attempts, heartbeat timing, and the claim-TTL path of L4. The differential test drives the store's transitions, not whole CLI commands | 0.2–0.3 acceptance and 0.1.0 |
| Power loss (property S7) | Crashes, I/O errors and a full disk are tested; power loss is not. Durability rests on fsync ordering and SQLite's guarantees on a local POSIX filesystem | 0.1.0 (documented assumption) |
| Docker and systemd scopes (properties S3, L2, L3) | No Docker daemon and no systemd user manager on the test host, so neither has run. Their command lines are built and their preflights refuse cleanly; that is not evidence they work | 0.5 acceptance and 0.1.0 |
| Remote CI | The new workflow has not run on the hosted matrix (Python 3.11 and 3.14). New local Headless checks run on Python 3.12; earlier phase records also include 3.13 | 0.1.0 |
| Contained proposers (property S5) | Native contained workers have an exact filtered environment and stage only named credentials. Pinned upstream does not seed OpenCode's `auth.json` or host database. Earlier fork mount-builder canaries ran through Podman; they do not certify this new runtime. The initial-readiness guardian closes SIGTERM/SIGKILL staging cleanup coverage; live agent containment and portable OpenCode v2 authentication remain open | Phase 2 acceptance |
| Templates and example tasks (0.6) | Banking77/Luna is settled and live classifier/judge checks passed; they do not accept the separate standalone `prompt` scaffold. Contained scientific examples still skip on this host, and kernel regression used system Rust/bubblewrap rather than the declared Rust image. Hidden-parameter hardening remains best effort; the full Phase 4 red-team workflow probes what remains | 0.6 acceptance and 0.1.0 |
| Full proposal records (0.8) | Native physical calls and raw submissions are captured. Physical in-session calls remain unknown; those runs are marked `history_complete: false`, and unknown counts/usage remain null/missing | Phase 2 acceptance |
| Claude smoke (1.5) | Claude Code is not installed on the test host, so the `headless claude` smoke (subscription billing, `--allow none`) has not run. The OpenCode smoke has | 1.5 acceptance |
| Hosted `compat` job | The required reusable job is now wired into CI, but has not run on GitHub; local pinned-reference checks are recorded separately | 1.4 acceptance and 0.1.0 |
| Headless proposer | Main replaces the fork; real CLI/SDK/no-tools tests and the live 52-cell comparison pass after the evaluator-launch repair. The earlier failed Sol and fork runs remain historical evidence. >=50-proposal single-run acceptance in the specified profiles, Claude smoke and portable OpenCode container authentication remain open; concurrency 2 is conservative, not empirically tuned | Phase 2 acceptance |
| Headless dependency audit | Remediated in the recorded local patch/security lock: fresh build audits with zero findings. The unchanged upstream lock retains its dated four-package findings; future audits and applicable runtime contracts remain required | Ongoing security maintenance |
| Repository location (D1) | Operator deferred the move/release. A local-development passthrough is explicit; move the engine, configure the real git URL/tag and update snapshot-spec before release | Release |
| Compatibility and adoption | The pinned native/OpenEvolve/Shinka paths completed 52 live comparison cells with complete histories and shared scoring identities. The fifth task is `strip-packing-75`, not an open choice; current native symbolic regression misses the band (Sol π 0.0736). Still required: calibration, the registered §17.6 feature/configuration/MO study (not automatically 900 one-at-a-time cells), adoption/Pareto/front-inspiration decisions and locked finals. Alternative OpenEvolve provider routes need live evidence or explicit experimental scope. A recognized key is not a fully accepted feature | Phase 3 acceptance |
| Judge preparation configuration | Closed for initial readiness: the preparer defaults to Gemini 4 Neon, supports explicit overrides and emits fresh fingerprints/deadlines. Twelve serial live model checks pass with no unknown usage; historical Kimi evidence remains unchanged | Reproducible setup, implemented |
| Asta integration and research workflows | Local passthrough, bundle, skills and adapter exist, including real minimum-version enforcement. Git URL/tag/release and live permission behavior remain open; research workflows and assistant routing remain Phase 4. No upstream skill was edited | Phase 2 acceptance/release and Phase 4 |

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
