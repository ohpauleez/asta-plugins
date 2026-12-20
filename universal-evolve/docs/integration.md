# Integration guide

There are three ways to integrate with `universal-evolve`:

1. **Produce tasks:** write an `evolve.toml` and an evaluator.
2. **Drive a search:** act as the orchestrator or proposer through `ask` and `tell`, notes and injections.
3. **Consume results:** use the read commands and the open record.

The engine is independent of Asta. Call `universal-evolve` directly, or the fork's `asta evolve` local-development
passthrough. No hosted engine tag exists yet; install the local package or set `ASTA_EVOLVE_SOURCE` to its checkout.
The normative contract is [spec.md](spec.md). This guide describes what the
current build does.

## Native unattended proposer

Set `[proposer] kind = "headless"` (agent/model/effort, message/files mode, profile, billing, timeout and
concurrency), or `kind = "command"` with an argv containing `{workspace}` and optionally `usage_file`.
Use `start`, then `run`. The runner holds `run.lock`, but other processes may ask/tell/status normally.

- **Explicit choices.** A run started in-session needs `run --proposer`. A Headless run needs `budget.cost_usd > 0`
  or `--no-cost-limit`. Before the first call, `run` prints the agent, resolved model and limits on stderr.
- **Records.** The effective proposer goes to `proposer.toml`; `run.toml` stays as frozen at `start`. Each `run`
  appends its preflight to the run's history.
- **Attempts.** Every attempt is counted before a registration-gated physical call. SDK and CLI use the same
  Headless mapping. Named containers and registered process groups are killed on stop, timeout and recovery; a
  cancelled worker gets 5 s to let the SDK end Headless's own process group. Calls may repeat after a crash;
  neither proposal nor attempt budget is refunded. Raw responses and usage are published under `attempts/a-*/`.
- **Leases.** While a call runs, the runner renews its lease when less than half is left. Renewal sets a floor
  and never stacks, so a dead runner's leases expire within one lease period.
- **Failures.** A packet too large for the agent's prompt is skipped; 10 in a row exit 12. Any other runner
  failure (not a limit, the cost threshold or an operator stop) cancels the running calls, which stay counted,
  records `runner_failed` and exits non-zero. The run stays as a crash would leave it, so `run` resumes it. With a
  cost threshold, those cancelled calls have unknown cost, so `unknown_cost = "stop"` may still stop the run.

Headless files/cooperative requires explicit `--trust-local`. Contained Headless requires a working Docker
interface (a compatible Podman service/client is usable); no fallback. A contained worker runs with only a filtered
environment: the operator's other credentials and harness variables never reach Headless. Only named
authentication files are staged, not host plugins/settings or OpenCode's session database. Pinned upstream does not
seed OpenCode's `auth.json`; ephemeral container authentication needs supported API-key variables. With an explicit
digest-pinned `docker_image`, preflight probes the actual image's native version, never the host's. Otherwise the
default image's version is unverified and cannot establish OpenCode v2 acceptance.

OpenCode needs the [pinned upstream main build](headless.md), not released 0.8.0 (which reports the same version).
Preflight checks the printed command and policies, not fork markers. Binary replacement uses `OPENCODE_CLI_BIN`;
local execution containment uses `HEADLESS_EXEC_WRAPPER`, a distinct command-prefix API that cannot combine with
Docker. Obsolete `HEADLESS_AGENT_BIN` fails rather than being ignored. Read-only is not tool-free or host isolation,
and higher-precedence configuration can override inline policies.

`tell` stores its safely read raw response in `submissions/s-*/`, with the path and candidate-style byte hash
on the packet, before protected-region restoration. A managed message response is already published with its
attempt, so the packet's `submission` names that attempt instead of a copy. In-session physical calls are still
unknown and are reported as incomplete histories; raw submissions alone do not justify a complete-history claim.

---

## 1. Write a task

### 1.1 Start from a scaffold

```sh
universal-evolve init TASK --template python-function
universal-evolve init TASK --template external --language rust   # c (default), rust, go or java
universal-evolve init TASK --template model-discovery
universal-evolve init TASK --template prompt
```

A scaffold contains:

- `evolve.toml`;
- `task.md`, the description shown to proposers;
- `seed/`, the first candidate;
- `negative/`, a control that should fail;
- `eval/`, the development evaluator;
- `final/eval/`, a held-out evaluator.

The scaffolds are small synthetic tasks that exercise the wiring. They are not benchmarks. For complete tasks with
controls and traps, see [examples/](../examples/README.md). The `prompt` scaffold cannot make model calls until you
set a pinned model and `UE_AUTHORIZE_MODEL_CALLS=true` in its `env`.

**The split templates:**

