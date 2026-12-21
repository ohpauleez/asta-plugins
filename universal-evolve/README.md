# universal-evolve

`universal-evolve` is an evolutionary search engine for programs, algorithms and prompts, in the style of
AlphaEvolve.
You supply a task: candidate files and an evaluator that scores them. The engine decides what to
change next and hands that work to a proposer (an agent, a subagent or a script) as a *packet*. It then evaluates
whatever comes back and keeps an archive of the best candidates.
Universal-evolve also supports import/export to other engines (OpenEvolve, ShinkaEvolve, etc.), allowing for a diverse set of strategies.

Three aspects shape the evolution:

- **Only the engine scores.** Proposers return files, never numbers. Every ranked score comes from an evaluator
  launch the engine ran itself, under one fixed *evaluation identity* (the evaluator's code, data, settings,
  environment and executables).
- **Budgets are spent permanently.** Issuing a packet uses one proposal, even if it later expires or comes back
  malformed. Every evaluator launch counts against the evaluation budget.
- **The record can be audited.** SQLite holds the authoritative state. The open record (`run.json`, the JSONL
  files and `best/`) can be rebuilt from it at any time.

The library/package is independent of Asta: it needs only Python 3.11 or later, Click and jsonschema, and no provider
credentials. It lives in `asta-plugins/universal-evolve/` until its first release, then moves to its own
repository.

## Status

**2026-12-21: Phases 0–4 functionality is implemented; not released, not fully accepted, and not
security-certified.** See [docs/evidence.md](docs/evidence.md) for current conclusions and remaining release gates.

What works:

- task scaffolds (`python-function`, `external` in C, Rust, Go or Java, `model-discovery`, `prompt`) and validation,
  including the hostile-candidate suite (`validate --adversarial`);
- versioned development tasks and superseded examples in [examples/](examples/README.md), with their controls,
  traps and evaluator limitations documented there;
- seeds, the ask/tell loop, injected candidates and research notes, and a deterministic mock proposer;
- cooperative and contained evaluation (current bubblewrap checks pass; earlier Podman evidence is retained,
  but current missing-runtime tests are not acceptance evidence; Docker construction is not runtime acceptance);
- verification, sealing, finalization and forks;
- reports (with a best-so-far curve and an optional plot) and the open record;
- a Headless support library (capability matrix, preflight, option mapping, billing, usage and retries), tested
   against a fake `headless` binary and the real Python SDK;
- the native unattended `run` loop with Headless SDK/CLI and command proposers, durable physical-attempt records,
  lease renewal, a run lock, bounded retries and process/container cancellation;
- the `asta evolve` local-development passthrough and `asta-evolve` setup/search/inspection skills in the fork;
- export to OpenEvolve (pinned commit `e833158b`), a bridge that answers OpenEvolve's prompts through Headless, and
  import of the result as a run record that can be finalized;
- Shinka export/import and the policy-enforced Headless shim, including physical attempts and sidecar usage;
- 2–4 declared objectives, weighted/Chebyshev/lexicographic combinations, bounded Pareto fronts, exact normalized
  hypervolume, front inspirations and front inspection/verification/finalization;
- opt-in experimental selection and proposer techniques, auxiliary seed/note calls, and a judge component whose
  outputs are gates/metrics, never fitness;
- manifest-driven development comparisons with cost accounting and pre-registered adoption analysis.

Experimental techniques remain off: the 192-cell Sol §17.6 feature-default study completed 185/192 cells
($136.09 observed, 0 unknown usage) with no v1 feature passing adoption; all v0 defaults remain unchanged.
See [docs/evidence.md](docs/evidence.md), [docs/phase3.md](docs/phase3.md), and
[benchmarks/pre-study-readiness-2026-12-20.json](benchmarks/pre-study-readiness-2026-12-20.json) for details.
The locked final matrix has not been authorized or run.

The defects found by the reviews of Phases 0, 2, 3, and 4 have been fixed. [docs/evidence.md](docs/evidence.md)
records what has been tested, and what still blocks a release.

