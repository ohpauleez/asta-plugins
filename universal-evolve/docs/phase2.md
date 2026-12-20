# Phase 2 implementation and acceptance

Implementation date: 2026-12-12. **Implemented, not fully accepted or released.**

## Current status (2026-12-20)

The fork/version/adapter references below describe the dated Phase 2 milestone, not the current runtime. Supported
Headless is now the [pinned upstream main build](headless.md); the old native OpenCode adapter remains removed.
The [52-cell live regression](live-headless-regression.md) and evaluator-launch repair pass, and the latest local
suite has 860 passes with six runtime-dependent skips. These ten-proposal cooperative-message cells do not replace
plan Phase 2.7's >=30-proposal in-session runs in both harnesses or >=50-proposal Claude/cooperative-none and
OpenCode/contained runs. Portable contained authentication, actual files-mode containment, skipped runtime gates
and hosted CI remain open. See [project-status.md](project-status.md) for the current checklist and estimate.

## Historical Phase 2 evidence

## Review fixes (2026-12-12)

A code review of this phase found three defects that blocked live contained or long runs, and several smaller ones.
Plan revision 5 records each finding and its resolution (Appendix F). In short:

- **Contained attempts.**
  - The container name now reaches Headless as two arguments; the old `--docker-arg=--name=…` exited 2.
  - The disposable worker replaces its environment with the filtered one. Previously the SDK merged the operator's
    other credentials back in.
  - OpenCode v1's `.local/share/opencode/auth.json` is staged; the old path was one OpenCode never reads.
- **Leases.** Renewal sets a floor (max(current, now + `--by`)) and never stacks. Each 10 s heartbeat used to add a
  whole lease. The runner renews at half a lease and no longer writes heartbeats.
- **`run` choices.**
  - An in-session run needs `--proposer`, and a Headless run needs `budget.cost_usd` or `--no-cost-limit`.
  - The agent, resolved model and limits are printed before the first call.
  - `proposer.toml` records the effective proposer; `run.toml` stays frozen.
- **`run` failures.** Oversized packets are skipped (10 in a row exit 12). Other runner failures cancel the running
  calls (still counted) and leave the run resumable, instead of stopping it for good as `operator`.