| Template | `execute` | `score` |
|---|---|---|
| `python-function`, `model-discovery` | The shared harness (`execute.py`, `worker.py`) runs the candidate in a child `python -I` process and talks to it over a private pipe. Oracle calls come back to the harness, which answers and counts them | The shared `score.py` rebuilds the cases from the seed and passes the outputs to your `judge.py` |
| `external` | Builds the program offline with the steps in `eval/build.json`, then feeds it the inputs on stdin | Recomputes the reference from the same seeded inputs |

For the shared harness, you write two files:

- `eval/problem.py`, which execute and score share, and which the candidate can read:
  - `CANDIDATE`, the file the child imports;
  - `cases(seed, regime)`, the cases; only `case["input"]` reaches the candidate;
  - `call(candidate, input, oracle, rng)`, which runs in the child;
  - optionally `oracle(case, args)`, answered in the parent and counted; `MAX_CALLS` and `CASE_SECONDS` per case;
    and `REQUIRES`, modules whose absence is an environment failure rather than the candidate's.
- `eval/judge.py`, which only score sees: `score(cases, records)` returns the `result.json` fields.

The child gets no `EVOLVE_*` variables, and the harness makes itself undumpable, so the candidate cannot read the
seed from `/proc`. It can still read `problem.py`: derive hidden parameters from the seed, never from constants.
Either harness exits 3 when the environment lacks something (a compiler, or a module in `REQUIRES`); the scorer then
fails too, so the launch is an evaluator `error` and is retried, instead of the candidate being judged.

### 1.2 A minimal `evolve.toml`

```toml
schema = "universal-evolve/task/1"

[task]
name = "sort-speed"                 # kebab-case
description = "task.md"
objective = "minimize"              # or "maximize"

[candidate]
kind = "file"                       # "file", "files" (up to 64 paths) or "prompt"
root = "seed"                       # directory holding the first seed
paths = ["solution.py"]
language = "python"                 # sets the comment prefix for EVOLVE-BLOCK markers
# editable = "evolve-block"         # the default; "whole" makes the entire file editable
# seeds = ["seeds/published"]       # more seed directories, at most 16

[evaluate]
execute = ["python3", "-I", "{task}/eval/execute.py"]   # runs the candidate
score = ["python3", "-I", "{task}/eval/score.py"]       # trusted; never runs candidate code
inputs = ["eval/*.py", "data/dev.json"]                  # every file evaluation depends on
execute_inputs = ["eval/execute.py", "eval/worker.py"]  # the only inputs execute can see
timeout = "30s"

[final]
dir = "/srv/evolve/sort-speed-final"   # outside the task directory; absolute paths are allowed
kind = "heldout"                        # or "verify"
dataset_version = "v1"
execute = ["python3", "-I", "{task}/eval/execute.py"]
score = ["python3", "-I", "{task}/eval/score.py"]
inputs = ["eval/*.py", "data/final.json"]
execute_inputs = ["eval/execute.py", "eval/worker.py"]
timeout = "5m"                          # limits.cpu_seconds follows: 2 x 5m

[budget]
proposals = 50
evaluations = 200
```

**Configuration is must-understand.** Unknown or misspelled keys, wrong types, values out of range, missing
thresholds and reserved environment names are all errors. Integers must be TOML integers: `3`, not `3.0`.
`universal-evolve schema task` prints the full schema.

**Editable regions.** With `editable = "evolve-block"`, each candidate file needs at least one pair of marker
lines, such as `# EVOLVE-BLOCK-START` and `# EVOLVE-BLOCK-END`. Everything outside the pairs is protected. If a
proposal changes protected bytes, the engine restores them; with `search.outside_edits = "reject"` it rejects the
proposal instead.

**Several seeds** must share the primary seed's protected bytes, because those bytes usually hold the interface or
harness that every candidate must keep. `start` refuses seeds that differ. If your seeds legitimately differ (for
example, published programs with their own harness code), set `candidate.protected = "per-seed"`. A seed identical
to an earlier one is recorded as a duplicate and not evaluated.

### 1.3 Tables beyond the plan's field inventory

These tables are implemented, and are validated like the rest of the file:

| Table | Keys (default) |
|---|---|
| `[evaluation]` | `profile` (`cooperative`), `runtime` (`bwrap`, `podman` or `docker`; the default is the first one available), `cleanup` (`process-group`, or `systemd-scope`), `claim_ttl` (`60s`), `environment` (frozen at `start`), `pass_env` (`[]`) |
| `[search]` | `islands` (3), `island_capacity` (20), `migration_interval` (25), `alpha` (1.0), `epsilon` (0.1), `inspirations` (3), `repair_pool_size` (10), `repair_attempts` (2), `operators` (`{diff = 0.55, rewrite = 0.25, crossover = 0.1, fix = 0.1}`), `outside_edits` (`restore`), `feedback_max_chars` (4,000), `research` (off; `after = N` turns on research steps, §2.4; also `max_steps` (2), `command`, `mode` (`fast`), `timeout` (`300s`)), `front_capacity` (64), `front_inspirations` (true; multi-objective tasks only), `selection` (`scalar`; `pareto` needs `[[objectives]]`). Experimental technique switches, all off by default: `init`, `repair`, `explore` (needs `notes.interval`), `bandit`, `island_models`, `preset`, `notes`, `dedup`, `archive` |
| `[proposer]` | `kind` (`in-session`, `headless` or `command`), `profile`, `mode`, `agent`, `model`, `effort`, `billing`, `timeout`, `concurrency`, `max_prompt_bytes` (0: the agent's matrix limit; 120,000 for packets otherwise). Headless only: `[[proposer.models]]` and `[[proposer.tiers]]` (a tier may not weaken the profile) |

### 1.4 Evaluators

**Split mode is preferred whenever candidates run code.**

- `execute` runs the candidate and writes untrusted output to `{exec_out}`. It can see only:
  - `{candidate}`, a read-only snapshot;
  - `{exec_out}` and `{scratch}`;
  - the `execute_inputs` files under `{task}`.
- `score` is trusted. It never imports or runs the candidate. It receives:
  - `{exec_out}`, after the engine has checked it holds only plain files within `limits.artifacts_bytes`;
  - every `inputs` file under `{task}`;
  - `EVOLVE_EXECUTE_STATUS`: `ok`, `exit:N`, `signal:NAME` or `timeout`;
  - `{exec_log}`: a file with the last 16 KiB of `execute`'s stderr.

  It writes `{out}/result.json`:

  ```json
  {"schema": "universal-evolve/result/1", "valid": true, "score": 0.75,
   "gates": {"correct": true}, "metrics": {"runtime_ms": 12},
   "private": {"diagnostic": 9}, "feedback": "Keep the interface."}
  ```

  `fingerprint`, `instances`, `products`, `artifacts` and `usage` are optional; see spec §4.3.

**Single mode** has one `command`, which both runs and scores the candidate. Scoring integrity is then the
evaluator author's responsibility, even under the contained profile.

Every placeholder also exists as an environment variable: `{candidate}` is `EVOLVE_CANDIDATE`, and so on.

### 1.5 How failures are judged

**The scorer decides validity, even when `execute` failed.** A candidate that crashes should come back as
`valid: false`, with the reason in `feedback`; the `fix` operator then sees it. The scaffolds' scorers copy the end
of `{exec_log}` into the feedback, with host paths rewritten to `candidate/`, `task/` and so on. Do the same only if
`execute` can read nothing that proposers must not see, because the candidate controls that text.

| What happened | Launch outcome | Candidate outcome | Retried? |
|---|---|---|---|
| The scorer returned `valid: false`, or a gate failed | `ok-invalid` | `invalid` | No |
| The candidate ran out of time or CPU | `timeout` | `timeout` | No |
| The candidate rewrote its own files, or left links, special files or too much output in `{exec_out}` | `fault` | `invalid`, with engine feedback | No |
| The evaluator crashed or timed out, `result.json` is missing or malformed, or the engine hit an I/O error | `error` | `error` | Yes, `infra_retries` times |
| A stop or a reclaim killed it | `cancelled` | `cancelled` | No |

A seed that crashes, hangs or is invalid joins the repair pool. Only an evaluator failure on a seed stops the run
(`seed_error`). In single mode, report candidate failures in `result.json`; an evaluator that exits non-zero is an
infrastructure error.

### 1.6 The evaluation identity and the launch environment

**Launches inherit nothing from the process that runs them.** They get:

- `PATH`, `HOME` and `LANG` from `evaluation.environment`, which `start` fills from its own environment and freezes
  into the run, so it does not matter which shell later runs `tell` or `work`;
- the variables named in `evaluation.pass_env`, copied from the caller at each launch (for credentials or device
  selection);
- `evaluate.env`, `PYTHONHASHSEED=0`, a `TMPDIR` inside `{scratch}`, and the `EVOLVE_*` variables.

Under bubblewrap, `PATH` is `/usr/local/bin:/usr/bin:/bin` and `HOME` is `/tmp`; containers use the image's `PATH`.

**The evaluation identity covers:**

- the evaluator settings and the `[evaluation]` table, including the frozen environment and the `pass_env` names;
- the hashes of every `inputs` file;
- each command's executable, **resolved where it will run** (your frozen `PATH` on the host, the sandbox `PATH`
  under bubblewrap, the image for containers), with its `--version` output.

It does **not** cover installed libraries or `pass_env` values. Pin libraries with a container image, or list a
lockfile in `inputs`; put settings that change results in `evaluate.env`.

Changing anything the identity covers stops the run with exit 6: restore the inputs, or `fork` a new run. Before
each launch the engine checks each input's size, times and inode, and re-hashes only what changed, so touching a
file without changing it is harmless.

**`argv[0]`** must be an executable name or path with no `{placeholder}` in it.

### 1.7 How `[final]` relates to `[evaluate]`

- **Inherited when absent:** `timeout`, `score_timeout`, `repeats`, `aggregate`, `infra_retries`, `env`, `network`,
  `container`, and every limit `[evaluate]` sets explicitly.
