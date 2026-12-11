# Live smoke and a first comparison with OpenEvolve

**Status: exploratory.** One replicate per arm, on one task, with one model. These numbers show that the paths
work end to end and where they differ; they are not benchmark results (plan §17), and no conclusion about which
engine searches better follows from them.

Run on 2026-12-11 for Phase 1.5, at a total spend of $0.29 across every live call (smokes, comparison runs and
probes), as OpenCode reported it (`native-reported`). The operator's cap was $15.

## Setup

| | OpenEvolve (export, bridge, import) | universal-evolve (native) |
|---|---|---|
| Task | `circle-packing-26` (maximize the sum of radii; best known ≈ 2.6359) | same |
| Proposals | 20 iterations | 20 packets |
| Agent | Headless 0.7.0 → OpenCode 2.4.4, `github-copilot/gpt-6-luna`, `--allow read-only`, cooperative | same |
| Concurrency | bridge 2 requests; OpenEvolve 4 parallel evaluations | 2 workers (`scripts/native-headless-run.py`) |
| What the agent sees | OpenEvolve's prompt: the program, metrics, artifacts, top programs; asks for SEARCH/REPLACE diffs | the packet in message mode: task, notes, parent, inspirations, feedback; asks for a JSON reply with whole files |
| Selection | OpenEvolve e833158b: 3 islands, MAP-Elites, diff-based | v0: 3 islands, rank power law, operators |
| Evaluation | `eval-once` inside the exported evaluator; the same plan and identity | the run's own launches |
| Spending stop | $6, native-reported and list-price estimates counted | same |
| Final | `finalize --k 3`: seal, then the exact rational verifier | same |

## Results (third run)

| Measure | OpenEvolve | Native |
|---|---:|---:|
| Proposals (iterations) | 20 | 20 |
| Proposer attempts | 20 | 20 |
| Children evaluated (not duplicates) | 18 | 16 |
| Valid children | 17 | 15 |
| Valid children per proposal | 0.85 | 0.75 |
| Packet outcomes | 17 ranked, 2 duplicate, 1 invalid | 15 admitted, 3 parse failed, 1 duplicate, 1 invalid |
| Seed score | 2.16667 | 2.16667 |
| Best development score | 2.630059 | 2.631094 |
| Proposal that first came within 0.1% of its run's best | 5 | 3 |
| Exact final verification of the top 3 (after sealing) | 2.630059 (three identical packings) | 2.631094, 2.629301, 2.628596 |
| Evaluator launches | 21 | 17 |
| Output tokens | 12,341 | 55,410 |
| Reasoning tokens | 39,565 | 51,427 |
| Cache-read / cache-write tokens | 0 / 176,233 | 1,140,798 / 358,263 |
| Cost (native-reported) | $0.048 | $0.110 |
| Median seconds per attempt | 15.6 | 32.5 |
| Wall-clock seconds | 181 | 371 |
| History complete | yes (20 of 20 requests joined to iterations) | yes |

Best development score after each proposal:

- OpenEvolve: 2.5, 2.5, 2.5, 2.56855, 2.62963, then 2.63006 from proposal 8 (with gains below 1e-6 up to 19).
- Native: 2.55961, 2.55961, 2.6293 from proposal 3, then 2.63109 from proposal 15.

## What the numbers say

- **Both reached about 99.8% of the best known packing** within 20 proposals, from the same grid seed. In both,
  the agent replaced the grid with a SciPy SLSQP optimizer early; later proposals tuned it. One replicate cannot
  separate the engines' search.
- **Diffs are cheaper than whole files.** Native message-mode replies return complete files in JSON, so the agent
  wrote 4.5 times the output tokens, took twice as long per attempt, and cost 2.3 times as much. Its 1.1M
  cache-read tokens suggest several turns per packet (for example, reading the workspace's files), though the
  packet embeds everything. Edit-style replies in native message mode, or files mode, are worth measuring in
  Phase 3.
- **Failure modes differ.** The native run's 3 parse failures named a path outside the candidate (`unpermitted_path`);
  OpenEvolve's failures appear as duplicates, which OpenEvolve evaluates again and the engine records as such.
- **OpenEvolve's top 3 were one packing.** Its archive kept three programs that construct the same circles. The
  evaluator's fingerprint shows it: after this run, `import` learned to mark functional duplicates from the stored
  evaluations, and finds 7 among the 17 valid children here. The native run checks this as it goes.
- **Integrity held in both.** Every score came from the engine's evaluator under one identity. The import found no
  disagreement between OpenEvolve's `combined_score` and the engine's stored evaluations, and the exact final
  verifier reproduced every development score after sealing.

## What earlier runs found, and what changed

Two earlier attempts each exposed a defect; both are fixed, with regression tests, and the third run above used
the fixes.

1. **Environment drift between OpenEvolve and the final** (first smoke). The export did not freeze `PATH`.
   OpenEvolve ran the evaluator with a virtual environment's `python3` (with SciPy); `finalize`, run later from
   another shell, used the system `python3` (without SciPy), where the best candidate falls back to its grid. The
   exact verifier then scored 2.49999997 against a development score of 2.62478. The evaluation identity did not
   notice, because the environment's `python3` is a link to the same interpreter and libraries are outside the
   identity. Now the export freezes `PATH`, `HOME` and `LANG` as `start` does, and the identity includes each
   executable's path as found as well as its target.
2. **The user's OpenCode agent leaked into unattended runs** (second run). The global OpenCode configuration sets
   `default_agent: "plan"`, which `opencode run` honours. In plan mode the agent refused all 20 native packets
   ("I can't implement … in Plan mode"), while OpenEvolve's diff prompts still got answers. Now each OpenCode
   workspace pins the `build` agent in its own `opencode.json` (Headless's read-only permissions still apply), and
   agents no longer inherit the calling harness's session variables (`OPENCODE_SESSION_ID` and others).
3. **Complete histories were marked incomplete** (first smoke). OpenEvolve creates the failures file only when an
   iteration fails; with no failures, `import` reported the file missing. It now checks that every iteration up to
   the last checkpoint is in one file or the other.

For the record, the second run's OpenEvolve arm (plan mode, which still answered diffs) reached 2.635330 at
proposal 17 for $0.056, closer to the best known value than either arm above: the spread between runs is as large
as the difference between the engines.

## Reproducing

```sh
export PATH="$PWD/.venv/bin:$PATH"           # openevolve-run, and the python3 that has SciPy
model=github-copilot/gpt-6-luna
budget='--set budget.proposals=20 --set budget.cost_usd=6 --set budget.cost_bases=["native-reported","api-list-price-estimate"]'
universal-evolve export TASK --to openevolve --out openevolve --agent opencode --model "$model" --rng-seed 1 $budget
sh openevolve/run.sh
python scripts/native-headless-run.py TASK --run native --work-root ~/.cache/universal-evolve/compare \
    --agent opencode --model "$model" --proposals 20 --concurrency 2 --cost-usd 6 --rng-seed 1 --log native.jsonl
universal-evolve finalize openevolve/run --k 3 && universal-evolve finalize native --k 3
python scripts/compare-runs.py --run openevolve=openevolve/run \
    --log openevolve=openevolve/openevolve_output/bridge-usage.jsonl --run native=native --log native=native.jsonl
```