- **Smaller fixes.**
  - A 5 s kill grace (longer than the SDK's own 2 s).
  - A `status` warning for cost under uncounted bases.
  - `self-check` decided by the packet's own profile.
  - Staging sidecars removed after publication; managed message responses no longer copied.
  - An editable local `asta evolve` install.
- **OpenCode v2.** Testing found that v2's shared background service ignores the read-only permissions Headless
  supplies (the agent wrote a file through its shell tool), and that v2 rejects `--variant`.
  - The Headless fork in `references/headless-cli` (0.7.1, local build, not installed globally) runs v2 with
    `--standalone`, v2 permissions and policies, and `model#variant`.
  - It also adds `HEADLESS_AGENT_BIN` (for example a bubblewrap wrapper) and seeds OpenCode v1's `auth.json` into
    Docker. Its `capabilities` advertise `opencode-v2`, `agent-bin-override` and `opencode-docker-auth-seed`.
  - Preflight refuses OpenCode v2 without `opencode-v2`.

**Checks.**

- Engine suite: 333 passed, 5 skipped with the default 10,000 differential histories (the same Podman/contained
  skips).
- Lint and the spec snapshot check pass.
- The new tests include a contained run through the real SDK that fails if the worker keeps its own environment.
- The fork: 817 tests (814 passed, 3 platform skips), with a local `sqlite3` shim so the session-store tests run.
  Its Python SDK passes 70 tests.
- The OpenCode adapter passes 11 tests. (The fork's native adapter was removed later, when the fork synced with
  upstream `main`; upstream installs the skills in OpenCode with `npx skills add`.)

**Live checks.** These used `github-copilot/gpt-6-luna` under a separate $5 authorization. They cost about **$0.022**
in total, native-reported.

- Through the fork, an `--allow read-only` probe had only `glob`, `grep`, `read`, `webfetch` and `websearch` and
  created no file. The default-allow control created it.
- The bubblewrap wrapper `bw-opencode` ran through `HEADLESS_AGENT_BIN` with `#high`.
- A native `run` on circle-packing-26 (4 proposals, message/cooperative, concurrency 2) recorded 4 attempts.
  - Cost was $0.0205 against a $1 threshold, with no warnings, and the history is complete.
  - Best development score: 2.633822 (seed 2.166667).
  - One reply named `parent/pack.py` and was a parse failure; the grammar is unchanged.
- This is not 2.7 acceptance. That needs ≥ 50 proposals, the contained profile (no Docker daemon here) and Claude.
  Evidence: `/tmp/opencode/p2-review-live/`.

## Survey and decisions

The fork starts from `7b9b382` (semantic core) and `7b52833` (OpenEvolve compatibility).
Selection, safe responses, leases/claims, workers, research inputs, recovery and
replay already existed. Phase 2 adds the native unattended proposer lifecycle and
Asta distribution, without replacing that core or adopting Phase 3 techniques.

The operator chose to keep the engine in this checkout and defer its repository
split/release. `asta evolve` therefore uses an installed engine, this checkout's
local package, or `ASTA_EVOLVE_SOURCE`; it does **not** advertise an invented git
URL or attempt a nonexistent tag. Before release, move the engine, configure a
real git source, tag `v<minimum_version>`, and bump asta.conf for each engine tag.

The saved `smoke`, `compare` and `compare-run2` records were inspected. The first
20-proposal comparison reached development scores 2.63109 (native) and 2.63006
(OpenEvolve). In the second, all native proposals failed to parse because the
user's OpenCode `plan` agent refused to implement, while OpenEvolve reached
2.63533. The latest Phase 1 commit already corrected this by pinning `build` in
workspaces and stripping harness-session variables. These anecdotes do not
justify changes to the grammar, selection defaults or claims of superiority.

## What changed

- Native `run`: Headless SDK when importable, CLI otherwise, plus a command
  proposer. Preflight and one nonblocking run lock precede issuance.
- Permanently counted attempt documents and domain events, durable
  `attempts/a-*/{prompt.md,response.txt,usage.json,proposer.log}`, and usage counted
  once per physical call, not again at tell. Missing usage remains unknown.
- Registration-gated disposable worker processes, named containers, bounded
  retries, lease renewal, signal/stop cancellation and recovery of dead owners.
  Managed issuance is atomic, and a restarted runner can finish its leased
  packets while draining. Changing their proposer configuration is refused.
- Safe raw submissions published before protected-region restoration, with
  hashes and paths on packet rows. In-session raw responses are now captured;
  physical in-session calls remain unknown, so history remains incomplete.
- Public `self-check` on cooperative leased workspaces, with no ranking launches.
- Contained native proposers stage named authentication files rather than whole
  host settings directories. OpenCode's DB, service credentials and plugins are
  not copied. A portable container login is needed for DB-backed native auth.
- Local-development `asta evolve`, including a real lower-version stub test.
- `asta-evolve` marketplace bundle, depending on asta-tools and asta-flows:
  evolve-setup, evolve, evolve-inspect and their supporting workflows. Existing
  upstream skills and assistant routing are unchanged.
- OpenCode reference rewriting, catalog/package/native-runtime assertions and
  enable-bundle support for the new bundle. Skill counts derive from the catalog.

## Checks and limitations

- Full engine suite: **316 passed, 5 skipped**, with the default 10,000
  differential histories. The skips were the default-environment Podman
  proposer canary/deadline tests and two contained example tasks. The proposer
  canary is separately run successfully through the configured Podman service.
  The final command-UTF-8/response/report regressions and full Headless matrix
  were also checked in a focused **87-test** run, all passing.
- Native runner tests exercise concurrency 1–4, physical failures/retries,
  no retry on parse failure, cost/unknown-cost stopping, raw records/replay,
  command proposals, lock/preflight failures, a hung proposer, dead-owner
  recovery and cooperative self-check. No model calls are needed.
- Real Headless Docker mount construction is exercised through Podman with a
  digest-pinned Python image. Hostile code attempts to read final/development
  files, another packet/run, fake-home secrets and config-directory canaries.
  The matching cooperative test deliberately demonstrates disclosure. This is
  mount-construction evidence, not live model/agent acceptance or a claim for
  every Docker deployment.
- OpenCode npm package plus real V2 native registry/prompt tests: **11 passed**
  using the adapter's pinned OpenCode 2.0.15 binary, including in-app
  enable-bundle/disable-bundle and prompt visibility for all three evolve skills.
  All 30 skills validate. (The adapter, these tests and the OPENCODE_RESULT
  fixtures below were removed when the fork synced with upstream `main`.)
- The root plugin suite initially exposed stale CI test fixtures missing
  OPENCODE_RESULT, introduced by the earlier OpenCode integration. The fixtures
  now supply that result, and a new test explicitly requires OpenCode success.
- The corrected plugin suite passes **1,045 tests with 8 skips**. The workspace
  suite passes 2,341 tests with two inherited-locale failures; both failures pass
  when re-run with LC_ALL=C.UTF-8 and PYTHONIOENCODING=utf-8:surrogateescape.
  No unrelated workspace code was changed.
- The literal root `make ci` was blocked by latest Ruff formatting Python code
  fences in the operator's untracked `evolve_implementation_review.md`. That
  user-authored review is not rewritten or discarded to make a check pass.
  Individual lint, plugin, skill and adapter checks are run separately.
  A legacy Ruff 0.14 formatting check passes, but that older linter produces
  pre-existing F811 pytest-fixture false positives; modern Ruff lint passes.

The portable `scripts/phase2-smoke.py` completed a **50-proposal** command-proposer
run on circle-packing-26 with bubblewrap evaluation, a final verifier outside the
task, sealing and reports. All 50 submissions were evaluated; no parse failures,
timeouts or evaluator errors occurred. There were 51 valid/admitted candidates
including the seed and 14 functional duplicates. The deterministic proposer
deliberately shrinks grid radii, so this is not evidence of search improvement.
All 50 usage records are not_applicable (no model calls). Records replayed
exactly and the independent final assessment completed. Local evidence is at
`/tmp/opencode/phase2-native-smoke/run/`; reproduce on another host with:

```sh
python scripts/phase2-smoke.py OUTPUT --work-root /outside/project/work
```

Runtime checks in an outer sandbox may need a writable XDG_RUNTIME_DIR and the
existing Podman user service. A Docker client can discover that service through
DOCKER_HOST, but the host's Docker 29 client encountered an attach protocol 409
against Podman 4.9; the Podman remote CLI works. For the mount test, put pytest's
temporary files on a path visible to that service, rather than an isolated /tmp:

```sh
CONTAINER_HOST=unix:///run/user/$(id -u)/podman/podman.sock \
  python -m pytest tests/security/test_proposer_canaries.py \
  --basetemp=.scratch/phase2-canaries
```

## Live acceptance is still open

The operator authorized OpenCode `github-copilot/gpt-6-luna`, at most 50
proposals, with a **$5 observed-cost threshold** and no paid fallback. It was not
used to silently substitute cooperative execution. No new model spending was
performed: the published Headless image has OpenCode 1.14.25, not the host's V2,
and native DB-backed authentication is not safely portable by copying the DB.
The operator requested Podman/bubblewrap tests; real Podman canary checks and
the bubblewrap evaluator checks provide zero-spend runtime evidence instead.

Still required for 2.7: the >=30-proposal in-session runs in both Claude Code and
OpenCode (including permission behavior), the >=50-proposal Claude
message/cooperative-none and OpenCode message/contained runs, valid records,
funnels and reports. Claude Code is absent on this host. Do not label a fake
proposer run, a container mount check or an old-image run as that acceptance.

Remaining release debt also includes earlier independent-model review, full
Docker/systemd evidence, hosted CI/compat and Phase 0 template acceptance. A
killed worker's authentication-staging cleanup was still open at that date. The
[2026-12-20 cleanup](cleanup-status.md) adds a pipe-owned trusted guardian and dedicated SIGTERM/SIGKILL regressions;
it does not close unavailable runtime or live contained-agent acceptance. No
release, benchmark or new technique-default claim is made here.