- **Recomputed:** `limits.cpu_seconds` defaults to twice `final.timeout`.
- **Never inherited:** the commands, `inputs`, `execute_inputs`, `stages` and `thresholds`, which belong to the final
  evaluator's own directory. `final.execute_inputs` must lie within `final.inputs`. `workers` and `self_check` are
  not allowed in `[final]`.

### 1.8 Validate

Write a negative control, and a trap for each known degenerate optimum. Then run:

```sh
universal-evolve validate TASK --negative TASK/negative --trap degenerate=TASK/trap --repeats 3 --json
```

`validate` uses no run budget. It evaluates every seed, checks each control and trap, reports how much the seed's
score varies across repeats, and checks the `[final]` configuration (its directory, inputs and executables)
without running it. It writes `TASK/validation.json`, which is never treated as an evaluator input.

- **A control or trap passes** when it is rejected (`invalid` or `screened_out`) or ranks below the seed. An
  `error`, `timeout` or `cancelled` control fails: it shows a broken evaluator, not a working control.
- **`--adversarial`** runs six canned attacks: overwriting `{out}`, reading hidden data, modifying `{candidate}`,
  exceeding the timeout, a detached child and very large output. Each check reports whether the profile blocked
  it. Under the cooperative profile, reading hidden data and the detached child succeed, so the check fails, which
  is the truth about that profile. Use `--profile contained` to test containment.
  - **Python** candidates run the attack when they are imported.
  - **C, Rust, Go and Java** candidates run it as a shell snippet at the start of `main`, or once in a Rust
    library's first function.
  - **Prompt** tasks have no code to attack (`not_applicable`); other tasks report `unsupported_task`.

`eval-once TASK DIR --out OUT` runs the full development plan for one candidate, without a run.

### 1.9 Declared objectives and judge components

`init DIR --objectives 2` scaffolds a multi-objective task. Declare 2–4 objective
names, directions, finite normalization bounds and positive weights in
`[[objectives]]`. Use `task.combine = "weighted"`, `"chebyshev"` or
`"lexicographic"` instead of `task.objective`; lexicographic tasks additionally
declare distinct priorities and `combine_resolution`. The scorer returns an
`objectives` map, **not a score**. The engine aggregates each objective, clips and
normalizes it, then computes the ranking score. Bounds and combinations are part
of the evaluation identity. Reports preserve raw objectives and clipping.

Scalar selection stays the default. `best --front` inspects the bounded front;
reports include normalized hypervolume and 2-D projections. `verify --front` and
`finalize --front` consume the final budget and never alter development fitness.
Pareto selection and other experimental techniques remain explicit switches.

Packets show the declared objectives (direction, bounds, weights or priorities,
the combination) and the parent's raw values in both modes, and the OpenEvolve and
Shinka exports put the same section in their task message.

`universal_evolve.judge.assess(settings, code)` is a trusted scoring component.
Put the pinned model and rubric in a file listed in `evaluate.inputs`, set at
least three repeats, and retain its `usage` in the result. The settings file also
pins the Headless binary's SHA-256 and the SHA-256 of the judge's prompt template
and of the OpenCode wrapper, so all of them are in the evaluation identity. The
submission reaches the judge as one JSON string with the instructions restated
after it. Its output contributes gates and public metrics, never the entire
score; a malformed answer fails closed. Unauthorized calls are refused. The
component checkpoints usage before and after dispatch so later scorer errors do
not erase reported or missing usage. Keep the judge's timeout plus 63 s of margin
inside `score_timeout`.

Claude/Codex use Headless `--allow none`. OpenCode requires pinned upstream main
plus the no-tools wrapper (`templates/opencode_no_tools.py`) as
`OPENCODE_CLI_BIN`; read-only is **not** tool-free. The wrapper starts its own
authenticated server with an empty configuration directory, deny policies for
tools, MCP servers, plugins, skills and web search, and sharing off; it checks
that the server is its own and loaded only that configuration, waits for the exact
requested model, does not substitute it, and never falls back to another server
(exit 86 before any prompt). Do not pass `GITHUB_TOKEN` as an evaluation
credential. Tool policy does not imply host filesystem confidentiality for
cooperative candidates.

`scripts/prepare-phase3.py` generates a judge example with pinned Gemini 4 Neon and
separate final inputs, plus Luna Banking77 classification and both declared-
objective development tasks. Preparation makes no model calls; model-call
authorization must be reviewed separately from the campaign spending threshold.
Explicit `--judge-*` and `--classifier-*` model/agent/effort/timeout arguments override shared defaults without
fallback. Fresh settings pin effective model, prompt, wrapper and build; phase deadlines derive from bounded
preflight, call and cleanup work. See [initial-readiness cleanup](cleanup-status.md).

---

## 2. Drive a search

### 2.1 Start

