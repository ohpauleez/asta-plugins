# Example tasks

These are the development tasks of plan §17.1, each with negative controls and traps. `validate` passes each one and
rejects its controls:

```sh
universal-evolve validate examples/circle-packing-26 \
    --negative examples/circle-packing-26/negatives/overlapping \
    --trap nan-radius=examples/circle-packing-26/traps/nan-radius
```

| Task | Candidate | Objective | Evaluation | Final |
|---|---|---|---|---|
| `circle-packing-26` | `pack.py`: `construct()` returns 26 circles | Sum of radii, maximize | Split; floating-point check with a 1e-9 tolerance | `verify`: an independent exact check in rational arithmetic |
| `function-minimization` | `search.py`: `minimize(f, lo, hi, budget, rng)` | Mean normalized regret, minimize | Split; the harness serves `f` and counts calls (at most 1,000); 3 repeats with new transforms | Five other functions |
| `symbolic-regression` | `model.py`: `N_PARAMS`, `predict(X, params)` | Mean normalized MSE over two laws, minimize | Split; parameters fitted with SciPy | A disjoint extrapolation range |
| `k-module` | `pipeline.py`: `configure()` picks 4 of 5 options each | Modules right / 4, maximize | Split, contained; the target is hidden from execute | None (development only) |
| `kernel-speed` | `src/lib.rs`: `crc32c(data)` in safe Rust | Geometric mean of ns/byte, minimize | Offline build and a fixed harness, contained in a pinned Rust image | New sizes and seeds |

`prompt-classification` is not here yet: its dataset is chosen in Phase 3 (plan §19).

## What each task needs

- **Python tasks** use the shared harness in `eval/`: `execute.py`, `worker.py` and `score.py` are copies of
  `src/universal_evolve/templates/harness/`. Run `python scripts/sync-examples.py` after changing the harness, and
  `--check` to compare. Each task supplies `problem.py` (cases and how to call the candidate) and `judge.py`
  (trusted scoring).
- **`symbolic-regression`** needs NumPy and SciPy in the evaluator's `python3`; `eval/requirements.txt` lists the
  tested versions. Without them, the launch is an evaluator `error`, not the candidate's fault.
  `generate.py` rebuilds the data from fixed seeds.
- **`k-module`** runs contained: in a cooperative run a candidate could look for the target. `draw-target.py <seed>`
  draws a new target; the benchmark runner (Phase 3) draws one per replicate and keeps it outside the task.
- **`kernel-speed`** runs in `rust:1.94-slim`, pinned by digest, through Podman. With
  `--evaluation-profile cooperative`, it uses the host's `rustc` instead. Timing depends on the host, and the harness
  shares a process with the candidate, so its integrity is weaker than a split evaluator's; every timed call's
  result is still checked.

## Known limits

- **Hidden parameters in the same sandbox.** In split mode, `execute` and the candidate share a sandbox, so the
  candidate can read `problem.py`. The harness therefore derives hidden parameters (shifts, rotations) from the
  seed, hides the seed from the candidate's process, and makes itself undumpable so `/proc/<pid>/environ` is
  unreadable. The `seed-thief` trap tests this; `evaluator-red-team` (Phase 4) probes what remains.
- **Interpolation in `symbolic-regression`.** The development split is random within one range, so a candidate that
  reads the fit data could interpolate. The extrapolation final is what exposes that.
- **These are development tasks.** A result on them is not a benchmark result until the §17 protocol runs.
