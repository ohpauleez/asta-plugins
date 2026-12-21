# Initial-readiness cleanup

**Updated 2026-12-20.** Implements the agreed [cleanup plan](../../prep_cleanup_plan.md). This is code readiness,
not a release, statistical acceptance or permission to run a feature-default/held-out study. TLA+ execution and
all real Claude Code/Headless Claude runs (including incidental probes) are excluded.

**Historical initial cleanup; subsequent work complete:** [pre-study-readiness.md](pre-study-readiness.md) records
the later decision/provenance/startup fixes and selected full-fit-v2 calibration (three in-band replicates plus
post-fix confirmation). The other four selected baselines, positive Asta/Pareto fixtures and 12-call resource probes
pass. Follow-up reported cost is $12.668537 under a separate additional $20 threshold, with no new unresolved model
usage; original conservative flags and earlier unknown attempts remain intact. The original cleanup results below
are preserved, not relabelled as current study data. The latest full suite passes 915 tests with six skips; no
model job or feature/held-out study is running.

## Implementation checklist

| Work / owner | Implementation and acceptance |
|---|---|
| Configuration / engine | `defaults.py` centralizes operational defaults and named protocol/deadline limits; normalization copies mutable values and schema defaults are annotations from the same source. Explicit configuration still wins; no registered search default changed. |
| Paths / engine and adapters | Shared XDG-aware work/cache paths replace inconsistent literals. `eval-once` resolves relative output paths before launching from scratch; regression coverage includes relative output and explicit fitting-seed bases. |
| Benchmark budgets / scheduler | Development evaluation allowances derive from proposals, seed count, diverse-seed count, stages, repeats and infrastructure retries. Public self-checks are not counted ranking launches; finals remain separately budgeted. Duplicate/screened evaluations may consume less. |
| Packets / proposer | Message contracts enumerate every candidate path, rather than only the first file. Protected-region rules and trust profiles are unchanged. |
| Judge / task preparation | Gemini 4 Neon is now the default; Luna remains the classifier. Explicit `--judge-*`/`--classifier-*` arguments override defaults, with no environment model selection or fallback. Model choices validate before output creation; fresh settings pin effective model, prompt, wrapper and build. Deadlines include bounded preflight, call and cleanup work. |
| Reference pins / adapters and CI | Bundled `reference-pins.json` supplies supported OpenEvolve/Shinka commits and versions to adapters and CI requirements. Their known-good pins remain unchanged; newer original reference checkouts are not overwritten. Headless SDK pin remains authoritative in Python package metadata/`pyproject.toml`. |
| Headless security / installer | Versioned `headless-patch.json` plus reviewed generated `headless-lock.json` fix the four affected dependencies. Installer applies exact source replacements on a fresh clone, builds, audits all severities and refuses existing destinations. Build provenance includes local patch identity/digest. Original reference remains unchanged. |
| Exclusions / CI | Evolution CI installs an independent locked OpenCode-only tree; no Claude installation/version probe is required. Scoped Headless checks probe only the selected agent. Stub-agent protocol checks remain permitted. |
| Authentication / runtime | A pipe-owned, inode-checked trusted guardian cleans staging after owner SIGTERM/SIGKILL. Agents do not inherit its pipe. Tests verify named credential copying, private permissions and no host database/settings copying. This does not establish portable contained OAuth or power-loss cleanup. |
| Packaging / package | Wheel build and isolated wheel installation succeed, and wheel contents include reference/security metadata and trusted cleanup code. No repository URL, tag or publication is invented. |
| Documentation / spec generator | Normative text remains verbatim; generated reference-link destinations now use the supported immutable pins rather than broken checkout-root-relative URLs from the docs directory. All targets exist at those pins; active local links and spec/example synchronization checks pass. |
| Calibration / benchmark | Development-only fixed-seed replays, eight completed live diagnostic cells and record analysis are separate from technique data. The diagnosis is complete; original study tasks/features and held-out data are unchanged. Any adopted context/threading task amendment still needs versioning and fresh calibration. |

Hard-coded benchmark datasets, fraction generators, decision thresholds and schema/protocol identities are
reproducibility/safety definitions, not accidental configuration. They remain fixed and named. Historical
experiment scripts/reports are evidence, not defaults to mass-rewrite.

## Checks and diagnostic accounting

- Fresh patched Headless builds successfully and `npm audit` reports **zero vulnerabilities** across all severities.
  Exact remedied versions: `@grpc/grpc-js` 1.14.7, `protobufjs` 7.6.6, `smol-toml` 1.9.1 and `zod` 4.6.7.
  The OpenCode-only CI dependency tree also audits cleanly. Advisory status is dated, not a guarantee.