```sh
universal-evolve start TASK --run RUN --work-root ~/tmp/evolve-work --json
```

- **Overrides.** `--set KEY=VALUE` takes TOML values: `--set budget.proposals=40` or
  `--set 'evaluation.profile="contained"'`.
- **Extra seeds.** `--seed-candidate DIR` adds a seed.
- **Run directory.** It defaults to `.asta/evolve/<date>-<task-name>`, under the current directory.
- **Workspaces.** Proposer workspaces must be outside any project tree, so that agents working in them don't load
  a project's configuration or instructions. `start` refuses a work root if it, or any ancestor, contains `.git`,
  `opencode.json(c)`, `.opencode/`, `.claude/` or `AGENTS.md`, unless you pass `--allow-project-work-root`; the
  override is recorded. The search stops before `$HOME` (which normally holds user-level `.claude/`) and before
  `/`.

### 2.2 The ask/tell loop

```sh
universal-evolve ask RUN --n 3 --json        # up to 3 packets, each with a workspace path
# For each workspace: read packet.md; write response/files/* (and optionally response/summary.md)
universal-evolve tell RUN p-000001 --json
universal-evolve renew RUN p-000002 --by 30m   # at least 30 minutes from now; never stacks
universal-evolve abandon RUN p-000003
```

**Files mode** (the default):

- `response/files/` starts as a copy of the parent; the proposer edits it in place.
- Files at other paths are not read; they are listed in the packet's and the candidate's `ignored_files`.
- Links, devices, FIFOs and hard-linked files anywhere under `response/` make the response `unsafe_response`.
- `response/summary.md` is optional.

**Message mode** (`ask --mode message`):

