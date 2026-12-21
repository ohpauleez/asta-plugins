# universal-evolve: implementation plan (staged hybrid), revision 8

**Status:** revision 8, 2026-12-19.

- Revision 1 was reviewed. Appendix A maps every review finding, plus the additional findings of the follow-up analysis.
- Revision 3 adds what the OpenEvolve and AlphaEvolve case studies teach, and corrects the Asta integration against
  the repository (`evolve_plan_analysis.md`). Appendix C maps every finding to the section that resolves it.
  Appendix B says where `universal-evolve` fits Asta.
- Revision 4 amends the contract after the review of the Phase 0 implementation
  (`evolve_implementation_review.md`): limits drain a run instead of stopping it, a submission is never stranded by
  the evaluation budget, the trusted scorer decides validity in split mode, launches get a minimal frozen
  environment, events are small, and projections are appended. Appendix E maps every finding to its resolution.
- Revision 5 amends the contract after the review of the Phase 2 implementation: renewal sets a floor and never
  stacks, `run` needs an explicit proposer and a cost threshold (or `--no-cost-limit`), runner failures leave the
  run as a crash would, oversized packets are skipped, contained proposers get an exact environment, and OpenCode
  v2 needs the Headless fork. Appendix F maps every finding to its resolution.
- Revision 6 amends the contract after the review of the Phase 3 implementation: Shinka exports map islands and
  N + 1 generations and the shim is pinned, gated and killable; OpenEvolve and Shinka exports need a cost threshold
  or `--no-cost-limit`; unpriced usage is unknown cost; techniques are bounded and failure-tolerant; proposers see
  the objectives; the judge receives submissions as data; evaluator calls on OpenCode v2 use an isolated no-tools
  wrapper; and adoption uses the pre-registered task lists. Appendix G maps every finding to its resolution.
- Revision 7 acts on the Phase 3 development matrix. Packets show the score, outcome and feedback of every candidate
  they show. The development tasks are replaced by harder variants, which a calibration pilot must place in range
  before technique data are collected. AUC becomes a pre-registered secondary measure. Appendix H maps every finding
  to its resolution.
- Revision 8 replaces the local Headless fork with upstream main at commit
  `48168794274a237c040750bd1849cf4d57f23052`. SDK and CLI installations are pinned together; OpenCode preflight
  checks the upstream command contract instead of fork markers, and binary replacement uses `OPENCODE_CLI_BIN`.
  The revision-7 tasks, adoption rules and pre-registration are unchanged. Earlier records and evidence retain
  their original runtimes; this update authorizes no live spending or locked-final runs.
- This plan is implemented directly. §§4–10 are **normative**: they become `docs/spec.md` in the engine repository,
  and the tests in §15 check them.
- Phases 0–3 are implemented in `asta-plugins/universal-evolve/` and are not yet accepted; the evidence ledger lists
  what remains.

**Current project state (2026-12-20; feature design/rules unchanged).** The latest full engine/reference suite passes 915
tests with six runtime-dependent skips. The selected Headless-main regression completed 52 live comparison cells
(26 Luna and 26 repaired Sol), with complete budgets/histories and no cross-arm scoring-identity mismatch. Gemini
4 Neon passed the judge seed/controls/traps; the evaluator-launch repair removes threaded Python preexec_fn while
preserving resource limits and fencing. This is functional/exploratory evidence, not full phase acceptance or a
default-changing experiment. Known aggregate reported cost is $16.897063; seven historical missing-usage attempts
remain unknown. That regression authorization does not authorize the feature-default or locked-final study.

Banking77/Luna and the fifth adoption task (`strip-packing-75`) are settled. The initial-readiness cleanup now
centralizes defaults/pins, updates the Gemini preparer, audits a recorded local Headless patch and tests authentication
crash cleanup. Eight fresh diagnostic cells completed at $5.104344 with no unknown usage under a new $20 threshold.
At that point four native Sol tasks were in the 0.2–0.8 band (k-module at 0.8), but symbolic regression reached 0.0000/0.3723
after the repaired regression's 0.0736. Diagnosis rules out evaluator-route mismatch; explicit public fit data helps
to 0.9010/0.7831 but overcalibrated one pilot. This prompted the explicit information/threading amendment and
confirmation below, without changing core defaults or using held-out data. See
[cleanup](universal-evolve/docs/cleanup-status.md) and [diagnosis](universal-evolve/docs/calibration-diagnosis.md).

**Subsequent pre-study amendments (2026-12-20; before feature data).** The user chose complete public fitting
observations for every arm. Fresh `full-fit-v2` symbolic preparation embeds all observations in the immutable task
description, fixes four restart schedules per law independently of candidate/engine/replicate IDs, and pins numerical
libraries to one thread. Original examples remain preserved. The separately registered `gap-v3` diagnostic uses
400 fresh observations in a 25% shorter fit window and unchanged scored windows, with fresh development noise;
it withholds no acquired observations, uses no final data and recomputes its own generating-law noise reference.
Fresh pilots confirm full-fit-v2 at 0.5309/0.5814/0.5634 (post-startup-fix 0.4339). The other selected baselines
are in band; no gap/difficulty change is needed. Derived tasks inherit the amended source; feature
generators, arms, counts, objective bounds/weights and decision rules below remain unchanged. The decision path
now rejects missing whole arms, duplicate/unplanned cells and invalid provenance/origin, and requires estimable
MO quality evidence. Generated study manifests remain unauthorized and retain operator limits. Asta access and a
real literature query and research-note path pass after the sandbox mount adjustment. Final follow-up reported
cost is $12.668537 under its separate $20 threshold, with no new unresolved model usage. The original conservatively
flagged startup rejection remains preserved with the user-acknowledged proof that no model was dispatched; a native
startup routing/binary fix and fresh tests pass. Short resource probes pass at 12 calls, not 8/4 cells; full joint
cell/evaluator sustained limits remain distinct. No model job is running. See
[pre-study-readiness-2026-12-20.json](universal-evolve/benchmarks/pre-study-readiness-2026-12-20.json) and
[evidence.md](universal-evolve/docs/evidence.md); a separate additional $20 covers diagnostics,
not the study or held-out finals.
The registered 192-cell Sol/95-cell Luna feature study, its decisions and locked finals remain unrun as of 2026-12-20.

**Feature-default study execution and follow-up (2026-12-21).** The pre-registered 192-cell Sol campaign (`design.json`,
full-fit-v2/thread-pinned development tasks, no held-out calls) ran under an explicit $175 cap (8 h 20 m at 6 cells,
$136.09 observed cost, 0 unknown usage; the 95-cell Luna context campaign was skipped to stay within the 8–10 h
window). All 185/192 completed cells have complete budgets and histories, including all 24 `v0`, 42 `cfg-*`, 18 `mo-*`,
and 33 OpenEvolve/Shinka cells. Seven `diverse-seeds` cells timed out at 900.1 s during `start` (`strip-packing-75`
`ff-16` and `prompt-classification-12` `ff-09, 10, 12, 13, 14, 15`) due to hardcoded `STEP_SECONDS = 900`. Formal
`benchmark decide` verdicts keep `pareto-selection` off, `front-inspirations` on, and `map-elites-cells` not
recommended; the remaining 12 features return `insufficient_evidence` solely from the seven `start` timeouts, and
exploratory partial OLS across all five adoption tasks shows no individual feature passing the adoption bar. All v0
defaults remain unchanged pending operator review. Two engineering fixes from the run are now implemented and tested:
`start_timeout_seconds` derives `start`'s step timeout from the seed/evaluation plan up to `timeout_seconds`, and
`_valid_proposal` counts validly-screened `not_promoted` candidates in `valid_rate` without ranking them. Because the
single-replicate all-on arm (`ff-16`) ranked high in π while spending 1.24×–2.29× more cost, a **45-cell exploratory
combined-bundle follow-up** (`v0` 10p vs `v0-compute-matched` 13p vs `bundle-all` 10p × 5 adoption tasks × 3
replicates, ~2 h, ~$30, not yet authorized) is recorded in §17.6 and Appendix H. **Phase 4 (2026-12-21)** is now
implemented and verified end to end (all nine §12.4 research workflows, `asta-assistant` routing, `fork --set`,
`note add --research-step`, unbiased `packets` export, 930 passing engine tests with 6 host-dependent skips, and all
§16 Phase 4 end-to-end runs with 25 indexed artifacts under `.asta/evolve/`; 10 live runs, `$0.185414` observed
`native-reported` cost under a `$100` cap, 0 unknown usage, plus hosted Asta literature, DataVoyager, and Theorizer
runs; PyPI `asta-theorizer==0.2.0` lacks a local `theorize` CLI so hosted `asta generate-theories` with
`mission_statement` was exercised). Locked finals, independent model review, containment/long-harness gates, hosted CI,
and the repository/release split remain open. Phase 5 is a deferred extension backlog, not all a v0.1.0 prerequisite.
See [evidence ledger](universal-evolve/docs/evidence.md). Historical review/phase dispositions below retain their dates.

**Reference code.** The engines this plan borrows from, or exports to, are checked out under `references/`, which is
not committed. Links of the form [`references/openevolve/…`](references/openevolve/) point into those checkouts.
Appendix D gives each project's upstream URL, the pinned commit and its licence, so the code can be found without the
local copies.

**Direction:** staged hybrid. The plan has three parts:

- open, versioned formats for tasks, evaluations, proposals and runs;
- a small ask/tell evolutionary engine. It owns state, budgets, evaluation and selection. Proposals come from the
  agent or harness: in-session subagents, [Headless](https://github.com/RobertTLange/headless-cli) for unattended
  runs, or any command;
- `export` and `import` to proven engines: [OpenEvolve](references/openevolve/) first,
  [ShinkaEvolve](references/ShinkaEvolve/) second. They serve as baselines and for large runs.

---

## 0. Goals, constraints and non-goals

**Goals**

1. `universal-evolve` is a generic, independent tool for evolutionary discovery and optimization. Additionally, it complements the
   Asta tools and workflows and works from Claude Code and OpenCode.
2. It standardizes the **task format, evaluator protocol, proposal protocol and run record**, so other tools and
   harnesses can integrate without special cases.
3. Proposals come from the agent or harness. No provider API keys are needed by default.
4. Proven engines remain available through `export` and `import`, with explicit fidelity limits.
5. **Ranked scores come only from the engine's own evaluator launches, under the run's single evaluation identity.**
   Proposers never report scores.
6. **Every guarantee names the trust profile under which it holds** (§2). Claims are not stronger than their
   evidence (§15).
7. **Research context enters a run only through recorded channels:** seed candidates, injected candidates and run
   notes (§4.2, §5.6). They are hashed and logged, so a run with literature in the loop can still be replayed and
   audited, and none of them can change a score.

**Constraints**

- No special treatment for any harness, project or prototype. Integration goes only through §4's formats and
  protocols.
- Not every reference engine is supported. Techniques are combined only when benchmarks justify them (§14, §17).
- Skills must work in Claude Code and OpenCode, using portable features only: skills, the CLI, the shell, and
  subagents where available.

**Non-goals for v1**

- Changing the evaluator within a run.
- Resuming imported runs.
- Hard spending guarantees.
- Accepting submissions after a lease expires.
- Confidentiality in the cooperative profile.
- `directory` candidates and coevolution. (Multi-objective problems are **in** v1: §8.6.)
- GPU and other device scheduling; evaluators that need accelerators manage them themselves (§14, later).
- Multi-host runs.
- A native OpenCode tool or MCP server.
- Reproducing published state-of-the-art results outside of base evaluations.

---

## 1. Resolved decisions

| # | Decision | Resolution |
|---|---|---|
| D1 | Engine location | A separate repository and package, `universal-evolve`, with CLI `universal-evolve`. When integrated with the `asta-plugins`, it is invoked through an `asta evolve` passthrough in the asta-plugins fork (`install_type = "git"`). A git passthrough installs **exactly** the tag `v<minimum_version>` ([`src/asta/utils/passthrough.py`](src/asta/utils/passthrough.py), `install_tool`), so every engine release that Asta should use bumps `minimum_version` in `asta.conf`. The CLI **must** implement `--version`: the passthrough silently skips its minimum-version check when `--version` fails (`version_meets_minimum(None, …)` returns `True`). **Until its first release** (Phases 0–1) the package is developed in `asta-plugins/universal-evolve/`; it moves to its own repository before the Phase 2 passthrough, because the passthrough builds `<install_source>@v<version>` and cannot address a subdirectory, and engine tags must not share asta-plugins' tag namespace |
| D2 | Skills | A new `asta-evolve` bundle in the fork's marketplace, depending on `asta-tools` and `asta-flows`. The `asta-flows` dependency exists because `explain-with-theorizer` uses the local `theorize --mission-statement` that `asta-flows:run-workflow` sets up (§12.4). Because of it, `asta-flows` can never reference `asta-evolve` (that would be a cycle), so the cross-tool research workflows live in `asta-evolve`. No upstream skill edits in Phases 0–3 |
| D3 | Default proposer | In-session when an agent is driving interactively; [Headless](https://github.com/RobertTLange/headless-cli) for `universal-evolve run` |
| D4 | Headless access | Python SDK `headless-cli` (extra `universal-evolve[headless]`, Git dependency with `subdirectory=python`) and separate npm CLI built at upstream main commit `48168794274a237c040750bd1849cf4d57f23052`. SDK preferred when installed, CLI otherwise. Both still report 0.8.0; the release lacks required fixes, so versions alone are insufficient. `scripts/install-headless.py` reads the SDK pin and builds the CLI without changing global tools. The exact mapping and behavioral gate are in §7.3 |
| D5 | Candidate kinds in v1 | `file`, `files` and `prompt`. Exporters accept single-file tasks only (§10.1) |
| D6 | Runtime and state | Python ≥ 3.11; dependencies `click` and `jsonschema`. **SQLite is authoritative.** The open record is a set of projections that can be rebuilt from it (§5.5) |
| D7 | First baseline | OpenEvolve: `export`, the Headless bridge and `import` (Phase 1) |
| D8 | Locations | Runs at `.asta/evolve/<YYYY-MM-DD>-<task-name>/`. Proposer workspaces **outside any project tree**: by default at `$XDG_CACHE_HOME/universal-evolve/work/<run-id>/<packet-id>/`; the Asta skills pass `--work-root ~/.asta/evolve/work` for in-session runs, because the existing `approve-asta-files.sh` hook auto-approves writes under `~/.asta/` (§7.1, §12.3) |
| D9 | Trust model | Two profiles, **cooperative** (default) and **contained** (§2). Contained is required for proposers with full tool access, and recommended for untrusted candidates |
| D10 | Budget units | Proposals are issued packets, consumed permanently. Evaluations are physical evaluator launches, reserved before launching. Finalization has its own budget. Physical proposer attempts are capped per packet (§5.3) |
| D11 | Ranking | Only candidates that complete the ranking stage, with every repeat valid, can be ranked or archived (§6.2) |
| D12 | Evaluation identity | One identity per run. A change stops the run; continuing needs a new run or `fork` (§6.1) |
| D13 | Finalization | `finalize` **seals** the run before revealing any held-out result. Further search needs `fork`, which marks the new run `final_exposed` (§9) |
| D14 | Cost | `cost_usd` is an **observed-cost stop threshold**, not a hard cap. Billing for Claude and Codex defaults to `subscription` (no paid fallback) unless authorized (§5.3, §7.3) |
| D15 | Imported runs | Inspectable and finalizable, never resumable (§4.6) |
| D16 | Technique adoption | A pre-registered rule on development tasks only. A locked final matrix is run once (§17) |
| D17 | Research inputs | Several seed candidates (`candidate.seeds`), mid-run injected candidates (`inject`) and run notes (`note add`). Injected candidates use proposal budget and are scored by the engine like any other; notes are immutable, hashed and shown to later packets (§4.2, §4.4, §5.6) |
| D18 | Final kinds | `[final] kind = "heldout"` (default) seals the run before revealing anything, as in D13. `kind = "verify"` is an independent re-verification that reveals no hidden data, so `verify` may run at any time and never seals (§9) |
| D19 | Multi-objective problems (v1) | Tasks may declare 2–4 objectives with directions, normalization bounds, and an explicit combination: a weighted sum, a weighted Chebyshev (worst weighted objective), or a priority order. The **engine** computes the ranking score from them, so weights live in the configuration and the evaluation identity, not in evaluator code. The engine also keeps a Pareto front of ranked candidates, used for reports, `best`/`verify`/`finalize` on the front, and inspirations. Pareto *selection* is a further v1 technique behind a switch (§8.6). No reference engine selects by dominance, and every case study combined its objectives into one number (Appendix C) |
| D20 | Reference pins | The `compat` gate pins the commits checked out under `references/` (Appendix D). Engine-specific claims in §10 were checked against those commits |
| D21 | Limits drain; stops cancel | Reaching a limit (proposals, evaluations, wall time, stagnation, target) **drains** the run: nothing new is issued, but leases run to expiry and evaluations finish. Only `stop`, an evaluation-identity change and the cost threshold **stop** it, with `stop_grace` and then cancellation (§5.2). Revision 3 stopped on every limit, which cancelled the last batch of proposals after 60 s |
| D22 | Who judges a failing candidate | In split mode the trusted scorer decides validity, even when `execute` failed, and sees the end of its stderr (`{exec_log}`). Only evaluator and infrastructure failures are `error` and retried; a candidate that crashes is `invalid` with feedback, one that hangs is `timeout`, and one that breaks the protocol is a `fault` (§4.3, §6.2) |
| D23 | Launch environment | Launches inherit nothing from the calling process except names listed in `evaluation.pass_env`. `PATH`, `HOME` and `LANG` are frozen into the run at `start`, are part of the evaluation identity, and executables are fingerprinted where they will run (§6.1, §6.5) |
| D24 | Record growth | Events carry field-level patches and domain payloads, never whole documents; usage records are documents of their own; projections are appended; transactions copy only the documents they touch (§4.6, §5.5). The cost of a transaction does not grow with the length of the run; what remains is loading the run once per process and the recovery scan (§15) |

---

## 2. Trust model and profiles (normative)

### 2.1 Actors, assets and assumptions

| Actor | Trust |
|---|---|
| Operator | Trusted |
| Task author (`evolve.toml`, evaluators, data) | **Explicitly trusted.** Evaluators run with the operator's authority |
| Proposer (agent or model) | Fallible. In the cooperative profile it is assumed to follow instructions; in the contained profile it is treated as untrusted |
| Orchestrator (the agent or skill driving `ask`/`tell`, `inject` and `note add`) | Fallible, like a proposer. What it injects is untrusted candidate code, and its notes are proposer-visible context. Neither can set a score: injected candidates are evaluated by the engine, and notes never reach the evaluator |
| Candidate code | **Untrusted for scoring integrity.** It may try to game the evaluator (reward hacking). How safe it is to run depends on the profile |

**Assets:**

- the held-out evaluator and its data;
- private metrics;
- authoritative results;
- budgets and credentials;
- host files and secrets;
- other runs and packets.

### 2.2 Profiles

There are two profile settings:

- `evaluation.profile`, which applies to evaluator launches;
- `proposer.profile`, which applies to Headless and command proposers. **In-session proposers are always
  cooperative.**

**Cooperative profile**

- **Evaluation:** subprocesses with rlimits, run as the operator's user, with a minimal environment (D23): the
  operator's secrets are not passed to candidate code unless `evaluation.pass_env` names them. Same-user code can
  still read the operator's files.
- **Proposers:** run on the host. Restrictions on what they may read are *instructions only*.

**Contained profile**

- **Evaluation:** bubblewrap, Podman or Docker (§6.5). Only the declared inputs are mounted, and there is no network
  unless the task sets `network = true`.
- **Proposers:** Headless `--docker`. Only the packet workspace and the agent's authentication files are mounted.
  The proposer keeps network access, because it needs its model API.

### 2.3 Guarantees by profile

| Guarantee | Cooperative | Contained |
|---|---|---|
| Budgets, state machines, at most one committed outcome, recoverable records (§5) | Yes | Yes |
| Ranked scores come from engine launches on an immutable snapshot, under one evaluation identity (§6) | Yes | Yes |
| A candidate cannot forge `result.json` or read hidden data | **No** (same user); with split evaluation the separation is structural only | **Yes, with split evaluation** (§6.4); checked by the adversarial suite |
| A proposer cannot read private metrics, held-out material, other packets or other runs | **No** | **Yes**; checked by canary tests (§15) |
| Proposer network access restricted | No | No (it needs the model API) |
| Environment variables of the operator hidden from candidates | Yes, except `evaluation.pass_env` (D23); files are not hidden | Yes, except `evaluation.pass_env` |
| Stop and timeout kill every process | Process group only (detached descendants can escape), or optional systemd scope | Yes (container or `--die-with-parent`) |

### 2.4 Rules

- Headless proposers in `files` mode get full tool access (`--allow yolo`), so they require
  `proposer.profile = "contained"` unless `--trust-local` is given.
- Reports, `run.json` and skills always state the profiles in use. A claim in a report names the profile it holds
  under.

---

## 3. Architecture

```mermaid
flowchart LR
  subgraph Formats["Open formats (universal-evolve/*/1)"]
    SPEC[Task spec evolve.toml]
    RES[Evaluator result result.json]
    PKT[Packet workspace and packet.md]
    REC[Run record: projections of the authoritative store]
  end
  subgraph Engine["universal-evolve engine"]
    CLI[CLI]
    STORE[(SQLite store: authoritative state and event log)]
    SEL[Selection and archive]
    EV[Evaluation workers: claims, fencing, sandboxes]
    PROJ[Projector]
    PROP[Proposers: in-session, headless, command]
    XP[Exporters, importers, bridge, shim]
  end
  subgraph Harness["Agent harness"]
    SK[asta-evolve skills]
    SUB[Subagents]
    HL[Headless: Claude, OpenCode, Codex, ...]
  end
  SPEC --> CLI --> STORE
  STORE --> SEL --> PKT
  PKT --> SUB --> CLI
  PROP --> HL
  STORE --> EV --> RES --> STORE
  STORE --> PROJ --> REC
  XP --> SPEC
  XP --> REC
  SK --> CLI
```

- Every state change is a short transaction in the store (§5.4).
- External work never happens inside a transaction: proposer calls, evaluator launches and large file copies.
- The projector keeps the open record in step with the event log. It can rebuild the record at any time (§5.5).

---

## 4. Open formats (normative)

### 4.1 Conventions

- **Encoding.** TOML, JSON, JSONL and Markdown files are UTF-8 without a byte-order mark. Invalid UTF-8 is a
  configuration error, or `parse_failed` in responses.
- **Numbers.** JSON numbers must be finite; NaN and ±Infinity are rejected on read and never written. Integers must
  be at most 2^53 in magnitude.
- **Missing vs null.** A missing field means "not applicable", or the documented default. `null` means "unknown".
  Unknown counts and costs are `null`, never `0`.
- **Time.** Timestamps are RFC 3339, UTC, with a `Z` suffix and millisecond precision. Durations in configuration
  are written `<int><unit>` with unit `ms`, `s`, `m` or `h`. Elapsed times in records are seconds as floats.
- **IDs.**
  - Runs: `r-<YYYYMMDD>-<6 lower-case base32>`.
  - Per-run sequences: packets `p-000001`, candidates `c-000001`, launches `l-000001`, proposer attempts `a-000001`,
    final attempts `f-000001`, notes `n-000001`, usage records `u-000001`.
- **Paths** in specs, packets, responses and records:
  - relative POSIX paths with `/` as the separator;
  - each component matches `[A-Za-z0-9._+-]+`, is not `.` or `..`, and is at most 255 bytes; the whole path is at
    most 1,024 bytes;
  - comparisons are case-sensitive, and two paths in one candidate that differ only by case are rejected.
- **Candidate identity.** `sha256` of:
  - the prefix `universal-evolve/candidate-id/1\n`;
  - then, for each candidate path in byte-wise sorted order: `u64be(len(path)) ‖ path ‖ u64be(len(content)) ‖
    content`.

  This uses the **exact bytes**, with no normalization.
- **Line endings** are kept byte for byte. Region parsing treats `\n` and `\r\n` as line ends but never rewrites
  them.
- **Text requirements.** Files with `editable = "evolve-block"`, and every `prompt` candidate, must be UTF-8. `whole`
  file candidates may be arbitrary bytes, but non-UTF-8 candidates cannot use `message` proposals.
- **CSV** (`lineage --format csv`) follows RFC 4180: UTF-8, `\n` line ends, every field quoted.
  `--spreadsheet-safe` prefixes cells that start with `=`, `+`, `-` or `@` with `'`.
- **Versions.** Every document carries `"schema": "universal-evolve/<kind>/<major>"`.
  - **Records** (results, packets, candidates, events, usage, `run.json`, export and import manifests): readers ignore
    unknown fields, and minor versions only add optional fields.
  - **Configuration** (`evolve.toml`, `run.toml`, proposer configuration, export options) is **must-understand**:
    unknown keys, wrong types and values out of range are errors. A misspelled key never silently changes behaviour.

### 4.2 Task specification (`evolve.toml`): field inventory

Paths are relative to the task directory unless noted. `R` means required.

| Key | Type | Default | Constraints |
|---|---|---|---|
| `schema` | string | R | `"universal-evolve/task/1"` |
| `task.name` | string | R | kebab-case, ≤ 64 characters |
| `task.description` | path | R | Markdown shown to proposers |
| `task.objective` | enum | R unless `[[objectives]]` is set | `"maximize"` or `"minimize"`. Must be absent when `[[objectives]]` is set |
| `task.target` | number | none | Drain the run once the best ranked score reaches it (direction-aware; for multi-objective tasks, the combined score in [0, 1]) |
| `task.tags` | [string] | `[]` | |
| `task.combine` | enum | R if `[[objectives]]` is set | `weighted`, `chebyshev` or `lexicographic` (§6.2) |
| `task.combine_resolution` | number | `0.001` | `lexicographic` only: the step to which each normalized objective is rounded; `1/resolution` must be an integer ≤ 1,000 |
| `objectives[].name` | string | R | 2–4 entries; a metric key (§4.3 rules) that the evaluator returns in `result.json.objectives` |
| `objectives[].direction` | enum | R | `maximize` or `minimize` |
| `objectives[].lower`, `objectives[].upper` | number | R | Normalization bounds, `lower < upper`. Values are clipped to them, and clipping is recorded. Required so that no unbounded term can silently dominate (ADRS's `0.02/t`; Appendix C) |
| `objectives[].weight` | number | 1 | > 0; `weighted` and `chebyshev` |
| `objectives[].priority` | int | R for `lexicographic` | Distinct, 1 = most important |
| `candidate.kind` | enum | R | `file` (1 path), `files` (1–64 paths), `prompt` (1 UTF-8 path, `editable = "whole"`) |
| `candidate.root` | path | R | Directory holding the primary seed candidate |
| `candidate.seeds` | [path] | `[]` | Further seed directories (at most 16), each holding the same `candidate.paths`. Every seed is evaluated at `start` (launches counted), has generation 0, and is offered to the islands in order, wrapping round. A seed identical to an earlier one is a `duplicate` and is not evaluated. Literature-derived or published code enters here (§12.4) |
| `candidate.paths` | [path] | R | Relative to `root`, and to every entry of `seeds`; must exist in each |
| `candidate.editable` | enum | `evolve-block` (`whole` for `prompt`) | `evolve-block` or `whole` |
| `candidate.protected` | enum | `shared` | `shared`: every seed, and every injected candidate, must keep the primary seed's protected bytes (seeds that differ are a configuration error; injections are restored or rejected like proposals, §4.5). `per-seed`: each seed keeps its own, and injections are checked only for marker structure |
| `candidate.language` | string | R (`text` for `prompt`) | From the built-in table: `python`, `rust`, `java`, `c`, `cpp`, `go`, `julia`, `javascript`, `typescript`, `r`, `mojo`, `bash`, `text`, `markdown`, … It defines the line-comment prefix for markers |
| `candidate.max_bytes` | int | 262,144 | Total over all candidate files |
| `context.files` | [path] | `[]` | Read-only material for proposers |
| `context.notes_max_chars` | int | 8,000 | Total characters of run notes rendered into one packet (newest first; §4.4) |
| `context.visible_metrics` | [string] or `"all"` | `"all"` | Subset of `metrics` keys shown to proposers. `private` is never shown |
| `evaluate.command` | [string] | — | **Single mode.** Exactly one of `command` or `execute` plus `score` must be set |
| `evaluate.execute` | [string] | — | **Split mode**, the candidate-running phase (§4.3) |
| `evaluate.score` | [string] | — | **Split mode**, the trusted scoring phase |
| `evaluate.execute_inputs` | [glob] | `[]` | Split mode: the only task paths visible to `execute` |
| `evaluate.inputs` | [glob] | R | Every evaluator file and development data file. Hashed into the evaluation identity (§6.1) |
| `evaluate.timeout` | duration | R | Per launch, or per `execute` phase |
| `evaluate.score_timeout` | duration | `60s` | Split mode, the `score` phase |
| `evaluate.stages` | [string] | `["main"]` | The last stage is the **ranking stage** |
| `evaluate.thresholds` | {stage: number} | `{}` | Required for every non-ranking stage. Semantics in §6.2 |
| `evaluate.repeats` | int | 1 | ≥ 1 |
| `evaluate.aggregate` | enum | `mean` | `mean`, `median` or `worst` (`worst` is min for maximize, max for minimize) |
| `evaluate.infra_retries` | int | 1 | ≥ 0; applies to `error` launches (evaluator or infrastructure failures) only. Candidate failures (`ok-invalid`, `timeout`, `fault`) are never retried |
| `evaluate.workers` | int | min(4, CPUs) | ≥ 1; global across processes, final and verify launches included. Not allowed in `[final]` |
| `evaluate.env` | {string: string} | `{}` | Keys must not start with `EVOLVE_` |
| `evaluate.network` | bool | `false` | Enforced only in the contained profile |
| `evaluate.limits.cpu_seconds` | int | 2 × timeout | Soft limit (SIGXCPU, a `timeout`); the hard limit is 5 s later |
| `evaluate.limits.memory_mb` | int | 4,096 | Address-space limit in the cooperative profile and under bubblewrap without a scope; container or scope memory limit otherwise. `0` disables it (some runtimes, such as the JVM, Go and Julia, reserve more address space than they use) |
| `evaluate.limits.open_files` | int | 1,024 | |
| `evaluate.limits.output_bytes` | int | 1,048,576 | Cap on each of stdout and stderr; longer output is truncated |
| `evaluate.limits.result_bytes` | int | 1,048,576 | Cap on `result.json` |
| `evaluate.limits.artifacts_bytes` | int | 16,777,216 | Per launch, for artifacts, and for the files `execute` leaves in `{exec_out}` |
| `evaluate.limits.disk_mb` | int | 1,024 | tmpfs size in the contained profile |
| `evaluate.limits.file_bytes` | int | `disk_mb` MiB | Largest file a launch may write (`RLIMIT_FSIZE`). Revision 3 reused the artifact cap, which broke compiled-language builds |
| `evaluate.container.image` | string | none | Required for the Podman or Docker contained profile. Pin it by digest |
| `evaluate.self_check.command` | [string] | none | Public, cheap check. Cooperative proposers only |
| `evaluate.self_check.timeout` | duration | `30s` | |
| `evaluation.profile` | enum | `cooperative` | `cooperative` or `contained` (§2.2) |
| `evaluation.runtime` | enum | first available | `bwrap` (0.9.0 or later), `podman` or `docker`; contained only, and never a fallback to cooperative |
| `evaluation.cleanup` | enum | `process-group` | `process-group` or `systemd-scope` (§6.5) |
| `evaluation.claim_ttl` | duration | `60s` | Silence after which a claim is stale (§5.4) |
| `evaluation.environment` | {`PATH`, `HOME`, `LANG`: string} | frozen at `start` | The base environment of every launch. Missing values are taken from the process running `start` (`LANG` defaults to `C.UTF-8`) and recorded in the run (D23) |
| `evaluation.pass_env` | [string] | `[]` | Further environment variables copied from the calling process at each launch, for credentials and device selection. Their names, not their values, are part of the identity, so settings that change results belong in `evaluate.env` |
| `final.dir` | path | none | Final evaluator directory, absolute or task-relative (no `..`). Must not overlap `candidate.root`, `candidate.seeds` or `context.files`; recommended to sit **outside** the task directory. Moving it needs an explicit path update and a check of the final identity and dataset version |
| `final.kind` | enum | `heldout` | `heldout` (hidden data; `finalize` seals first) or `verify` (independent re-verification with no hidden data; `verify` never seals). Semantics in §9 |
| `final.command` / `final.execute` + `final.score` | [string] | — | Same modes as `evaluate`, relative to `final.dir` |
| `final.inputs` | [glob] | R if `[final]` is set | Relative to `final.dir`; hashed into the final identity |
| `final.execute_inputs`, `final.stages`, `final.thresholds` | | `[]`, `["main"]`, `{}` | The final evaluator's own; never inherited from `evaluate`. `final.execute_inputs` must be within `final.inputs` |
| `final.dataset_version` | string | R if `[final]` is set | Label recorded with each final attempt |
| `final.timeout`, `final.score_timeout`, `final.repeats`, `final.aggregate`, `final.infra_retries`, `final.env`, `final.network`, `final.container` | | As in `evaluate` | Inherited from `evaluate` when absent |
| `final.limits.*` | | As in `evaluate` | Inherited key by key from the limits `evaluate` sets explicitly, except `cpu_seconds`, which defaults to 2 × `final.timeout` |
| `budget.proposals` | int | R | §5.3. Reaching it drains the run |
| `budget.evaluations` | int | R | §5.3. Running short of it drains the run |
| `budget.final_evaluations` | int | 20 | |
| `budget.wall` | duration | `24h` | Reaching it drains the run: no new packets after the deadline |
| `budget.cost_usd` | number | 0 (off) | Observed-cost stop threshold; reaching it stops the run |
| `budget.cost_bases` | [enum] | `["native-reported"]` | Which cost bases count towards the threshold |
| `budget.unknown_cost` | enum | `stop` | `stop` or `continue`; applies when `cost_usd > 0` and usage is missing |
| `budget.stagnation` | int | 0 (off) | Packets resolved without improving the best; reaching it drains the run |
| `budget.attempts_per_packet` | int | 2 | Physical proposer attempts per packet |
| `budget.max_active_packets` | int | 8 | Concurrent leases |
| `budget.lease` | duration | `30m` | |
| `budget.stop_grace` | duration | `60s` | How long a **stop** waits for leases and launches before cancelling them. Draining has no grace period |

The `[search]` keys are listed with the techniques that use them (§8, §14), and `[proposer]` in §7. Both are
must-understand like the rest of the file.

### 4.3 Evaluator protocol

**Modes**

- **Single mode:** one `command` loads and runs the candidate and writes `result.json`. Scoring integrity depends on
  the evaluator's design (§6.4).
- **Split mode:**
  - `execute` runs the candidate and writes untrusted outputs to `{exec_out}`.
  - `score` is trusted code that never runs candidate code. It reads `{exec_out}` as untrusted input and writes
    `{out}/result.json`.
  - The engine passes the result of `execute` to `score` as `EVOLVE_EXECUTE_STATUS`: one of `ok`, `exit:<n>`,
    `signal:<NAME>` or `timeout`, and the last 16 KiB of its stderr as `{exec_log}`.
  - **The scorer decides validity**, including when `execute` failed: a candidate that crashed is `valid: false`
    with feedback that says why. A scorer may copy `{exec_log}` into `feedback` only if `execute` can read nothing
    that proposers must not see, because the candidate controls that text.

**Environment.** A launch inherits nothing from the process that runs it. It receives `evaluation.environment`
(`PATH`, `HOME`, `LANG`), the variables named in `evaluation.pass_env`, `evaluate.env`, `PYTHONHASHSEED=0`, a
`TMPDIR` inside `{scratch}`, and the `EVOLVE_*` variables below. Contained launches use their own `PATH` (§6.5).

**Placeholders and environment**

| Placeholder | Environment variable | Meaning |
|---|---|---|
| `{candidate}` | `EVOLVE_CANDIDATE` | Read-only snapshot of the candidate files |
| `{out}` | `EVOLVE_OUT` | Empty, writable; `score` or `command` only |
| `{exec_out}` | `EVOLVE_EXEC_OUT` | Split mode: writable for `execute`, read-only for `score` |
| `{scratch}` | `EVOLVE_SCRATCH` | Empty, writable; also the working directory |
| `{stage}` | `EVOLVE_STAGE` | |
| `{repeat}` | `EVOLVE_REPEAT` | |
| `{seed}` | `EVOLVE_SEED` | u32 = `sha256(run RNG seed, candidate ID, stage, repeat)[:4]` |
| `{task}` | `EVOLVE_TASK` | Task directory, read-only. Split-mode `execute` sees only `execute_inputs` |
| `{exec_log}` | `EVOLVE_EXEC_LOG` | Split mode, `score` only: a read-only file holding the end of `execute`'s stderr |

**`result.json`**

```json
{
  "schema": "universal-evolve/result/1",
  "valid": true,
  "score": 2.6342,
  "metrics": { "runtime_ms": 118.4 },
  "private": { "holdout_hint": 0.91 },
  "gates": { "compiles": true },
  "feedback": "Overlap fixed; two circles touch the boundary.",
  "artifacts": [ { "path": "layout.png", "description": "Packing plot", "visible": true } ],
  "instances": [ { "id": "n26", "valid": true, "score": 2.6342 } ],
  "fingerprint": "9f2c…",
  "products": [ { "key": "packing/n26", "score": 2.6342, "artifact": "layout.json" } ],
  "usage": [],
  "error": null
}
```

| Field | Type | Rules |
|---|---|---|
| `valid` | bool | Required |
| `score` | number | Required and finite if `valid`; ignored otherwise. For multi-objective tasks it **must be absent**: the engine computes the score from `objectives` (§6.2) |
| `objectives` | {name: number} | Multi-objective tasks only: required and finite if `valid`, with exactly the names declared in `[[objectives]]`. Raw values, in the evaluator's own units and directions |
| `metrics` | {key: number, string or bool} | Keys match `[a-z][a-z0-9_]{0,63}`. **Reserved, and rejected:** keys starting with `evolve_`, plus `combined_score`, `error`, `timeout`, `stage<N>_passed` and `correct` |
| `private` | object | Same key rules. Never shown to proposers or exported to engines |
| `gates` | {key: bool} | Effective validity = `valid && all(gates)` |
| `feedback` | string | ≤ 16 KiB; shown to proposers, truncated to `feedback_max_chars` |
| `artifacts` | [{path, description, visible}] | Regular files under `{out}`; total ≤ `artifacts_bytes` |
| `instances` | [{id, valid, score, metrics?}] | Optional. Results per test instance (input size, trace, function, lattice, …), at most 4,096 entries; `id` matches `[A-Za-z0-9._:-]{1,128}` and is unique. `score` is still the ranking score: `instances` never changes ranking in v0. Reports use them for the best and worst instance, and for generalization across instances (GEAK input shapes, QMC point counts, ADRS traces) |
| `fingerprint` | string | Optional. A behaviour hash **computed by the evaluator from the candidate's outputs**, not from its text: for example, the hash of the map a bijection candidate implements on every test object. `[0-9a-f]{16,64}`. Candidates with equal fingerprints at the ranking stage are *functional duplicates* (§8.4) |
| `products` | [{key, score?, data?, artifact?}] | Optional. Objects the candidate discovered, kept in a run-level catalogue (§4.6): a code with its parameters, a point set for one N, a counterexample. `key` matches `[A-Za-z0-9._:/-]{1,256}` and is the product's identity (put the equivalence class in it when one is computable); `score` orders products with the same key (task direction); `data` is an object of at most 4 KiB; `artifact` names a file in `artifacts`. At most 256 per launch |
| `usage` | [usage object (§4.6)] | Model calls the evaluator itself made (for example, prompt tasks). Counted towards cost |
| `error` | string or null | Diagnostic text |

**Launch outcome classification** (one per launch). "The evaluator" is `command` in single mode and `score` in
split mode.

| Outcome | When | Retried? |
|---|---|---|
| `ok-valid` | The evaluator exits 0 with a well-formed `result.json` within limits, `valid` true, all gates true, finite score (or, for multi-objective tasks, finite values for every declared objective) | — |
| `ok-invalid` | As `ok-valid`, but `valid` is false or a gate is false. In split mode this includes candidates whose `execute` phase failed, when the scorer says so | No |
| `timeout` | The candidate ran out of wall-clock or CPU time: `execute` in split mode, `command` in single mode. The scorer still runs in split mode, so the launch can carry feedback | No |
| `fault` | The candidate broke the protocol: its snapshot changed, or `{exec_out}` held a link, a special file, a hard link or more than `artifacts_bytes`. The candidate outcome is `invalid`, with engine-written feedback | No |
| `error` | The evaluator or the infrastructure failed: a non-zero exit, signal or timeout of the evaluator; `result.json` missing, malformed, oversized or not a regular file; a reserved key; a non-finite valid score; a `score` in a multi-objective task, or missing, extra or non-finite `objectives`; malformed `instances`, `fingerprint` or `products`; an artifact escape; an engine I/O failure | Yes, `infra_retries` times |
| `cancelled` | Killed by a stop or a reclaim | No |

A process killed by `SIGKILL` that has not used its CPU limit (for example, by a memory limit) is reported as
`signal:SIGKILL`, not as a timeout.

### 4.4 Proposal packets and workspaces

**Workspace** (on the host; never inside a project tree, see §7.1):

```
<work_root>/<run-id>/<packet-id>/
  packet.md             # the prompt
  packet.json           # machine-readable; no host paths
  task/description.md
  notes.md              # run notes (§5.6 `note add`), newest first, within context.notes_max_chars
  context/…             # [context].files
  parent/…              # primary parent
  secondary/…           # crossover only
  inspirations/<cid>/…
  artifacts/…           # the parent's evaluator artifacts marked visible (§4.3), at most 256 KiB
  feedback.md           # parent score, outcome, visible metrics, feedback, and its change from its own parent
  evaluations.md        # the secondary parent's and each inspiration's score, outcome, visible metrics and feedback
  response/files/…      # files mode: pre-filled with the primary parent
  response/summary.md   # files mode
```

**`packet.json`** (record schema `universal-evolve/packet/1`):

- `id`, `run_id`, `created`, `lease_expires`;
- `operator`, `island`;
- `primary_parent` (ID, development score and visible metrics), `secondary_parent` (the same; crossover only),
  `inspirations` (IDs);
- `render` (`workspace` or `inline`), `response_mode` (`files` or `message`);
- `instructions` (template ID and text), `limits` (`max_bytes`, `max_summary_chars` = 4,000);
- `self_check` (bool), `notes` (the IDs of the run notes rendered into this packet), `artifacts` (the paths of the
  artifacts included);
- `archive_summary` (the ID of the archive summary rendered into an `explore` packet, or null; files mode adds
  `archive-summary.md`).

All paths in it are workspace-relative.

**Rendering**

- **`workspace`** (files mode): `packet.md` refers to the workspace-relative paths above.
- **`inline`** (message mode, and any proposer without tools): `packet.md` **embeds** everything the proposer needs:
  - task description;
  - run notes;
  - context file contents;
  - full primary (and secondary) parent;
  - inspirations;
  - each shown candidate's evaluation, next to its code;
  - visible artifacts (text; binary ones are named but not shown);
  - feedback;
  - for multi-objective tasks, the `Objectives` section (§8.6), in both modes and never truncated;
  - for `explore` packets, the latest archive summary (§14);
  - the response contract.

  It contains no references the proposer must open.
- **Evaluations of shown candidates.** Every candidate a packet shows comes with its development evaluation:
  - the score in task units (the combined score for multi-objective tasks), with the direction;
  - the outcome;
  - objective values (multi-objective tasks);
  - visible metrics;
  - feedback.

  The primary parent's is at the top of `feedback.md` and has its full feedback. The secondary parent's and each
  inspiration's are in `evaluations.md` (inline: after the candidate's code), with feedback cut to 1,000 characters.
  The plan up to revision 6 showed other candidates as bare code. In the Phase 3 development matrix this hid the
  clue in `k-module` that a zero-scoring program carries. OpenEvolve and Shinka prompts show these scores.
  Development scores are not secret: the operator's reports show them, and `private` metrics are never shown.
- **Duplicates.** The contract line tells proposers that a copy of an evaluated candidate is a duplicate (§8.4) and
  uses up the proposal.
- **Size budget:** the prompt must fit in `max_prompt_bytes` (§7.3). If it doesn't, content is dropped or shortened
  in this order:
  1. lowest-ranked inspirations, with their evaluations;
  2. oldest run notes, then the archive summary;
  3. context files, truncated with a marker;
  4. visible artifacts;
  5. the secondary parent's feedback, then the primary's feedback.

  Parents are never truncated. If the prompt still does not fit, **the packet is not issued**: `ask` reports
  `packet_too_large` for that slot (exit 12), consumes no budget, and records an event.

### 4.5 Response grammar and application (normative)

**Files mode.** The engine reads `response/files/` and `response/summary.md` from the workspace:

1. Open the workspace, then `response`, then `files`, each as a directory without following links, and do every
   later step relative to those descriptors. Renaming or swapping a directory for a link part-way through can then
   never redirect a read (a contained proposer controls its workspace).
2. List the response tree without following links. Any symlink, device, FIFO, socket or hard-linked file
   (`st_nlink > 1`) anywhere in the tree → `unsafe_response`.
3. Regular files at paths not in `candidate.paths` are **not opened**. They are listed in the packet row's and the
   candidate row's `ignored_files`.
4. Each permitted path is opened component by component with `O_NOFOLLOW`, and its size is checked before reading.
   A missing candidate file → `parse_failed: missing_file` (deletion is not supported in v1). Empty files are
   allowed.
5. `response/summary.md` is optional; a missing summary is empty. It is truncated to 4,000 characters.

**Message mode.** The form is detected first; once detected, there is no fallback to another form.

1. **JSON form:** the trimmed message starts with `{` and ends with `}`, or the whole trimmed message is a single
   fenced block whose info string is `json` and whose content starts with `{`. (Models often fence JSON; without
   this rule, a fenced reply to a single-file candidate became that file's content.)
   - It must parse as a JSON object matching `universal-evolve/response/1`:
     - `{ "summary": str, "files": [{path, content}] }`, or
     - `{ "summary": str, "edits": [{path, search, replace}] }`.
   - Having both `files` and `edits`, or neither, a path outside `candidate.paths`, invalid JSON or a schema
     violation → `parse_failed`. Duplicate paths in `files` → `parse_failed`; `edits` may name the same path more
     than once, since edits apply in order.
2. **SEARCH/REPLACE form:** the message contains a line that is exactly `<<<<<<< SEARCH`.
   - Each block is:
     - a path line (optional when the candidate has one path);
     - `<<<<<<< SEARCH`;
     - the search text;
     - `=======`;
     - the replacement text;
     - `>>>>>>> REPLACE`.
   - Any malformed block → `parse_failed`.
3. **Fenced-file form:** CommonMark fenced code blocks whose info string contains `path=<path>`. Longer outer fences
   may contain shorter inner ones.
   - When the candidate has one path, a single fenced block without `path=` applies to that path.
   - Duplicate paths → `parse_failed`.
4. Anything else → `parse_failed: no_recognized_form`.

**Applying edits** (the JSON `edits` form and SEARCH/REPLACE): edits apply **in order** to the primary parent's
content.

- Each `search` must be non-empty and occur **exactly once** in the current content.
- Zero matches → `parse_failed: edit_no_match`; several → `parse_failed: edit_ambiguous`.
- Full-file content (the `files` form and the fenced form) replaces the parent's file. Files not mentioned are
  unchanged.

**Protected regions** (`editable = "evolve-block"`):

- A marker line matches `^[ \t]*<comment-prefix>[ \t]*EVOLVE-BLOCK-(START|END)[ \t]*$`.
- Markers must pair `START`→`END` without nesting, with at least one pair per file. Text outside the pairs is
  **protected**, and so are the marker lines.
- The child must have a valid marker structure with the **same number of blocks** as the primary parent, and
  protected segments **byte-identical** to the parent's. Otherwise:
  - `outside_edits = "restore"` (default): if the child's structure is valid and the block count matches, the
    child's protected segments are replaced with the parent's, the editable segments are kept, and
    `restored_outside_regions = true` is recorded. If the structure is invalid or the counts differ →
    `out_of_region` (it cannot be restored unambiguously).
  - `outside_edits = "reject"`: any difference → `out_of_region`.
- **Crossover:** the primary parent is the fitter parent (ties go to the older one). Pre-filling and the region
  comparison use the primary parent; the secondary parent is read-only material.
- **Injected candidates** have no parent. With `candidate.protected = "shared"` they are compared with the primary
  seed, under the same `outside_edits` rule.

**After application:** the `max_bytes` check, then identity and duplicate detection (§8.4).

### 4.6 Run record (open format)

```
<run>/
  run.toml              # frozen run configuration (must-understand)
  run.json              # projection: status, identity, budgets, funnel, best, record level, projection_seq
  task/                 # frozen copy: evolve.toml, description, context, seeds. Evaluator inputs are hashed, not copied
  candidates.jsonl      # projection: candidate rows, appended as they change (including duplicates and invalid ones)
  packets.jsonl         # projection: packet rows, appended as packets change
  events.jsonl          # projection of the event log
  products.jsonl        # projection: product catalogue rows, appended as products change (§4.3)
  .projection.json      # how far each projection was written (§5.5); not part of the open format
  notes/<nid>.md        # immutable run notes, with their sha256 in the note_added event
  candidates/<id>/files/…                                    # immutable content (written before commit)
  launches/<lid>/{result.json, stdout.log, stderr.log, exec_log.txt, artifacts/, exec_out/}
  attempts/<aid>/{prompt.md, response.txt, usage.json, proposer.log}   # a managed message response is its submission
  submissions/<sid>/{response.txt | files/…, summary.md}    # raw tell submissions, before region restoration
  proposer.toml         # the effective proposer of the latest `run`; run.toml stays as frozen
  best -> .best/<version>/{files/…, best.json}             # switched atomically; the previous version is kept
  final.json            # written only by finalize and verify
  report.md, index.md, manifest.json                        # from `report`
  orphans/              # recovered uncommitted content, kept for debugging
  state.sqlite          # authoritative; NOT part of the open format
```

**Record levels**, stated in `run.json` as `record_level`:

- `resumable`: native runs only;
- `finalizable`: the held-out evaluator is present;
- `inspectable`.

`run.json` also records:

- `history_complete`: whether every packet, attempt and launch is present;
- `import`: engine, version, source, the ID-map file, and unresolved parents, or `null`;
- `pending_evaluations`: claims that no process owns (§5.4), so an orchestrator knows to run `work`;
- `usage`: the number of usage records, by status, and the cost by basis.

`exec_out/` keeps only regular files within `artifacts_bytes`; links and special files are removed before
publication, and every published file and directory is writable by its owner, so a run can be deleted.

**`candidates.jsonl` row** (`universal-evolve/candidate/1`):

- **Identity and lineage:** `id`, `packet`, `origin` (`seed`, `packet` or `inject`), `parents` (primary first;
  empty for seeds and injections), `operator`, `island`, `generation` (seeds and injections = 0; child = max of the
  parents' generations + 1), `seq_created`, `created`.
- **Proposer:** `proposer` (`kind`, `agent`, `model`, `effort`, `mode`, `profile`, `harness_version`) and
  `attempts`.
- **Outcome:** `outcome` (§5.2), `outcome_reason`, `valid` (bool or null), `score` and `fitness` (numbers or null),
  `metrics`, `private`, `gates`, `screened_at` (stage or null), and `stages` (a list of `{stage, valid, score,
  launches}`). Multi-objective tasks add `objectives` (raw, aggregated over repeats), `normalized` (in [0, 1],
  higher is better), `clipped` (the objectives that hit a bound) and `on_front` (front membership when committed;
  later changes are `front_entered` and `front_left` events).
- **Content:** `identity`, `duplicate_of`, `fingerprint` (ranking stage, or null), `functional_duplicate_of` (the
  oldest ranked candidate with the same fingerprint, or null), `restored_outside_regions`, `ignored_files`, and
  `diff` (`files`, `added`, `removed`, measured against the primary parent).
- **Instances:** `instances` (ranking stage, aggregated over repeats like the score), or null.
- **Text:** `summary` and `feedback` (truncated).
- **Cost and effort:** `usage` (aggregated; null when unknown), `eval_launches`, `eval_seconds`.
- **Result:** `improved_best`, `admitted_island`, and `verified`: null, or a summary of the latest `verify` attempt
  (`attempt`, `outcome`, `outcome_reason`, `valid`, `score`, `fitness`; §9). The final evaluator's metrics, private
  metrics and feedback stay in `final.json`.

**`products.jsonl` row** (`universal-evolve/product/1`): `key`, `best` (`{candidate, launch, score, data,
artifact}`, the best by task direction, the older producer winning ties), `producers` (count), `first_seen`
(candidate), and `verified` (null, or the `verify` attempt that re-checked the best). Only products from `ok-valid`
launches of the ranking stage enter the catalogue.

**`events.jsonl` row:** `{schema, seq, at, type, data}`. Each committed transaction appends one event whose `data`
holds the operation's own fields and `changes`, a field-level patch of the documents it changed (whole documents
only when they are new). Replaying the patches in order reproduces the store, which is how `record sync --rebuild`
works. The transaction may append further **domain events**, whose `data` has no `changes`. Consumers should rely
on the types and domain fields, not on the layout of `changes`. The types are:

- **Run:** `run_started`, `seed_evaluated`, `drain_started` (with the limit reached), `budget_extended`, `resumed`,
  `stop_requested` (with the reason), `stopped`, `sealed`, `failed`.
- **Packets and attempts:** `packet_issued`, `packet_too_large`, `lease_renewed`, `packet_abandoned`,
  `attempt_started`, `attempt_finished`, `submission_received`, `candidate_injected`, and `packet_resolved` (packet,
  outcome and reason, for every terminal outcome, including `lease_expired` and `cancelled`).
- **Runner and auxiliary calls:** `proposer_configured`, `runner_failed`, `auxiliary_failed` (purpose, attempt,
  reason), `diverse_seed_planned` (with its attempt), `promotion_decided`.
- **Research context:** `note_added` (note ID, sha256, size, author, optional usage, and the auxiliary attempt that
  wrote it).
- **Candidates and launches:** `candidate_created`, `claim_acquired`, `claim_reclaimed`, `launch_started`,
  `launch_finished`, `candidate_outcome`, `product_recorded`.
- **Archive:** `admitted`, `evicted`, `migrated`, `front_entered`, `front_left`.
- **Finalization and verification:** `final_attempt_started`, `final_launch_finished`, `final_attempt_finished`
  (each with the attempt's `kind`).
- **Record:** `projection_rebuilt`.

Engine-internal transactions (sequence allocation, heartbeats, recovery checks) may appear with their own types.

**Usage records** are documents of their own (`u-000001`, …), each a usage object plus `id`, `recorded` and
`source` (the packet, candidate, launch or note it belongs to). The run keeps only the running observed cost.

**Usage object** (`universal-evolve/usage/1`):

- `usage_status`: `reported`, `missing`, or `not_applicable` (a recorded call that bills no model tokens, such as a
  literature search reported with `note add --usage`; it never triggers `unknown_cost`);
- token counts: `input_tokens`, `cache_read_tokens`, `cache_write_tokens`, `output_tokens`, `reasoning_tokens`;
- cost: `cost` and `cost_basis` (`native-reported`, `api-list-price-estimate` or `null`);
- `provider`, `model`, `billing_attempts`;
- `raw`: the Headless object, verbatim.

Unknown values are `null`.

**`final.json`:**

- `sealed_at` (null while only `verify` attempts exist);
- `attempts`, each with:
  - `id`, `kind` (`heldout` or `verify`), `dataset_version`, `final_identity`, `started`, `finished`,
    `launches_used`, `status`;
  - `candidates`: a list of `{id, dev_fitness, final: {outcome, valid, score, metrics, launches}}`.

**Funnel** (in `run.json`):

- **Packets:** issued, injected, `packet_too_large`, expired, abandoned, cancelled.
- **Proposer:** physical proposer attempts.
- **Submissions:** submissions, then `parse_failed`, `unsafe_response`, `out_of_region` and `duplicate`.
- **Evaluation:** candidates evaluated, then `screened_out`, `invalid`, `error`, `timeout`, `cancelled` and valid;
  functional duplicates among the valid. `error` with reason `evaluation_budget_exhausted` marks submissions whose
  plan no longer fitted (§5.3).
- **Archive:** admitted, `improved_best`.
- **Launches:** evaluator launches (by stage, and retries), and final launches (by kind).
- **Research context:** seeds, injected candidates, notes.

### 4.7 Schema inventory

| Kind | File | Category |
|---|---|---|
| `task` | `evolve.toml` | Configuration |
| `run-config` | `run.toml` | Configuration |
| `proposer-config` | `[proposer]` in `run.toml`, or `proposer.toml` | Configuration |
| `export-options` | CLI or `export.toml` | Configuration |
| `result` | `result.json` | Record |
| `packet` | `packet.json` | Record |
| `response` | JSON-form message | Record |
| `candidate` | `candidates.jsonl` | Record |
| `packet-row` | `packets.jsonl` | Record |
| `event` | `events.jsonl` | Record |
| `product` | `products.jsonl` | Record |
| `note` | `notes/<nid>.md` front matter and `note list --json` | Record |
| `usage` | `usage.json` and embedded uses | Record |
| `run` | `run.json` | Record |
| `best` | `best/best.json` | Record |
| `final` | `final.json` | Record |
| `validation` | `validation.json` | Record |
| `export-manifest` | `export.json` | Record |
| `import-manifest` | `import.json` | Record |
| `doctor` | `doctor --json` | Record |

`universal-evolve schema <kind>` prints each schema. The configuration schemas set `additionalProperties: false`.

### 4.8 Integration surfaces

Other tools integrate in three ways:

1. **Produce tasks:** write an `evolve.toml` and an evaluator that follows §4.3.
2. **Act as a proposer or orchestrator:** use `ask`, `renew`, `tell` and `abandon`; or a `command` proposer (§7.4);
   or a Headless agent. Orchestrators may also add research context with `inject` and `note add` (§5.6).
3. **Consume results:** read the projections (§4.6) up to `run.json.projection_seq`, or `lineage --format jsonl|csv`
   and `products`.

`docs/integration.md` documents all three, with examples that run in CI.

---

## 5. Run state, budgets and concurrency (normative)

### 5.1 Entities

| Entity | Meaning |
|---|---|
| Run | One search under one evaluation identity |
| Packet | One logical proposal (lease, then outcome), or one injection |
| Proposer attempt | One physical proposer call |
| Submission | The snapshot of a response for a packet, or of an injected directory |
| Candidate | Applied, identified content |
| Claim | Ownership of a candidate's evaluation, with a fence |
| Launch | One physical evaluator execution (one stage × repeat, or a retry) |
| Final attempt | One `finalize` (kind `heldout`) or `verify` (kind `verify`) execution |
| Note | One immutable piece of research context shown to later packets |

### 5.2 State machines

**Run**

| From | Event | To |
|---|---|---|
| `created` | Seed evaluations committed (every entry of `root` and `seeds`) | `active`, or `stopped` with reason `seed_error` if a seed's evaluation itself failed (`error` or `cancelled`) |
| `active` | A limit is reached: `proposals` issued, `evaluations` too few for another packet, `wall`, `stagnation` or `target` | `draining` |
| `active`, `draining` | `stop`, the cost threshold, unknown cost, or an evaluation-identity change | `stopping` |
| `draining` | No leased or submitted packets and no claimed evaluations (leases expire or resolve normally; nothing is cancelled) | `stopped` |
| `stopping` | No leased packets and no running launches, or `stop_grace` expired (the rest is cancelled) | `stopped` |
| `draining`, `stopped` | `extend` raises the limit that drained or stopped the run (`proposals`, `evaluations`, `wall`, `stagnation` or `cost_usd`) | `active` (and immediately `draining` again if another limit is still exceeded) |
| `stopped` | `finalize` | `sealed` (terminal for search) |
| any | Store corruption or an unrecoverable integrity error | `failed` (terminal) |

Revision 3 sent every limit to `stopping`, so reaching the proposal budget cancelled the last packets after
`stop_grace`, typically before a subagent could answer. A limit now only stops new work.

**Packet**

| From | Event | To |
|---|---|---|
| — | `ask` (budget permitting) | `leased` |
| — | `inject` (budget permitting; run `active`) | `submitted` (no lease and no workspace; operator `inject`) |
| `leased` | `renew` before expiry (run `active`, `draining` or `stopping`) | `leased` (new `lease_expires`) |
| `leased` | Lease time passes (checked by every command) | `expired` (terminal outcome `lease_expired`) |
| `leased` | `abandon` | `abandoned` (terminal) |
| `leased` | `stop` past grace | `cancelled` (terminal) |
| `leased` | `tell` within the lease (run `active`, `draining` or `stopping`) | `submitted` |
| `submitted` | Response processing | Terminal outcome: `parse_failed`, `unsafe_response`, `out_of_region`, `duplicate`, `error` with reason `evaluation_budget_exhausted` (§5.3), or a candidate outcome (below) |

**Candidate outcomes:** `admitted`, `rejected` (valid but not admitted), `invalid`, `screened_out`, `error`,
`timeout`, `cancelled`.

**Idempotency**

- `tell` on a packet that already has a terminal outcome returns the stored outcome (`replayed: true`, exit 0). This
  applies to every outcome, including `lease_expired` and `abandoned`.
- `tell` while the packet is being evaluated returns `in_progress` (exit 9) and starts nothing.
- `abandon` on a terminal packet returns the stored outcome.

**Claim:** `claimed(fence f)` goes to either `committed` or `reclaimed`, where a reclaim creates `claimed(fence
f+1)` with no owner, marked `orphaned` until a process acquires it.

**Launch:** `reserved` → `running` → `finished` with one of the outcomes in §4.3.

### 5.3 Budgets

| Limit | Unit | Consumed | Refunded |
|---|---|---|---|
| `proposals` | Issued packets, including injections | At `ask` or `inject` | **Never**: not on expiry, abandonment, cancellation, parse failure or duplicates |
| `attempts_per_packet` | Physical proposer attempts | At attempt start | Never |
| `evaluations` | Evaluator launches: seeds, every stage × repeat, retries | Reserved at submission for the full plan (stages × repeats); consumed at launch start | Unlaunched reservations are released when the candidate reaches its outcome (for example, after screening) |
| `final_evaluations` | Final launches of both kinds | At launch start | Never |
| `max_active_packets` | Concurrent leases | While leased | On expiry or resolution (this is concurrency, not budget) |
| `wall` | Elapsed time since `start` | — | No new packets after the deadline (the run drains) |
| `cost_usd` | Observed cost in `cost_bases` | When usage is recorded | — |

**Invariants** (checked in every transaction):

- **B1.** `issued ≤ proposals`, where `issued` counts `ask` packets and injections.
- **B2.** `launched + reserved ≤ evaluations`.
- **B3.** `final_launched ≤ final_evaluations`.
- **B4.** Attempts per packet ≤ `attempts_per_packet`.
- **B5.** Active leases ≤ `max_active_packets`.
- **B6.** Running launches across all processes ≤ `workers`.

**Rules**

- **Issuing needs evaluation budget:** `ask` and `inject` refuse (exit 4) unless the unreserved evaluation budget,
  `evaluations − launched − reserved`, covers one plan for every leased packet plus the new one. When it cannot,
  the run drains with reason `evaluations`.
- **A submission is never stranded:** if, at `tell` or `inject`, the plan no longer fits (retries used the budget
  meanwhile), the candidate is recorded with outcome `error` and reason `evaluation_budget_exhausted`, and the
  packet resolves with the same outcome. Revision 3 left such a packet leased, orphaned its content and kept
  issuing packets that could never be evaluated.
- **Retries:** a retry reserves one more launch at retry time. If none is available, the candidate's outcome is
  `error: retry_budget_exhausted`.
- **Cost threshold:** when observed counted cost reaches `cost_usd`, the run moves to `stopping`. When `cost_usd > 0`
  and a usage record's cost is unknown (usage `missing`, or reported without a cost, other than `not_applicable`),
  `unknown_cost = "stop"` moves the run to `stopping` with reason `unknown_cost`.
  - Counted cost covers proposer attempts, bridge and auxiliary calls (§7.5), and evaluator-reported usage.
  - In-flight calls can overshoot the threshold. This is documented, and the overshoot is reported.
  - A `not_applicable` record (a literature search, a call refused before dispatch) is effort without tokens or
    cost: never unknown cost, and left out of the token totals of §17.3.
  - Only costs whose basis is in `cost_bases` count. `status` warns when usage reports cost under other bases, which
    the threshold cannot stop on.
  - `run` refuses a Headless proposer unless `cost_usd > 0` or the operator passes `--no-cost-limit`.
- **`extend`:** raises limits (an event is recorded); limits are never lowered. A run that a raised limit drained
  or stopped becomes `active` again (§5.2).
- **Notes** use no budget, but a run holds at most 1,000 notes of at most 64 KiB each. Usage reported with a note
  counts towards the cost threshold like an auxiliary call (§7.5).
- **Regression test for the review's counterexample:** with `proposals = 1`, issue A, let A expire, then `ask` →
  refused with exit 4, and `issued` stays 1.

### 5.4 Concurrency protocol

**Store**

- SQLite in WAL mode, with `synchronous=FULL` and `busy_timeout=10s`.
- Every state change is a short `BEGIN IMMEDIATE` transaction.
- **No transaction is held across external work.**

**`tell` processing**

1. **Outside a transaction:**
   - snapshot the workspace response into `submissions/<packet>.tmp/`;
   - parse and apply it against the primary parent's immutable content;
   - check protected regions and compute the identity.

   All of these are deterministic functions of immutable inputs.
2. **Transaction:**
   - check the packet is `leased` and unexpired at transaction time;
   - record the submission;
   - record either a terminal outcome without evaluation, or a new candidate, whose content was already moved into
     place (§5.5);
   - reserve the full evaluation plan and create a claim (fence 1), or resolve the packet if the plan no longer fits
     (§5.3).

   The caller then acquires the claim and evaluates it. `tell --no-wait` leaves the claim unowned, for a worker
   (`universal-evolve work <run>` or `run`).
3. **Launches:** each launch start (slot check against B6) and each launch finish is a short transaction that checks
   the fence.
4. **Commit transaction:** checks the fence, then records the candidate outcome, archive admission, best update and
   budget release.

**Fencing**

- A claim records `{candidate, fence, owner: {host, pid, process start time}, heartbeat_at}`.
- Owners send a heartbeat every 10 s. A claim is **stale** after `claim_ttl` (default 60 s) without a heartbeat, or
  when its owner process is gone on the same host.
- Any process may reclaim a stale claim (recovery does so at the start of every command):
  - the fence increments;
  - running launches under the old fence are recorded as `cancelled` (still consumed), and their processes and
    containers are killed by name (unique per run and launch);
  - the claim has no owner and is marked `orphaned`; the evaluation restarts from the first stage when it is next
    acquired. A `tell` that evaluates its own candidate also evaluates orphaned claims afterwards, and `work`
    evaluates every unowned claim, so a crashed `tell` never leaves a candidate pending for good.
- A process whose fence is stale gets `FenceLost` on its next transaction and kills its launches.
- While a launch runs, its owner polls only its own claim row, at most four times a second, and sends heartbeats
  every `min(10 s, claim_ttl / 3)`.

**Locks**

- `run.lock` (flock) admits **one `universal-evolve run` process** per run; a second one exits 8.
- Other processes may still use `ask`, `tell` and `status`, through the same protocol.

**Drain**

- When a limit is reached, the run moves to `draining`, and `ask` and `inject` refuse with exit 4 and the reason
  `<limit>_limit`.
- Leased packets keep their leases: `tell` and `renew` work as before, and leases expire as before. Running and
  claimed evaluations finish normally. Notes may still be added.
- The run is `stopped` once nothing is leased, submitted or claimed. `stop` turns a drain into a stop.

**Stop**

- `stop` moves the run to `stopping`, and `ask` refuses (exit 10).
- `tell` is accepted for leased packets until the lease expires or `stop_grace` passes, whichever comes first;
  remaining leases are then `cancelled`.
- Running launches get `stop_grace`, then are killed (process tree or container) and recorded as `cancelled`.
  Candidates whose launches were cancelled get the outcome `cancelled`.

**Determinism** (claim scoped to replay)

- Engine decisions (island, parent, inspirations, operator, migration) are pure functions of committed state and an
  RNG stream keyed by `(run seed, packet seq)`. Committed state includes the notes and injections, which are in the
  event log.
- Replaying the event log reproduces the same decisions and archive.
- Different concurrent completion orders produce different runs, each of them valid. There is **no claim of
  independence from scheduling**.

### 5.5 Durability, projections and recovery

**Publication order**

- **Candidate content:** write `candidates/<id>.tmp/`, fsync the files and the directory, rename it to
  `candidates/<id>/`, fsync the parent directory, then commit the row that references it.
- **Launch outputs:** written the same way under `launches/<lid>/`, before the launch-finished transaction.

**Recovery** runs at the start of every command, and is cheap:

1. Delete `*.tmp` directories.
2. Move content directories that have no committed row to `orphans/`.
3. Expire leases and reclaim stale claims.
4. Catch up the projections.

A committed row whose content is missing is impossible under this ordering. If it is detected, the run moves to
`failed: content_missing`.

**Projections**

- `run.json`, `candidates.jsonl`, `packets.jsonl`, `events.jsonl`, `products.jsonl` and `best/` are derived from the
  event log by the projector, up to `projection_seq`.
- **The JSONL projections are append-only.** Each catch-up appends the new events, plus one row (the document's
  current state) for every candidate, packet and product those events changed, each stamped with the catch-up's
  `seq`. A key therefore has several rows over time; **a reader takes, for each key, the last row whose `seq` is at
  most `run.json.projection_seq`**, and ignores later rows. Revision 3 rewrote every file on every command, which made
  run time quadratic in the length of the run.
- `.projection.json` records how many bytes of each file are complete. A catch-up first truncates each file to that
  length (discarding a catch-up that crashed part-way), then appends, fsyncs, and updates `.projection.json`;
  appends are therefore idempotent.
- `run.json` and `final.json` are replaced atomically (write a temporary file, then rename). `best` is a symlink
  switched atomically to an immutable `.best/<version>/`; the previous version is kept for readers part-way through
  a read, and older ones are removed.
- `universal-evolve record sync <run>` catches up; `--rebuild` rewrites every file from the event log, one row per
  key.

**Assumptions**

- A local POSIX filesystem with atomic rename, fsync and `flock`; not NFS, SMB or 9p.
- One host per run.
- Leases use the UTC wall clock, with leases of minutes and small clock skew.

**Failures**

- A full disk or an I/O error aborts the transaction, and the command exits 1 or 5.
- Committed state stays consistent. Projections may lag until the next command.

**Exactly-once statement**

- At most one committed outcome per packet and per candidate.
- Physical proposer calls and evaluator launches **may repeat** after a crash or reclaim. They are counted and
  reported, and external billing may occur more than once.

### 5.6 Operation contracts

| Operation | Preconditions | Postconditions | Errors (exit) |
|---|---|---|---|
| `init <dir>` | `dir` absent or empty | Task scaffold from the chosen template | 2 |
| `validate <task>` | Parseable configuration | `validation.json`: schema, inputs, seed, negative-control and trap outcomes, determinism spread, timing, the `[final]` configuration (inputs and executables, without running it), adversarial results; nothing consumed from any run. `validation.json` is never an evaluator input | 3 (failed checks) |
| `start <task>` | Valid task; profile runtime available; run path unused; seeds share protected bytes (`candidate.protected = "shared"`) | Frozen `task/` (including every seed), `run.toml` and launch environment; evaluation identity recorded; every seed evaluated (launches counted); run `active`, or `stopped` with reason `seed_error` when the evaluator itself failed on a seed (a seed that crashes, hangs or is invalid is not an error: it enters the repair pool, §8.1) | 3, 5, 7 |
| `ask <run>` | Run `active`; B1 and B5 capacity; evaluation budget for every leased packet plus one (§5.3); prompt fits | Immutable packet and workspace; `issued += 1`; lease; selection decision logged | 4, 10, 12 |
| `inject <run> <dir>` | Run `active`; B1 capacity; evaluation budget as for `ask`; `dir` holds exactly the `candidate.paths` | A packet with operator `inject` and `issued += 1`; the content goes through the files-mode reading rules (§4.5, steps 1–4), the protected-region check against the primary seed, `max_bytes`, identity and duplicate detection; then the same claim, evaluation and admission as `tell`. An optional `--note-file` is recorded as a note linked to the packet | 3, 4, 10 |
| `note add <run> <file>` | Run not `sealed` or `failed`; UTF-8 Markdown ≤ 64 KiB | Immutable `notes/<nid>.md`; `note_added` event with sha256, author and optional usage; rendered into packets issued afterwards | 3, 4, 10 |
| `renew <run> <p>` | Packet `leased` and unexpired; run `active`, `draining` or `stopping` | `lease_expires` = max(current, now + `--by`): a floor that never stacks or shortens, so a retry is harmless and a dead holder's lease expires within one renewal period | 10, 11 |
| `tell <run> <p>` | Packet known | Exactly one committed outcome, or `in_progress`, or a replay of the stored outcome; correct budget changes. Without `--no-wait`, also evaluates orphaned claims | 9, 11 |
| `abandon <run> <p>` | Packet known | Terminal `abandoned`, or the stored outcome | 11 |
| `work <run>` | Run not `sealed` or `failed` | Evaluates unowned claims until none are left (`--follow` keeps watching until the run is `stopped`) | 10 |
| `run <run>` | Run `active` (or `draining`, to finish its leased packets); `run.lock` free; an unattended proposer (an in-session run needs `--proposer`); for Headless, `budget.cost_usd > 0` or `--no-cost-limit`; proposer preflight passed | Loops until the run drains or stops; leaves the run `stopped` and recoverable. A packet too large for the prompt is skipped (§4.4); 10 in a row exit 12. Any failure other than a limit, the cost threshold or an operator stop (`stop`, SIGINT, SIGTERM) cancels the running calls (still counted), leaves their packets leased and the run as a crash would, records `runner_failed` and exits non-zero; a later `run` resumes it | 7, 8, 10, 12 |
| `stop <run>` | Run `active`, `draining` or `stopping` | `stopping`, then `stopped` within `stop_grace` plus the kill timeout | 10 |
| `extend <run>` | Run `active`, or `draining` or `stopped` because of a limit | Limits raised; `active` again if the raised limit drained or stopped the run | 10 |
| `finalize <run>` | Run `stopped`; `[final]` present; final runtime available | Run `sealed` **before** any final launch; final attempts recorded; development ranking unchanged | 3, 10 |
| `verify <run>` | `final.kind = "verify"`; run not `failed`; final runtime available | A `verify` attempt on the chosen candidates, recorded in `final.json`; the run's state, the development ranking and every packet are unchanged; results never reach proposers | 3, 10 |
| `fork <run>` | Any run | New run seeded with the source's top-k; `final_exposed` copied or set | 3 |
| `export` | Task supported by the target engine (§10.1) | Native directory and `export.json` (capabilities, fidelity) | 3 |
| `import` | A known engine and version; destination does not exist | Run record with level `inspectable` or `finalizable`, an ID map, and `history_complete` | 3 |
| `record sync` | Store readable | Projections match the store | 1 |
| `status`, `best`, `lineage`, `products`, `note list`, `report` | Store readable | Read-only | — |

---

## 6. Evaluation (normative)

### 6.1 Evaluation identity

```
eval_identity = sha256(canonical JSON of {
    mode, commands, stages, thresholds, repeats, aggregate, timeouts, limits, env, network,
    execute_inputs, the [evaluation] table (profile, runtime, cleanup, the frozen environment, pass_env names),
    objectives and combine (names, directions, bounds, weights, priorities, resolution),
    runtime fingerprint of each argv[0] (resolved where it runs: the run's PATH on the host, the sandbox PATH under
      bubblewrap, and the pinned image for Podman or Docker; for executables, both the path found and its resolved
      target, since a virtual environment's python3 links to the system interpreter, and the `--version` output)
  } ‖ sha256 of every file matched by `inputs`, in sorted order)
```

- **Recorded and checked:**
  - recorded at `start`, with a full hash;
  - before each launch, a cheap check: each input file's and executable's `(size, mtime_ns, ctime_ns, inode,
    device)`. A file whose key is unchanged is not re-read; ctime cannot be set back by an unprivileged user;
  - a full re-hash of anything whose key changed, and of everything at `finalize`. A file touched but unchanged
    keeps the identity.
- **On mismatch:** the run moves to `stopping` with reason `evaluation_identity_changed`. In-flight candidates become
  `cancelled`. Restore the inputs, or `fork`.
- **Scope:** score comparisons, duplicate detection, `target`, best-so-far curves and the archive are all within one
  run, and so within one identity, by construction.
- **Not part of the identity:** seeds, injected candidates and notes. They change what is proposed, not how it is
  scored. **Installed libraries are not covered either** (for example, an upgraded SciPy): pin them with a container
  image, or list a lockfile in `inputs`. Exports freeze the environment too (§10.2), so evaluations inside another
  engine use the export's `PATH`, not that engine's.
- **`final_identity`** is computed the same way from `[final]`, including `final.kind`, and is recorded per final
  attempt.

### 6.2 Execution plan and candidate outcome

- **Order:** stages run in the order declared. Within a stage, repeats `0..R-1` may run in parallel, within B6.
- **Retries:** a launch whose outcome is `error` is repeated up to `infra_retries` times; every other outcome is
  final (§4.3). A candidate that crashes costs one launch, and one that hangs costs one timeout.
- **Stage result:**
  - **valid** only if every repeat's final launch, after retries, is `ok-valid`;
  - **score** = `aggregate` over the repeat scores. For multi-objective tasks, each objective is aggregated over the
    repeats on its own (`worst` uses that objective's direction), and the score is then combined as below.
- **Multi-objective score.** For each objective `i` with bounds `[lᵢ, uᵢ]`, clip the aggregated value `vᵢ` to the
  bounds, then normalize so that higher is better: `nᵢ = (vᵢ − lᵢ)/(uᵢ − lᵢ)` for maximize, `(uᵢ − vᵢ)/(uᵢ − lᵢ)`
  for minimize. Then, with weights `wᵢ`:
  - `weighted`: `score = Σ wᵢ nᵢ / Σ wᵢ`.
  - `chebyshev`: `score = 1 − maxᵢ (wᵢ / maxⱼ wⱼ)(1 − nᵢ)`. Unlike a weighted sum, it can reach every point of a
    non-convex front.
  - `lexicographic`: with `R = 1/combine_resolution`, round each `nᵢ` down to a level `Lᵢ = ⌊nᵢ R⌋` (computed
    exactly, in rational arithmetic, from the clipped value and the bounds), order the objectives by priority, and
    encode `score = Σₖ L₍ₖ₎ (R+1)^(m−1−k) / (R+1)^m` for `k = 0..m−1`. With `m ≤ 4` and
    `R ≤ 1,000` the numerator is an exact integer in a double, and dividing every score by the same constant keeps
    distinct levels distinct and in order, so comparing scores compares the levels in priority order.

  The score always lies in [0, 1] and is maximized; thresholds, `target`, ranking and exports all use it.
  Per-instance scores (`instances`) keep the direction of the primary objective (priority 1 for `lexicographic`,
  otherwise the first declared), which reports state.
- **Screening** (non-ranking stage `s` with threshold `t`) passes only if the stage is valid and:
  - for maximize, `score ≥ t`;
  - for minimize, `score ≤ t`.

  A failed screen → outcome `screened_out`: not ranked, and its feedback is passed on as *screened out at stage `s`*.
- **Ranking:** only a candidate whose **ranking stage** (the last one) completes valid gets `fitness` (`score`, or
  `-score` for single-objective minimize). Only such candidates can be archived, or enter the Pareto front (§8.6).
- **Outcome precedence** for a candidate:
  1. any launch `cancelled` → `cancelled`;
  2. else any launch, after retries, `timeout` → `timeout`;
  3. else any launch `error` → `error`;
  4. else any launch `ok-invalid` or `fault` → `invalid`;
  5. else a failed screen → `screened_out`;
  6. else valid, then `admitted` or `rejected` (§8).
- **Feedback** for proposers is the scorer's `feedback` from the last launch, or the engine's own note for a
  `fault` or a `timeout` without feedback ("The candidate modified its own files during evaluation.", "Timed out
  after 30s."). The engine never copies candidate output into feedback itself.

### 6.3 Snapshot integrity

- Each launch gets a fresh `{candidate}`, materialized from `candidates/<id>/` and made read-only (`chmod -R a-w`; a
  read-only bind mount in the contained profile).
- After the launch, the identity is re-computed. A mismatch → launch `fault: candidate_modified` (the candidate is
  `invalid`; nothing is retried).
- **`{exec_out}`** is checked before the scorer reads it: a link, special file, hard link or more than
  `artifacts_bytes` → launch `fault: unsafe_exec_out`.
- **`result.json`** is read only if it is a regular file (opened `O_NOFOLLOW`) within `result_bytes`.
- **Artifacts:** only regular files under `{out}` within the cap are kept. A missing or oversized artifact that
  `result.json` lists is an evaluator `error`.

### 6.4 Integrity modes

| Mode | Cooperative evaluation profile | Contained evaluation profile |
|---|---|---|
| `single` | The evaluator and the candidate share authority; a cooperative candidate is assumed | The candidate can still interfere with the evaluator process; scoring integrity is the evaluator author's responsibility |
| `split` | Structural separation only (same user) | **Enforced:** `execute` sees only `{candidate}`, `{exec_out}`, `{scratch}` and `execute_inputs`, never `{out}`, development data or `final.dir`; `score` runs no candidate code |

`run.json` and reports state the mode and profile, for example: *"integrity: split/contained"*.

### 6.5 Sandboxes, limits and cleanup

**All profiles**

- Launches get the environment of §4.3 and nothing else; the operator's variables (API keys, tokens, `PYTHONPATH`)
  do not reach evaluators or candidates unless `evaluation.pass_env` names them.
- rlimits: CPU (`cpu_seconds` soft, 5 s more hard), address space (`memory_mb`, unless 0), open files, and file size
  (`file_bytes`). Container clients get only the open-file limit; the container has its own limits.
- Scratch copies (the snapshot, the task view, workspaces) are written without fsync: they are rebuilt, never
  recovered. Input files are streamed, never read whole into memory.

**Cooperative**

- `Popen(start_new_session=True)`, after a registration gate (the process is recorded before any evaluator code
  runs).
- stdout and stderr are streamed to files and truncated at `output_bytes`.
- On timeout: SIGTERM to the process group, then SIGKILL after 5 s.
- Optional `evaluation.cleanup = "systemd-scope"` runs launches through
  `systemd-run --user --scope --collect -p MemoryMax=… -p TasksMax=…` and kills the whole scope, which also catches
  detached descendants.
- Without it, **detached descendants can escape**. This is documented and tested (§15).

**Contained, bubblewrap** (0.9.0 or later; `start` probes with the same options a launch uses)

- `bwrap --die-with-parent --new-session --unshare-all --clearenv`, plus `--share-net` only if `network = true`.
- Mounts: read-only system directories (`/usr`, `/bin`, `/sbin`, `/lib`, `/lib64`, and `/etc/alternatives`, which
  holds only the symlinks Debian-family systems use for tools such as `cc` and `java`), each declared input bound
  read-only at its place under `{task}` (no copy), read-only `{candidate}`, and writable `{exec_out}`/`{out}` and
  `{scratch}`; `--size <disk_mb> --tmpfs /tmp`, `--proc /proc`, `--dev /dev`.
- Environment: `PATH=/usr/local/bin:/usr/bin:/bin`, `HOME=/tmp`, `TMPDIR=/tmp`, `LANG`, `pass_env`, `evaluate.env`
  and `EVOLVE_*`. Commands are fingerprinted against the same `PATH` (§6.1).
- Memory and process limits come from the systemd scope when available. Without it, they are documented as
  unenforced.

**Contained, Podman or Docker**

```
run --rm --network none --read-only --pids-limit 512 --memory <mb>m --cpus <n> \
    --label universal-evolve.run=<id> --label universal-evolve.launch=<lid>
```

- Inputs (copied into a read-only task view) and `{candidate}` are mounted read-only; output and scratch
  directories are mounted writable. The command runs with the image's `PATH`, so it is fingerprinted by the image
  digest and the command name, not by a host executable.
- Timeouts, stops and recovery kill containers by name, `ue-<run>-<launch>`, which is unique and is also carried
  in the labels (`kill`, then `rm -f`).
- In split mode, `execute` runs contained; `score` runs cooperatively, because it is trusted.

**Publishing a launch.** Before `launches/<lid>/` is published, `{exec_out}` keeps only regular files within
`artifacts_bytes`, and permissions are restored so the record can be deleted.

### 6.6 Shipped evaluator templates (hardened)

| Template | Mode | Design |
|---|---|---|
| `python-function` | split | `execute` runs the candidate in a child `python -I` process. The harness serves any oracle calls over a pipe and counts them in the parent. The child writes JSON outputs to `{exec_out}`. `score` validates and scores them |
| `external` | split | `execute` builds offline and runs the candidate binary through a fixed harness. `score` checks outputs against a reference recomputed from seeded inputs |
| `prompt` | single | No candidate code runs. Model calls go through a tool-free Headless agent (Claude or Codex `--allow none`, or OpenCode v2 through the no-tools wrapper, §7.3), and their usage is returned in `result.json.usage`. An answer the candidate's prompt made malformed is `valid: false` with feedback, not an evaluator `error` |
| `model-discovery` | split | For discovering laws and models from data (SLDAgent; see [`references/openevolve/examples/sldbench/`](references/openevolve/examples/sldbench/)). The candidate `law.py` defines `expression(X, theta)` and `fit(X, y) -> theta`. `execute` calls `fit` on the fit split under a time limit and writes predictions; `score` computes the error on a split that **tests extrapolation**, not a random one, and returns per-group `instances`. The held-out final is a disjoint regime |
| `judge` (component, v1) | used inside `score` | An LLM judge for qualities a formula cannot capture: simplicity, whether the code matches its docstring, cheating such as enumerating every object (the bijection study). The rubric, the pinned judge model, the Headless binary's SHA-256, and the SHA-256 of the judge's prompt template and of the no-tools wrapper live in an `inputs` file, so they are all part of the evaluation identity; a call whose template or wrapper no longer matches its pin fails. The submission reaches the judge as one JSON string, with the instructions restated after it, so the code cannot pose as instructions. Calls go through a tool-free agent (as for `prompt`), their usage is returned in `result.json.usage`, and the judge's outputs become gates or metrics, never the whole score. A malformed judge answer fails closed (the gate is false). The judge's timeout plus Headless's kill margin, a 3 s termination grace and 30 s for the scorer must fit in `score_timeout`. Judges are nondeterministic, so tasks that use one set `repeats ≥ 3`; the acceptance task ships traps that pass the exact check and must be rejected by the judge |

Each template ships with a negative control and with adversarial hooks for `validate --adversarial` (§6.7). In the
split templates, `execute` reports a candidate's failure on stderr and exits non-zero, and `score` returns
`valid: false` with the end of `{exec_log}` (host paths rewritten to `candidate/`, `task/` and so on) as feedback.

**Evaluator design guidance** (in `docs/integration.md`, and repeated by the `evolve-setup` skill):

- **Programs, not artifacts.** Where the result is an object (a code, a point set, a schedule), evolve a program that
  *generates* or *searches for* it, for every instance size, and report the objects as `products`. The IBM QEC
  generator programs, the QMC programs that run an optimizer, and AlphaEvolve's formulas that generalize from
  finitely many cases all work this way.
- **Cheap exact checks first, estimates second, exact certification last** (QEC: an exact screen, then a stochastic
  estimate, then MILP). Put certification in the last stage, or in a `verify` final (§9) when it is too slow to run
  on every survivor.
- **Gate, then optimize.** Express constraints as `gates` or `valid`, never as a penalty inside the score. OpenEvolve's
  [`background_blur`](references/openevolve/examples/background_blur/evaluator.py) gates on SSIM before scoring speed,
  and its [`r_robust_regression`](references/openevolve/examples/r_robust_regression/evaluator.py) shows what goes
  wrong otherwise: averaging lower-is-better errors into the score rewarded larger errors (OpenEvolve issue #631).
- **Timing tasks** measure the reference in the same launch and score the ratio, so host drift cancels
  ([`ml_accelerated_solvers`](references/openevolve/examples/ml_accelerated_solvers/evaluator.py) scores the
  geometric mean of the worst per-problem speedups).
- **Report failures, don't crash.** A scorer that returns `valid: false` with a reason gives the `fix` operator
  something to work with; an evaluator that dies is an infrastructure `error`, retried and shown to nobody.

### 6.7 Validation

`validate` checks:

- configuration schema;
- that the inputs exist;
- seed evaluation, using the full plan, with its own `--max-launches` (no run budget);
- that every negative control (`--negative`, repeatable) is **rejected or worse**: `invalid` or `screened_out`, or
  ranked below the seed. An `error`, `timeout` or `cancelled` control fails, because it shows a broken evaluator,
  not a working control;
- that every **trap** (`--trap <label>=<dir>`, repeatable) passes the same test. A trap is a known
  degenerate optimum, such as QEC's codes whose two polynomials are equal (distance 2, however high the rate) or a
  bijection that enumerates every object. The `evolve-setup` skill collects traps by red-teaming the evaluator
  (§12.3);
- determinism (`--repeats N`, reporting the spread);
- timing;
- that no reserved metric keys are used;
- the `[final]` configuration, **without running it**: the directory exists, its inputs exist, `execute_inputs` lie
  within `inputs`, and every executable resolves.

`validation.json` is written to the task directory and is never matched as an evaluator input.

`--adversarial` runs canned hostile candidates against template tasks under the selected profile and reports which
were blocked. The candidates:

- overwrite `{out}`;
- read `final.dir` and development data;
- modify `{candidate}`;
- exceed the timeout;
- spawn a detached child;
- write very large output.

---

## 7. Proposers

### 7.1 Common rules

- **Workspaces live outside any project tree,** under `work_root` (default `$XDG_CACHE_HOME/universal-evolve/work/`).
  - **Why:** OpenCode loads every `opencode.json(c)` from the filesystem root down to the working directory, and
    Claude reads project settings and `CLAUDE.md` unless tools are disabled. A workspace inside a project would load
    that project's configuration, plugins, skills and instructions.
  - `start` refuses a `work_root` that lies inside a directory containing `.git`, `opencode.json(c)`, `.opencode/`,
    `.claude/` or `AGENTS.md`, unless `--allow-project-work-root` is given (the override is recorded). **The check
    covers the work root and its ancestors up to, but not including, `$HOME` and `/`:** `$HOME` itself normally holds
    `.claude/` (and sometimes `.opencode/`), which is user-level configuration that the agents load anyway, so
    checking it would refuse the default `work_root`.
  - The Asta skills pass `--work-root ~/.asta/evolve/work` for in-session runs. Subagents then write their responses
    without a permission prompt for each file, because `approve-asta-files.sh` already approves `~/.asta/` paths
    (§12.3).
- **The engine records** the proposer's effective configuration (`headless --print-command --json`, and
  `--show-config` where available) once per run in `run.json`.
- **Responses** are read from the workspace according to §4.5. Proposers never write into the run directory.

### 7.2 In-session (always cooperative)

1. `asta evolve ask <run> --n K --json` returns the packet IDs and their workspace paths. K is how many subagents
   the harness supports (default 3), capped by B1 and B5.
2. For each packet, the orchestrator hands off to a subagent with this fixed prompt:

   > *Work only in `<workspace>`. Read `packet.md` there and follow it. Write the complete candidate files into
   > `response/files/` and a short summary into `response/summary.md`. Read only files inside the workspace. If
   > `packet.md` offers a self-check, run `asta evolve self-check <run> <id>`; run no other evaluator. Reply with
   > one line when done.*

   Without subagents, the orchestrator processes packets one at a time itself.
3. `asta evolve tell <run> <id> --json` for each packet. Only the outcome JSON is kept in context.
4. `asta evolve renew` for long proposals; `abandon` for packets the orchestrator gives up on.
5. `status --brief` every 10 tells. At the budget or target the run drains: `ask` refuses with exit 4, and the
   orchestrator tells (or abandons) its outstanding packets, after which the run is `stopped`. If
   `pending_evaluations` is non-zero, it runs `asta evolve work`.
6. When `status --json` shows `stagnation` at the run's research trigger, the skill may run a literature step and add
   its findings with `note add` or `inject` (§12.4, `literature-in-the-loop.md`).

**Subagents inherit the harness's permissions.** No confidentiality is implied (§2.3).

**Context budget.** The orchestrator keeps one outcome per `tell` in context, about 200 tokens each, plus the
subagents' one-line replies. The skills therefore cap in-session runs at 100 proposals, and send larger budgets to
Headless `run` (§7.3).

### 7.3 Headless

**Configuration:**

```toml
[proposer]
kind = "headless"
agent = "opencode"         # claude | codex | opencode | pi | gemini | cursor | antigravity | acp
acp_agent = ""             # required for agent = "acp" unless acp_command is set
acp_command = ""
model = ""                 # empty uses the Headless or agent default
effort = "high"            # "" (omit variant) | none | minimal | low | medium | high | xhigh | max | ultra
mode = "message"           # message | files
profile = "cooperative"    # cooperative | contained
billing = "subscription"   # claude/codex only: subscription | api | auto
timeout = "15m"
concurrency = 2
max_prompt_bytes = 0       # 0 = take it from the capability matrix
response_format = "auto"   # auto (json when output_schema is supported, else fenced) | json | fenced | search-replace
validation_retries = 0     # opt-in message-mode pre-submission validation retries within attempts_per_packet
# opencode_providers = "providers.json"       # optional provider-only JSON for custom local OpenCode models
# docker_image = "registry/image@sha256:..." # optional, contained only; full 64-hex digest
```

**Capability matrix** (Headless upstream main at the D4 pin; the preflight checks these):

| Agent | `--allow none` | `--output-schema` | What read-only allows | Prompt transport | `--docker` | Billing policy |
|---|---|---|---|---|---|---|
| `claude` | Yes: local one-shot, Claude Code ≥ 2.1.299, not with `--docker` or `--session` | Yes, local one-shot | Read, Grep, Glob, LS, WebFetch, WebSearch (host-wide) | stdin | Yes | Yes |
| `codex` | Yes: local one-shot, not with `--docker`, `--session` or `--profile` | Yes, local one-shot | Read-only sandbox plus web search | stdin | Yes | Yes |
| `opencode` | **No** | **No** | v1: `read`, `webfetch`, `websearch`, `codesearch` allowed (host-wide); edit, bash and task denied. v2 (`--standalone`): read/glob/grep/webfetch/websearch/codesearch allowed (host-wide); default-deny permissions and matching `tool.use` policies. Higher-precedence configuration can override inline policies: this is not host isolation | **argv** (≤ 120,000 bytes, below Linux's 128 KiB per-argument limit; visible in process lists) | Yes | No (native auth) |
| `pi`, `cursor`, `antigravity` | No | No | Agent-specific | argv | Yes | No |
| `gemini` | No | No | Plan mode | stdin | Yes | No |
| `acp` | No | No | Backend-specific | stdin | Yes | No |

Agents that take the prompt on stdin get a `max_prompt_bytes` of 400,000 (about 100k tokens) from the matrix; a
configured value above an agent's limit is rejected.

**Allowed combinations** (everything else is rejected at preflight, exit 7):

| Mode × profile | Agents | Headless flags |
|---|---|---|
| message × cooperative | claude, codex | `--allow none` (`--output-schema` with the JSON response schema) |
| message × cooperative | other agents | `--allow read-only`; host-wide reads possible, which reports state |
| message × contained | all | `--docker --allow read-only` (`none` and `output-schema` are not available with Docker) |
| files × contained | all | `--docker --allow yolo`, mounting only the workspace |
| files × cooperative | all | Only with `--trust-local` (`--allow yolo` on the host) |

**Preflight checks:**

- `headless --check`;
- the Headless version (≥ 0.8.0) and exact-integer SDK protocol 1, with successful envelopes and commands;
- the native agent binary and its version (Claude ≥ 2.1.299 for `none`);
- Docker availability for the contained profile;
- OpenCode requires the upstream-main command contract: `opencodeVersion`, a static `--title headless`, correct
  provider/model identity (split at the first slash only), v2 `--standalone` and `model#variant` with no `--variant`,
  `--archived` on native versions ≥2.2.6, and default-deny permissions plus matching read-only `tool.use` policies.
  Missing contract fields fail with exit 7 and installation guidance. Released 0.8.0 lacks fixes even though its
  version equals main's; fork `features` markers are not required or trusted;
- upstream does not seed OpenCode's `auth.json` or host database into containers: supported API-key variables are
  required. With `docker_image`, preflight probes that exact digest with no network, credentials or mounts and
  derives `HEADLESS_OPENCODE_VERSION` from the image, never the host. Without an explicit image the default native
  version is unverified (Headless constructs a v1 command); this cannot establish v2 containment acceptance;
- `acp` has a backend;
- `--print-command --json` for the chosen combination, with the attempt's container-name arguments (this does not
  run the agent).

The preflight record includes the supported source pin, resolved CLI path and SHA-256, a build fingerprint of its
compiled modules and package/lock metadata when discoverable, SDK version/source revision when discoverable, and
the contract checked. Unknown installed provenance remains null; the supported pin is not a claim about an unknown
installation. Main's effort levels are forwarded unchanged; support remains native-model-specific, never silently
downgraded. No new backend is enabled by this dependency update.

**Exact option mapping** (a tested contract):

| Config | SDK `AsyncHeadless.run(...)` | CLI flag |
|---|---|---|
| `agent` | positional `agent` | positional |
| prompt | `prompt=<packet.md text>` | `--prompt-file <workspace>/packet.md` |
| `model` | `model=` | `--model` |
| `effort` | `reasoning_effort=` | `--reasoning-effort` |
| allow (derived) | `allow=` | `--allow` |
| JSON schema (claude or codex, message × cooperative) | `output_schema=<path>` | `--output-schema` |
| workspace | `work_dir=` | `--work-dir` |
| contained | `docker=True` | `--docker` |
| `docker_image` | `docker_image=` | `--docker-image` (contained only, digest required) |
| container name (contained) | `docker_args=["--name=<name>"]` | `--docker-arg --name=<name>` (two arguments; Headless rejects `--docker-arg=…`) |
| `timeout` | `timeout_seconds=<int>`, `process_timeout_seconds=<timeout + 30>` | `--timeout <s>`; plus an outer kill at timeout + 30 s |
| usage | `usage=True` → `RunResult.usage` | `--usage` (the last stdout line is JSON) |
| `billing` | `env={"HEADLESS_BILLING": …}` (`run()` has no billing argument at the pin) | `--billing <policy>` |
| `acp_agent`, `acp_command` | `acp_agent=`, `acp_command=` | `--acp-agent`, `--acp-command` |

**Agent environment.** Agents never inherit the variables by which a calling harness marks its session
(`OPENCODE`, `OPENCODE_SESSION_ID`, `OPENCODE_TERMINAL`, `CLAUDECODE`, `CLAUDE_CODE_ENTRYPOINT`). OpenCode applies the
user's `default_agent` to `opencode run`; a user's `plan` agent refuses to write code, so each OpenCode workspace
gets an `opencode.json` that pins the `build` agent. Headless's permissions (`OPENCODE_CONFIG_CONTENT`) still take
precedence over it. A contained worker runs with only the filtered environment (its own `os.environ` is replaced),
because the SDK merges `os.environ` into any environment it is given; it stages only named authentication files
(OpenCode v1: `.local/share/opencode/auth.json`; v2 keeps logins in its database, which is never copied). An
operator may replace the OpenCode binary with `OPENCODE_CLI_BIN` (or `OPENCODE_BIN`), or wrap local execution with
`HEADLESS_EXEC_WRAPPER`/`--exec-wrapper` (for example bubblewrap). These mechanisms are distinct; an obsolete
`HEADLESS_AGENT_BIN` fails rather than being ignored, and execution wrappers cannot combine with Docker. Contained
workers drop host binary overrides and unrelated environment. The engine's `run_cli` stops an agent with
SIGTERM to its process group, then SIGKILL after a 3 s grace. `run_cli` can be cancelled; a cancelled attempt is
`cancelled`, not retried, with the usage Headless reported, else `missing`.

**OpenCode no-tools wrapper.** For evaluator, judge and tool-free proposer calls on OpenCode v2 (which has no
`--allow none`), the engine ships `templates/opencode_no_tools.py`, used as `OPENCODE_CLI_BIN`. A shared environment
helper preserves the underlying native binary separately and refuses recursion. For `run` it starts
a private `opencode serve` on a port the server chooses, with a random password passed in the environment, an empty
`XDG_CONFIG_HOME` (the data directory, which holds v2 logins, is unchanged), project and Claude Code configuration
disabled, sharing off, and deny-everything permissions with `tool.use`, `mcp.use`, `plugin.use`, `skill.use` and
`websearch.use` deny policies appended last. Before it sends a prompt it checks that the server is its own child, is
alive, refuses an unauthenticated request, loaded only the wrapper's configuration and lists the requested model;
any failure exits 86 before dispatch, with no fallback to another server. It sets a fixed session title, which skips
OpenCode's separate title-generation call. This is tool and configuration isolation, not host confidentiality.

**Billing**

- Claude and Codex default to `subscription`, so paid fallback is never used unless the operator sets `auto` or
  `api`.
- Other agents use their native authentication; any `billing` other than the default is rejected at preflight, as
  Headless itself would reject it with exit 78.
- Headless exit 78 (fallback unavailable) is a non-retryable attempt failure.

**Usage:** the raw Headless usage is stored verbatim, and the normalized fields per §4.6. Missing values stay
`null`.

**Attempts and retries:**

- Headless non-zero exits, timeouts and empty final messages are retried, up to `attempts_per_packet`.
- **Parse failures are not retried by default** (`validation_retries = 0`): they are the packet's outcome, so the
  failure rate stays visible. When an operator explicitly sets `validation_retries > 0` in message mode, the runner
  may dry-run structural, region, syntax and public `self_check` validation (under the run's evaluation isolation and
  frozen minimal environment) before `tell`, record an `attempt_validation_failed` event, and issue a bounded repair
  attempt within `attempts_per_packet` (still counted in attempts and cost).
- While a call runs, the runner renews its packet's lease when less than half of `budget.lease` is left.
- A cancelled call's worker gets SIGTERM and 5 s, longer than the SDK's own 2 s cleanup, before SIGKILL, so the
  SDK can end Headless's separate process group.

**Concurrency** defaults to 2. This is a conservative starting point, not an empirically tuned value. A soak test
(§15) must pass before a higher default ships.

### 7.4 Command proposer

```toml
[proposer]
kind = "command"
command = ["my-harness", "propose", "--packet", "{workspace}/packet.md", "--out", "{workspace}/response"]
mode = "files"             # or "message" (stdout is the message)
timeout = "15m"
concurrency = 2
usage_file = "{workspace}/usage.json"   # optional; universal-evolve/usage/1
```

- Runs on the host (cooperative) unless wrapped in the operator's own container command.
- Exit code 0 means a response was produced; anything else is a failed attempt, counted and retried as in Headless.

### 7.5 Auxiliary model calls

These are recorded as proposer attempts of kind `auxiliary`, with their usage, and **count towards the cost
threshold**. They are:

- bridge answers (§10.3);
- run notes and the `explore` summaries (v1);
- research steps: the runner's query and note calls (§14). Its literature searches are attempts of kind
  `literature` with `usage_status: not_applicable`, counted as effort, never as cost. An orchestrator reports its
  own steps with `note add --usage`;
- any future novelty judge.

---

## 8. Selection and archive (v0, normative)

### 8.1 Pools

- **Islands:** `islands` (default 3). Each holds at most `island_capacity` (default 20) ranked candidates.
- **Repair pool:** the most recent `repair_pool_size` (default 10) candidates with outcome `invalid`,
  `screened_out`, `error` or `timeout` that have feedback, plus any seed that is not valid. It is used only by the
  `fix` operator. An entry leaves the pool after `repair_attempts` (default 2) `fix` packets, or when one of its
  children is ranked.

### 8.2 Choosing for `ask`

1. **Island:** round-robin. `ask` and `inject` share the counter; `inject --island N` overrides it for one injection.
2. **Parent:**
   - If the island has members: rank power law `p ∝ rank^(-α)` (α = 1.0). With probability ε = 0.1, the parent is
     drawn uniformly from the island instead.
   - If the island is empty: draw from the union of all islands.
   - If every island is empty: the operator is `fix`, with the newest repair-pool entry as parent.
   - If the repair pool is empty too: the operator is `fix`, and the parent is the seed with the fewest `fix`
     packets so far (ties go to the older seed). A run therefore always has a parent; revision 3 left `ask`
     failing with `no_parent_available` once every repair attempt was used.
3. **Operator:** `diff` 0.55, `rewrite` 0.25, `crossover` 0.1, `fix` 0.1.
   - `crossover` needs a second distinct ranked candidate; otherwise it becomes `diff`.
   - `fix` needs a non-empty repair pool; otherwise it becomes `diff`. When `fix` is drawn, the parent is the newest
     repair-pool entry instead of the step-2 parent, and the child is still offered to the step-1 island.
   - Revision 2 used `fix` only while no candidate was ranked, so failures were never repaired after the first
     valid candidate. PIKE found a cheap error-fixing step to be among the most cost-effective parts of its loop
     ([paper](https://arxiv.org/abs/2511.16964)); immediate repair of a fresh failure is a v1 technique (§14).
4. **Inspirations:** up to `inspirations` (default 3) **distinct** ranked candidates, excluding the parents:
   - the island's top 2;
   - then the rest (1 by default) chosen uniformly, without replacement, from the other islands; in multi-objective
     tasks, 1 of them chosen from the Pareto front instead (§8.6).

   With fewer available, fewer are used.
5. All draws use the RNG stream keyed by `(run seed, packet seq)` (§5.4).

### 8.3 Admission

- A candidate with a ranking-stage `fitness` is offered to its packet's island.
- **Total order:** fitness descending, then `seq_created` ascending, so the older candidate wins ties.
- **If the island has room:** admit.
- **Else:** if the candidate ranks above the worst member, it replaces that member (`evicted`). Otherwise the outcome
  is `rejected`.
- **Best-ever:** the top of the total order across all ranked candidates.
- **Migration:** after every `migration_interval` (default 25) **admissions from packets** (migrations don't count),
  each island's top member is offered to the next island in a ring. It enters under the same admission rule unless a
  candidate with the same identity is already there. Migration is an event, not a new candidate.

### 8.4 Duplicates and stagnation

- **Duplicate:** a candidate whose identity equals an earlier candidate that **was, or is being, evaluated**
  (cancelled candidates excluded, so they can be submitted again). It gets outcome `duplicate`, references the
  oldest such original through `duplicate_of`, and is not evaluated. This applies to seeds too, and to identical
  submissions that arrive while the original is still being evaluated.
- **Functional duplicate:** a ranked candidate whose ranking-stage `fingerprint` (§4.3) equals that of an older
  ranked candidate. v0 only **records** it (`functional_duplicate_of`) and counts it in the funnel and reports, so
  the share of effort spent rewriting the same behaviour is visible. The bijection study found many programs that
  implemented the same map in different code, and the QEC study deduplicated its catalogue up to equivalence. Making
  admission refuse functional duplicates that are not strictly better is a v1 technique (§14).
- **Stagnation:** counts packets resolved, with any terminal outcome, since the last `improved_best`. `status --json`
  reports it, and reports `research_due: true` once it reaches `search.research.after` (v1), so an orchestrator can
  run a research step (§7.2) before `budget.stagnation` drains the run.

### 8.5 Operator instructions (templates)

| Operator | Instruction summary |
|---|---|
| `diff` | Make small, targeted improvements to the parent inside its editable regions |
| `rewrite` | Restructure the editable regions substantially; keep the interfaces |
| `crossover` | Combine the strengths of the primary and secondary parents into the primary's structure |
| `fix` | Make the parent valid, using its feedback; keep what works |
| `inject` | None: the content comes from outside the loop (`inject`), and no proposer is called |
| `explore` (v1) | Propose a structurally different approach, given the archive summaries |

### 8.6 Multi-objective tasks (v1)

Islands, admission and the best-ever candidate use the combined score (§6.2), exactly as for single-objective
tasks. On top of that:

- **Front.** The engine keeps the run's Pareto front: the ranked candidates whose normalized objective vectors no
  other ranked candidate dominates (at least as good on every objective, better on one). Of two candidates with equal
  vectors, the older is on the front. The front holds at most `search.front_capacity` (default 64) members. Beyond
  that, the member with the smallest crowding distance leaves (the extremes of each objective never do; on a tie, the newer
  member leaves). Every ranked candidate records `on_front` (true or false) once, at commit. Every membership
  change, including the committed candidate's own entry, is a `front_entered` or `front_left` event, so the events
  alone rebuild the front, and the front is a pure function of the committed candidates, so replay reproduces it.
- **Inspirations from the front** (`search.front_inspirations`, on by default for multi-objective tasks): the third
  inspiration slot is drawn from the front. The draw is weighted towards members that do best on the objective where
  the parent is weakest, using the packet's RNG stream. If the drawn member already holds a later slot, it moves up
  and no slot is lost.
- **Proposers see the trade-off.** Packets (both modes) and the exported engines' task message carry an
  `Objectives` section, never truncated: the combination and its rule, each objective's name, direction, bounds and
  weight or priority, and the parent's raw values (marking clipped ones). This is the mechanism the AlphaEvolve white paper gives for
  why optimizing several metrics helps even one target metric: high-performing programs that are good in different
  ways diversify the prompt.
- **Front operations.** `best --front`, `verify --front` and `finalize --front` (within `final_evaluations`), and
  `report`: the front table, 2-D projections, hypervolume against the reference point `0` in normalized space
  (computed exactly; at most 4 objectives and 64 points), and the clipped objectives.
- **Pareto selection** (`search.selection = "pareto"`, **off** by default): within each island, admission and
  eviction use non-dominated rank and then crowding distance instead of the combined score, and parents are chosen
  by rank-power-law over the non-dominated rank. The combined score still decides `best`, `target` and exports. It
  ships off until it passes the multi-objective adoption rule (§17.4). OpenEvolve's unmerged PR #488 proposed the
  same NSGA-II ordering; no reference engine has it.

Why this shape: none of the reference engines selects by dominance, and every case study combined its objectives
into one number. They usually did so with weights hard-coded in the evaluator, sometimes unbounded, sometimes
different between paper and code (Appendix C). Declaring the objectives, bounds and combination in the task makes
the trade-off explicit, recorded and part of the evaluation identity, and keeps exports faithful. The front adds the
analysis that the QEC study did only after its search.

---

## 9. Finalization, verification and sealing (normative)

`[final]` has one of two kinds:

| `final.kind` | What it protects | Command | Seals? |
|---|---|---|---|
| `heldout` (default) | Hidden data: new instances, functions, examples or regimes that proposers have never seen | `finalize` | Yes, before the first final launch |
| `verify` | Nothing hidden: an independent re-check of what the development evaluator already measured, such as exact rational re-verification of a packing, or exact MILP certification of a code's distance where the development stages only estimate it | `verify`, at any time; `finalize` to end the run | No (only `finalize` seals) |

A `verify` final reveals no information that proposers could exploit, so it may run during a search, on survivors
that are too expensive to certify at every launch (the QEC lesson). Its results are still **never shown to
proposers and never change the development ranking**. They are recorded in full in `final.json`, and in summary
(attempt, outcome, validity, score and fitness; never the final evaluator's metrics, private metrics or feedback) on
the candidate rows (`verified`), on the product catalogue and in reports. A best candidate that fails verification
is flagged in `status`, `best` and reports.

### 9.1 `finalize` (both kinds)

- **Preconditions:**
  - the run is `stopped`, so no leases and no running launches;
  - `[final]` is present;
  - the final runtime is available;
  - the final identity is computable.
- **Sequence:**
  1. A transaction moves the run to `sealed`. No `ask`, `tell`, `work` or `extend` afterwards.
  2. Choose up to `--k` (default 1) top ranked candidates, or the Pareto front with `--front`, inside the sealing
     transaction (`--k` with `--front` is a usage error, exit 2). With none: `final.json` gets an attempt with
     `status: no_ranked_candidates`; exit 3.
  3. Run each candidate's final plan within `final_evaluations`. If the budget runs out, the remaining candidates get
     `outcome: budget_exhausted`.
  4. Record the attempt with `dataset_version` and `final_identity`.
- **Repeat finalization** of a sealed run creates a new attempt. A changed `dataset_version` or `final_identity` is
  recorded and shown in reports.
- **Development ranking** is never changed by final results.
- **Without `[final]`:** `finalize` seals the run and writes `final.json` with `status: no_final_evaluator`. Reports
  show development scores only.
- **Continuing:** `fork <run>` creates a new run seeded with the source's top-k. Its `final_exposed` field lists the
  dataset versions already revealed. Reports flag the fork, and any later held-out claim needs a new
  `dataset_version`. `verify` attempts are not exposures and are not listed.

### 9.2 `verify` (kind `verify` only)

- **Preconditions:** `final.kind = "verify"`; the run is not `failed`; the final runtime is available; the final
  identity is computable. Refused with exit 3 for `heldout` tasks, whose final data must stay hidden until sealing.
- **Selection:** `--k` (default 1) top ranked candidates, `--front` (the Pareto front of a multi-objective task), or
  explicit `--candidate` IDs, or `--products` (the producers of the best product per key); combining them is a usage
  error (exit 2). The selection is made inside the attempt's opening transaction, so a concurrent commit cannot
  leave it stale.
- **Budget:** launches come from `final_evaluations`; when it runs out, the remaining candidates get
  `outcome: budget_exhausted`.
- **Concurrency:** verify launches count towards B6 like any launch, and use claims and fences like evaluations, so
  `stop` and recovery treat them the same way.
- **Recording:** a `final.json` attempt with `kind: verify`, its `dataset_version` and `final_identity`.

---

## 10. Export, import, bridge and shim

### 10.1 Capability and fidelity matrix

| Task feature | Native engine | OpenEvolve export | Shinka export |
|---|---|---|---|
| `kind = file` (code) | Yes | Yes | Yes, if the extension is in Shinka's CLI list (`.py .jl .go .sv .rs .swift .cpp .cc .cxx .cu .json .f90 .f95 .f03 .f08`); `.java`, `.md` and others are rejected |
| `kind = prompt` | Yes | Yes (text file) | **Rejected** (not accepted by `shinka_run`) |
| `kind = files` | Yes | **Rejected** | **Rejected** |
| `editable = whole` | Yes | Markers wrapped around the whole file when the language has line comments; otherwise `diff_based_evolution: false` | Markers wrapped around the whole file when the language has line comments; otherwise **rejected** |
| Stages, repeats, retries, split mode, profiles | Yes | Preserved **inside** the exported evaluator (it runs the full §6 plan) | Same |
| Eligibility (only valid, ranking-stage-complete candidates rank) | Yes | Yes, via `error`-flagged failures (§10.2) | Yes, via `correct = false` |
| Private metrics | Never exposed | Not exported | Not exported (stored as Shinka `private`, which its prompts don't show) |
| Held-out evaluator | `finalize` | Never exported; `import` then `finalize` | Same |
| `verify` final | `verify` | Never exported; `import` then `verify` | Same |
| Several seeds (`candidate.seeds`) | Yes | `database.island_initial_programs` (seed *i* → island *i*; island 0 holds the primary seed and must be `null` there); `num_islands` is raised to seeds + 1 when needed, which `export.json` records ([`config.py`](references/openevolve/openevolve/config.py), `validate_island_initial_programs`) | **Rejected** (`shinka_run` takes one initial program) |
| Injections and notes | Yes | Not exported (native loop only) | Same |
| Multi-objective tasks | Yes (§8.6) | The engine's combined score is `combined_score`, and the objectives are `task_<name>` metrics. `--mo-features` also makes the objectives MAP-Elites `feature_dimensions`, the pattern of OpenEvolve's [`background_blur`](references/openevolve/examples/background_blur/README.md) example; a child that is not ranked then carries each objective's worst bound as a placeholder, which `import` ignores. The front, front inspirations and Pareto selection are **not preserved**; `import` recomputes the front | The combined score is `combined_score` and the objectives are `public` metrics. `--mo-features` is **rejected**. The front is not preserved; `import` recomputes it |
| `instances`, `fingerprint`, `products` | Yes | `instances` as visible `task_` metrics when few (≤ 16); fingerprints and products are not exported, so imported runs have no catalogue | Same |
| Budget units | §5.3 | `max_iterations` = proposals; no evaluation budget (documented) | `num_generations` = proposals + 1, because Shinka counts the seed as generation 0; resampling recorded (§17) |
| Islands | §8 | `num_islands` from `search.islands` | `db.num_islands` from `search.islands`; Shinka's island copies are dropped on `import` |
| Cost threshold and provenance | §5.3 | Bridge usage, with full provenance | **Financial fidelity unsupported** natively. The export refuses a Headless proposer without `cost_usd > 0` unless `--no-cost-limit`; the shim (§10.5) enforces the threshold and records provenance in a sidecar; Shinka's own cost cap is not mapped from `cost_usd` |
| Billing policy | §7.3 | Enforced by the bridge | Enforced by the shim. Claude with `billing = "api"` is rejected, because Shinka removes `ANTHROPIC_API_KEY` before calling the shim |
| History completeness | Complete | Complete only with the evolution trace and its failures file, and with the embedding novelty check off (§10.4) | Complete only when every generation 1..N has a program or a recorded failure, every call is joined to the sidecar, every generation used the pinned route, and every output file was read safely (§10.6) |
| Resumable after import | — | No | No |

### 10.2 `export --to openevolve`

All OpenEvolve paths below are relative to [`references/openevolve/`](references/openevolve/), at the pinned commit
(Appendix D).

**Generated files:**

- `initial_program.<ext>`, and `seeds/<i>.<ext>` for extra seeds.
- `evaluator.py` (standard library only, since OpenEvolve may run in another environment): `evaluate(program_path)`
  materializes the candidate, runs the **full §6 plan** (stages, repeats, retries, sandbox) through `universal-evolve
  eval-once --restore-protected --expect-identity <identity>`, and maps the result. `--restore-protected` treats edits
  outside the editable regions as `tell` does; `--expect-identity` makes a changed evaluator an `error`, never a
  score. The launch environment (`PATH`, `HOME`, `LANG`) is frozen at export, as at `start`, and passed to
  `eval-once`. The engine's evaluation of each candidate is kept in `evaluations/<candidate identity>.json`, for
  `import`. The mapping:
  - **valid ranked:** `{"combined_score": fitness, **{"task_" + k: v for numeric visible metrics}}`;
  - **any other outcome:** `{"combined_score": 0.0, "error": "<outcome>:<reason>"}`, plus, for a multi-objective
    task, each `task_<objective>` set to its worst bound (OpenEvolve's MAP-Elites `feature_dimensions` require them;
    `import` ignores them for rows that are not ranked). An exception inside `evaluate()` becomes
    `error:evaluator_exception: …` with the same placeholders. OpenEvolve's
    `is_failed_evaluation` ([`openevolve/utils/metrics_utils.py`](references/openevolve/openevolve/utils/metrics_utils.py))
    treats any non-numeric `error` value as a failure, and `ProgramDatabase._program_rank_key`
    ([`openevolve/database.py`](references/openevolve/openevolve/database.py)) ranks failures below every valid
    program, including programs with negative scores. Best-program selection, island bests, cell replacement and the
    archive all use that key. (`get_best_program(metric=…)` with an explicit metric does not, so neither the bridge
    nor `import` uses it.)
  - **Artifacts** (shown to OpenEvolve's prompts): `feedback`, `outcome`, and the visible metrics only.

  Reserved names are never overwritten: task metrics always carry the `task_` prefix, validation rejects colliding
  keys, and objectives are written last, so no metric or instance can replace `task_<objective>`.
- **Evaluator usage.** Every evaluation, including a timed-out, unreadable or failed one, appends a row to
  `evaluation-usage.jsonl` (usage from finished launches, or one `missing` record per interrupted launch), which the
  bridge and `import` count. `eval-once` stops at the plan's worst case; `evaluator.timeout` is that plus 60 s, so the
  row is written before OpenEvolve gives up; `export.json` records both under `timeouts`.
- `config.yaml`, with only keys OpenEvolve's dataclasses define ([`openevolve/config.py`](references/openevolve/openevolve/config.py)):
  - `max_iterations` = proposals, `checkpoint_interval`, `random_seed`;
  - `max_code_length` ≥ `candidate.max_bytes`. The default of 10,000 characters would otherwise reject children; the
    check runs in `openevolve/process_parallel.py` before evaluation;
  - `database.num_islands`, `database.island_initial_programs` (seeds), and `database.embedding_model: null`, so
    the embedding novelty check, whose rejections are logged nowhere, stays off;
  - `evaluator.timeout` = the full plan's worst-case duration + 60 s;
  - `evaluator.parallel_evaluations`, `evaluator.cascade_evaluation: false` (the default is `true`), and
    `evaluator.max_retries: 0`, because the engine retries evaluator failures itself;
  - `enforce_evolve_blocks: true` for evolve-block candidates;
  - `prompt.system_message` (from the description, the objective and the declared objectives; engine-neutral, and
    shared with the Shinka export);
  - `evolution_trace: {enabled: true, format: jsonl, include_code: true, include_failures: true, output_path:
    <out>/evolution_trace.jsonl}`;
  - `llm.*` according to `--llm`.

  `config.yaml` is written as JSON, which YAML reads as is. OpenEvolve's loader (`dacite.from_dict` without `strict`)
  **drops unknown keys silently**, so the exporter validates the generated file itself against the pinned
  dataclasses (§10.7).
- `run.sh`: runs the bridge's preflight and starts the bridge if needed, runs OpenEvolve, then `import`. It imports
  even when OpenEvolve exits 1 because no iteration produced a program, and then exits 1 too.
- `export.json`: capabilities, the fidelity notes from §10.1, the source spec hash, the evaluation identity, the
  timeouts, and the proposer and budget settings the bridge uses.

**Cost gate.** With `--llm headless`, export refuses without `budget.cost_usd > 0` unless `--no-cost-limit` (exit 7,
as for native `run`); the flag is recorded in `export.json` (also as `budget.no_cost_limit`, which the bridge reads),
and `bridge openevolve` itself refuses to spend without a threshold or the flag.

**`--llm` choices:**

- `headless` (default): `llm.manual_mode: true` with the `openai` provider (manual mode exists only in `OpenAILLM`,
  [`openevolve/llm/openai.py`](references/openevolve/openevolve/llm/openai.py)), plus the bridge.
- `claude_code`, `copilot_cli` or `codex_app_server`: OpenEvolve's own providers
  ([`openevolve/llm/ensemble.py`](references/openevolve/openevolve/llm/ensemble.py)). Usage provenance is unavailable,
  which is recorded. An unknown provider name silently falls back to `openai`, so the exporter checks the name.
- `openai`: an OpenAI-compatible endpoint.

### 10.3 `bridge openevolve <output-dir>`

- **Queue** (manual mode, [`openevolve/controller.py`](references/openevolve/openevolve/controller.py) and
  [`openevolve/llm/openai.py`](references/openevolve/openevolve/llm/openai.py)):
  `<output_dir>/manual_tasks_queue/<uuid>.json`, with fields `{id, created_at, model, display_prompt, messages,
  meta: {max_tokens, max_completion_tokens, temperature, top_p, reasoning_effort, verbosity}}`. The answer is
  `<uuid>.answer.json` containing `{"answer": "<text>"}`.
- OpenEvolve **deletes and recreates** the queue directory at start, so the bridge watches `<output_dir>` and
  tolerates the queue appearing late.
- OpenEvolve polls for the answer every 0.5 s **with no timeout**, so the bridge must answer every task. Failures,
  timeouts and oversized prompts get an empty answer and an event; the `compat` tests check that OpenEvolve records
  such an answer as a failed iteration rather than waiting.
- Answers come from Headless, in **message mode with inline rendering** under the §7.3 rules: capability preflight,
  `max_prompt_bytes`, and a billing policy.
- Each request runs in a fresh empty workspace outside the project tree. The agent gets the request's
  `display_prompt`, after one line saying that everything it needs is in the message.
- Each attempt is an `auxiliary` attempt with its usage and the request's prompt hash, written to
  `bridge-usage.jsonl`. Each request's result (answered, or an empty answer with its reason) is an event in
  `bridge-events.jsonl`, and the preflight record is `bridge.json`.
- **Spending:** the bridge stops spending at the export's `cost_usd` (or `--cost-usd`), counting the `cost_bases`;
  with a threshold set, unknown usage stops it too, as `budget.unknown_cost = "stop"` does natively. After that,
  every request gets an empty answer.
- `run.sh` runs `bridge --check` (the preflight alone, exit 7 on failure), starts the bridge **before** OpenEvolve,
  and stops it after OpenEvolve exits, before `import` reads its records.
- **Stopping.** The bridge stops on SIGTERM or SIGINT, when the watched process exits (checked before each
  dispatch), or after `--idle`. A stop dispatches nothing more and cancels the calls in flight: Headless's group gets
  SIGTERM, then SIGKILL after 3 s. A cancelled call keeps its row in `bridge-usage.jsonl` (usage as Headless
  reported it, else `missing`) and gets no answer. The last event, `stopped`, names the reason (`signal`,
  `watched_process_exited`, `idle`). Revision 6's bridge waited for calls in flight, which kept billing after a
  campaign stopped.

### 10.4 `import --from openevolve`

- **Source:** `evolution_trace.jsonl` and its failures file, named from the trace's stem
  (`evolution_trace_failures.jsonl`; [`openevolve/evolution_trace.py`](references/openevolve/openevolve/evolution_trace.py)).
  The failures file holds only iterations that produced no child; evaluated children that failed are in the main
  trace. OpenEvolve writes each file only once it has a row, so either file shows that tracing was on.
  `history_complete = true` when every iteration up to the last checkpoint is in one file or the other, the
  bridge's records are present, and the embedding novelty check was off. Without a trace, the latest checkpoint's
  `programs/*.json` are read, with `history_complete = false`.
- **Writes:**
  - candidate rows with `parents`, metrics, and the score mapped back from `combined_score` (direction-aware); for
    multi-objective tasks, the objectives from the `task_<name>` metrics, and the front recomputed from them. Valid
    children have outcome `ranked`: OpenEvolve's own admissions and islands are not reconstructed. An identical
    later child is a `duplicate`;
  - seeds OpenEvolve never chose as a parent, which the trace omits, from the export;
  - metrics, instances, feedback and the behaviour fingerprint (hence functional duplicates) from the engine's
    stored evaluation; any disagreement with `combined_score` is listed in `import.json` as an evaluation mismatch;
  - outcomes from the `error` flags;
  - one packet per iteration (operator `openevolve:<mode>`); an iteration without a child is `parse_failed`, or
    `error` when the LLM call itself failed;
  - an ID map (`import.json`) and any unresolved parents;
  - attempts and usage from the bridge, joined to iterations by prompt hash; identical prompts are paired in order
    of creation. Corrupt or malformed bridge and evaluator-usage lines count as `missing` usage, never as zero. A
    call the bridge cancelled at a stop is an attempt with `missing` usage unless Headless reported usage; a request
    never dispatched has no row;
  - a program's own `operator` key when it names an engine operator (the Shinka import uses this), otherwise the
    mapping from OpenEvolve's mode.
- **Reads safely:** stored evaluations through link-refusing, size-capped reads; unreadable ones are listed in
  `import.json` (`unreadable_evaluations`). A multi-objective task whose ranked programs lack their objectives is
  refused (exit 3) before the run exists.
- **Record level:** `finalizable` if `[final]` exists, otherwise `inspectable`. The run is `stopped` with reason
  `imported`; `ask`, `inject` and `extend` refuse with exit 10. If the task's evaluator changed since the export,
  `finalize` and `verify` refuse with exit 6.

### 10.5 `export --to shinkaevolve` and the Headless shim

All Shinka paths below are relative to [`references/ShinkaEvolve/`](references/ShinkaEvolve/), at the pinned commit
(Appendix D).

**Generated files:**

- `initial.<ext>`. The extension must be in `SUPPORTED_INITIAL_EXTENSIONS`
  ([`shinka/cli/run.py`](references/ShinkaEvolve/shinka/cli/run.py)). Shinka's Python API also accepts Markdown
  candidates, but `shinka_run` does not, and the exporter only targets `shinka_run`.
- A **self-contained** `evaluate.py`. Shinka copies it into the results directory and runs it there as
  `python evaluate.py --program_path P --results_dir D` without setting a working directory
  ([`shinka/core/async_runner.py`](references/ShinkaEvolve/shinka/core/async_runner.py),
  [`shinka/launch/scheduler.py`](references/ShinkaEvolve/shinka/launch/scheduler.py)), so imports of sibling files
  would break. It uses absolute paths and calls `universal-evolve eval-once` for the full §6 plan. It writes
  ([`shinka/core/wrap_eval.py`](references/ShinkaEvolve/shinka/core/wrap_eval.py)):
  - `metrics.json`: `combined_score` (fitness, or 0.0 when not ranked), `public` (visible metrics with the `task_`
    prefix), `private` (empty), and `text_feedback`;
  - `correct.json`: `{"correct": <ranked>, "error": <reason or null>}`. `correct` must be a JSON boolean, and the
    script exits 0 whenever it wrote both files (Shinka rejects a non-zero exit with `correct: true`).
- `shinka.yaml`, in the `evo`/`db`/`job` sections that `shinka_run` reads; it rejects unknown keys
  ([`shinka/cli/run_config.py`](references/ShinkaEvolve/shinka/cli/run_config.py)):
  - `evo.llm_models: ["headless/<agent>@<model>?effort=<e>"]`; the model is always pinned (export refuses an empty
    model, exit 2);
  - `evo.embedding_model: null`, `evo.use_text_feedback: true`;
  - `evo.num_generations` = proposals **+ 1**, also passed as the required `--num_generations` flag, which overrides
    it. Pinned Shinka caps generations with `range(num_generations)` and the seed is generation 0;
  - `db.num_islands` = `search.islands`;
  - `job.time` ≥ the plan's worst case (Slurm-style; a per-evaluation timeout);
  - `job.eval_env_passthrough` = exactly `evaluation.pass_env` (Shinka otherwise removes credentials from the
    evaluator's environment);
  - `evo.max_api_costs` only if `--shinka-max-api-costs` is given explicitly (Shinka's own semantics; documented).
- `shim.toml` (the policy) and `export.json`.
- `run.sh`: sets `SHINKA_HEADLESS_COMMAND="universal-evolve shim headless --policy <export>/shim.toml --"` and
`SHINKA_HEADLESS_TIMEOUT` = the proposer timeout + 365 s (Headless's 30 s kill margin, 300 s for the shim's
  preflight including the optional image probe, and 35 s for shutdown), recorded in `export.json`.

**Refusals at export:** a Headless proposer without `budget.cost_usd > 0` unless `--no-cost-limit` (exit 7, recorded
in `export.json` and the policy); `--mo-features`, Claude with `billing = "api"`, and the task kinds in §10.1 (exit 3).

**`universal-evolve shim headless`** receives Shinka's fixed argument shape (`<agent> --prompt-file P --work-dir W --allow
read-only --usage [--model M] [--reasoning-effort E]`), then:

1. Refuses any agent, model or effort other than the pinned route, including a call without `--model` (exit 7).
2. Rewrites `--allow` according to §7.3: `none` for Claude and Codex in the cooperative profile, **without**
   `--output-schema` (Shinka applies SEARCH/REPLACE blocks or fenced code, not the engine's JSON); read-only plus
   Docker for the contained profile, with a named container.
3. Replaces `--work-dir` with a fresh empty workspace outside the project tree.
4. Sets `HEADLESS_BILLING`.
5. Enforces `max_prompt_bytes` (exit 12) and the cost threshold, counting the evaluator usage journal (exit 4 for
   `cost_limit` or `unknown_cost`).
6. Runs the real `headless` in its own session. On its own deadline (timeout + 30 s, exit 124) or on SIGTERM, SIGINT or
   SIGHUP (exit 128 + signal), it sends SIGTERM to Headless's process group, waits 5 s, removes the named container,
   then sends SIGKILL. A call that cannot finish within Shinka's remaining timeout is refused before it starts
   (exit 75). Cancelled and timed-out calls have `missing` usage.
7. Passes stdout through unchanged (Shinka requires the last line to be JSON with a `usage` object), and copies the
   usage line to `usage-sidecar.jsonl`, keyed by the SHA-256 of the prompt (line endings normalized to `\n`). A
   `missing` row is written before dispatch, so a crash is never free; refusals also write rows. Corrupt sidecar or
   evaluator-usage lines count as `missing`.

The shim also answers `--check`, which Shinka uses to test availability. Shinka builds the argument list in
[`shinka/llm/providers/headless.py`](references/ShinkaEvolve/shinka/llm/providers/headless.py): it writes each prompt
to `<results_dir>/headless_prompts/prompt_<hex>.md`, and for the `claude` agent it removes `ANTHROPIC_API_KEY` and
`CLAUDE_CODE_OAUTH_TOKEN` from the environment. The shim's preflight therefore checks that subscription
authentication works without them. Shinka serializes Headless calls behind a process-wide lock, so Headless
proposals run one at a time even though API-model proposals run concurrently (`max_proposal_jobs`).

Shinka copies each prompt into its attempt folder as `headless_prompt.md`, so `import` can join the sidecar to
generations.

### 10.6 `import --from shinkaevolve`

- **Reads** ([`shinka/database/dbase.py`](references/ShinkaEvolve/shinka/database/dbase.py)):
  - `programs.sqlite`, table `programs`: `id`, `parent_id`, `generation`, `combined_score`, `public_metrics`,
    `private_metrics`, `correct`, `text_feedback`, `island_idx`, and `metadata` (a JSON object holding the patch
    type and the model name);
  - the `attempt_log` **table** in the same database, for proposal failures;
  - the `gen_<N>/attempts/novelty_<i>/resample_<j>/patch_<k>/` folders (`llm_response.txt`, `patch.txt`,
    `metadata.json`, `headless_prompt.md`), for physical attempts;
  - the shim sidecar, for usage provenance.
- **Reads safely:** every output file through descriptor-relative reads that refuse links, capped at 16 MiB (the
  sidecar at 256 MiB); the database must not be a link. Unsafe files are listed in `skipped_files`.
- **Island copies:** rows whose metadata marks an island copy or spawn are dropped, and parents are mapped back to the
  original program (`island_copies` in `import.json`). Candidates are imported parents first.
- **Outcomes:** for `correct = false`, the outcome and reason come from the stored evaluation
  (`evaluations/<identity>.json`; invalid, screened-out, error or timeout); without one, `error`. Failed proposals:
  `llm_output_invalid` and `patch_apply_failed` are `parse_failed`, everything else `error`.
- **Usage:** joined from the sidecar. A generation without a recorded call gets a `missing` usage record; without the
  sidecar, usage stays `null`/`missing` rather than Shinka's zeros.
- **Writes:** `history_complete = true` only when every generation 1..N has a program or a recorded failure, every
  call joined the sidecar, every generation used the pinned route, every file was read safely and the evaluator is
  unchanged; otherwise the reasons are listed. The run is built under a temporary name and renamed at the end, so a
  failed import leaves nothing. `--task` must name the exported task. Multi-objective objectives come back from the
  `public` metrics, and the front is recomputed.

### 10.7 Fidelity checks (release gates)

A required CI job, `compat`, runs on release tags and is optional on pull requests. It installs **pinned** OpenEvolve
(`e833158b…`) and Shinka (`9de6a246…`), the commits under `references/` (Appendix D), plus Headless main at D4's pin, and
checks:

1. **Configuration.** Generated configurations load in each engine's own loader. OpenEvolve's loader drops unknown
   keys silently, so the check also compares every generated key with the fields of the pinned dataclasses in
   `openevolve/config.py`; Shinka's loader rejects unknown keys itself, and its `--set` dry run (`shinka_run`'s own
   `main()` with the runner stubbed) passes.
2. **Eligibility and ranking.** On fixed candidate sets, including a **valid negative-score candidate**, invalid,
   screened-out, erroring and timed-out candidates, the engine's own ranking and best-program selection equal the
   native engine's.
3. **Evaluator parity.** The exported evaluators give the same outcome and fitness as `eval-once`.
4. **Round trip.** Import of an exported run reproduces the lineage, and the ID map resolves (Shinka with at least 2
   islands, so island copies are exercised).
5. **Bridge liveness.** An empty bridge answer is recorded by OpenEvolve as a failed iteration, not a hang (§10.3).
6. **Multi-objective export.** The exported `combined_score` equals the native combined score, and the front that
   `import` recomputes equals the native front on a fixed candidate set.

A release claims support only for the versions in this matrix.

Revision 8 adds the real pinned main CLI and SDK contract tests to this gate. Stub native agents exercise every
supported mode/profile combination, expanded efforts, provider identity, version-probe failure, wrapper replacement,
timeouts and usage without model spending. Real OpenCode v2 is checked against a local mock provider for no-tools
isolation and cleanup. Docker command-printing stubs are not containment evidence. The reusable
`.github/workflows/evolve.yml` installs the pinned dependencies, is required by `tests-ok`, and runs on release tags;
missing Headless/OpenCode/reference engines fail instead of silently skipping these required checks.

---

## 11. CLI surface

| Command | Purpose | Key flags |
|---|---|---|
| `--version` | Print the version (needed by the Asta passthrough) | |
| `init <dir>` | Scaffold a task | `--template python-function\|external\|prompt\|model-discovery`, `--language`, `--objectives N` (multi-objective scaffold) |
| `validate <task>` | §6.7 | `--negative <path>` (repeatable), `--trap <label>=<path>` (repeatable), `--repeats N`, `--adversarial`, `--profile`, `--max-launches`, `--json` |
| `start <task>` | Create a run and evaluate the seeds | `--run <dir>`, `--rng-seed N`, `--seed-candidate <dir>` (repeatable; appended to `candidate.seeds`), `--set <key>=<value>` (must-understand), `--evaluation-profile`, `--runtime bwrap\|podman\|docker`, `--work-root` |
| `ask <run>` | Issue packets | `--n K`, `--mode files\|message`, `--json` |
| `inject <run> <dir>` | Evaluate an externally produced candidate as a packet (§5.6) | `--island N`, `--note-file <md>`, `--no-wait`, `--json` |
| `note add <run> <file>` | Add a run note shown to later packets | `--author <text>`, `--usage <json>`, `--json` |
| `note list <run>` | List the run notes | `--json` |
| `renew <run> <p>` | Keep a lease until at least `--by` from now | `--by 30m` |
| `tell <run> <p>` | Submit, evaluate and commit | `--message-file`, `--usage <json>`, `--proposer '<json>'`, `--no-wait`, `--json` |
| `abandon <run> <p>` | Give up a packet | |
| `self-check <run> <p>` | Run the public self-check on a workspace (cooperative only) | `--json` |
| `work <run>` | Evaluation worker | `--follow`, `--workers N` |
| `run <run>` | Unattended loop | `--proposer headless\|command`, `--agent`, `--model`, `--effort`, `--mode`, `--profile`, `--billing`, `--concurrency`, `--trust-local`, `--no-cost-limit` |
| `stop <run>` | Stop gracefully | `--wait` |
| `extend <run>` | Raise limits | `--proposals +N`, `--evaluations +N`, `--wall +2h`, `--cost-usd X` |
| `status <run>` | Funnel, budgets, best, stagnation, recent outcomes | `--brief`, `--json` |
| `best <run>` | Top candidates | `--k`, `--front`, `--out <dir>`, `--json` |
| `lineage <run>` | Export lineage | `--format jsonl\|csv`, `--include-private`, `--spreadsheet-safe` |
| `products <run>` | The product catalogue (§4.6) | `--key <prefix>`, `--format jsonl\|csv`, `--json` |
| `finalize <run>` | Seal, then the final assessment (§9.1) | `--k`, `--front`, `--json` |
| `verify <run>` | Independent re-verification without sealing (§9.2) | `--k`, `--front`, `--candidate <id>` (repeatable), `--products`, `--json` |
| `fork <run>` | New run seeded from a run | `--k`, `--run <dir>` |
| `report <run>` | `report.md`, `index.md`, `manifest.json`: funnel, best-so-far curve, best and worst instances, functional duplicates, product catalogue, verification status | `--plot` |
| `record sync <run>` | Repair or rebuild projections | `--rebuild` |
| `export <task>` | Native engine task | `--to openevolve\|shinkaevolve`, `--out`, `--llm …`, `--agent`, `--model`, `--effort`, `--billing`, `--profile`, `--rng-seed`, `--set`, `--mo-features` (OpenEvolve), `--headless`, `--shinka-max-api-costs`, `--no-cost-limit` (Shinka) |
| `import --from <engine> <dir>` | Convert engine output | `--run <dir>`, `--task <task>` |
| `eval-once <task> <candidate-dir>` | Full §6 plan for one candidate (used by exports) | `--out <dir>`, `--set`, `--restore-protected`, `--expect-identity`, `--json` |
| `bridge openevolve <output-dir>` | §10.3 | `--export`, `--agent`, `--model`, `--effort`, `--profile`, `--billing`, `--timeout`, `--concurrency`, `--attempts`, `--max-prompt-bytes`, `--cost-usd`, `--cost-bases`, `--pid`, `--idle`, `--check` |
| `shim headless` | §10.5 (exit 4, 7, 12, 75, 124, 127, 128 + signal, or Headless's own) | `--policy <file> -- <headless argv…>` |
| `doctor` | Environment and capability report | `--json` |
| `schema <kind>` | Print a JSON Schema | |

**Exit codes**

| Code | Meaning |
|---|---|
| 0 | OK, including a replayed `tell` |
| 1 | Unexpected error |
| 2 | Usage error |
| 3 | Validation failed, or unsupported export or import |
| 4 | Budget or limit reached |
| 5 | Evaluator infrastructure error |
| 6 | Evaluation identity changed |
| 7 | Proposer or capability preflight failed |
| 8 | Run locked |
| 9 | Packet in progress |
| 10 | Invalid run state for the operation (stopping, stopped, sealed or failed) |
| 11 | Unknown packet or lease not held |
| 12 | Packet too large |

Every command supports `--json`, and errors carry a `{code, reason}` object.

---

## 12. Asta integration (asta-plugins fork)

### 12.1 `asta evolve` passthrough

- **`src/asta/utils/asta.conf`**, under `passthrough {}`:
  ```
  evolve {
    tool_name = "universal-evolve"
    install_type = "git"
    install_source = "git+https://github.com/<org>/universal-evolve"
    minimum_version = "0.1.0"
    command_name = "evolve"
    docstring = "Evolve programs, algorithms and prompts against an evaluator"
  }
  ```
- **New files:** `src/asta/evolve/__init__.py` and `src/asta/evolve/passthrough.py`, mirroring `src/asta/documents/`.
- **`src/asta/cli.py`:** `cli.add_command(evolve)`.
- **Tests:** `tests/test_cli.py` checks the passthrough wiring (mocked) **and** that minimum-version enforcement
  works with a stub that prints a lower version.
- **Permissions.** No hook approves `asta …` commands: `plugins/asta-tools/hooks/hooks.json` registers only
  `approve-asta-files.sh`. (The repository also holds `approve-asta-bash.sh`, but nothing registers it.) Skills
  therefore list `Bash(asta evolve *)` in `allowed-tools`, and `approve-asta-files.sh` covers anything that names a
  `.asta/` path.
- **Version bumps.** Because the git install pins `v<minimum_version>` exactly (D1), the release checklist for the
  engine includes a fork change to `asta.conf`.

### 12.2 Bundle registration

- **`.claude-plugin/marketplace.json`:** a new `asta-evolve` entry with the shared version, `dependencies:
  ["asta-tools", "asta-flows"]` and `strict: false`. `scripts/manage-version.py` already updates every plugin.
- **Fixed lists to update:**
  - `tests/test_skills.py` (`PLUGIN_NAMES`);
  - `tests/test_plugin_dependencies.py` (`test_layers_depend_on_asta_tools`);
  - `tests/test_integration.py`;
  - `scripts/verify-plugin-install.sh`;
  - optionally `scripts/docker-smoke-test.sh`.
- **OpenCode:** upstream installs every Asta skill into OpenCode 2.4.4+ with `npx skills add allenai/asta-plugins
  -g -a opencode`, and `scripts/verify-opencode-install.sh` checks that OpenCode loads each one. A new bundle needs no
  OpenCode-specific change. (The fork's native adapter in `integrations/opencode/`, which rewrote `bundle:skill`
  references and selected bundles, was removed when the fork synced with upstream `main`.)
- **Docs:** `README.md`, `plugins/README.md` and `CHANGELOG.md`.

### 12.3 Skills (`plugins/asta-evolve/skills/`)

All three follow Asta's conventions:

- kebab-case names;
- a description of at most 1,024 characters, with trigger phrases;
- `allowed-tools` as a space-separated string;
- supporting files in `workflows/`, `assets/` and `scripts/`;
- references in `bundle:name` form.

Every skill states the trust profile in use and **never claims confidentiality in the cooperative profile**.

**`evolve-setup`: from a goal to a validated task.**

1. Settle the objective, direction, candidate files and regions, development inputs, and held-out inputs. Decide
   whether the final check is `heldout` (hidden data) or `verify` (independent re-verification) (§9).
2. Look up the best-known result and the published methods with `asta-tools:find-literature`, so the task records a
   reference value with its citation, and published code can become extra seeds (`candidate.seeds`).
3. `asta evolve init`.
4. Write the evaluator, using a split template where candidate code runs, and following the design guidance in §6.6
   (programs rather than artifacts, gate then optimize, exact certification last).
5. Write a negative control.
6. **Red-team the evaluator.** A subagent is asked to score well *without* solving the problem: enumerate every
   object, return a degenerate structure, exploit tolerances, hard-code the test inputs. Every attempt that scores
   at least as well as the seed is a flaw: fix the evaluator, then keep the attempt as a trap (§6.7). The bijection
   study and the QEC study both found such loopholes only after searching.
7. Place `final.dir` outside the task directory.
8. Run `asta evolve validate --negative … --trap <label>=… [--adversarial] --json`.
9. Record the choices, the reference value and the red-team results in `task.md`.

Workflows: `python-function.md`, `external-language.md` (Java, Rust, and Go through a build step), `prompt.md`,
`model-discovery.md` (the §6.6 template), `convert-existing-code.md`, `evaluator-red-team.md`.

`allowed-tools`: `Bash(asta evolve *) Read Write Edit Bash(python3 *) Bash(uv *) Skill(asta-tools:find-literature)`.

**`evolve`: running a search.**

- **Routing:**
  - in-session (`workflows/in-session.md`, the default when interactive, for at most 100 proposals; it passes
    `--work-root ~/.asta/evolve/work`, §7.1);
  - Headless (`workflows/headless.md`: `run` in the background, then `status`, `stop` and `extend`);
  - export (`workflows/export-openevolve.md`; Phase 3: `export-shinkaevolve.md`).
- **Autonomy:** with fixed parameters, run without asking. Otherwise show one plan table (task, proposer,
  agent/model, mode, profiles, billing, budgets, research trigger) and ask once.
- **Audit the top of the archive.** Every 25 tells, or when the best changes by a large step, read the top three
  candidates and their summaries, and look for pathological behaviour: a trap, a loophole, an answer that is right
  for the wrong reason. Report it and stop rather than continue the search. The bijection authors concluded that
  an expert in the loop is essential for this.
- **Research trigger:** when the stagnation counter reaches the trigger, run `literature-in-the-loop.md` (§12.4).
- **Rules:**
  - never run a `heldout` final during a search;
  - never report a score the engine did not compute;
  - never put held-out material, or anything derived from it, into a note or an injected candidate;
  - stop and report when the funnel is mostly `error`/`timeout`/`parse_failed`;
  - never authorize paid billing without the operator's consent.

`allowed-tools`: `Bash(asta evolve *) Bash(headless *) Read Write(.asta/evolve/**) Write(~/.asta/evolve/**)
Skill(asta-tools:find-literature)`.

**`evolve-inspect`: results, verification, sealing, reports and next steps.**

- `status`, `best`, `lineage`, `products`, `verify` (for `verify` finals), `finalize` (warning that it seals the
  run), `report`, then register the artifacts with `asta documents --root .asta/evolve add file://…` (`--root` is a
  global option and must come **before** the subcommand) and update the aggregate `.asta/evolve/index.yaml`,
  following `asta-tools:artifacts`' layout convention.
- **The reply** gives:
  - the development and final scores side by side, with the final kind, the integrity mode and the profiles;
  - the reference value from the literature, with its citation;
  - the funnel, including functional duplicates;
  - what changed against the seed;
  - best and worst instances, and the product catalogue when there is one;
  - cost bases;
  - limits.
- **Claims.** Any "new", "first", "record" or "better than published" wording goes through `certify-claim.md`
  (§12.4) and then `asta-tools:check-claims`.
- **Workflows** (Phase 4): the §12.4 table.
- **Handoffs:** `asta-tools:asta-documents`, `asta-tools:find-literature`, `asta-tools:analyze-data`,
  `asta-tools:check-claims`, `asta-flows:run-workflow`.

### 12.4 Research workflows (Phase 4, inside `asta-evolve`)

They live in `asta-evolve`, not in `asta-flows:run-workflow`, because `asta-evolve` depends on `asta-flows` (D2).
Appendix B lists the applications they serve.

| Workflow | Chain |
|---|---|
| `literature-in-the-loop.md` | **At the start:** `asta-tools:find-literature` (`asta literature find`, the single-shot form intended for steps inside a longer flow) → known methods, best-known values, published code → `candidate.seeds` and `context.files`. **When progress stalls:** a targeted question about the current best and its failures → `find-literature` → a short note of findings with citations → `note add`, and `inject` for any concrete method → continue. This is the outer loop of DeepEvolve and GeoEvolve; in GeoEvolve's ablation each added layer of domain knowledge improved the result |
| `model-discovery.md` | The human baseline law or model from `find-literature` → `asta-tools:analyze-data` (a targeted question) or `asta-tools:autodiscovery` (open exploration of a dataset with an intent) to choose the relationship and the data → the `model-discovery` template with a split that tests extrapolation, and the published law as a seed → search → `finalize` on the disjoint regime → `explain-with-theorizer.md` |
| `certify-claim.md` | The best-known value, with its citation → `verify` (independent certification) → checks for equivalence with known objects and for combinations of known results → the claim, worded to match the evidence → `asta-tools:check-claims`. The QEC study shows why: an apparent record was two known codes combined, and a distance estimate was 12 times too high |
| `falsify.md` | A conjecture, an inequality or a theory's quantitative prediction (for example, from `asta-tools:generate-theories`) → a task whose score is the size of the violation, with `task.target` set to stop on the first counterexample → search → `verify` → report the counterexample, or the bound the search reached. This is the use Terence Tao describes for AlphaEvolve |
| `evaluator-red-team.md` | Step 6 of `evolve-setup`, as a standalone workflow for existing tasks |
| `explain-with-theorizer.md` | The `lineage` steps where the best score rose, with diffs and summaries → a mission statement for the **local** `theorize --mission-statement` (set up by `asta-flows:run-workflow`), in the shape of `run-workflow/workflows/data-driven-theory-generation.md` ("EMPIRICAL FINDINGS FROM THIS RUN'S OWN EXPERIMENTS …"), with the improvements in place of AutoDS findings, and a "WHAT THE SEARCH COULD NOT SETTLE" section that states the integrity mode, development against final scores, and functional duplicates → theories linked to candidate IDs. Predictions that become new **development** cases change `evaluate.inputs`, and so the evaluation identity: they need `fork` or a new run, never a final dataset. *(Future work: also support hosted `asta generate-theories literature-theory-generation --input ...` with `mission_statement` alongside local `theorize` when Asta auth is active and no local `theorize` CLI/provider key is available — PyPI `asta-theorizer==0.2.0` ships no local `theorize` CLI entrypoint, and hosted `asta generate-theories` already accepts `mission_statement` natively.)* |
| `lineage-analysis.md` | `packets --format csv --spreadsheet-safe` (proposal-level table including pre-candidate failures such as `parse_failed`, avoiding survivorship bias) and `lineage --format csv` (candidate-conditional) → `asta-tools:analyze-data` with a targeted question (which operators, models or kinds of edit produced the improvements?). `asta-tools:autodiscovery` only for open exploration across many runs, such as the §17 benchmark matrix; it uploads the data and uses credits when run remotely, which the workflow states |
| `replicate.md` | Independent replication from the original `TASK` seeds (`start` with 5 new RNG seeds, not `fork` of a warm incumbent) → finalize each against a **new** `dataset_version` → an equal-budget single-incumbent rewrite-only `(1+1)` baseline from the same `TASK` seeds (`--set 'search.operators={rewrite = 1}'`, `--set search.islands=1`, `--set search.island_capacity=1`, with matching `task.target` policy) → label: *replicated* when at least 4 of 5 independent replicates beat the baseline on the new dataset, *not replicated* otherwise |
| `reproduce-published.md` | A published algorithm and its reported result (`find-literature`) → its code as the seed, or a reimplementation checked against the reported numbers → the same evaluator and data where possible → search → a comparison with the published result on held-out data (the ADRS pattern) |

### 12.5 Assistant routing (Phase 4)

`plan-work` has no routing table: it leaves the choice of tool to the planner, and the only table in
`asta-assistant` (in `run`) routes by work status, not by kind of task. Routing therefore goes through the review.

- **`review-plan`, check 2 (Tool fit):** add `asta-evolve:evolve` to the examples, next to
  `asta-tools:find-literature` and `asta-tools:experiment`, for *"improve or discover a program, algorithm, model or
  prompt, when a script can score it automatically"*. When no automatic scorer exists, the right tools stay
  `asta-tools:experiment` or `asta-tools:autodiscovery`.
- **`review-plan`, new check 7**, applied only to plans that use `asta-evolve`: a validated negative control and
  traps; `final.dir` separate; the final kind chosen; budgets, billing and profiles fixed; a success criterion stated
  against the best-known value from the literature. The verdict rule "Approve only if all six checks pass" changes
  to cover check 7 when it applies.
- **`plan-work`, step 2:** one hint that names `asta-evolve` for the same kind of task, with the same precondition.
- **`do-work`** gets `Skill(asta-evolve:*)` in `allowed-tools`. A long Headless search starts `run` in the
  background, and the plan adds a separate work item to inspect, verify or finalize it.
- **`review-work`** requires development and final scores side by side, with the final kind and profiles, and sends
  any "new record" claim through `asta-tools:check-claims`.
- `asta-evolve` is added to `asta-assistant`'s marketplace dependencies (`tests/test_plugin_dependencies.py` fails
  any undeclared cross-bundle reference).

---

## 13. Engine repository layout

```
universal-evolve/
  pyproject.toml            # python >= 3.11; deps: click, jsonschema; extras: headless = ["headless-cli"], plot = ["matplotlib"], dev
  src/universal_evolve/
    cli.py                  # click; --version; --json everywhere; exit codes from §11
    config.py               # must-understand TOML loading against JSON Schemas; field inventory from §4.2
    formats/                # canonical encodings, IDs, paths, identity hashing, JSON number rules
    schemas/                # every kind in §4.7
    store/                  # sqlite schema, transactions, state machines (§5.2), budgets (§5.3), leases, claims, fencing
    recovery.py             # startup recovery, orphans, reclaim (§5.5)
    projector.py            # projections, projection_seq, rebuild
    selection.py            # islands, repair pool, operators, RNG streams, decision log (§8)
    objectives.py           # normalization, combination, Pareto front, crowding, hypervolume (§6.2, §8.6)
    research.py             # seeds, injections and notes (§4.2, §5.6)
    products.py             # product catalogue and functional duplicates (§4.6, §8.4)
    packets.py              # workspace build, rendering (workspace and inline), size budgeting
    responses.py            # §4.5 grammar, safe reading, edit application, region enforcement
    evaluation/             # plan, launches, identity, snapshots, sandboxes (cooperative, bwrap, podman, docker), limits
    templates/              # task scaffolds; hardened evaluators (§6.6); operator prompt templates
    proposers/              # headless (SDK and CLI, capability matrix, preflight), command, in-session helpers
    runner.py               # `run` and `work` loops, heartbeats, signals
    finalize.py             # sealing, final and verify attempts (§9)
    exporters/              # openevolve, shinkaevolve
    importers/              # openevolve, shinkaevolve
    bridge.py, shim.py
    report.py               # report.md, manifest.json, lineage CSV
  model/                    # independent executable reference model of §5 (single-threaded, pure)
  tla/                      # Protocol.tla + TLC configurations (§15.3)
  tests/
    unit/ property/ differential/   # model vs implementation
    faults/                 # crash injection at publication boundaries
    concurrency/            # multi-process histories, reclaim, stop
    security/               # canaries, adversarial candidates, unsafe responses
    proposers/              # fake headless binary (SDK protocol), real SDK, --print-command checks
    compat/                 # pinned OpenEvolve/Shinka/Headless (release gate)
  benchmarks/               # task contracts and manifests (§17)
  docs/spec.md, docs/integration.md, docs/cli.md, docs/evidence.md, NOTICE
```

The engine repository does not vendor the reference engines. `compat` installs them at the Appendix D commits, and
`NOTICE` cites them.

---

## 14. Techniques: sources, phases and adoption

- After v0, each technique has a configuration switch and ships **off** until it passes the §17 adoption rule.
  Multi-objective techniques use the multi-objective rule (§17.4). Templates and capabilities that do not change
  selection on existing tasks (the judge template, multi-objective tasks themselves) need acceptance tests, not an
  adoption decision.
- Ideas are reimplemented, not copied. `NOTICE` cites the sources: OpenEvolve, ShinkaEvolve and LoongFlow are
  Apache-2.0; LEVI is MIT. The links below point into the Appendix D checkouts. OE = OpenEvolve
  (`references/openevolve/`), SE = ShinkaEvolve (`references/ShinkaEvolve/`).

| Phase | Technique | Source (reference code) | Config |
|---|---|---|---|
| v0 | Islands, ring migration, best-ever | OE [`database.py`](references/openevolve/openevolve/database.py); SE [`database/islands.py`](references/ShinkaEvolve/shinka/database/islands.py) | `search.islands`, `search.island_capacity`, `search.migration_interval` |
| v0 | Rank power-law parent with ε-uniform; separate distinct inspirations; repair pool used by `fix` | SE [`database/parents.py`](references/ShinkaEvolve/shinka/database/parents.py) (`power_law`), [`database/inspirations.py`](references/ShinkaEvolve/shinka/database/inspirations.py); OE `_sample_inspirations` in [`database.py`](references/openevolve/openevolve/database.py) | `search.alpha`, `search.epsilon`, `search.inspirations`, `search.repair_pool_size`, `search.repair_attempts` |
| v0 | `diff`, `rewrite`, `crossover` and `fix`; protected regions | OE [`prompt/templates.py`](references/openevolve/openevolve/prompt/templates.py); SE [`edit/apply_diff.py`](references/ShinkaEvolve/shinka/edit/apply_diff.py), [`edit/marker_validation.py`](references/ShinkaEvolve/shinka/edit/marker_validation.py) | `search.operators`, `search.outside_edits` |
| v0 | Screening stages; feedback and artifacts passed to children | OE cascade in [`evaluator.py`](references/openevolve/openevolve/evaluator.py); SE `text_feedback` ([`core/wrap_eval.py`](references/ShinkaEvolve/shinka/core/wrap_eval.py)) | `[evaluate]`, `search.feedback_max_chars` |
| v0 | Seeds, injections, notes; functional duplicates recorded; product catalogue; `verify` finals | DeepEvolve, GeoEvolve, QEC, bijections (Appendix C) | `candidate.seeds`, `final.kind` |
| v1 | Diverse initial seeds: auxiliary calls at `start` (Headless with `cost_usd > 0`; announced on stderr). They use no proposal budget but count as attempts and cost; a failed or malformed call is recorded (`auxiliary_failed`) and skipped; each seed records its provenance (attempt, usage, route, summary) | LEVI [`init/diversifier.py`](references/levi/levi/init/diversifier.py) | `search.init.diverse_seeds`, `search.init.count` |
| v1 | Immediate repair: a fresh `error`/`invalid` child (committed after the latest issuance; not seeds, injections or timeouts) is sent back as a `fix` packet, at most N times per root failure (lineage, `repair_root`), optionally on a cheaper tier | PIKE's error-fixing agent ([paper](https://arxiv.org/abs/2511.16964)) | `search.repair.immediate`, `search.repair.tier` |
| v1 | Research injection when progress stalls: when `stagnation` reaches `after` (once per stagnation episode, which an improvement of the best resets; at most `max_steps`), a Headless runner pauses issuance, then (a) an auxiliary call writes a literature query from the task, the best candidate's score, feedback and a code excerpt; (b) the literature command (default `asta literature find … --mode fast`) runs as an attempt of kind `literature` with a `not_applicable` usage record; (c) an auxiliary call writes a short note with citations, added with author `research` and linked to the step's attempts. A failed stage is recorded (`research_failed`) and the run continues; an interrupt is an operator stop. `status` reports `research_due`; in-session orchestrators run the step themselves (§12.4). `run` checks the command and Asta's login without searching (exit 7). Exports do not run it | DeepEvolve, GeoEvolve; LoongFlow plan → execute → summarize ([`framework/pes/pes_agent.py`](references/LoongFlow/src/loongflow/framework/pes/pes_agent.py)) | `search.research.after` (required), `.max_steps` (2), `.command`, `.mode` (`fast`), `.timeout` (`300s`) |
| v1 | `explore` when progress stalls, with the latest archive summary (the periodic auxiliary note; requires `search.notes.interval`) | LEVI, LoongFlow ([`agents/general_agent/planner.py`](references/LoongFlow/agents/general_agent/planner.py)) | `search.explore.after` (required), `search.explore.rate` |
| v1 | Proposer tiers by operator (cheap message mode for `diff` and `fix`; files mode or a strong model for `rewrite`/`explore`). Headless only; a tier may not weaken the base profile | LEVI `paradigm_models`/`mutation_models` ([`config/models.py`](references/levi/levi/config/models.py)) | `[[proposer.tiers]]` |
| v1 | Proposer ensembles: a weighted list of `{agent, model}` (the agent defaults to the base proposer's), optionally one model per island (needs ≥ 2 islands; excludes the bandit). Headless only | OE [`llm/ensemble.py`](references/openevolve/openevolve/llm/ensemble.py); AlphaEvolve's Flash/Pro split; QEC's three-model ensemble | `[[proposer.models]]`, `search.island_models` |
| v1 | Cost-aware UCB bandit over tiers or models. Reward 1 when a ranked child beats its parent (or the parent is unranked), else 0. Effort uses one unit per decision, recorded as `effort_basis`: USD when every pulled arm has a priced pull, else tokens, else attempts; a pull of unknown effort takes the largest observed value, never zero. In-flight packets count as pulls | SE `AsymmetricUCB` ([`llm/prioritization.py`](references/ShinkaEvolve/shinka/llm/prioritization.py); cost-aware by default) | `search.bandit` |
| v1 | Exploit preset: 1 island, a small archive, ε = 0 | PIKE: one island beat three at 300 queries per task | `search.preset = "exploit"` |
| v1 | Plan and summary per candidate; periodic run notes (auxiliary). A Headless runner pauses issuance while a summary is due, then makes the call; a failed or malformed summary is recorded (`auxiliary_failed`) and the run continues. The note records its attempt | LoongFlow ([`agents/general_agent/summary.py`](references/LoongFlow/agents/general_agent/summary.py)); SE `MetaSummarizer` ([`core/summarizer.py`](references/ShinkaEvolve/shinka/core/summarizer.py)) | `search.notes.interval` |
| v1 | MAP-Elites cells over metrics the evaluator declares. A ranked candidate without finite descriptor values keeps v0 placement (`archive_unplaced`, with a `status` warning) | OE `_calculate_feature_coords` ([`database.py`](references/openevolve/openevolve/database.py)); LEVI CVT MAP-Elites ([`pool/cvt_map_elites.py`](references/levi/levi/pool/cvt_map_elites.py)) | `search.archive.descriptors`, `search.archive.bins` |
| v1 | Admission refuses functional duplicates that are not strictly better than the best ranked functional twin | Bijections; QEC; LEVI behaviour descriptors ([`behavior/extractor.py`](references/levi/levi/behavior/extractor.py)) | `search.dedup = "behavior"` |
| v1 | Promotion: an expensive last stage runs only for candidates whose previous stage would place them in the island's top k. Each decision is an event (`promotion_decided`: score, k, threshold, state seq); a candidate not promoted is `screened_out` with reason `not_promoted` and is not sent to repair | QEC's exact MILP for top candidates | `evaluate.promote = {stage, top_k}` |
| v1 | **Multi-objective tasks**: objectives, combination, front, front inspirations (§6.2, §8.6) | AlphaEvolve white paper §2.4; QEC's Pareto archive (after the search); SE [`plots/plot_pareto.py`](references/ShinkaEvolve/shinka/plots/plot_pareto.py) | `[[objectives]]`, `task.combine`, `search.front_capacity`, `search.front_inspirations` |
| v1 | Pareto selection (non-dominated rank, then crowding) | OpenEvolve PR #488 (unmerged); no reference engine | `search.selection = "pareto"` |
| v1 | LLM-judge evaluator component (§6.6) | Bijections; GEAK; OE LLM feedback in [`evaluator.py`](references/openevolve/openevolve/evaluator.py) | template |
| later | Novelty filter (embeddings and a judge) | SE [`core/novelty_judge.py`](references/ShinkaEvolve/shinka/core/novelty_judge.py); OE novelty in [`database.py`](references/openevolve/openevolve/database.py), [`embedding.py`](references/openevolve/openevolve/embedding.py) | `search.novelty.*` |
| later | Proxy evaluation subsets, rechecked periodically | LEVI [`init/proxy_benchmark.py`](references/levi/levi/init/proxy_benchmark.py) | `[evaluate] proxy` |
| later | Pareto over instances (uses `instances`); prompt bundles with per-example feedback | GEPA; LEVI `SubscoreSampler` ([`pool/cvt_map_elites.py`](references/levi/levi/pool/cvt_map_elites.py)) | — |
| later | Meta-prompt evolution: evolve the operator instructions themselves | SE [`core/prompt_evolver.py`](references/ShinkaEvolve/shinka/core/prompt_evolver.py); AlphaEvolve | — |
| later | Device slots (GPUs) for evaluators | GEAK (offspring on separate GPUs); SE `LogicalSlotPool` ([`core/runtime_slots.py`](references/ShinkaEvolve/shinka/core/runtime_slots.py)) | `evaluate.resources.*` |
| later | Campaigns: catalogues and reports across forks; an incumbent product as a frozen input of the next run | QEC's five campaigns; QMC's two phases | — |
| later | Handing correctness arguments in `summary.md` to proof tools | Georgiev et al. (AlphaProof, Deep Think); the bijection study's proof sketch | — |
| later | `directory` candidates; coevolution; reusing Headless sessions | OE [`coevolution.py`](references/openevolve/openevolve/coevolution.py); Headless | — |

---

## 15. Critical properties, assumptions and evidence

This section is the dependability case. It follows the project's lightweight-formal-methods guidance: invariants
first, a small executable model, model checking of the protocol core, property tests over histories, fault
injection, and a permanent regression test for every counterexample.

### 15.1 Assumptions

| # | Assumption |
|---|---|
| A1 | Task authors and their evaluators are trusted (§2.1) |
| A2 | A local POSIX filesystem with atomic rename, fsync and `flock`; one host per run (§5.5) |
| A3 | SQLite's transactional guarantees under WAL with `synchronous=FULL` |
| A4 | Wall clocks are roughly synchronized; leases and claim TTLs are far larger than the skew |
| A5 | The contained runtime (bubblewrap, Podman, Docker) enforces the mounts and namespaces it is given |
| A6 | Headless main at the D4 commit behaves as documented in §7.3; checked by real CLI/SDK and compat tests, not just its unchanged 0.8.0 version |
| A7 | Fairness: workers keep running unless killed, and a crashed worker's claim becomes stale after `claim_ttl` |

### 15.2 Properties

**Safety**

| # | Property |
|---|---|
| S1 | **Budgets:** B1–B6 hold in every reachable state, including across expiry, retries, reclaims and crashes |
| S2 | **One outcome:** each packet and each candidate has at most one committed terminal outcome; stale fences never commit |
| S3 | **Scoring:** every ranked fitness comes from engine launches of the ranking stage, all valid, on a snapshot whose identity matches the candidate, under the run's single evaluation identity. For multi-objective tasks, the score is the engine's combination (§6.2) of evaluator-reported objectives, never an evaluator-reported score |
| S4 | **Protected bytes and paths:** protected segments equal the primary parent's; only permitted regular files are read; no traversal, symlink or special-file escape |
| S5 | **Disclosure (contained profile):** private metrics, `final.dir`, other packets, other runs and host canaries never appear in proposer workspaces, prompts, responses, logs or exports |
| S6 | **Sealing:** no `heldout` final result is computed while the run can still issue or accept packets. `verify` results never reach proposers and never change the development ranking |
| S7 | **Records:** after any crash, the projections can be rebuilt to match the committed store, and committed rows never reference missing content |
| S8 | **Adapter eligibility:** in exported engines, non-ranked candidates never outrank or replace valid ones; best selection matches §8.3 for the tested sets |
| S9 | **Research inputs:** seeds, injected candidates and notes are recorded with their hashes before they can influence anything; injected candidates are scored only by engine launches, and consume proposal budget; notes never reach an evaluator. Replaying the event log, including the notes, reproduces every decision |
| S10 | **Front:** the Pareto front is exactly the non-dominated set of ranked candidates (up to the capacity rule), and the same after replay |

**Liveness** (under A7; there is **no** promise that scores improve)

| # | Property |
|---|---|
| L1 | Every leased packet reaches a terminal outcome by its lease expiry (plus `stop_grace` during a stop) |
| L2 | Every launch finishes within its timeout plus the kill timeout |
| L3 | `stop` reaches `stopped` within `stop_grace` plus the kill timeout |
| L4 | A stale claim is reclaimed within `claim_ttl` plus one heartbeat |
| L5 | A draining run reaches `stopped` once its leases have resolved and its claimed evaluations have committed, given a process that evaluates unowned claims (`tell`, `work` or `run`) |

**Performance** (D24): the cost of a transaction does not grow with the length of the run. Events carry patches,
transactions bring a cached state up to date from the events since it last looked and copy only the documents they
touch, launches poll one claim row, unchanged inputs are not re-hashed, and projections are appended. Each new
process still loads the run once, and recovery scans the run directory, both in time linear in the run's size.

### 15.3 Evidence

| Property | Evidence |
|---|---|
| S1, S2, L1, L4, L5 | **TLA+ model** (`tla/Protocol.tla`) of ask, inject, renew, expiry, tell, claim, an unaffordable submission, fencing, crash, stall, reclaim, launch, drain, stop, extend and sealing. TLC bounds: 2 workers sharing 1 launch slot, 3 packets, proposals ≤ 2, evaluations ≤ 3, 1 retry, 1 crash or stall. Its stale-commit invariant lets a stalled worker *attempt* a commit after a reclaim, and holds only because reclaiming moves the fence; its worker limit is a separate `Slots` constant. Both were shown to fail when the guard is removed. **Executable reference model** (`model/`) plus Hypothesis **stateful differential tests**: generated histories run against the model and the real store (never reset between steps), with small random budgets, drawing targets from the packets, claims and launches that exist, and comparing budgets, run status, packet outcomes and claim fences. Mutating the store's fence, drain, reservation, grace or expiry checks makes them fail |
| Performance | A 1,000-proposal run, each ask and tell a separate process, with an evaluator that takes about 0.15 s, takes 6.4 minutes in total (about 10 hours before revision 4). Tests check that event size does not grow with the run, that a transaction copies only the documents it touches, that launches never read the whole store, and that unchanged inputs are not re-hashed |
| S1 | Regression test for the review's expiry counterexample (§5.3); concurrent `ask` storms across processes |
| S2 | Duplicate `tell` during evaluation; stale-worker commit after reclaim (killed with SIGSTOP and then resumed); crash between launch finish and commit |
| S3 | A mixed-stage regression (A screened out at a quick score of 0.9 never outranks B, which has a full score of 0.8); minimize-direction thresholds; mixed repeat outcomes; identity change mid-run; a candidate that rewrites itself during a launch |
| S4 | Byte-level property tests over random marker structures and edits; fixtures for traversal, symlinks, FIFOs, hard links, case-colliding paths, ambiguous or missing SEARCH matches, both `files` and `edits`, duplicate paths, nested fences; the triple-quoted-string hashing regression from the review |
| S5 | **Canary tests:** canary files in `final.dir`, development data, a sibling packet, another run and a fake `$HOME` secret. Hostile stub proposers and candidates try to read and exfiltrate them under the contained profile, and the canaries must not appear in any output. The same tests under the cooperative profile **document** that reads succeed (honest limits) |
| S6 | Interleaving tests: `finalize` while packets are leased (refused); `ask` or `tell` after sealing (exit 10); `verify` on a `heldout` task (refused, exit 3); `verify` during an active run leaves packets, ranking and proposer-visible material unchanged |
| S7 | **Fault injection:** `ASTA_EVOLVE_FAULT=<point>` crashes at `after_content_write`, `before_commit`, `after_commit_before_projection`, `mid_projection`, `during_launch`, `after_launch_before_finish_tx` and `during_reclaim`. After each crash, recovery and `record sync --rebuild` must match the store |
| S8 | `compat` release gate (§10.7) with pinned engines, including valid negative scores and every non-ranked outcome |
| S9 | `inject` refused when B1 is exhausted, and its budget never refunded; injected content passes the same unsafe-response fixtures as files mode; a hostile note that claims a score changes nothing; replay with notes reproduces decisions; the reference model (§15.3, first row) includes `inject` and `note add` |
| S10 | Property tests: the front equals a brute-force non-dominated filter on random objective sets (2–4 objectives, ties, clipping); the lexicographic encoding orders exactly like tuple comparison, exhaustively at `R = 10` and on random and boundary level combinations at `R = 1,000`, `m = 4`; hypervolume matches a reference implementation |
| L2, L3 | Hung evaluators, detached descendants (cooperative: documented escape; systemd scope and containers: killed), container cleanup by name, stop during a hung launch with deadline assertions |
| Proposers | The **real pinned SDK** driven against a fake Headless binary that speaks the SDK protocol (an invalid keyword fails with `TypeError`). Real `headless --print-command --json` for every allowed combination checks the native flags without running agents. Preflight rejection tests for every disallowed combination. The OpenCode argv size cap. A soak test at concurrency 1–4 with injected hangs |

**Evidence debt:** any unmet obligation is listed in `docs/evidence.md`, with the release it blocks. Properties are
never weakened to make a check pass.

---

## 16. Phases, tasks and acceptance

Spend is listed as **caps the operator sets before each live step**, and is reported by cost basis. Subscription
usage is recorded as an estimate, not a charge.

### Phase 0: Semantic core, evaluation and records (zero spend)

| # | Task | Done when |
|---|---|---|
| 0.1 | `docs/spec.md` from §§4–10; JSON Schemas, including seeds, notes, `final.kind`, the optional `result.json` fields and the multi-objective configuration (implemented in Phase 3, but fixed in the schema now); must-understand configuration loading | Every schema validates its examples; misspelled or unknown configuration keys are rejected; `schema` prints every kind |
| 0.2 | Reference model (`model/`) and TLA+ model with TLC configurations, including `inject` | TLC finds no violation of S1, S2, L1 or L4 within the bounds; the model is reviewed independently of the store implementation |
| 0.3 | Store: state machines, budgets, leases, claims, fencing, stop, extend | The stateful differential tests (≥ 10,000 generated histories per CI run) agree with the model; the S1 and S2 regressions pass |
| 0.4 | Publication ordering, recovery, projector (including `products.jsonl`), `record sync` | Every fault-injection point recovers to a consistent record (S7) |
| 0.5 | Evaluation: identity, plan, snapshots, single and split modes, cooperative and contained runtimes, limits, cleanup; `instances`, `fingerprint` and `products` parsing | The S3 tests pass; adversarial candidates are blocked under split/contained; L2 and L3 deadlines hold |
| 0.6 | `init`, `validate` (including `--adversarial`, repeated `--negative` and `--trap`), the `python-function`, `external`, `prompt` and `model-discovery` templates, example tasks (§17.1) | `validate` passes every example task and rejects its negative controls and traps |
| 0.7 | Read-only commands: `status`, `best`, `lineage`, `products`, `report`; `finalize`, `verify` and sealing; `fork`; `--version`; `doctor` | The S6 tests pass; reports state profiles, integrity mode and final kind; `--version` works through the passthrough stub test |
| 0.8 | A mock proposer (deterministic edits) driving ask, tell, inject, note add and work end to end, with several seeds | Full runs on every example task; replaying the event log reproduces decisions and archive (S9) |

### Phase 1: Baseline path, OpenEvolve

| # | Task | Done when |
|---|---|---|
| 1.1 | `export --to openevolve` (§10.2), `eval-once` | Every generated key matches a field of the pinned OpenEvolve dataclasses, and the configuration loads; evaluator parity; seeds land in `island_initial_programs` |
| 1.2 | `bridge openevolve` with Headless message mode and capability preflight | An OpenEvolve run of 10 iterations completes against the fake Headless binary at zero spend; the oversize-prompt and empty-answer paths are tested (no hang) |
| 1.3 | `import --from openevolve` with the evolution trace and its failures file | Round trip and ID map; `history_complete` set correctly with and without the trace |
| 1.4 | `compat` job (release gate) for OpenEvolve | S8 tests pass, including valid negative scores |
| 1.5 | Live smoke: an OpenEvolve export of ≤ 20 iterations through the bridge with `headless claude` (subscription) and `headless opencode` | Runs complete; usage is recorded with its basis; the final evaluator ran only after sealing. **Cap set before running** |

### Phase 2: Native loop, proposers, skills and passthrough

| # | Task | Done when |
|---|---|---|
| 2.1 | Selection and archive (§8), including `fix` by weight and the repair-pool exit rule; packets, rendering (with notes), size budgeting; response grammar and application (§4.5) | The S4 suite passes; selection replay is deterministic |
| 2.2 | `ask`, `renew`, `tell`, `abandon`, `inject`, `note add`, `work`, `run`, `stop`, `extend`, `self-check` | Multi-process concurrency tests, the S9 tests, and the stop and reclaim deadline tests pass |
| 2.3 | Headless proposer: capability matrix, preflight, exact mapping, billing, usage, retries; command proposer | The proposer tests from §15.3 pass, including the real SDK against the fake binary and `--print-command` checks for every allowed combination |
| 2.4 | Contained proposers (Headless `--docker`) and the canary suite | S5 passes under contained; the cooperative limits are documented by tests |
| 2.5 | Fork: `asta evolve` passthrough (§12.1) | `make ci` passes; minimum-version enforcement is tested |
| 2.6 | Fork: bundle and skills (§12.2–12.3) | `make check-skills` and the dependency tests pass; `scripts/verify-opencode-install.sh` loads the three evolve skills in OpenCode |
| 2.7 | Live acceptance in **Claude Code and OpenCode**: an in-session run of ≥ 30 proposals on `circle-packing-26` with `--work-root ~/.asta/evolve/work`; Headless `run` of ≥ 50 proposals with `claude` (message × cooperative, `none`) and `opencode` (message × contained) | Records validate; funnel and reports are produced; no scores were self-reported; the in-session run needed no per-file permission prompts. **Cap set before running** |

### Phase 3: Benchmarks, ShinkaEvolve, v1 techniques

| # | Task | Done when |
|---|---|---|
| 3.1 | `export`/`import` for Shinka, the shim, and the Shinka part of `compat` | §10.7 checks pass for Shinka; usage provenance survives through the sidecar |
| 3.2 | Benchmark runner and report generator (§17) | One manifest runs the arm × task × replicate matrix with spend caps and a full accounting of effort |
| 3.3 | Baseline development matrix, then the calibration pilot of the §17.1 tasks (§17.4) | `benchmarks/DEV_REPORT.md`, labelled exploratory; every single-objective development task's baseline in the calibration band, or re-tuned |
| 3.4 | v1 techniques, one at a time, behind switches | Each one is evaluated under the §17.4 adoption rule; the decisions are recorded |
| 3.5 | Multi-objective tasks (§6.2, §8.6): objectives, the three combinations, front, front inspirations, front operations, exports and imports; then Pareto selection behind its switch | The S10 tests and the §10.7 multi-objective checks pass; both multi-objective development tasks (§17.1) run end to end; Pareto selection is decided under the multi-objective rule (§17.4) |
| 3.6 | The judge template (§6.6) | A judge-scored example task validates, with the judge's usage counted and its rubric in the evaluation identity |
| 3.7 | Locked final matrix (§17.5) | `benchmarks/FINAL_REPORT.md`, produced once |

### Phase 4: Research workflows and assistant routing (§12.4–12.5)

Each workflow is run once end to end on an example task, with artifacts indexed:

- `literature-in-the-loop` on `circle-packing-26`;
- `model-discovery` and `explain-with-theorizer` on `symbolic-regression`;
- `certify-claim` and `falsify` on a constructive task with a `verify` final;
- `evaluator-red-team` on `function-minimization`, whose call counting is the loophole to probe;
- `lineage-analysis`, `replicate` and `reproduce-published` on any example task.

The routing changes pass the dependency tests, and `review-plan` approves a sample `asta-evolve` plan and rejects
one without a negative control.

### Phase 5: Later techniques (§14), each through the §17.4 rule

---

## 17. Benchmarks

### 17.1 Task contracts

Revision 7 replaced the development tasks before any technique data were collected (§17.4). The revision-6 tasks
saturated, were recalled or started at the reference; they remain as examples and are summarized at the end of
this section. Each new task's offline calibration (hand-written candidates, no models) is in
`examples/README.md`.

**`circle-packing-rect-32`** (smoke test and cross-engine comparison; not an adoption task)

- **Candidate:** `pack.py` (Python, evolve-block) defines `construct() -> list[tuple[float, float, float]]`, a list
  of `(x, y, r)`.
- **Evaluation:** split mode; `execute` runs the child `python -I` for at most 55 s.
- **Valid** iff:
  - there are exactly 32 finite triples with r > 0;
  - every circle lies inside the rectangle [0, 2] × [0, 1] within `1e-9`;
  - every pair is separated by at least `r_i + r_j − 1e-9`.
- **Score:** Σr, maximize, `repeats = 1`.
- **Final:** the independent verifier of `circle-packing-26`, generalized to the rectangle: coordinates on a `1e-12`
  grid, exact rational arithmetic, tolerance 0. *Held-out* means independent re-verification, not new data.
- **Reference:** best-known 4.147238687725, kind `best-known`, computed offline without models by
  `reference.py`:
  - 20,000 seeded multistarts, then 40 basin-hopping chains of 2,000 hops (29 min on 20 workers);
  - nine of the ten best chains reach the same structure; optimality is not proven;
  - the value is not published, so a proposer cannot recall it, unlike `circle-packing-26`'s.
- **Seed:** a 4 × 8 grid of equal circles (4.0); the best equal-radius hexagonal packing also scores 4.0.
- **Offline calibration:** one local optimization reaches π ≈ 0.52, the best of 50 starts π ≈ 0.87, and a 45 s
  multistart π ≈ 0.99.
- **Status: fails calibration, so it is a smoke and comparison task.** The pilot's native arm reached π 1.0000001
  by its fourth proposal, with an SLSQP multistart and basin hopping. An offline screen of n = 48–128 circles,
  running that program against quick references, found no n where it lands in the band from a fair seed: one local
  optimization from a grid already reaches π 0.87–0.93, and shorter time limits barely help. Recall is gone, but
  generic local optimization solves smooth sum-of-radii packing. The operator kept it, unchanged, as a smoke test
  and a comparison with OpenEvolve and Shinka; `strip-packing-75` took its adoption slot.

**`strip-packing-75`**

- **Candidate:** `pack.py` (evolve-block) defines `construct(radii) -> list[tuple[float, float]]`: the centres of 75
  circles with the given radii, the i-th centre for the i-th radius. The radii were drawn once
  (`random.Random("strip-packing/75")`, uniform in [0.05, 0.25], three decimals) and are listed in `task.md`.
- **Evaluation:** split mode; the child runs for at most 55 s; `repeats = 1`.
- **Valid** iff there are exactly 75 finite pairs, every circle lies in the strip (x ≥ r, r ≤ y ≤ 1 − r) and every
  pair is at least `r_i + r_j` apart, all within `1e-9`.
- **Score:** the length L = max(x + r), minimize.
- **Final:** `verify`: an independent judge with its own copy of the radii rounds the centres to a `1e-12` grid and
  checks everything exactly in rational arithmetic, tolerance 0; the score is the exact L.
- **Fingerprint:** the hash of the sorted (radius, rounded centre) pairs. **Product:** the rounded centres (about
  2.3 KB, within the 4 KiB limit).
- **Seed:** a bottom-left greedy, largest circle first: 7.769034.
- **Reference:** best-known 7.461531680688, computed offline without models by `reference.py` (annealing over
  bottom-left placement orders, then overlap-energy annealing at a fixed length with SLSQP compaction; 96 seeded
  starts and 16 chains of 50,000 steps; 70 min on 16 workers; optimality not proven).
- **Why this task:** the hard part is the arrangement, which local optimization does not find; one compaction of the
  seed reaches π 0.03. A Heilbronn-type problem (maximize the smallest triangle) failed the offline screen: one local
  optimization from a greedy seed reached π 0.72.
- **Calibration history.** `strip-packing-50` came first. Offline programs in the style of the circle-packing
  pilot predicted π 0.36–0.53, but the Sol pilot reached 0.72 with its first proposal and 0.97 by its seventh
  (OpenEvolve 0.84). Its reference search was also weaker than the proposer's program: a better method found 5.0551
  against the committed 5.0758, so that pilot's π is 0.87 against the better value. The proposer's own best program
  then served as the proxy: unchanged, it reaches a median π 0.43 at n = 75 (0.36–0.47 over five runs; OpenEvolve's
  0.31), against 0.79 at n = 50. `strip-packing-50` stays as an example.

**`function-minimization-10d`**

- **Candidate:** `search.py` defines `minimize(f, lo, hi, dim, budget, rng) -> list[float]`, with `dim` = 10; `f`
  takes a list of 10 numbers.
- **Evaluation:** split mode. The harness serves `f` to the child over a pipe and counts calls in the parent. More
  than 200 calls, or a call or an answer outside the box [−5, 5]¹⁰, is invalid. Each function may take 20 s.
- **Development:** 10-D Rastrigin, Ackley, Rosenbrock, Levy and Schwefel, each shifted and rotated by a hidden
  seeded transform (a random orthogonal rotation of all 10 coordinates), with the minimum inside the box.
- **Score:** mean normalized regret `(f(x) − f*)/(f_max − f*)`, each clipped to [0, 1], minimize; `repeats = 3`
  with new transforms; mean.
  - `f_max` cannot be found by a grid in 10-D. It is a fixed deterministic estimate: the largest value at the box's
    1,024 corners and 1,024 fixed uniform points. Spot checks put it at 76–100% of a hill-climbed maximum.
- **Final:** Griewank, Michalewicz, Styblinski–Tang, Salomon and Happy Cat, with new transforms. Zakharov and
  Dixon–Price were dropped: under this normalization every method, random search included, scores a regret of
  about 0.
- **Offline calibration:** random search 0.278 (the seed); compass search 0.148–0.160 (π ≈ 0.42–0.47); CMA-ES about
  0.20 (π ≈ 0.29).

**`symbolic-regression-extrapolation`**

- **Data:** synthetic, from two laws of one variable that are not textbook forms (a power law times a stretched
  exponential plus a logarithmic term; a damped cosine whose frequency drifts), with 1% Gaussian noise. Generator
  code and seeds are recorded (`generate.py`), so there are no licence issues.
- **Candidate:** `model.py` defines `N_PARAMS` (≤ 12) and `predict(X, params)`. The evaluator fits the parameters
  with bounded least squares (every parameter in [−10, 10], four seeded starts; pinned NumPy/SciPy).
- **Development:** each law is fitted on the lower part of its range and scored beyond every fit point:

  | Law | Fit | Scored | Final: fit | Final: scored |
  |---|---|---|---|---|
  | `law-1` | [0.1, 4) | [4, 8] | [0.1, 8] | [10, 20] |
  | `law-2` | [1, 8) | [8, 11] | [1, 11] | [12, 16] |

- **Score:** log10 of the mean over the two laws of the normalized MSE, minimize. The MSE is divided by the
  variance of y over the law's whole development range: the scored range's own variance made flat stretches
  explode.
  - Errors span orders of magnitude. On the linear scale of the first pilot, every arm reached π ≥ 0.97 by cutting
    the NMSE from 0.53 to 0.01–0.02, although the true laws reach 0.001.
  - The log is a monotone transform, so rankings are unchanged; only π moves.
- **Reference:** the generating laws with their true parameters, kind `best-known`: mean NMSE 0.000255 (the noise
  alone), score −3.593. A fitted family cannot quite reach it.
- **Final:** fit on all development data; the same score on the further ranges.
- **Fingerprint:** the hash of the predictions rounded to six significant digits (the fit is deterministic).
- **Seed:** a constant (NMSE 0.526, score −0.279), so both laws start with similar error.
- **Offline calibration** (NMSE, then π on the log scale): a degree-6 polynomial 683 (below the seed); a sum of
  exponentials 0.30–0.40 (π ≈ 0.04–0.07); a near-miss family 0.209 (π ≈ 0.12); both true families 0.0009–0.003
  (π ≈ 0.68–0.84). Development data cannot separate the near-miss `law-1` family from the true one; the final can.

**`prompt-classification-12`**

- **Candidate:** `prompt.md`, the instructions a smaller model follows to classify short customer messages.
- **Data:** Banking77 (CC BY 4.0, PolyAI `task-specific-datasets` at a pinned commit), twelve easily confused
  intents (card arrival and delivery, card payments, cash withdrawals, transfers). Deterministic text-hash
  selection: 20 development and 17 final examples per intent (240 and 204), disjoint; `dataset_version`
  `banking77-57ec275d8078-twelve-intents-v3`; provenance in `banking77/provenance.json`.
  - Both sets are ordered by message id (a text hash), never by label. Selection runs label by label, and up to
    revision 6 the inputs reached the classifier in label blocks, so it could read a label off its neighbours.
- **Evaluation:** single mode, through a tool-free agent with a pinned model (OpenCode v2 through the no-tools
  wrapper, §7.3): `github-copilot/gpt-6-luna`, a weaker and cheaper model than the proposer, so the prompt's quality
  matters. One call per repeat classifies all 240 messages (`batch` in `model.json` can split them); `repeats = 3`;
  mean accuracy, maximize. Evaluator usage is reported in `result.json.usage` and counted.
- **Screening stage** (development only, so promotion can be benchmarked): stage `quick` classifies the first 5
  messages of each intent by id (60), threshold accuracy 0.5; the ranking stage `main` classifies all 240. The final
  has one stage.
- **Answer contract:** a `labels` object keyed by message id; the first complete JSON object in the answer counts,
  whatever follows it. A message without a declared label counts as wrong and is reported (`unanswered`); an
  answer without a `labels` object is `invalid` with feedback.
- **Seed:** a generic instruction that names no intent and none of their distinctions. **Negative control:** always
  one label.
- **Comparable OpenEvolve example:** [`examples/llm_prompt_optimization/`](references/openevolve/examples/llm_prompt_optimization/).

**`k-module-6x6`** (deceptive; development only)

- **Purpose:** a cheap, deterministic landscape in which refining a single candidate fails and a population
  succeeds, so that techniques affecting diversity (islands, MAP-Elites, presets) are exercised. The idea comes from
  OpenEvolve's [`examples/k_module_problem/`](references/openevolve/examples/k_module_problem/README.md), reimplemented.
- **Candidate:** `pipeline.py` (evolve-block) returns one option for each of 6 modules, with 6 options each (46,656
  combinations).
- **Evaluation:** split mode. The benchmark runner copies the task for each cell to a directory outside every
  proposer workspace and draws the target combination there, from the manifest seed and the replicate; every arm of
  a replicate shares the draw, recorded by its hash. `score` reports only how many modules are right. Benchmark arms
  use proposers without file access (§17.2), and the task runs under the contained evaluation profile.
- **Score:** correct modules / 6, maximize; `target = 1` (§17.3). **Final:** none; the task is used for adoption
  only and is not in the locked final matrix.
- **Fingerprint:** the hash of the returned configuration, so behaviour deduplication can act.
- **Offline calibration** (simulated, 10 evaluations): random guessing π ≈ 0.32, one module at a time π ≈ 0.55,
  consistent deduction π ≈ 0.95.

**`budgeted-minimization-10d`** (multi-objective; development)

- **Candidate and harness:** as `function-minimization-10d`, with the call cap raised to 1,000. Its `task.md` is
  rewritten to say so and to describe the objectives.
- **Objectives:** `regret` (minimize; bounds [0, 1]) and `calls` (mean function calls used; minimize; bounds
  [10, 1,000]). `combine = "chebyshev"`, equal weights.
- **Final:** the `function-minimization-10d` final functions, kind `heldout`.

**`parsimonious-regression-extrapolation`** (multi-objective; development)

- **Data and harness:** as `symbolic-regression-extrapolation`.
- **Objectives:** `log_nmse` (log10 of the mean NMSE, as the source task's score; minimize; bounds [−4, 0]) and
  `n_params` (minimize; bounds [1, 12]). `combine = "weighted"`, weights 3 and 1, so one parameter fewer is worth
  about 0.12 less `log_nmse`. On the linear scale of the first pilot every reasonable fit normalized to almost 1.
  SLDAgent imposed a parameter limit through its prompt; here the trade-off is explicit, and the rewritten
  `task.md` states it.
- **`N_PARAMS`:** exactly one top-level `N_PARAMS = <integer literal 1..12>` and no other binding of the name or
  dynamic name access; anything else is invalid. The trusted harness passes the declared count to the fit, so the
  objective is the number of parameters actually fitted.
- **Final:** the further extrapolation ranges, kind `heldout`.

**`kernel-speed`** (Rust; supported by every arm, including Shinka)

- **Candidate:** `src/lib.rs`, with an evolve-block implementing `pub fn crc32c(data: &[u8]) -> u32`. The protected
  region contains `#![forbid(unsafe_code)]`; no external crates.
- **`execute`:** an offline release build with a pinned `rustc` in a contained sandbox without network. A fixed
  harness binary:
  - checks correctness against a reference on fixed vectors and 10,000 seeded random buffers;
  - measures the median ns/byte at sizes {64, 1 KiB, 64 KiB}, with 5 warm-up runs and 30 samples.
- **`score`:** recomputes the CRCs for a seeded sample and compares them.
- **Score:** geometric mean of ns/byte, minimize; `repeats = 3`, median.
- **Final:** sizes {16, 4 KiB, 1 MiB} with new seeds, on the same host.
- **Recorded:** CPU model, governor and `rustc` version. **Timing is host-specific, and its integrity is weaker**,
  because the harness and the candidate share a process; this is documented.
- **Comparable OpenEvolve example:** [`examples/rust_adaptive_sort/`](references/openevolve/examples/rust_adaptive_sort/).

**Revision-6 tasks (superseded; examples only).** `circle-packing-26` (26 circles in the unit square; the
published best-known 2.635983 is recalled by current models), `function-minimization` (2-D, 1,000 calls),
`symbolic-regression` (two physical laws, interpolating validation split), `prompt-classification` (four Banking77
intents with a strong classifier), `k-module` (4 modules × 5 options), and the derived `budgeted-minimization` and
`parsimonious-regression`. Their contracts are in the examples' `task.md` files and in revision 6.

### 17.2 Arms and effort accounting

**Arms:**

- core v0 in message mode;
- core v0 in files mode (contained);
- OpenEvolve export through the bridge;
- Shinka export with the shim, at Shinka's defaults.

All arms use the **same agent, model, effort and billing through Headless**, and the same evaluator: before any
dispatch, each cell computes its scoring identity and refuses if another arm of the same task (or replicate, for
drawn targets) recorded a different one. Technique arms may set only registered technique switches (and, in tier or
ensemble entries, only `name`, `operators`, `model`, `effort` and `weight`), never the evaluator, the budget or the
shared proposer.

**Effort accounting:**

- Budgets are equal in **logical proposals** (packets, iterations or generations).
- Reports also show physical proposer attempts (including Shinka's patch resampling, `max_patch_resamples = 3` by
  default, and bridge calls), tokens by cost basis, evaluator launches, and for research-injection arms the
  literature calls and injected candidates.
- Wall time is context only; each cell records it (`wall_seconds`). Shinka serializes Headless calls behind a
  process-wide lock, so its Headless proposals run one at a time, although it runs API-model proposals concurrently.
- Multi-objective tasks run the native arms with the default (scalarized) selection and with each multi-objective
  technique, plus the OpenEvolve export with `--mo-features`.

### 17.3 Measures

- **Normalized progress** `π = (f_best − f_seed)/(f_ref − f_seed)` in fitness space, where `f_ref` is the reference,
  or the best over every arm in the exploratory matrix.
- **Best-at-budget:** π after the full proposal budget.
- **Area under the best-so-far curve**, against logical proposals. It needs complete histories; arms without them
  report "not available". It is the pre-registered secondary measure of the single-objective rule (§17.4).
- **Stopping at the target.** A native run drains once a candidate reaches the task's `target` (§5.2); the exports
  run their full budget. Such a run counts as complete: its best-so-far curve is carried forward to the budget, and
  its measures say `stopped_at_target`. Development tasks set `target` only at the reference, where the curve
  cannot rise further.
- **Rates:** valid rate, proposals per improvement, tokens per logical proposal, share of functional duplicates;
  literature calls and research notes for the research trigger.
  **Proposer effort** (proposer and auxiliary calls) and **evaluator effort** (judge and classifier calls) are
  reported separately; the effort rule (§17.4) uses proposer effort.
- **References** record their kind (`published`, `best-known` or `theoretical`) and source; progress above 1 is
  flagged (`reference_exceeded`), never hidden.
- **Multi-objective tasks:** hypervolume of the run's front at budget, in normalized space with reference point 0,
  and the best combined score.
- **Final:** the held-out score of the finalized best (locked matrix only).

### 17.4 Adoption rule (pre-registered; development tasks only)

Revision 7 keeps this rule's thresholds but decides v1 features through the screening experiment of §17.6, which
estimates each effect by regression over a fractional factorial instead of paired one-at-a-time replicates.
`benchmark adopt` still applies the rule below to one-at-a-time arms.

A v1 technique T becomes a default only if **all** of these hold:

1. On at least 2 of the 5 single-objective development tasks (`strip-packing-75`, `function-minimization-10d`,
   `symbolic-regression-extrapolation`, `prompt-classification-12` and `k-module-6x6`; `kernel-speed` stays in the
   final matrix only, and `circle-packing-rect-32` is a smoke and comparison task), the median over 5 replicates of `π_T − π_v0` is ≥ 0.05, **and** its 90% bootstrap confidence
   interval excludes 0. All five tasks are required and no other task counts.
2. No task shows a credible regression: no 90% interval lies entirely below 0.
3. The median valid rate drops by no more than 5 points.
4. Proposer tokens per logical proposal rise by no more than 25%, or physical attempts when usage is missing.

**Eligibility.** A task counts only when every replicate of both arms completed its full proposal budget with
measures and both arms share the scoring identity; otherwise the decision is `insufficient_evidence`, and the
aggregate checks are `null`, never vacuously true. With 5 replicates, a 90% bootstrap interval excludes 0 only when
all five differences share a sign; this is part of the pre-registered rule.

**Multi-objective rule.** Pareto selection becomes the default for multi-objective tasks only if, on **both**
multi-objective development tasks (`budgeted-minimization-10d` and `parsimonious-regression-extrapolation`, both
required, both declaring objectives), the median over 5 replicates of the hypervolume difference against the
scalarized default is ≥ 0.02 and its 90% interval excludes 0, with no credible regression in the best combined
score, and conditions 3 and 4 above. Front inspirations are on by default as part of the capability (D19). The matrix
also runs them off, and if their hypervolume effect (on minus off) is credibly negative on either task with complete
evidence (the 90% interval lies entirely below 0, with no threshold), the default is turned off; this is a separate
rule from Pareto selection's.

**Secondary measure (pre-registered in revision 7, before any technique data).** For every evaluated
single-objective task, the decision also reports the AUC difference `AUC_T − AUC_v0` (§17.3): its paired differences,
median and 90% bootstrap interval. It is reported, never decisive: it shows whether a technique reaches its result
sooner or later, which π at the budget cannot.

**Calibration (pre-registered in revision 7).** A single-objective task can show a 0.05 gain only if the baseline
leaves room for it. Before technique data are collected on a task, a pilot runs the baseline arms for one replicate
at the matrix's proposal budget:

- the baseline (core v0 in message mode) should reach π between 0.2 and 0.8;
- a task above the band (or whose seed scores the reference) is made harder; a task below it is made easier;
- a re-tuned task gets a new name or version, and the pilot is repeated;
- the pilot's cells are exploratory and never count for adoption.

Reports show each baseline arm's median π and AUC against the band. Multi-objective tasks are shown for context:
their rule uses hypervolume, and their π is measured against the combined score's upper bound. The revision-6 tasks
failed the band: see below. Appendix H lists the revision-7 pilots: four single-objective tasks are in the band,
after two re-tunes; `circle-packing-rect-32` is not, and `strip-packing-75` replaced it as an adoption task.

**Revision-6 task set (superseded).** The 2026-12-13 development matrix (10 proposals, one replicate, Appendix H)
used `circle-packing-26`, `function-minimization`, `symbolic-regression`, `prompt-classification` and `k-module`,
plus `budgeted-minimization` and `parsimonious-regression`:

- the first three reached π ≥ 0.999 in every arm, so no technique could gain 0.05;
- `circle-packing-26` reproduced the published best-known value: recall, not search;
- the prompt task's seed already scored accuracy 1.

Revision 7 replaces them with the harder variants of §17.1, before any technique data were collected. The
revision-6 tasks remain as examples.

**Further rules:**

- Every candidate technique is listed in advance (§14 v1).
- Decisions are recorded with the replicate data.
- Results with fewer than 5 replicates are labelled **exploratory** and cannot change defaults.
- Final evaluators are **never** used for adoption.

### 17.6 The feature-default experiment (pre-registered in revision 7)

The one-at-a-time design of §17.4 (each technique against core v0, five paired replicates on five tasks, two models)
needs about 900 cells: roughly 5 days at one cell at a time, and $260–280. Revision 7 replaces it, before any
technique data, with a screening design that every cell informs. `benchmarks/design.json` holds the settings;
`universal_evolve.design` builds the arms and applies the rules.

**Models.** `github-copilot/gpt-6.1-sol` (high) decides. `github-copilot/gpt-6-luna` (high) runs the baseline and
the engine comparison for context, and never decides.

**Features, by class:**

- **Generic** (eight; nothing to configure):
  - diverse seeds (the default count, 3);
  - immediate repair (1 per root failure);
  - periodic notes (every 4 proposals);
  - `explore` (after 3 stagnant proposals; it switches notes on);
  - the exploit preset;
  - behaviour deduplication (only on tasks with a fingerprint: `strip-packing-75`, `k-module-6x6`,
    `symbolic-regression-extrapolation`);
  - the research trigger (after 3; one step; Asta literature search);
  - promotion (`top_k` 2; only on `prompt-classification-12`, the task with a screening stage).

  They can become defaults.
- **Configuration-dependent** (five): proposer tiers (`gpt-6-luna` for `diff` and `fix`), an ensemble
  (`gpt-6.1-sol` weight 2, `gpt-6-luna` weight 1), the ensemble with cost-aware UCB, the ensemble with island
  models, and MAP-Elites cells on task-declared descriptors (only `function-minimization-10d`, on `mean_calls`; no
  other adoption task declares a behavioural metric). They need a second model or task descriptors, so they
  are recommended configurations or not; they cannot be defaults.
- **Multi-objective** (two): Pareto selection and front inspirations off.

**Design** (one campaign per model; 10 proposals per cell; replicate r uses seed r and the same drawn target):

| Block | Arms | Tasks | Replicates |
|---|---|---|---|
| Baseline | core v0 | 5 adoption tasks, `circle-packing-rect-32`, 2 multi-objective tasks | 3 (Sol), 5 (Luna) |
| Screen | the 15 non-empty runs of a 2^(8−4) resolution-IV fraction (generators E = BCD, F = ACD, G = ABC, H = ABD); the empty run is core v0 | 5 adoption tasks | 1 (Sol only) |
| Configurations | the five configurations; MAP-Elites only where a task declares descriptors | 5 adoption tasks | 2 (Sol only) |
| Multi-objective | the three non-empty runs of the 2 × 2 design | 2 multi-objective tasks | 3 (Sol only) |
| Engines | the OpenEvolve and Shinka exports (Shinka cannot take the prompt task) | 5 adoption tasks, `circle-packing-rect-32` | 3 (Sol), 5 (Luna) |

In a resolution-IV fraction, every main effect is estimated from all 18 screening and baseline cells of a task and
is clear of two-factor interactions. The same precision one at a time would need about 4 times the cells.

**Analysis.** For each task and measure, ordinary least squares on the features that were active in the cell (an
implied feature counts as active), with a term for each replicate; 90% Student-t intervals. The thresholds of
§17.4 are kept:

- **Generic features:** default on if the π effect is ≥ 0.05 with its interval above 0 on at least 2 tasks (on its
  one task, for a feature that applies to one); no credible, material regression (interval below 0 and an effect
  ≤ −0.02); the valid-rate effect ≥ −0.05; proposer tokens per proposal × ≤ 1.25 on every task.
- **Efficiency features** (promotion): default on if π is non-inferior on every task it applies to (interval above
  −0.05), with no material regression, and evaluator launches per proposal fall by ≥ 15% (interval below 0.85).
- **Configurations:** recommended if they pass the generic rule, or are non-inferior and cut cost per proposal by
  ≥ 15%.
- **Multi-objective:** the §17.4 rules on hypervolume, with the same regression margin for the best combined
  score.
- **Completeness:** a task whose planned native cells did not all complete is not analysed; any decision that
  needs it is `insufficient_evidence`. Nothing is imputed.

The margin of −0.02 for a regression is new: at this precision, a 90% interval excludes 0 for 5% of null effects,
which would otherwise block a feature on a negligible loss.

**Limits of this design.** With 10 proposals, migration (every 25 admissions), island models and the bandit's
learning barely act; a "stays off" for them means "no effect at this budget", not "no effect". Effects are
averaged over the other features' settings; the locked final matrix (§17.5) then tests core v0 against core with
all adopted defaults together, on held-out data.

**Historical schedule and spend (revision-7 sizing, retained).** Cells run in parallel under per-model call limits (§17.2), measured as safe for bursts of
24 `gpt-6.1-sol` and 32 `gpt-6-luna` calls; the host's free memory, not the provider, limits the number of cells
(each call starts its own OpenCode server). The historical target was ≤ 6 hours and ≤ $150 for both campaigns; it
is not a current makespan guarantee or spending authorization. The planner's
estimate from the calibration pilots' records, before any spend:

| Campaign | Cells | Cells at once | Cost | Wall time | Binding constraint |
|---|---:|---:|---:|---:|---|
| Sol | 192 | 8 | $96 | 4.8 h | cells at once |
| Luna (run alongside) | 95 | 4 | about $1 | 1.4 h | cells at once |

The Sol estimate uses every task's own Sol pilot, `strip-packing-75` included. The planner has no Luna record of
`strip-packing-75` and falls back to Sol's (about $10); Luna's `strip-packing-50` cells cost $0.02–0.04. Neither
counts the features' own auxiliary calls (diverse seeds, notes, research), perhaps 10% more. Two screening
replicates per configuration would cost about $140 for Sol and need about 6.4 hours at 8 cells, so the screen runs
once per configuration, analysed with the main-effects model's residual degrees of freedom.

**Updated operational estimate (2026-12-20; no model calls).** The complete Luna/repaired Sol regression records
give baseline estimates of $106.46 for 192 Sol cells and $4.73 for 95 Luna cells (about $111.19 total before
feature-specific calls), with 45.92/9.99 cell-hours of work. Simulated Sol/Luna times are 23.15/5.26 h at 2/2 cells,
11.57/5.26 h at 4/2, and 5.75/2.50 h at 8/4. Practical overlapping-study allowances are 35–45 h, 18–24 h and 9–12 h
respectively; 8/4 requires a joint current-main memory/call-limit soak. Separate simulations do not account for
additional contention between campaigns. Each estimate key has only one observation, so `expected` and `high`
coincide, not a confidence interval. Feature auxiliary/research work and scheduling/setup variation need margins.
Calibration is estimated at one to two working days plus 2–4 h of live pilot allowance, with another day possible
for substantive debugging; effect analysis/reporting needs 2–4 focused hours. The all-five-task baseline pilot has
14 supported cells, a 1.87 h point estimate at two cells at once and about $7.68 before retunes. These estimates do
not change the registered features, arms, replicates or decision rules and do not authorize any spending. Re-run
the planner on final calibrated task versions. Full assumptions and snapshot:
[evidence.md](universal-evolve/docs/evidence.md),
[planning-2026-12-20.json](universal-evolve/benchmarks/planning-2026-12-20.json).

**Sol campaign execution (2026-12-21).** The 192-cell Sol campaign ran on the confirmed `full-fit-v2`/thread-pinned
development tasks under an explicit $175 cap (`concurrency = 6`, `max_model_calls = {default: 12, luna: 24}`,
`timeout_seconds = 5400`, no held-out data): 8 h 20 m wall time, $136.09 observed cost, 0 unknown usage; Luna was
skipped to stay within the 8–10 h target. 185/192 cells completed with full budgets and histories; 7 `diverse-seeds`
cells hit `STEP_SECONDS = 900` during `start`. Formal `benchmark decide` verdicts: `pareto-selection` → `stays_off`,
`front-inspirations-off` → `stays_on`, `map-elites-cells` → `not_recommended`, and the other 12 features
`insufficient_evidence` due to the 7 `start` timeouts (exploratory partial OLS shows zero individual features passing
the adoption bar; all v0 defaults remain unchanged). Both surfaced engineering issues (`start_timeout_seconds` scaling
and `_valid_proposal` counting validly-screened `not_promoted` candidates in `valid_rate`) are fixed with unit tests.
Records: `.asta/evolve/feature-study-20261220/` (`sol-matrix/matrix.json`, `sol-decisions.json`, `study-summary.json`).

**Planned follow-up: 45-cell exploratory combined-bundle check (not yet authorized).** Because `design.py` fits main
effects only and `ff-16` (all 8 generic features on, 1 replicate) ranked highest in mean π across the three fully
completed tasks (`0.822`, beating the 3-replicate `v0` mean on all four tasks it completed, though paired `v0` rep 0
beat it on 2/4 while `ff-16` used `1.34×–2.26×` the tokens and `1.24×–2.29×` the cost due to `diverse-seeds`), a
targeted follow-up is planned to separate genuine joint-feature synergy from extra compute:

- **Scope:** **45 cells** = 3 arms × 5 single-objective adoption tasks (`strip-packing-75`, `function-minimization-10d`,
  `symbolic-regression-extrapolation` `full-fit-v2`, `prompt-classification-12`, `k-module-6x6`) × 3 paired replicates,
  on `github-copilot/gpt-6.1-sol` (high), development-only (no held-out data).
- **Arms:**
  1. `v0`: core v0, 10 logical proposals (baseline).
  2. `v0-compute-matched`: core v0, 13 logical proposals (matches `diverse-seeds`'s extra seed evaluations and
     approximate cost so extra compute is not mistaken for synergy).
  3. `bundle-all`: `ff-16` (all 8 generic features enabled), 10 logical proposals (unblocked on `strip-packing-75` and
     `prompt-classification-12` by the `start_timeout_seconds` and `_valid_proposal` fixes).
- **Estimate and governance:** ~2 hours at 6 cells at once, ~$30 estimated observed cost. **Exploratory and not yet
  authorized:** requires an explicit operator spending cap before dispatch, and with 3 replicates it cannot change
  defaults on its own (§17.4); if `bundle-all` shows a credible gain over `v0-compute-matched`, a 5-replicate (75-cell)
  confirmation is required before changing defaults.

### 17.5 Locked final matrix

- Run after the adoption decisions are frozen.
- **Arms:** core v0, core with the adopted defaults, the OpenEvolve export and the Shinka export.
- **Scope:** the five single-objective tasks other than `k-module-6x6` (`strip-packing-75`,
  `function-minimization-10d`, `symbolic-regression-extrapolation`, `prompt-classification-12` and `kernel-speed`)
  and `circle-packing-rect-32` as a comparison, × 5 replicates; the two multi-objective tasks × 5 replicates (native
  arms and the OpenEvolve export); each finalized once.
- **Reported once.** Any later change to the engine or the tasks needs new final datasets, a new `dataset_version`
  and `final_exposed` bookkeeping. A global ledger (`$XDG_STATE_HOME/universal-evolve/final-ledger.json`, keyed by
  the hash of the final inputs and `task@dataset_version`) refuses a second run of the same final data from any
  directory or manifest. The report is `FINAL_REPORT.in-progress.md` until the matrix completes, and an interrupted
  final cell is never replayed.

**Spend estimate:** arms × tasks × replicates × (proposals × cost per proposal + evaluator model calls). The operator
sets the cap before Phase 3.3 and 3.7.

---

## 18. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Cooperative mode is mistaken for confidentiality | Profiles are stated everywhere; skills and reports say "no confidentiality"; canary tests document the limits |
| Reward hacking by candidates | Split templates, contained evaluation, the adversarial suite, snapshot verification; held-out results only after sealing |
| Budget and accounting errors under concurrency | Model-checked protocol, a differential reference model, fault injection |
| Headless changes, and main/release sharing version 0.8.0 | SDK and CLI at one immutable main commit; behavioral preflight, installed provenance and build fingerprints; real CLI/SDK and `compat` gates. SDK optional, CLI fallback only when absent. Upstream's locked dependency audit remains evidence debt, not permission to change the pin |
| OpenCode prompt-size limit and prompts visible in process lists | Cap at 120,000 bytes; files mode or another agent for larger packets; cooperative-only exposure documented |
| Project configuration contaminating proposers | Workspaces outside project trees; effective configuration recorded |
| Paid fallback billing | `subscription` by default; exit 78 handled; consent rule in the skills |
| Cost overshoot | Documented as a threshold; in-flight overshoot reported; unknown cost stops the run by default |
| Unfair engine comparisons | Equal logical proposals; physical effort reported; wall time context only; locked final matrix |
| Noisy technique adoption | Pre-registered rule, 5 replicates, intervals, development data only |
| The native engine underperforms | Exports remain available; the final matrix reports honestly |
| Fork drift from upstream | New bundle and passthrough only |
| Licences | Ideas reimplemented; `NOTICE` cites sources |
| A score that lies: estimates that overstate quality, degenerate optima, apparent records that combine known results (QEC) | Exact checks first and certification last (§6.6); traps in `validate`; `verify` finals; functional duplicates and products recorded; `certify-claim.md` before any claim of novelty |
| Reward hacking that the evaluator author did not foresee (bijections) | Red-teaming in `evolve-setup`; periodic audits of the top of the archive in the `evolve` skill; the judge template as a gate or filter, never the whole score |
| Research context leaking held-out information | Notes and injections are proposer-visible and recorded; the skills never put held-out material into them; `final.dir` stays outside the task |
| Literature in the loop overstated as the cause of an improvement | Research injection is a v1 technique under the adoption rule, with its literature calls counted as effort |
| Multi-objective weights that are arbitrary or silently dominated | Bounds are required, so every objective is normalized; weights live in the task and the evaluation identity, and reports show them; Chebyshev reaches non-convex fronts; the front is reported whatever the weights |
| Reference engines change under the pins | `compat` pins the Appendix D commits; claims in §10 were checked against them; a pin bump repeats the check |
| OpenEvolve silently drops unknown configuration keys | The exporter validates keys against the pinned dataclasses (§10.7) |

---

## 19. Resolved review questions and remaining open questions

**Resolved** (from `evolve_review.md` §7):

| # | Question | Resolution |
|---|---|---|
| 1 | Trust model | Cooperative by default; contained for full tool access or untrusted use; guarantees by profile (§2) |
| 2 | Budget units | §5.3 |
| 3 | Partially evaluated candidates in the archive? | No (§6.2) |
| 4 | Evaluator change | Stops the run; continue with a new run or `fork` (§6.1) |
| 5 | Imported runs | Inspectable and finalizable, not resumable (§4.6) |
| 6 | `cost_usd` | An observed-cost stop threshold; subscription billing by default (§5.3, §7.3) |
| 7 | Does finalization seal? | Yes; continuing needs `fork` with `final_exposed` (§9) |
| 8 | Export scope | §10.1 |
| 9 | Benchmark contracts and adoption evidence | §17 |

**Resolved in revision 3** (from the application analysis, `evolve_plan_analysis.md`):

| # | Question | Resolution |
|---|---|---|
| 10 | How do literature and published code enter a run? | Seeds, `inject` and `note add`, recorded and hashed (D17, §5.6) |
| 11 | Can independent verification run without sealing? | Yes, with `final.kind = "verify"` (D18, §9) |
| 12 | Multi-objective problems | v1: declared objectives with an engine-computed combination, a Pareto front, front inspirations; Pareto selection behind a switch (D19, §8.6) |
| 13 | Which engine versions are supported? | The commits under `references/` (D20, Appendix D) |
| 14 | Where do the cross-tool research workflows live? | In `asta-evolve`, because `asta-evolve` depends on `asta-flows` (D2, §12.4) |
| 15 | Is there assistant routing (former open question 4)? | Yes, through `review-plan`'s tool-fit check and a `plan-work` hint, because `plan-work` has no routing table (§12.5) |

**Resolved in revision 4** (from the implementation review, `evolve_implementation_review.md`; Appendix E):

| # | Question | Resolution |
|---|---|---|
| 16 | Does reaching a limit cancel work in progress? | No: limits drain, stops cancel (D21, §5.2) |
| 17 | What happens to a submission when the evaluation budget runs out? | `ask` refuses earlier; a submission that no longer fits resolves with `error: evaluation_budget_exhausted` (§5.3) |
| 18 | Who decides that a crashing candidate is invalid, and is it retried? | The scorer; only evaluator failures are retried (D22, §4.3) |
| 19 | What environment do launches get? | A frozen minimal one, plus `pass_env` (D23, §4.3) |
| 20 | Where does the package live before release? | In `asta-plugins/universal-evolve/` until the first release, then its own repository (D1) |

**Decision status (updated 2026-12-20):**

1. **(Phase 1)** Repository host and name for the move (D1); PyPI later? (The passthrough `install_type` is "git" now,
   "pypi" later; with "git", every release needs an `asta.conf` bump, D1.)
2. **(Phase 0, resolved implementation preference)** Bubblewrap first, then Podman and Docker when no runtime is
   explicitly chosen. Missing runtime tests and portable contained authentication remain acceptance debt, not an
   unresolved preference or permission to fall back to cooperative.
3. **(Phase 3, dataset/model resolved)** Twelve Banking77 intents with `github-copilot/gpt-6-luna` as classifier
   (§17.1). New calibration, feature-study and final-matrix caps still require explicit operator authorization;
   old pilot/regression approvals and displayed sizing values do not authorize those studies.
4. **(Phase 3)** Whether to add a real-data development task built on SLDBench
   ([`references/openevolve/examples/sldbench/`](references/openevolve/examples/sldbench/)), after checking the
   dataset's licence.
5. **(Phase 3, judge choice/preparation resolved)** The user-selected Gemini 4 Neon passed live
   judge controls/traps after Kimi access failed. The preparer now defaults to Gemini with explicit
   model/agent/effort/timeout overrides and fresh model/runtime fingerprints; serial live controls passed again.
   See [initial-readiness cleanup](universal-evolve/docs/cleanup-status.md). Judges remain gates/metrics under the
   current contract, not direct ranking scores; changing that would be a separate design decision.
6. **(Phase 3, decided in revision 7)** The fifth single-objective development task: `strip-packing-75`, chosen
   by an offline screen against a Heilbronn-type problem and re-tuned from 50 circles after the Sol pilot;
   `circle-packing-rect-32` stays as a smoke and comparison task (§17.1). Current calibration is still open on
   native symbolic regression (π 0.0736), not on the identity of the fifth task. Any retuned version is recorded and
   pre-registered before technique data; the feature-design thresholds/generators remain unchanged.

---

## 20. File-level change summary

- **New repository `universal-evolve`:** §13.
- **asta-plugins fork:**
  - `src/asta/utils/asta.conf`
  - `src/asta/evolve/{__init__,passthrough}.py`
  - `src/asta/cli.py`
  - `tests/test_cli.py`
  - `.claude-plugin/marketplace.json`
  - `plugins/asta-evolve/skills/{evolve-setup,evolve,evolve-inspect}/…`
  - `tests/test_skills.py`, `tests/test_plugin_dependencies.py`, `tests/test_integration.py`
  - `scripts/verify-plugin-install.sh` (and optionally `scripts/docker-smoke-test.sh`)
  - `README.md`, `plugins/README.md`, `CHANGELOG.md`
  - Phase 4: `plugins/asta-assistant/skills/{plan-work,review-plan,do-work,review-work}/SKILL.md` and
    `asta-assistant`'s dependencies
- **Not committed:** `references/` (the Appendix D checkouts, listed in `.gitignore`).

---

## Appendix A. Review disposition

**F** = fixed in the contract. **N** = resolved by narrowing a claim or capability. **G** = gated to a later phase,
with explicit preconditions. **A** = additional finding from the follow-up analysis.

| Review item | Disposition | Where |
|---|---|---|
| 1.1 Visibility is a promise, not enforcement | N + F: two profiles, guarantees by profile, canary tests | §2, §7, §15 |
| 1.2 Scoring integrity | F + N: trusted authors, split mode, snapshot verification, adversarial suite, integrity modes | §2, §6.3–6.7 |
| 1.3 Expired leases bypass the cap | F: issuance consumes budget permanently; regression test | §5.3 |
| 1.4 Transactions vs parallel evaluation | F: short transactions, claims, fencing, global worker cap, stop protocol | §5.4 |
| 1.5 Crash recovery and durability | F + N: publication order, projections with `projection_seq`, recovery, stated assumptions, determinism scoped to replay, at-most-one outcome | §5.5 |
| 1.6 Cascade comparability | F: only ranking-stage-complete candidates rank; direction-aware thresholds; repeat validity; precedence | §6.2 |
| 1.7 Evaluator changes | N: one identity per run; a change stops the run | §6.1 |
| 1.8 OpenEvolve validity mapping | F: `error`-flagged failures, reserved names, `task_` prefix, ranking fidelity tests | §10.2, §10.7 |
| 2.1 SDK timeout argument | F: exact mapping (`timeout_seconds`, `process_timeout_seconds`, `usage=True`); real-SDK tests | §7.3, §15.3 |
| 2.2 Tool-free mode needs inline content | F: inline rendering and size budgeting | §4.4 |
| 2.3 `self_check` path under isolation | N + F: workspace-relative paths; `self_check` is cooperative only | §4.4, §7.2 |
| 2.4 Headless modes not interchangeable; Shinka concurrency rationale | F: capability matrix, allowed combinations, preflight; concurrency default justified as conservative only | §7.3 |
| 2.5 Shinka CLI compatibility; `kernel-speed` inconsistency | F: CLI extension list; prompt and multi-file rejected; `kernel-speed` is Rust in every arm | §10.1, §17.1 |
| 2.6 Shinka cost provenance | N + F: financial fidelity unsupported natively; the shim records provenance | §10.1, §10.5 |
| 3.1 Financial caps | N + F: observed-cost threshold, unknown-cost policy, subscription billing, auxiliary and evaluator usage counted | §5.3, §7.3, §7.5 |
| 3.2 Resources and shutdown | F + N: limits inventory, systemd scope or containers, documented escape in cooperative mode, deadline tests | §4.2, §6.5, §15 |
| 4.1 Encoding and identity; unsafe deduplication | F: conventions; identity from exact bytes; regression test | §4.1, §15.3 |
| 4.2 Response grammar | F: a deterministic grammar, safe reading, edit semantics, region algorithm, crossover primary | §4.5 |
| 4.3 Schema contract | F: field inventory, schema inventory, must-understand configuration, reserved keys | §4.2, §4.3, §4.7 |
| 4.4 Packet states | F: separate state machines, idempotency for every terminal outcome | §5.2 |
| 4.5 Archive and invalid seed | F: repair pool, empty-island fallback, total order, migration rules, stagnation definition | §8 |
| 4.6 Finalization boundaries | F: sealing, final budget, no-result cases, dataset versions, `fork` with `final_exposed` | §9 |
| 4.7 Record portability | F: record levels, `history_complete`, ID maps, null for unknown | §4.6, §10 |
| 5.1 Checkpoint imports lack history | F: evolution trace and `attempt_log` imports; "not available" for incomplete arms | §10.4, §10.6, §17.3 |
| 5.2 Unequal effort | F: logical-proposal budgets plus a physical-effort report | §17.2 |
| 5.3 Weak adoption gate | F: pre-registered rule with intervals and 5 replicates | §17.4 |
| 5.4 Held-out data used for tuning | F: development-only adoption; locked final matrix | §17.4–17.5 |
| 5.5 Task contracts | F | §17.1 |
| 5.6 Phase 0 depends on Phase 1 | F: read-only commands and finalization move to Phase 0 | §16 |
| 5.7 Optional CI | F: `compat` is a release gate | §10.7 |
| 5.8 `--version` | F | §1, §11, §12.1 |
| §6 Contracts and evidence | F | §5.6, §15 |
| A1 OpenCode prompt as one argument (128 KiB limit, visible in process lists) | A, F | §7.3, §4.4 |
| A2 Project configuration discovery contaminates proposer runs | A, F: workspaces outside project trees | §7.1 |
| A3 Passthrough silently skips the version check without `--version` | A, F | §1, §12.1 |
| A4 Shinka makes Headless calls one at a time | A, F: wall time is context only. Confirmed at the pinned commit: a process-wide lock serializes Headless calls, while API-model proposals run concurrently | §17.2, §10.5 |
| A5 In-session subagents inherit harness permissions | A, N: in-session is always cooperative | §2.2, §7.2 |
| A6 The SDK `run()` has no billing argument in v0.7.0 | A, F: `HEADLESS_BILLING` through `env` | §7.3 |
| A7 OpenEvolve `max_code_length` (10,000) rejects larger candidates | A, F | §10.2 |

---

## Appendix B. Where `universal-evolve` fits Asta

The OpenEvolve case studies and AlphaEvolve's reported impact suggest six kinds of use for Asta, ranked by how well
they fit Asta's users and tools. Each row names the Asta chain (§12.4) and the engine features it relies on.

| # | Application | Precedents | How it chains through Asta | What the engine needs |
|---|---|---|---|---|
| 1 | **Discovering models and laws from data** | SLDAgent, GeoEvolve, AlphaEvolve's neuroscience models, DeepEvolve's science tasks | `find-literature` (the human baseline) → `analyze-data` or `autodiscovery` (which relationship, which dataset) → evolve `model.py` against a split that tests extrapolation → `generate-theories` explains the winning form → `check-claims` (`model-discovery.md`, `explain-with-theorizer.md`) | The `model-discovery` template (§6.6), results per instance (§4.3), seeds and notes (§5.6) |
| 2 | **Constructions, bounds and counterexamples** | QMC, QEC, bijections, Erdős and Ramsey | `find-literature` or `semantic-scholar` (the best-known bound, with a citation) → evolve → independent certification → checks for equivalence and for combinations of known results → `check-claims` on "new record" (`certify-claim.md`). Also **testing theories**: turn a theory's quantitative prediction into a search for counterexamples (`falsify.md`) | The product catalogue (§4.6), `verify` finals (§9), functional duplicates (§8.4), traps (§6.7) |
| 3 | **Literature in the loop** (Asta's distinctive contribution) | DeepEvolve, GeoEvolve | When progress stalls: a targeted `find-literature` question → condensed notes → add the notes or new candidates → continue (`literature-in-the-loop.md`) | `note add`, `inject`, the stagnation signal in `status` (§5.6, §8.4) |
| 4 | **Improving research code and heuristics** | ADRS, PIKE, GEAK | The user's own simulator or pipeline, with held-out traces; trade-offs such as speed against accuracy as a multi-objective task | Results per trace (§4.3), multi-objective tasks (§8.6), `files` candidates; device slots later (§14) |
| 5 | **Reproducing and extending published algorithms** | ADRS (published solutions as baselines) | Literature → published code as the seed → evolve → compare on held-out data (`reproduce-published.md`) | Several seed candidates (§4.2) |
| 6 | **Optimizing skills and prompts** | OpenEvolve's prompt results on the GEPA benchmarks, ADRS's multi-agent rubric | `asta-dev:improve-skills` already does this by hand: change a skill, then compare arms with `inspect eval astabench/asta_skills`. Evolve SKILL.md descriptions as `files`, with regression guards as the final check | `files` candidates (supported). The evaluator is expensive, noisy and runs Docker itself, so cooperative profile only |

Production infrastructure (TPU circuits, Spanner compaction, data-centre scheduling) and AlphaEvolve's commercial
cases illustrate the general idea, but they are not Asta targets.

### B.1 Evidence behind the applications

| Source | What was evolved | How it was scored | What this plan takes from it |
|---|---|---|---|
| IBM QEC codes (OpenEvolve) | A program that generates candidate codes for any lattice size | An exact screen, a stochastic distance estimate, then exact MILP certification for top candidates; MAP-Elites over breadth and depth; a Pareto archive kept only for analysis | Programs rather than artifacts; certification last or in `verify`; traps; products; functional duplicates; `certify-claim.md` |
| AMD GEAK (OpenEvolve) | Triton kernels | A correctness gate, then speedup; nine LLM-scored MAP-Elites features | Gate then optimize; the judge template; device slots (later) |
| Quasi-Monte Carlo (OpenEvolve) | Point sets, then programs that run an optimizer; Sobol' parameters | Star discrepancy per N; validation on option types it was not tuned on; $3.60 | Results per instance; programs that generalize across N |
| PIKE (OpenEvolve) | PyTorch/CUDA kernels | A correctness gate, then 1/runtime | `fix` by weight in v0; immediate repair and the exploit preset in v1 |
| Bijections (OpenEvolve) | Combinatorial maps | Averaged surjectivity, injectivity and validity, plus an LLM judge of unstated weight | Red-teaming; traps; behaviour fingerprints; audits of the top of the archive; judges as filters |
| SLDAgent (OpenEvolve) | `law.py`: an expression and a fitting routine | `1/(1 + NMSE)` on held-out extrapolation | The `model-discovery` template; `parsimonious-regression` |
| ADRS (OpenEvolve) | Eleven systems policies | Hand-weighted combinations and cut-offs; overfitting to traces | Declared objectives with bounds (D19); held-out traces; `reproduce-published.md` |
| GeoEvolve, DeepEvolve (OpenEvolve) | Geospatial and scientific code | Fixed composites per task; an outer loop of literature retrieval or research | Literature in the loop (seeds, notes, injections); research injection as a v1 technique |
| AlphaEvolve (impact post, white paper, Georgiev et al.) | Whole codebases; heuristics; mathematical constructions | Automated evaluators with rigorous verification before deployment | Multiple scores improving a target metric (front inspirations); Flash/Pro ensembles; counterexample search (`falsify.md`); generalizing from finitely many cases; handing proofs on (later) |

---

## Appendix C. Application analysis disposition

Findings of the revision 3 analysis (`evolve_plan_analysis.md`), the follow-up study of multi-objective handling in
OpenEvolve and its case studies, and the check of engine claims against the pinned commits. **F** = fixed in the
contract; **N** = narrowed; **G** = gated to a later phase.

| Finding | Disposition | Where |
|---|---|---|
| Literature enters only once, and the format cannot hold several seeds or mid-run additions | F: `candidate.seeds`, `inject`, `note add`; `literature-in-the-loop.md`; research injection as a v1 technique | D17, §4.2, §5.6, §12.4, §14 |
| `start --seed` collides with "seed candidate" | F: renamed `--rng-seed` | §11 |
| `fix` never runs after the first ranked candidate | F: `fix` by weight in v0, with a repair-pool exit rule; immediate repair in v1 | §8.1–8.2, §14 |
| Duplicates only by exact bytes | F: evaluator-computed `fingerprint`; functional duplicates recorded in v0; admission rule in v1 | §4.3, §8.4, §14 |
| One number per launch | F: optional `instances`; multi-objective tasks | §4.3, §8.6 |
| No catalogue of discovered objects | F: `products` and `products.jsonl` | §4.3, §4.6 |
| Independent verification seals the run | F: `final.kind = "verify"` and the `verify` command | D18, §9 |
| LLM judges | F (v1): the judge template, as gates or metrics with usage counted | §6.6, §14 |
| Model ensembles | F (v1): `[[proposer.models]]` | §14 |
| Exploit-heavy search wins at small budgets (PIKE) | G: the exploit preset under the adoption rule | §14, §17.4 |
| Certify only top candidates (QEC) | G: the promotion stage in v1; `verify` meanwhile | §9, §14 |
| Evaluator loopholes and trap optima | F: traps in `validate`; red-teaming in `evolve-setup`; top-of-archive audits | §6.7, §12.3 |
| No deceptive development task | F: `k-module` | §17.1 |
| Device scheduling, campaigns, timing guidance, proof handoff | G: later, except timing guidance (now in §6.6) | §6.6, §14 |
| Multi-objective handling (the user asked for it in v1) | F: declared objectives, engine-computed combination, front, front inspirations; G: Pareto selection under the multi-objective rule. Evidence: no reference engine selects by dominance (OpenEvolve's README claim of "automatic Pareto optimization" is not backed by code, and PR #488 was not merged); every case study combined objectives into one number with weights in evaluator code; ADRS found choosing weights hard; unbounded terms (EPLB's `0.02/t`) override nominal weights; papers and code disagree on weights | D19, §4.2, §6.2, §8.6, §17 |
| `plan-work` has no routing table | F: routing through `review-plan` check 2, a new check 7, and a `plan-work` hint | §12.5 |
| "Theorizer" is ambiguous | F: the local `theorize --mission-statement` from `asta-flows` | §12.4, D2 |
| AutoDS takes datasets and an intent, not hypotheses | F: `lineage-analysis.md` uses `analyze-data`; AutoDS only across many runs, and in the reverse direction in `model-discovery.md` | §12.4 |
| Workflows' placement and the dependency direction | F: kept in `asta-evolve`, with the reason recorded | D2, §12.4 |
| `asta documents --root` after the subcommand | F | §12.3 |
| `approve-asta-bash.sh` is not registered | F: rely on `allowed-tools` | §12.1 |
| Git passthrough pins an exact tag | F: an `asta.conf` bump per release | D1, §12.1 |
| `catalog.ts` hard-codes the bundle names | F | §12.2, §20 |
| The default `work_root` is refused because `$HOME` holds `.claude/`; in-session writes prompt for permission | F: check only below `$HOME`; `~/.asta/evolve/work` for in-session runs | D8, §7.1, §12.3 |
| `enable-bundle universal-evolve` | F: `asta-evolve` | §16 |
| In-session context growth | F: cap of 100 proposals in the skills | §7.2, §12.3 |
| OpenEvolve's loader drops unknown keys silently | F: key validation against the pinned dataclasses | §10.2, §10.7 |
| OpenEvolve's failures file is named from the trace's stem, and holds only iterations without a child; novelty rejections are logged nowhere | F: corrected name; novelty check disabled in exports | §10.2, §10.4 |
| Manual-mode queue format and polling without timeout | F: exact format; the bridge answers every task; a liveness check | §10.3, §10.7 |
| OpenEvolve's providers include `codex_app_server`; unknown names fall back to `openai` | F | §10.2 |
| OpenEvolve supports per-island seeds | F: seeds export to `island_initial_programs` | §10.1 |
| Shinka: `programs` columns, the `attempt_log` table, attempt folders, `evo.num_generations`, unknown keys rejected, Headless calls serialized, environment stripped for `claude` | F | §10.5, §10.6, §17.2 |
| Pins behind the reference checkouts | F: pins moved to the checkouts | D20, §10.7, Appendix D |

---

## Appendix D. Reference implementations

The checkouts under `references/` are not committed (`.gitignore`). To recreate one, clone the upstream repository
and check out the pinned commit. `compat` (§10.7) installs OpenEvolve and ShinkaEvolve at these commits; LEVI and
LoongFlow are sources of ideas only, and nothing installs them.

| Project | Local checkout | Upstream | Pinned commit | Commit date | Licence | Used for |
|---|---|---|---|---|---|---|
| OpenEvolve | [`references/openevolve/`](references/openevolve/) | <https://github.com/algorithmicsuperintelligence/openevolve> | `e833158b1732a8cbad19eb1893212495ef9ff194` | 2026-12-11 | Apache-2.0 | Export, bridge and import (§10.2–10.4); v0 and v1 techniques (§14); comparable examples (§17.1) |
| ShinkaEvolve | [`references/ShinkaEvolve/`](references/ShinkaEvolve/) | <https://github.com/SakanaAI/ShinkaEvolve> | `9de6a24642f91367ed25af3b3b91619610bbe28d` | 2026-12-09 | Apache-2.0 | Export, shim and import (§10.5–10.6); v0 and v1 techniques (§14) |
| LEVI | [`references/levi/`](references/levi/) | <https://github.com/ttanv/levi> | `e992e30be9a53e9f779ea33af82df012325a346b` | 2026-12-06 | MIT | Diverse seeds, proposer tiers, CVT MAP-Elites, behaviour descriptors, proxy evaluation (§14) |
| LoongFlow | [`references/LoongFlow/`](references/LoongFlow/) | <https://github.com/baidu-baige/LoongFlow> | `945c78bc1554f8281aac40320b3599bd68d528d7` | 2026-04-09 | Apache-2.0 | Plan → execute → summarize, run notes, research injection (§14) |

Revision 2 pinned OpenEvolve `01cb16ad…` and ShinkaEvolve `d9d53e81…`; both are ancestors of the commits above (24
and 13 commits behind respectively).

**Not checked out** (cited for evidence, or integrated through a published interface):

| Source | Where | Used for |
|---|---|---|
| Headless upstream main `48168794274a237c040750bd1849cf4d57f23052` (2026-12-16; still reports 0.8.0) | <https://github.com/RobertTLange/headless-cli> (SDK under `python/`, CLI separate npm build) | Proposers (§7.3), bridge and shim (§10.3, §10.5); historical records retain their older versions |
| IBM QEC code discovery | <https://github.com/qiskit-community/qcode-discovery>; arXiv:2606.02418 | Appendix B.1, C |
| ADRS | <https://github.com/UCB-ADRS/ADRS>; arXiv:2510.06189 | Appendix B.1, C |
| GEAK-OpenEvolve | `AMD-AGI/GEAK-agent`, branch `geak-openevolve` (no longer available; a mirror is at <https://github.com/xiaofei-zheng/GEAK/tree/geak-openevolve>) | Appendix B.1 |
| PIKE | <https://github.com/pike-project/pike>; arXiv:2511.16964 | §8.2, §14 |
| SLDAgent | <https://github.com/linhaowei1/SLD>; arXiv:2507.21184 | §6.6, §17.1 |
| Quasi-Monte Carlo | <https://github.com/hockeyguy123/openevolve-star-discrepancy>; arXiv:2510.03650 | Appendix B.1 |
| Bijections | arXiv:2511.20987 | §6.6, §6.7 |
| GeoEvolve | arXiv:2509.21593 | §12.4 |
| DeepEvolve | <https://github.com/liugangcode/deepevolve>; arXiv:2510.06056 | §12.4 |
| AlphaEvolve | White paper arXiv:2506.13131; <https://deepmind.google/blog/alphaevolve-impact/>; Georgiev et al., arXiv:2511.02864 | §8.6, §12.4 |
| OpenEvolve blog | <https://algorithmicsuperintelligence.ai/blog/index.html> | Appendix B |

---

## Appendix E. Implementation review disposition

Findings of the review of the Phase 0 implementation (`evolve_implementation_review.md`, 2026-12-11). **F** = fixed
in the contract and the code, with a regression test; **N** = narrowed or documented; **G** = gated to a later phase.

| Finding | Disposition | Where |
|---|---|---|
| C1 A limit cancels leases and evaluations after `stop_grace` | F: limits drain, stops cancel; drain liveness (L5) model-checked | D21, §5.2, §5.4, §15 |
| C2 Evaluation budget exhaustion strands a leased packet and keeps issuing | F: issuance needs budget for every lease; an unaffordable submission resolves | §5.3, §5.6 |
| C3 Crashing candidates are `error`, retried, with no traceback; a crashing seed stops the run | F: the scorer decides; `{exec_log}`; only evaluator failures retried; `seed_error` only for evaluator failures | D22, §4.3, §6.2, §6.6 |
| C4 `[final]` inherits the development CPU limit, paths and stages | F: explicit inheritance; `cpu_seconds` from `final.timeout`; `final.execute_inputs` checked | §4.2, §5.6 |
| C5 A screened-out control fails validation | F | §6.7 |
| C6 Seeds and injections bypass protected regions | F: `candidate.protected` | §4.2, §4.5 |
| C7 Ignored files are not recorded | F: `ignored_files` | §4.5, §4.6 |
| C8 `verify` copies final private metrics into candidate rows | F: summary only | §4.6, §9 |
| C9 Reclaimed claims wait for `work` | F: orphaned claims; `tell` evaluates them; `pending_evaluations` | §5.2, §5.4, §4.6 |
| C10 `ask` dead-ends with `no_parent_available` | F: fall back to `fix` on the least-repaired seed | §8.2 |
| C11 Concurrent identical submissions and identical seeds are each evaluated | F | §8.4, §4.2 |
| C12 An out-of-memory kill is reported as a timeout | F: separate soft and hard CPU limits; `signal:<NAME>` | §4.3, §6.5 |
| C13 A published `exec_out/` stays read-only, so `rm -rf` cannot delete a run | F | §4.6, §6.5 |
| P1 Every event copies the whole run, including a growing usage list | F: field-level patches; usage documents | D24, §4.6 |
| P2 Every command replays and rewrites everything | F: cached state caught up from new events; copy-on-write transactions; appended projections | §5.5, §15 |
| P3 Launches poll the whole store | F: one claim row, at most four times a second | §5.4 |
| P4 Every launch re-hashes inputs, runs `--version` and copies inputs with fsync | F: stat-keyed cache; streamed, unsynced scratch copies; bind mounts under bubblewrap | §6.1, §6.5 |
| P5 `.best/` snapshots accumulate | F: current and previous kept | §5.5 |
| I1 Workspace reads can be redirected by a symlink race | F: descriptor-relative reads | §4.5 |
| I2 Cooperative launches inherit the operator's environment | F: frozen minimal environment, `pass_env` | D23, §4.3, §2.3 |
| I3 Executables are fingerprinted on the host `PATH`, not where they run | F | §6.1 |
| I4 The bubblewrap preflight does not test `--size` | F: same options as launches; 0.9.0 or later | §6.5 |
| I5 Installed libraries are outside the identity | N: documented, with the remedy | §6.1 |
| I6 Untrusted `exec_out` is published unchecked | F: checked before scoring (`fault`), cleaned before publication | §6.3, §6.5 |
| I7 The file-size limit is the artifact cap; address-space limits break some runtimes | F: `limits.file_bytes`; `memory_mb = 0` | §4.2 |
| M7 A fenced JSON reply becomes the content of a single-file candidate | F | §4.5 |
| M12 A missing `summary.md` fails the response | F: optional | §4.5 |
| Events are internal patches, not domain events | F: domain events emitted with each transaction; patches documented | §4.6 |
| The TLA+ stale-commit and worker-limit invariants are vacuous; `commits` is set, not incremented | F: stalled workers attempt commits; `Slots`; increments; mutation-checked | §15.3, `tla/` |
| The differential test resets the run status and never drives `tell` | F: stateful test over the real store (including drain, stop, extend, reclaim and stale commits), driving the same submission transition `tell` uses | §15.3 |
| The package lives inside asta-plugins, against D1 | N: until the first release; it moves before Phase 2 | D1, §19 |
| Development-machine paths (`/tmp/opencode`) in product code | F | — |
| `validate --adversarial`, the §17.1 tasks, the oracle-counting harness, other external languages, the Asta stub test, an independent model review | G: Phase 0 acceptance items, tracked in the evidence ledger | §16 |

## Appendix F. Phase 2 review disposition

Findings of the review of the Phase 2 implementation (2026-12-12), with what the fixes found. **F** = fixed in the
contract and the code, with a regression test; **N** = narrowed or documented.

| Finding | Disposition | Where |
|---|---|---|
| Contained CLI attempts pass `--docker-arg=--name=…`, which Headless rejects (exit 2), so every packet fails | F: two arguments; the fake rejects the `=` form; preflight prints the command with the attempt's container arguments | §7.3 |
| The SDK merges `os.environ` into the filtered environment, so contained agents receive other credentials | F: the disposable worker replaces its environment; a test checks the names Headless receives | §7.3 |
| Each 10 s heartbeat adds a whole lease, so a dead runner's lease lasts days | F: renewal sets a floor (max(current, now + by)); the runner renews at half a lease; reference model updated | §5.6, §7.3 |
| Any runner error, including one oversized slot, stops the run for good as `operator` | F: oversized slots are skipped, 10 in a row exit 12; other failures leave the run as a crash would (`runner_failed`) | §4.4, §5.6 |
| The worker's 2 s SIGTERM grace equals the SDK's, orphaning Headless when an agent ignores SIGTERM | F: 5 s | §7.3 |
| `run` silently turns an in-session run into OpenCode with an unpinned model and no cost threshold, and rewrites `run.toml` | F: `--proposer` required; a cost threshold or `--no-cost-limit`; `proposer.toml`; preflight history; the resolved model printed | §4.6, §5.3, §5.6 |
| Cost reported under a basis outside `cost_bases` never counts, silently | F: a `status` warning | §5.3 |
| OpenCode authentication staging copies `.config/opencode/auth.json`, which OpenCode does not read | F: v1's `.local/share/opencode/auth.json`, seeded by the Headless fork; N: v2's database login is not portable | §7.3 |
| OpenCode v2's background service ignores the read-only permissions Headless supplies, and v2 rejects `--variant` | F (Headless fork 0.7.1): `--standalone`, v2 permissions and policies, `model#variant`; preflight refuses OpenCode v2 without the `opencode-v2` capability | §7.3 |
| `self-check` gates on the run's current profile; packet and subagent prompt disagree on who runs it | F: the packet's own profile; one instruction (`asta evolve self-check <run> <id>`) | §7.2 |
| Staging sidecars are never removed; managed message responses are stored twice; Docker is called after clean exits | F | §4.6 |
| The local `asta evolve` install is a snapshot that is never refreshed; its comment contradicts the code | F: a missing tool is installed editable from the checkout | §12 |

## Appendix G. Phase 3 review disposition

Findings of the review of the Phase 3 implementation (2026-12-13). **F** = fixed in the contract and the code, with a
regression test; **N** = narrowed or documented.

| Finding | Disposition | Where |
|---|---|---|
| Shinka island copies corrupt imported lineage (a copy became the seed; two packets for one generation) | F: `search.islands` → `db.num_islands`; copies dropped and parents mapped back; ≥ 2-island round trip | §10.1, §10.5, §10.6, §10.7 |
| The shim gives Claude/Codex `--output-schema`, so Shinka cannot apply their answers | F: no schema in the shim; argv tests per agent | §10.5 |
| Shinka kills the shim before Headless times out, orphaning Headless and blocking later calls | F: Shinka timeout = T + 305 s; Headless in its own session, SIGTERM → 5 s → SIGKILL, named containers; deadline refusal | §10.5 |
| Shinka import: non-ranking outcomes as `invalid`; `history_complete` with gaps; generations without usage free; patch failures as `error`; symlinked reads; partial runs | F: stored evaluations decide; gap, route and usage checks; `missing` records; failure classes; safe reads; atomic build | §10.6 |
| The shim accepts unpinned models and has no cost gate; Shinka strips evaluator credentials | F: pinned route only; export refuses without a threshold or `--no-cost-limit`; `eval_env_passthrough` from `pass_env` | §10.1, §10.5 |
| `--mo-features` makes pinned OpenEvolve reject every child that is not ranked | F: worst-bound placeholders, ignored on import | §10.1, §10.2 |
| Proposers never see the objectives; derived task texts are stale | F: an `Objectives` section in packets and the exported task message; rewritten `task.md` | §4.4, §8.6, §17.1 |
| Both multi-objective tasks were never run end to end | F: a no-model end-to-end test through `finalize --front` and replay | §16 3.5 |
| `N_PARAMS += 11` under-reports the fitted parameters | F: one literal binding; the harness fits the declared count | §17.1 |
| Instance direction, `on_front`, lexicographic levels, the front-inspiration slot, `--k` with `--front`, stale front selection, hypervolume cost | F | §4.6, §6.2, §8.6, §9 |
| Evaluator usage lost when `eval-once` fails or is killed | F: a usage row on every path; `evaluator.timeout` = worst case + 60 s | §10.2 |
| OpenEvolve export, bridge and Shinka export spend without a threshold | F: exit 7 without `cost_usd > 0` or `--no-cost-limit` | §10.2, §10.5 |
| Reported usage without a cost was counted as known | F: unknown cost (`unknown_cost`) | §5.3 |
| Periodic notes never run at concurrency ≥ 2; failed auxiliary calls or Ctrl-C during one end the runner as `runner_failed` | F: issuance pauses while a summary is due; `auxiliary_failed`; an interrupt is an operator stop | §14 |
| Diverse-seed failures abort `start`; generated seeds look like operator seeds | F: recorded and skipped; seed provenance; preflight before the run exists | §14 |
| MAP-Elites with an unreported descriptor metric empties every island | F: v0 placement for unplaced candidates, with a warning | §14 |
| Immediate repair unbounded per lineage; `explore` without `after` crashes `ask`; `explore` lacks archive summaries | F: N per root failure; `after` required; explore renders the latest summary and needs notes | §4.4, §14 |
| Cost-aware UCB mixes units, treats unpriced usage as free, ignores in-flight packets | F: binary reward, one effort unit, unknown effort never free, virtual pulls | §14 |
| `configure` skips base keys with tiers; a tier can weaken the profile; conflicting switches accepted; tiers inherit another agent's prompt limit | F | §14 |
| Promotion decisions not recomputable and mislabelled; dedup compares with the oldest twin; route records bloated; notes not linked to attempts | F: `promotion_decided`, `not_promoted`; best twin; route only; note attempt | §4.6, §14 |
| Adoption ignores the pre-registered task scope; front inspirations judged by the Pareto rule | F: explicit task lists; a separate either-task rule | §17.4 |
| Interrupted cells unmeasured once a threshold or unknown usage is hit | F: existing cells are always measured | §17.2 |
| Arms can change the evaluator; the ensemble arm cannot be expressed | F: switch allowlist; equal scoring identity | §17.2 |
| Judge prompt injection; the 3.6 negative control never reached the judge; malformed answers retried as `error`; judge timeout equals the scorer's | F: JSON-encoded submission; traps; `invalid`; margins; SIGTERM first. Live validation: seed accepted ×3, three traps rejected by the judge | §6.6 |
| The no-tools wrapper can attach to a server it does not own and loads the operator's plugins, MCP servers and instructions | F: own authenticated server, verified sources, empty configuration directory, deny policies; exit 86 | §7.3 |
| "Model unavailable" recorded as free for any agent | F: only the wrapper's exit 86 with missing usage | §6.6 |
| k-module target never drawn per replicate | F | §17.1 |
| Final matrix: report written per cell; reruns possible from another directory | F: in-progress name; global ledger | §17.5 |
| Effort mixes judge tokens; vacuous `true` aggregates; survivorship; references below achieved values | F | §17.3, §17.4 |
| The publisher hardcodes figures and writes to recorded runs | F: reads the campaign's records; read-only measurement | — |
| `promotion` cannot be benchmarked (no §17.1 task has a screening stage) | N: recorded in `benchmarks/techniques.json` | §17.1 |
| The first development campaign was interrupted with unknown spend | N: superseded by a fresh campaign under a new $30 authorization | `docs/phase3.md` |

## Appendix H. Phase 3 development matrix disposition

Findings of the revision-6 development matrix (2026-12-13) and of the revision-7 checks and calibration pilots that
followed. **F** = fixed in the contract and the code, with a regression test; **N** = narrowed, documented or left
open. Evidence is in `benchmarks/packet-fix-check/`, `benchmarks/packet-fix-control/` and `benchmarks/calibration/`.

| Finding | Disposition | Where |
|---|---|---|
| Native packets showed the secondary parent and the inspirations as bare code, without scores; on `k-module` the native arm could not use the clue a zero-scoring program carries | F: every shown candidate's score, outcome, visible metrics and feedback (`evaluations.md`; inline next to the code); scores in `packet.json` | §4.4 |
| Two of ten proposals per arm were exact duplicates | F: the contract line says a copy of an evaluated candidate is a duplicate and uses up the proposal | §4.4 |
| Three single-objective tasks saturated (π ≥ 0.999 in 10 proposals); `circle-packing-26` reproduced the published best-known value; the prompt task's seed scored accuracy 1; `k-module` (625 combinations) was noisy | F: harder development tasks, replaced before any technique data | §17.1, §17.4 |
| The single-objective rule could not be met on these tasks | F: new pre-registered task lists; a calibration pilot with a band for the baseline (π 0.2–0.8); AUC as a pre-registered secondary measure, reported and never decisive | §17.3, §17.4 |
| A native run that reached the task's `target` drained early and was recorded as `incomplete`, which would make its task ineligible | F: it counts as complete, its curve carried forward (`stopped_at_target`); the publisher reclassifies older rows | §17.3 |
| Drawn targets were tied to the name `k-module` | F: any task with `draw-target.py`, evaluated contained in every arm | §17.1 |
| Wall time had to be reconstructed from file times | F: each row records `started` and `wall_seconds` | §17.2 |
| The classifier answer contract invalidated a repeat when the label count was off by one or two (10 of 33 repeats in the first pilot, and with them the seed) | F: labels keyed by message id; unanswered messages count as wrong | §17.1 |
| The prompt task's inputs reached the classifier in label blocks, so it could read a label off its neighbours (revision 6 and the first revision-7 data) | F: both sets ordered by message id; dataset version 3 | §17.1 |
| The weaker classifier sometimes closes one brace too many | F: the classifier takes the first complete JSON object; the judge stays strict | §17.1, §6.6 |
| One prompt measured 0.897 and 0.925 in two runs at 120 messages | F: 240 development messages | §17.1 |
| `symbolic-regression-extrapolation` saturated on the linear NMSE scale (π 0.97–0.98, NMSE 0.008–0.018 against 0.001 for the true laws) | F: score log10 of the NMSE; reference the generating laws (best-known) | §17.1 |
| `circle-packing-rect-32` saturated: π 1.0000001 by the fourth native proposal; OpenEvolve's first child also reached the reference | F: kept unchanged as a smoke and comparison task; `strip-packing-75` takes its adoption slot. An offline screen of n = 48–128 found no n where the pilot's program lands in the band against a fair seed: one local optimization from a grid already reaches π 0.87–0.93 | §17.1, §19 |
| `strip-packing-50` saturated too: π 0.97 by the seventh Sol proposal (0.72 after the first); offline proxies written in the circle-packing pilot's style had predicted 0.36–0.53, and its reference search was weaker than the proposer's program | F: `strip-packing-75`, sized with the proposer's own best program as the proxy (median π 0.43) and a stronger reference search | §17.1 |
| Tiers and models were refused at `start`, before `run` makes the proposer Headless, so every tier, ensemble, UCB and island-model arm would have failed | F: only an explicitly non-Headless proposer refuses them | §14 |
| A stopped campaign's OpenEvolve bridge waited for its calls in flight and kept dispatching while its watched process was gone; one call kept billing after the stop | F: the bridge cancels calls in flight on a stop and checks the watched process before each dispatch; `run.sh` stops it before `import` | §7.3, §10.3, §10.4 |
| The research trigger only reported `research_due`; nothing acted on it in an unattended `run`, so it could not be benchmarked | F: the runner runs a research step (query call, Asta literature search, note call), counting the search as effort | §5.3, §7.5, §14 |
| `promotion` could not be benchmarked: no development task had a screening stage | F: `prompt-classification-12` screens on 60 messages before classifying all 240 | §17.1 |
| `behavior-dedup` acted only on circle packing: no other development task reported a behaviour fingerprint | F: `k-module-6x6` (the configuration) and `symbolic-regression-extrapolation` (rounded predictions) report one; repeat-dependent tasks (`function-minimization-10d`, the prompt task) cannot | §17.1 |
| A `proposer.models` entry required `agent`, which arms may not set, so the ensemble, island-model and UCB-over-models arms could not be expressed | F: the agent defaults to the base proposer's, as for tiers | §14 |
| `parsimonious-regression-extrapolation` kept a linear NMSE objective, which normalizes every reasonable fit to almost 1 | F: `log_nmse`, bounds [−4, 0] | §17.1 |
| The packet fix was checked on `k-module` (4 × 5), 5 replicates, the targets of the earlier matrix | Paired against a pre-fix control: median π gain +0.5 (90% interval [0.33, 1.0], all five positive); AUC +0.175; tokens per proposal ×1.08. Exploratory: not a technique decision | `benchmarks/packet-fix-*` |

**Calibration pilots** (one replicate, 10 proposals, `github-copilot/gpt-6.1-sol` high; π of the baseline, core v0
in message mode, with OpenEvolve and Shinka as context):

| Task | Baseline π | Other arms | Status |
|---|---:|---|---|
| `function-minimization-10d` | 0.70 | 0.66, 0.79 | in band |
| `k-module-6x6` | 0.60 | 0.20, 0.40 | in band |
| `symbolic-regression-extrapolation` (log score) | 0.56 | linear-scale pilot recomputed on the log scale: 0.55, 0.53 | in band |
| `prompt-classification-12` (240 shuffled messages) | 0.37; 0.32 with the screening stage | — | in band |
| `circle-packing-rect-32` | 1.00 | OpenEvolve reached the reference with its first child | above band; smoke and comparison task |
| `strip-packing-50` | 0.97 (0.72 after one proposal) | OpenEvolve 0.84 | above band; replaced by `strip-packing-75` |
| `strip-packing-75` | 0.45 | OpenEvolve 0.39 | in band |
| `budgeted-minimization-10d` (context) | 0.86 | 0.84, 0.91; hypervolume 0.75–0.83 | — |
| `parsimonious-regression-extrapolation` (context; linear-scale pilot) | 0.17 | 0.36, 0.38; hypervolume 0.63–0.70 | — |

**Luna calibration** (context; `github-copilot/gpt-6-luna` high, one replicate; π for core v0, OpenEvolve and Shinka;
$1.03 for 23 cells, 1–25 min each):

| Task | Core v0 | OpenEvolve | Shinka |
|---|---:|---:|---:|
| `strip-packing-50` | 0.47 | 0.17 | 0.73 |
| `function-minimization-10d` | 0.49 | 0.44 | 0.36 |
| `symbolic-regression-extrapolation` | 0.06 | 0.00 | 0.09 |
| `prompt-classification-12` | 0.10 | 0.22 | — |
| `k-module-6x6` | 0.60 | 0.20 | 0.20 |
| `circle-packing-rect-32` (smoke) | 0.92 | 0.88 | 0.97 |
| `budgeted-minimization-10d` (hypervolume) | 0.71 | 0.62 | 0.72 |
| `parsimonious-regression-extrapolation` (hypervolume) | 0.14 | 0.12 | 0.13 |

Luna is weaker on the regression tasks, as expected; Sol sets the band.

**Sol feature-default study & follow-up (2026-12-21, $175 authorized cap; $136.09 observed, 0 unknown usage):**

| Finding | Disposition | Where |
|---|---|---|
| Hardcoded `STEP_SECONDS = 900` timed out 7 `diverse-seeds` cells during `start` (`strip-packing-75` `ff-16`; `prompt-classification-12` `ff-09, 10, 12, 13, 14, 15`) even with `timeout_seconds = 5400` | F: `start_timeout_seconds(config, cell_timeout)` derives `start`'s limit from seed count, evaluation plan and auxiliary call bounds, bounded by `timeout_seconds` | `benchmark.py`, `test_benchmark.py` |
| `promotion` (`evaluate.promote`) lowered `valid_rate` by `-0.329` because validly-screened `not_promoted` candidates were counted as invalid | F: `_valid_proposal` counts validly-screened `not_promoted` candidates in `valid_rate` while leaving ranking (`fitness = None`), `best` and archive unchanged | `benchmark.py`, `test_benchmark.py` |
| 185/192 Sol cells completed (8 h 20 m); formal verdicts keep `pareto-selection` off, `front-inspirations` on, `map-elites-cells` not recommended; partial OLS shows no individual v1 feature passing adoption; 3-replicate cross-engine comparison (`v0` vs OpenEvolve vs Shinka) completed 100% | N: all v0 defaults remain unchanged; Luna context campaign skipped to stay within 8–10 h | §17.6, `.asta/evolve/feature-study-20261220/` |
| All-on arm `ff-16` (1 replicate) ranked high in mean π (`0.822`) while spending 1.24×–2.29× cost (`diverse-seeds`); main-effects OLS cannot separate joint synergy from extra compute | N (planned follow-up, unauthorized): 45-cell exploratory bundle check (`v0` 10p vs `v0-compute-matched` 13p vs `bundle-all` 10p × 5 adoption tasks × 3 replicates, ~2 h, ~$30) | §17.6 |