Earlier live regressions (52 Luna + repaired Sol comparison cells) and the 2026-12-21 local-model evaluation
(`DR-Tulu2-4B`) are summarized in [docs/evidence.md](docs/evidence.md).

## Quick start

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/universal-evolve --version

ue=.venv/bin/universal-evolve
$ue init ~/tmp/evolve-demo/task                       # a small synthetic task
$ue validate ~/tmp/evolve-demo/task --negative ~/tmp/evolve-demo/task/negative
$ue start ~/tmp/evolve-demo/task --run ~/tmp/evolve-demo/run --work-root ~/tmp/evolve-work
$ue ask ~/tmp/evolve-demo/run                          # prints the packet ID and its workspace
# Read <workspace>/packet.md, edit <workspace>/response/files/solution.py, then:
$ue tell ~/tmp/evolve-demo/run p-000001
$ue status ~/tmp/evolve-demo/run --brief
$ue stop ~/tmp/evolve-demo/run --wait
$ue finalize ~/tmp/evolve-demo/run                     # seals the run, then runs the held-out check
$ue report ~/tmp/evolve-demo/run
```

Proposer workspaces must live outside any project tree. A `--work-root` under `/tmp` or `~/tmp` is fine. Without
it, the engine uses `$XDG_CACHE_HOME/universal-evolve/work`.

## How a run works

1. **`start`** freezes the task and the launch environment, evaluates every seed candidate, and records the
   evaluation identity.
2. **`ask`** chooses a parent from the archive, plus inspirations and an operator (`diff`, `rewrite`, `crossover`
   or `fix`). It writes a packet workspace and leases it to the caller.
3. The proposer writes complete candidate files into `response/files/`, or replies with a message.
4. **`tell`** reads the response safely, restores any edits outside the editable regions, and checks for
   duplicates. It then evaluates the candidate through every stage and repeat, and commits exactly one outcome.
5. Ranked candidates compete for places on islands. The best one is published under `best/`.
6. **When a limit is reached**, the run *drains*: it issues nothing new, but outstanding proposals and evaluations
   finish normally. Only `stop` (or an evaluator change, or the cost threshold) cancels work in progress.
7. **`finalize`** seals the run and then runs the held-out evaluator. A task whose final check is `verify` can
   instead run `verify` at any time; verification never seals and never changes the ranking.

`note add` and `inject` bring research context into a run: notes are shown to later packets, and injected
candidates are scored like any other. Both are recorded and hashed.

## Unattended search

Configure `[proposer]` with `kind = "headless"` (message mode by default) or `kind = "command"`, then start and run.
`run` also accepts `--agent`, `--model`, `--effort`, `--mode`, `--profile`, `--billing` and `--concurrency`.
An in-session run needs `--proposer`, and a Headless run needs `budget.cost_usd` or `--no-cost-limit`.
It prefers the optional Headless Python SDK, falling back to the CLI only when that SDK is absent.
Install the SDK with `[headless]` and build the separate CLI with
`python3 scripts/install-headless.py` (Node.js 22+ and npm). Both use the immutable upstream main pin
`48168794274a237c040750bd1849cf4d57f23052`; released `0.8.0` is insufficient despite sharing the same version.
OpenCode preflight checks the actual main command contract, not fork markers. See [docs/headless.md](docs/headless.md).
Every physical call consumes an attempt before launching; prompts, raw responses and normalized usage are
published under `attempts/a-*/`. Every tell also records a safe raw submission before restoring protected bytes.
Parse failures are never retried. Cost is counted once per attempt, including failures with reported usage.

Contained Headless uses Docker (a compatible Podman client/service can provide that interface), with a named
container per attempt and only a filtered environment. It stages named authentication files, never the
operator's entire configuration or OpenCode database. A DB-backed host login is not automatically portable into the container. Check the image's
agent version and arrange supported container authentication before live calls. No cooperative fallback occurs.
In-session physical call counts remain unknown; their histories are explicitly incomplete.
See [docs/phase2.md](docs/phase2.md) for acceptance evidence and the remaining live-run gates.

## Trust

The engine has two trust profiles, and every claim it makes names the profile it holds under.

- **Cooperative** (the default):
  - evaluators and candidate code run as your user;
  - they get a minimal environment (`PATH`, `HOME`, `LANG`, frozen at `start`), so your API keys and tokens are not
    passed to candidate code unless you list them in `evaluation.pass_env`;
  - there is **no confidentiality and no host isolation**: candidate code can read your files and held-out data,
    and can forge evaluator results;
  - processes that detach from their process group can outlive a timeout.

  Use it only with code you would run yourself.
- **Contained** (`--evaluation-profile contained`):
  - launches run under bubblewrap 0.9.0 or later, or Podman or Docker with an image pinned by digest;
  - only the declared inputs are mounted, and there is no network;
  - if containment is unavailable, `start` fails; it never falls back to cooperative;
  - without a systemd scope, bubblewrap does not limit total memory or process count.

`validate --adversarial --profile contained` runs six canned attacks against a task and reports which were blocked.
The attacks reach Python candidates on import, and C, Rust, Go and Java candidates from their entry point. In-session
proposers (subagents) are always cooperative. A packet's instructions are not a security boundary.

## Development

```sh
.venv/bin/pip install -e '.[dev,headless,plot,examples]'
.venv/bin/pip install 'openevolve @ git+https://github.com/algorithmicsuperintelligence/openevolve.git@e833158b1732a8cbad19eb1893212495ef9ff194'
.venv/bin/pip install 'shinka-evolve @ git+https://github.com/SakanaAI/ShinkaEvolve.git@9de6a24642f91367ed25af3b3b91619610bbe28d'
.venv/bin/python -m pytest            # latest full local suite: 915 passed, 6 runtime-dependent skips
.venv/bin/ruff check . && .venv/bin/ruff format --check .
python3 scripts/snapshot-spec.py --check   # docs/spec.md must match the plan
python3 scripts/sync-examples.py --check   # the examples' harness copies must match the package
python3 scripts/golden-examples.py         # regenerate the example document of every schema kind
python3 scripts/native-headless-run.py --help   # a native run driven by a Headless agent (experiments only)
python3 scripts/compare-runs.py --help     # compare runs of one task from their records
python3 scripts/check-model.py --download  # TLC, small configuration; --full for the plan's bounds
```

Tests that need a runtime skip when it is missing: bubblewrap, Podman with the pinned images, `rustc`, NumPy and
SciPy, and reference engines (`tests/compat`; `.github/workflows/evolve.yml` sets `UE_REQUIRE_COMPAT=1`, so missing
required engines fail instead). Its required CLI/SDK/OpenCode checks also cannot silently skip.
A skipped test is never containment evidence. Podman tests keep their files in `.scratch/`, because a Podman
service may not see this process's `/tmp`.

## Documentation

| Document | Contents |
|---|---|
| [docs/evidence.md](docs/evidence.md) | Current conclusions, test/study evidence, and remaining release blockers |
| [docs/headless.md](docs/headless.md) | Pinned Headless SDK/CLI installation, OpenCode no-tools wrapper, and custom local providers |
| [docs/integration.md](docs/integration.md) | Writing tasks and evaluators, driving a search, reading results |
| [docs/cli.md](docs/cli.md) | Command reference and exit codes |
| [docs/spec.md](docs/spec.md) | The normative formats and protocols (generated from the plan; the target, not a status report) |
| [docs/phase2.md](docs/phase2.md) / [docs/phase3.md](docs/phase3.md) | Historical Phase 2 and Phase 3 milestone summaries |
| [benchmarks/pre-study-readiness-2026-12-20.json](benchmarks/pre-study-readiness-2026-12-20.json) | Calibration confirmation, technical/resource evidence, and accounting snapshot |
| [examples/README.md](examples/README.md) | The example tasks, their controls and their limits |
| [docs/openevolve-comparison.md](docs/openevolve-comparison.md) | The Phase 1.5 live smoke, and a first comparison with OpenEvolve |
| [tla/README.md](tla/README.md) | The TLA+ model of the run protocol |