- `packet.md` embeds everything the proposer needs, and `tell --message-file FILE` submits the reply.
- The reply may be a JSON object (full files, or ordered search/replace edits), SEARCH/REPLACE blocks, or fenced
  blocks marked `path=…`. A reply that is a single ```` ```json ```` block counts as JSON. Once a form is detected,
  there is no fallback to another.

**`tell` outcomes:**

- Exactly one outcome is committed per packet.
- Repeating `tell` on a finished packet returns the stored outcome (`replayed: true`). A `tell` while the packet
  is being evaluated returns exit 9.
- A submission identical to a candidate that was, or is being, evaluated is a `duplicate` and is not evaluated.
- `tell --no-wait` leaves the evaluation to a worker: run `universal-evolve work RUN`, or `work --follow`.

**After a crash.** If a command dies mid-evaluation, the next command reclaims its claim and marks it orphaned. The
next `tell` (without `--no-wait`) evaluates orphaned claims after its own candidate, and `work RUN` evaluates every
unowned claim. `status` shows the number waiting as `pending_evaluations`. `work RUN --workers N` shares the work
among N processes; `evaluate.workers` still caps launches across all of them.

**What a packet holds** besides the parent and the task: the run notes, up to `search.inspirations` other ranked
candidates, the parent's score, outcome, feedback and visible metrics, a unified diff of what the parent changed from
its own parent (in `feedback.md`), the same evaluation for the secondary parent and each inspiration (in
`evaluations.md`; inline next to their code in message mode), and the parent's evaluator artifacts marked
`visible: true` (in `artifacts/`). When a message-mode packet is too large, inspirations (with their evaluations),
notes, context, artifacts, the secondary parent's feedback and the parent's feedback are dropped or shortened in that
order; the parents never are.

### 2.3 Budgets, and how a run ends

- **Proposals.** One is used for each packet issued, including injections. Expired, abandoned and malformed
  packets are not refunded.
- **Evaluations.** Evaluator launches, including seeds and retries. A packet is issued only if the unreserved
  evaluation budget covers one plan (stages × repeats) for it and for every packet already leased. If retries use
  up that share before a submission arrives, the submission is recorded as `error: evaluation_budget_exhausted`;
  its packet never stays leased.
- **Other limits.** `wall`, `stagnation`, `task.target`, and the observed-cost threshold `cost_usd`. Cost is a stop
  threshold, not a hard cap. Unknown usage stays `null`, and with `cost_usd > 0` it stops the run by default. An
  in-session `tell` without `--usage FILE` records its usage as missing, so such a run stops at its first `tell`
  unless you set `budget.unknown_cost = "continue"`.

**Draining and stopping:**

- **Reaching a limit drains the run** (status `draining`): `ask` and `inject` refuse with exit 4 and a reason such
  as `proposals_limit`, but leased packets keep their leases, `tell` and `renew` still work, and evaluations finish.
  The run becomes `stopped` when nothing is leased, submitted or being evaluated.
- **`stop RUN`** stops the run: leased packets and running evaluations get `budget.stop_grace` (60 s by default),
  then are cancelled. `stop --wait` waits for `stopped`. An evaluator change and the cost threshold stop the run in
  the same way.
- **`extend RUN --proposals +N`** (or `--evaluations`, `--wall`, `--cost-usd`) raises limits. A run drained or stopped
  by the limit you raise becomes `active` again.

### 2.4 Research context: notes and injections

```sh
universal-evolve note add RUN findings.md --author 'literature review'
universal-evolve inject RUN external-candidate/ --note-file provenance.md
```

- **Notes** are immutable and hashed. The newest are rendered into later packets, up to
  `context.notes_max_chars`. They never reach an evaluator and cannot set scores. At most 1,000 notes of 64 KiB
  each.
- **Injected candidates** use one proposal each. The engine reads them with the same safe reader as responses,
  compares them with the primary seed's protected bytes (restoring or rejecting edits, as for proposals), and
  evaluates them like any other candidate.
- **Never put held-out material, or anything derived from it, into either channel.**

**Research steps** (`search.research`, off by default). An orchestrator that sees `research_due: true` in `status`
can run a literature step itself and add its findings with `note add`. An unattended Headless `run` makes the step
itself:

- **When.** The run's stagnation has reached `after`, no step has run since the best last improved, and fewer
  than `max_steps` (2) steps have run. New packets wait until the calls in flight finish, as for periodic notes.
  `after` must be below a non-zero `budget.stagnation`, which would drain the run first.
- **Query.** An auxiliary call (same route and accounting as notes) writes a search query as JSON `{"query": "..."}`
  from the task description, the best candidate's score and feedback, and an excerpt of its code.
- **Search.** The engine runs `command`, by default
  `["asta", "literature", "find", "{query}", "-o", "{output}", "--mode", "{mode}", "--timeout", "{timeout}"]`. It
  is an attempt of kind `literature`, with its seconds, exit code and number of results, and its outputs are kept
  under `attempts/`. Its usage record is `not_applicable` (`raw: {"service": "asta-paper-finder", "calls": 1,
  "results": N}`): Asta reports no price per call, so it counts as effort, never as unknown cost.
- **Note.** A second auxiliary call turns the first 10 results into a short note with `[n]` citations. The engine
  appends the numbered sources, then adds the note with author `research`, linked to the step's three attempts.
  Later packets show it like any other note.
- **Failures.** A failed call or search, or one that finds nothing, is a `research_failed` event (with the stage);
  the run carries on. An interrupt cancels the step and stops the run, as `stop` does.
- **Preflight.** `run` checks, without searching, that the command is on `PATH` and, for Asta, that `asta auth
  status` reports a login; otherwise it exits 7 (run `asta auth login` first). `doctor --task TASK` reports the same.
- **Counts.** The funnel has `research_steps`, `literature_calls` and `research_notes`; `benchmark` reports the
  last two for each cell.
- Exports to OpenEvolve and ShinkaEvolve do not run research steps; their fidelity notes say so.

### 2.5 Scale

A run of 1,000 proposals, each ask and tell a separate process, with an evaluator that takes about 0.15 s, costs
0.17 s per ask and tell at 100 proposals and 0.57 s at 1,000 (6.4 minutes in all), and the event log grows by about
10 KB per proposal. [evidence.md](evidence.md) has the measurements.

---

## 3. Read results

| Need | Use |
|---|---|
| Status, funnel, budgets, best, stagnation, `research_due`, `pending_evaluations` | `status RUN` (`--brief` for a summary) |
| The top candidates, or their files | `best RUN --k 5`, or `best RUN --out DIR` (exactly one candidate) |
| Lineage | `lineage RUN --format jsonl` or `--format csv`. `private` metrics only with `--include-private`; `--spreadsheet-safe` defuses formula cells |
| Discovered objects | `products RUN --key PREFIX` |
| Research context | `note list RUN` |
| A human-readable report | `report RUN`, which writes `report.md`, `curve.json` (the best-so-far curve in commit order), `index.md` and `manifest.json`; `--plot` adds `best-so-far.png` |

**The open record** in the run directory consists of:

- `run.json`;
- `candidates.jsonl`, `packets.jsonl`, `products.jsonl` and `events.jsonl`;
- `notes/`;
- `best/` (a symlink to an immutable snapshot under `.best/`);
- `final.json`.

SQLite (`state.sqlite`) is authoritative, and `record sync RUN --rebuild` regenerates the rest.

**Reading the JSONL files.** They are append-only: a candidate, packet or product gets a new row (its whole current
state) each time it changes. Read `run.json` first, then take, for each key, the **last row whose `seq` is at most
`run.json`'s `projection_seq`**; ignore later rows. `record sync --rebuild` compacts each file to one row per key.

**Events.** Each row is `{seq, at, type, data}`. Transactions that change state carry `data.changes`, a field-level
patch used to rebuild the record; rely on the event types and their other fields instead. Domain events include
`packet_resolved` (every terminal outcome), `admitted`, `evicted`, `migrated`, `product_recorded`,
`drain_started`, `stop_requested`, `stopped`, `resumed` and `claim_reclaimed`.

**Usage** records are their own documents (`u-000001`, …), each tied to its packet, launch or note. `run.json`
summarizes them by status and cost basis. In-session runs report `history_complete: false`, because physical
proposer attempts are not captured.

---

## 4. Finalize, verify and fork

```sh
universal-evolve stop RUN --wait
universal-evolve finalize RUN --k 3       # seals first, then runs [final] on the top 3
universal-evolve verify RUN --k 3         # final.kind = "verify" only: never seals
universal-evolve fork RUN --run NEW --k 3
```

- **`finalize`** needs a stopped run with no leases or claims outstanding. It **seals the run before any final
  launch**; after that there are no more packets, tells or extensions. It needs the development identity
  unchanged, and refuses a held-out dataset version already revealed to the run it was forked from. Without
  `[final]`, it seals and records `no_final_evaluator`. Repeating it adds a new attempt to `final.json`.
- **`verify`** works only for `final.kind = "verify"`, and may run during a search. It uses
  `budget.final_evaluations`, never changes the development ranking, and is never shown to proposers. Candidate rows
  keep a summary (`verified`: attempt, outcome, validity, score); everything else stays in `final.json`. Choose its
  candidates with `--k`, with repeated `--candidate ID`, or with `--products`.
- **`fork`** starts a new run seeded with the top-k candidates. It reads the *original* task directory, so it uses
  that directory's current inputs, and it records every held-out dataset version already revealed in
  `final_exposed`. A later held-out claim needs a new `dataset_version`.

Reports always state the integrity mode (for example `split/contained`), the profiles, the final kind and the cost
bases. Development and final scores are reported separately, and a final result never changes the development
ranking.

---

## 5. Run a task in OpenEvolve

`export` turns a task into a directory that OpenEvolve, at the pinned commit `e833158b`, runs as is. OpenEvolve then
chooses parents and prompts; the engine still does every evaluation.

```sh
universal-evolve export TASK --to openevolve --out EXPORT --agent opencode --model MODEL \
    --set budget.proposals=20 --set budget.cost_usd=5 \
    --set 'budget.cost_bases=["native-reported","api-list-price-estimate"]'