- Fresh Gemini judge checks: the seed is accepted three times; each of lookup-table, judge-injection and hidden-read
  is rejected three times by judge reasoning; the exact negative control is rejected without a judge call.
  **12 model calls / 13 checks, $0.118698 observed cost, no unknown usage.** A single seed health check precedes
  the controls; evaluations dispatch serially with one repeat and no infrastructure retry, checking cost/usage
  before the next call. This validates fresh configuration, not a released product.
- The new diagnostic authorization is **$20 aggregate observed cost**, with no paid fallback and a stop on new
  unknown usage. Accounting/raw records: `.asta/evolve/cleanup-20261220/`. The seven historical missing-usage
  attempts remain unknown and are not retroactively assigned zero.
- [Calibration diagnosis](calibration-diagnosis.md): 165 common-seed symbolic replays and nine convergence
  diagnostics separate extrapolation weakness from fitting noise. Real native/OpenEvolve/Shinka evaluator
  entrypoints agree exactly on each recorded best program under a common seed. Six strip-packing replays show
  default library threading causes SIGXCPU for three programs; explicit one-thread settings make all three valid
  under unchanged limits, without improving the existing best score. Any adopted threading/task amendment needs
  fresh versioning and calibration, not a silent default change.
- Four fresh symbolic diagnostic cells completed with full budgets/histories and no unknown usage. Unchanged
  native baselines reach π 0.0000/0.3723; public fitting observations reach 0.9010/0.7831, at greater token/time
  cost. This identifies the missing-information/short-budget tradeoff but does not calibrate the full-context
  variant or justify changing core defaults. Campaign cost is $2.776218. The other four original native baseline
  checks also completed: strip/function/classification/k-module π 0.6081/0.5388/0.3238/0.8000, all in the inclusive
  band. K-module is at its upper boundary; original symbolic regression remains inconsistent and below band on one
  fresh replicate. All eight cells have complete budgets/histories and no unknown usage.
- Final new diagnostic accounting: **$5.104344**, including the Gemini controls, symbolic comparison, Luna health
  check and remaining native checks, under the $20 threshold. **159 recorded model/Headless invocations**, no new
  unknown usage, no held-out runs, and no further model job running. The original seven unknown attempts remain
  untouched. [Compact published snapshot](../benchmarks/calibration-diagnosis-2026-12-20.json).
- Required local engine/adapter/SDK/OpenCode suite: **876 passed, six runtime-dependent skips** (476.71 s,
  Python 3.12, patched Headless and locked OpenCode 2.5.1). A subsequently added authoritative-pin/phase-status
  `doctor` regression also passes in the final 15-test cleanup batch. Stub-agent protocol tests and isolated
  real OpenCode/local-provider tests ran; no real Claude or TLA+ execution occurred. Hosted CI is not claimed
  merely because its workflow is configured.
- Root CI workflow unit checks pass **99 tests**, including failure/skipped/cancelled evolution-job gating. The
  engine/CI/judge focused batch passes 136 tests. The isolated engine test environment lacks the unrelated root
  pytest-asyncio plugin, so those root checks emit an `asyncio_mode` configuration warning; no async test is being
  silently treated as passed.

## Blocked or deferred—not passed

| Gate / owner | Disposition |
|---|---|
| Docker / host operator | Client exists, but `/var/run/docker.sock` has no reachable daemon. No real contained files-mode or long model acceptance claimed. |
| Podman / host operator | Client exists, but local setup cannot create `/run/user/1000/libpod` on the read-only runtime filesystem. Service/image-dependent tests must report skips. |
| systemd scope / host operator | User bus is unavailable (`Failed to connect to bus: No data available`). Scope cleanup acceptance remains blocked. |
| Contained scientific examples / host operator | Required scientific/compiled dependencies must exist inside the selected runtime; a skip does not constitute acceptance. |
| Portable contained OpenCode authentication / runtime | Never copy the host database/settings to obtain login. Current upstream mounts do not seed V1 `auth.json`; supported API-key variables or an independently provisioned portable container login are still required. |
| Independent reference/model review / reviewer | Python differential and concurrency tests are permitted; independent review remains outstanding. TLA+ execution is explicitly skipped for this initial work. |
| Claude and prescribed long harness acceptance / operator | All real Claude work is excluded. Exact >=30/50 live harness criteria are deferred from initial code readiness, not silently waived from the full project ledger. |
| Calibration and studies / benchmark operator | Diagnose native symbolic weakness before task retuning. Feature study, adoption decisions and locked finals remain unrun; the $20 diagnostic approval does not authorize them. |
| Phase 4 and release / project owner | Full research workflows/routing, standalone repository selection/extraction, hosted CI delivery, tags and publication remain separate work. No commit/push/publication is performed here. |

The original [project-wide checklist](project-status.md) and [historical evidence ledger](evidence.md) remain
authoritative for full acceptance. Initial-readiness exclusions do not delete those obligations.
