# universal-evolve: normative specification

Generated from revision 8 of the implementation plan, sections 4–10.
Contract text is verbatim; repository-relative reference links resolve to the supported immutable pins.
Source SHA-256: `9732c68d85bc51a74874704eb990be3fbc0cbbae30f06d7a1067b21cb5536904`.

**This specification is the target contract, not a claim that every
capability or evidence obligation has been implemented.** See
[evidence.md](evidence.md) for the current milestone, known defects and
release blockers. Section references (§2, §15, Appendix E) point into the plan.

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
| `model-discovery` | split | For discovering laws and models from data (SLDAgent; see [`references/openevolve/examples/sldbench/`](https://github.com/algorithmicsuperintelligence/openevolve/tree/e833158b1732a8cbad19eb1893212495ef9ff194/examples/sldbench/)). The candidate `law.py` defines `expression(X, theta)` and `fit(X, y) -> theta`. `execute` calls `fit` on the fit split under a time limit and writes predictions; `score` computes the error on a split that **tests extrapolation**, not a random one, and returns per-group `instances`. The held-out final is a disjoint regime |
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
  [`background_blur`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/examples/background_blur/evaluator.py) gates on SSIM before scoring speed,
  and its [`r_robust_regression`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/examples/r_robust_regression/evaluator.py) shows what goes
  wrong otherwise: averaging lower-is-better errors into the score rewarded larger errors (OpenEvolve issue #631).
- **Timing tasks** measure the reference in the same launch and score the ratio, so host drift cancels
  ([`ml_accelerated_solvers`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/examples/ml_accelerated_solvers/evaluator.py) scores the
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
| Several seeds (`candidate.seeds`) | Yes | `database.island_initial_programs` (seed *i* → island *i*; island 0 holds the primary seed and must be `null` there); `num_islands` is raised to seeds + 1 when needed, which `export.json` records ([`config.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/config.py), `validate_island_initial_programs`) | **Rejected** (`shinka_run` takes one initial program) |
| Injections and notes | Yes | Not exported (native loop only) | Same |
| Multi-objective tasks | Yes (§8.6) | The engine's combined score is `combined_score`, and the objectives are `task_<name>` metrics. `--mo-features` also makes the objectives MAP-Elites `feature_dimensions`, the pattern of OpenEvolve's [`background_blur`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/examples/background_blur/README.md) example; a child that is not ranked then carries each objective's worst bound as a placeholder, which `import` ignores. The front, front inspirations and Pareto selection are **not preserved**; `import` recomputes the front | The combined score is `combined_score` and the objectives are `public` metrics. `--mo-features` is **rejected**. The front is not preserved; `import` recomputes it |
| `instances`, `fingerprint`, `products` | Yes | `instances` as visible `task_` metrics when few (≤ 16); fingerprints and products are not exported, so imported runs have no catalogue | Same |
| Budget units | §5.3 | `max_iterations` = proposals; no evaluation budget (documented) | `num_generations` = proposals + 1, because Shinka counts the seed as generation 0; resampling recorded (§17) |
| Islands | §8 | `num_islands` from `search.islands` | `db.num_islands` from `search.islands`; Shinka's island copies are dropped on `import` |
| Cost threshold and provenance | §5.3 | Bridge usage, with full provenance | **Financial fidelity unsupported** natively. The export refuses a Headless proposer without `cost_usd > 0` unless `--no-cost-limit`; the shim (§10.5) enforces the threshold and records provenance in a sidecar; Shinka's own cost cap is not mapped from `cost_usd` |
| Billing policy | §7.3 | Enforced by the bridge | Enforced by the shim. Claude with `billing = "api"` is rejected, because Shinka removes `ANTHROPIC_API_KEY` before calling the shim |
| History completeness | Complete | Complete only with the evolution trace and its failures file, and with the embedding novelty check off (§10.4) | Complete only when every generation 1..N has a program or a recorded failure, every call is joined to the sidecar, every generation used the pinned route, and every output file was read safely (§10.6) |
| Resumable after import | — | No | No |

### 10.2 `export --to openevolve`

All OpenEvolve paths below are relative to [`references/openevolve/`](https://github.com/algorithmicsuperintelligence/openevolve/tree/e833158b1732a8cbad19eb1893212495ef9ff194/), at the pinned commit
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
    `is_failed_evaluation` ([`openevolve/utils/metrics_utils.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/utils/metrics_utils.py))
    treats any non-numeric `error` value as a failure, and `ProgramDatabase._program_rank_key`
    ([`openevolve/database.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/database.py)) ranks failures below every valid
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
- `config.yaml`, with only keys OpenEvolve's dataclasses define ([`openevolve/config.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/config.py)):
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
  [`openevolve/llm/openai.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/llm/openai.py)), plus the bridge.
- `claude_code`, `copilot_cli` or `codex_app_server`: OpenEvolve's own providers
  ([`openevolve/llm/ensemble.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/llm/ensemble.py)). Usage provenance is unavailable,
  which is recorded. An unknown provider name silently falls back to `openai`, so the exporter checks the name.
- `openai`: an OpenAI-compatible endpoint.

### 10.3 `bridge openevolve <output-dir>`

- **Queue** (manual mode, [`openevolve/controller.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/controller.py) and
  [`openevolve/llm/openai.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/llm/openai.py)):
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
  (`evolution_trace_failures.jsonl`; [`openevolve/evolution_trace.py`](https://github.com/algorithmicsuperintelligence/openevolve/blob/e833158b1732a8cbad19eb1893212495ef9ff194/openevolve/evolution_trace.py)).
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

All Shinka paths below are relative to [`references/ShinkaEvolve/`](https://github.com/SakanaAI/ShinkaEvolve/tree/9de6a24642f91367ed25af3b3b91619610bbe28d/), at the pinned commit
(Appendix D).

**Generated files:**

- `initial.<ext>`. The extension must be in `SUPPORTED_INITIAL_EXTENSIONS`
  ([`shinka/cli/run.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/cli/run.py)). Shinka's Python API also accepts Markdown
  candidates, but `shinka_run` does not, and the exporter only targets `shinka_run`.
- A **self-contained** `evaluate.py`. Shinka copies it into the results directory and runs it there as
  `python evaluate.py --program_path P --results_dir D` without setting a working directory
  ([`shinka/core/async_runner.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/core/async_runner.py),
  [`shinka/launch/scheduler.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/launch/scheduler.py)), so imports of sibling files
  would break. It uses absolute paths and calls `universal-evolve eval-once` for the full §6 plan. It writes
  ([`shinka/core/wrap_eval.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/core/wrap_eval.py)):
  - `metrics.json`: `combined_score` (fitness, or 0.0 when not ranked), `public` (visible metrics with the `task_`
    prefix), `private` (empty), and `text_feedback`;
  - `correct.json`: `{"correct": <ranked>, "error": <reason or null>}`. `correct` must be a JSON boolean, and the
    script exits 0 whenever it wrote both files (Shinka rejects a non-zero exit with `correct: true`).
- `shinka.yaml`, in the `evo`/`db`/`job` sections that `shinka_run` reads; it rejects unknown keys
  ([`shinka/cli/run_config.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/cli/run_config.py)):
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
[`shinka/llm/providers/headless.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/llm/providers/headless.py): it writes each prompt
to `<results_dir>/headless_prompts/prompt_<hex>.md`, and for the `claude` agent it removes `ANTHROPIC_API_KEY` and
`CLAUDE_CODE_OAUTH_TOKEN` from the environment. The shim's preflight therefore checks that subscription
authentication works without them. Shinka serializes Headless calls behind a process-wide lock, so Headless
proposals run one at a time even though API-model proposals run concurrently (`max_proposal_jobs`).

Shinka copies each prompt into its attempt folder as `headless_prompt.md`, so `import` can join the sidecar to
generations.

### 10.6 `import --from shinkaevolve`

- **Reads** ([`shinka/database/dbase.py`](https://github.com/SakanaAI/ShinkaEvolve/blob/9de6a24642f91367ed25af3b3b91619610bbe28d/shinka/database/dbase.py)):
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