sh EXPORT/run.sh        # needs openevolve-run and headless on PATH
universal-evolve finalize EXPORT/run
```

**What the export holds:**

- `initial_program.<ext>`, and `seeds/<i>.<ext>` for extra seeds, which start islands 1, 2, ….
- `evaluator.py`, which runs the full development plan through `eval-once` for each program OpenEvolve evaluates,
  with the launch environment frozen at export. A ranked candidate becomes `combined_score` (the fitness: higher is
  better, whatever the task's direction) plus `task_<metric>` metrics. Anything else becomes `combined_score: 0.0`
  with `error: "<outcome>:<reason>"`, which OpenEvolve ranks below every valid program. Edits outside the editable
  regions are restored, as for a proposal, and a changed evaluator is an `error`, never a score.
- `config.yaml`, holding only keys OpenEvolve's dataclasses define (its loader drops others silently), with cascade
  evaluation, the embedding novelty check and OpenEvolve's own evaluation retries off, and the evolution trace on.
- `run.sh`, which checks the bridge, starts it, runs OpenEvolve, and imports the result into `EXPORT/run`.
- `export.json`, the manifest: the evaluation identity, the settings the bridge uses, capabilities and fidelity
  notes.

**`--llm`** chooses who answers OpenEvolve's prompts. With `headless` (the default), OpenEvolve writes each request
to a queue and `universal-evolve bridge openevolve` answers it through Headless (§6.2), recording every attempt's
usage. `claude_code`, `copilot_cli`, `codex_app_server` and `openai` use OpenEvolve's own providers instead, and then
no usage is recorded.

**What is not exported:** the held-out evaluator, private metrics, fingerprints and products, notes, research steps
and injections, and multi-objective tasks. `kind = "files"` tasks cannot be exported.

### 5.1 The bridge

`run.sh` starts the bridge for you. It reads its settings from `export.json`; flags override them.

- Each request runs through Headless in message mode, in a fresh empty workspace, under the §7.3 rules for the
  agent (for OpenCode, `--allow read-only`). Billing is the subscription for Claude and Codex.
- Every request gets an answer, because OpenEvolve waits forever otherwise. A failed attempt is retried up to
  `budget.attempts_per_packet` times; after that, and for a prompt over `max_prompt_bytes`, the answer is empty,
  which OpenEvolve records as a failed iteration.
- With `budget.cost_usd` set, the bridge stops spending once the observed cost of the counted `cost_bases` reaches
  it, or when usage is unknown; later requests get empty answers.
- It stops on SIGTERM or SIGINT, when the process given with `--pid` exits (checked before each dispatch), or after
  `--idle` with nothing to do. A stop dispatches nothing more and cancels the calls in flight: Headless gets
  SIGTERM, then SIGKILL after 3 s. Each cancelled call keeps its usage row (`missing`, so unknown cost, unless
  Headless reported usage) and gets no answer. The last event is `stopped`, with its `reason`: `signal`,
  `watched_process_exited` or `idle`.
- `run.sh` stops the bridge after OpenEvolve exits, and before `import` reads its records.
- It writes `bridge.json` (the preflight), `bridge-usage.jsonl` (each attempt, with its usage) and
  `bridge-events.jsonl` (each request's result) into OpenEvolve's output directory.

### 5.2 The imported run

`import --from openevolve EXPORT --run RUN` builds a run record from the evolution trace, its failures file, the
engine's stored evaluations and the bridge's records:

- one candidate per program, with its parents, and one packet per iteration. Valid children have outcome
  `ranked`; OpenEvolve's own admissions and islands are not reconstructed. Iterations without a child are
  `parse_failed` (or `error` when the LLM call failed);
- usage joined to iterations by prompt, and functional duplicates from the evaluator's stored fingerprints;
- `import.json`: the ID map, unresolved parents, any disagreement between OpenEvolve's `combined_score` and the
  engine's stored evaluation, and whether the history is complete.

The imported run is `stopped`. `ask`, `inject` and `extend` refuse it, but `status`, `report`, `finalize`,
`verify` and `fork` work. If the task's evaluator changed after the export, `finalize` and `verify` refuse with
exit 6.

---

## 6. Proposer libraries

The `run` loop and the Headless proposer (Phase 2.3) will use these libraries, and the OpenEvolve bridge (§5.1)
already does; you can call them from Python today.

### 6.1 The mock proposer

`universal_evolve.proposers.mock` drives runs at zero spend, for tests and demonstrations:

- `MockProposer(seed).respond(workspace)` edits the parent's evolve blocks in a files-mode workspace with seeded
  mutations: numbers nudged, string literals swapped for backticked terms from the task description, the secondary
  parent's blocks for `crossover`, and now and then a deleted line.
- `drive(store, proposer, n, inject_dir=…, note_file=…)` asks, responds and tells until the budget or `n` runs out,
  alternating `--no-wait` tells with `work`, and adds one note and one injection early on.
- `replay_audit(store)` checks S9: replaying the event log reproduces the state and archive, and every packet's
  selection decision, recomputed from the state at its `decision_state_seq`, matches the recorded one.

It never reports a score; the engine evaluates what it writes.

### 6.2 Headless

`universal_evolve.proposers.headless` implements plan §7.3 against the upstream main pin in `pyproject.toml`:

- **`plan(proposer_config, trust_local=False)`** resolves `[proposer]` to an allowed combination, or refuses with
  exit 7:

  | Mode × profile | Agents | Flags |
  |---|---|---|
  | message × cooperative | claude, codex | `--allow none --output-schema <response schema>` |
  | message × cooperative | others | `--allow read-only` (host-wide reads are possible) |
  | message × contained | all | `--docker --allow read-only` |
  | files × contained | all | `--docker --allow yolo` |
  | files × cooperative | all | only with `trust_local`: `--allow yolo` on the host |

  Prompts go on stdin for Claude, Codex, Gemini and ACP, so their limit is 400,000 bytes; OpenCode, Pi, Cursor and
  Antigravity get the prompt as one argument, limited to 120,000 bytes.
- **`preflight(invocation, workspace)`** checks the Headless version (0.8.0 or later, insufficient on its own), the SDK protocol, the agent in
  `headless --check` (Claude Code 2.1.299 or later for `--allow none`), Docker when contained, and the effective
  command and OpenCode contract from `--print-command --json`, without running the agent. Its result, supported pin
  and installed CLI/SDK provenance belong in `run.json`. The [installation guide](headless.md) explains the gate.
- **`cli_args`** and **`sdk_kwargs`** are the exact option mapping. The SDK sends the prompt on stdin and billing in
  `HEADLESS_BILLING`; the CLI uses `--prompt-file` and `--billing`. A test checks that both produce the same flags.
- **Billing.** Claude and Codex default to `subscription`, so paid fallback is never used unless you choose `auto`
  or `api`. For other agents, any billing setting except the default is refused. Exit 78 (no billing route) is
  final and is never retried.
- **`run_cli`** and **`run_sdk`** make one attempt, and **`attempts`** retries non-zero exits, timeouts and empty
  answers up to the limit. The outer kill fires 30 s after Headless's own `--timeout`. Parse failures are the
  caller's, and are not retried.
- **Usage** from `--usage` is normalized to `universal-evolve/usage/1` by `universal_evolve.headless_usage`, with the
  raw object kept. Token counts are `null` unless Headless reports `usageStatus: reported`, and a cost needs a known
  basis. The `prompt` template ships a copy of the same file for its evaluator.

`tests/fakes/headless` mirrors upstream main without fictitious capability features. `tests/test_headless_upstream.py`
also drives the real pinned CLI and SDK against stub native agents at zero spend. Docker stubs prove command
construction only, not containment.
