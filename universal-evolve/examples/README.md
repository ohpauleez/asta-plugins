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

`prompt-classification` is not here: `scripts/prepare-phase3.py` builds it from Banking77, which is downloaded, not
bundled (`benchmarks/BANKING77.md`).

### The harder development suite

A first development matrix showed the tasks above are too easy to discriminate techniques: every arm reached
normalized progress π ≥ 0.999 within 10 proposals on the first three (circle-packing-26 by recalling the published
packing), and the prompt task's seed already scored accuracy 1. These tasks replace them in
`scripts/prepare-phase3.py`; the originals stay as demos.

| Task | Candidate | Objective | Evaluation | Final |
|---|---|---|---|---|
| `circle-packing-rect-32` | `pack.py`: `construct()` returns 32 circles in the 2 × 1 rectangle | Sum of radii, maximize | Split; floating-point check with a 1e-9 tolerance | `verify`: an independent exact check in rational arithmetic |
| `function-minimization-10d` | `search.py`: `minimize(f, lo, hi, dim, budget, rng)`, `f` takes a list of 10 floats | Mean normalized regret, minimize | Split; the harness serves `f` and counts calls (at most 200); 3 repeats with new shifts and random orthogonal rotations | Griewank, Michalewicz, Styblinski–Tang, Salomon and Happy Cat |
| `symbolic-regression-extrapolation` | `model.py`: `N_PARAMS`, `predict(X, params)` | Mean NMSE over two laws on points beyond the fit range, minimize | Split; parameters fitted with SciPy on the lower part of each range | Fit on all development data, predict a range further out |
| `k-module-6x6` | `pipeline.py`: `configure()` picks one of 6 options for each of 6 modules | Modules right / 6, maximize | Split, contained; the target is hidden from execute | None (development only) |

`scripts/prepare-phase3.py` also derives `budgeted-minimization-10d` and `parsimonious-regression-extrapolation`
from them (`universal_evolve.examples.multiobjective`) and builds `prompt-classification-12` from Banking77.

## What each task needs

- **Python tasks** use the shared harness in `eval/`: `execute.py`, `worker.py` and `score.py` are copies of
  `src/universal_evolve/templates/harness/`. Run `python scripts/sync-examples.py` after changing the harness, and
  `--check` to compare. Each task supplies `problem.py` (cases and how to call the candidate) and `judge.py`
  (trusted scoring).
- **`symbolic-regression`** and **`symbolic-regression-extrapolation`** need NumPy and SciPy in the evaluator's
  `python3`; `eval/requirements.txt` lists the tested versions. Without them, the launch is an evaluator `error`,
  not the candidate's fault. `generate.py` rebuilds the data from fixed seeds. In the extrapolation task, the NMSE
  divides the MSE by the variance of y over the law's whole development range (recorded in `answers/`), so a short,
  flat stretch of targets cannot inflate it.
- **`k-module`** and **`k-module-6x6`** run contained: in a cooperative run a candidate could look for the target.
  `draw-target.py <seed>` draws a new target; the benchmark runner copies the task for each cell outside every
  proposer workspace and draws one there per replicate (from the manifest seed), shared by every arm of that
  replicate.
- **`function-minimization-10d`** cannot find `f_max` by a grid in 10-D. Its judge uses a documented deterministic
  estimate, the largest value at the box's 1,024 corners and 1,024 fixed uniform points (within 76–100% of a
  hill-climbed maximum in spot checks), and clips each regret to [0, 1].
- **`circle-packing-rect-32`** has no published optimum. `reference.py` computes the best-known value offline,
  without models, and `reference.json` records the committed run: 20,000 seeded multistarts (penalty L-BFGS-B, then
  SLSQP) and 40 seeded basin-hopping chains of 2,000 hops reach 4.147238716, or 4.147238688 after shrinking the
  radii for exact feasibility (29 minutes on 20 workers). Nine of the ten best chains end at the same structure;
  optimality is not proven. The seed's 8 × 4 grid scores 4.0, and no equal-radius hexagonal arrangement does better.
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
- **Data peeking in the regression tasks.** The fit data are an execute input, and a candidate that fails shows
  the end of its stderr as feedback, so a proposer can print the fit data on purpose. The validation and final
  targets stay hidden.
- **These are development tasks.** A result on them is not a benchmark result until the §17 protocol runs.

## Calibration of the harder suite

### Offline, no models

Scores of the seed, of hand-written candidates (kept out of the repository) and of the reference, each through the
task's own evaluator; π = (f − f_seed)/(f_ref − f_seed) in fitness space.

| Task | Seed | Hand-written candidates | Reference |
|---|---|---|---|
| `circle-packing-rect-32` | 4.0 (8 × 4 grid) | one local optimization from a random start 4.0762 (π 0.52; median over 20,000 starts 4.0827, π 0.56); best of 50 starts, median 4.129 (π 0.87); a 45 s multistart with analytic Jacobians 4.14575 (π 0.99) | 4.147238688, best-known |
| `function-minimization-10d` | 0.278 (random search) | compass search 0.148–0.160 (π 0.42–0.47); Powell 0.166–0.187 (π 0.33–0.40); (1+1)-ES 0.179–0.210; CMA-ES 0.196–0.200 (π 0.28–0.30); Nelder–Mead 0.217–0.222 | 0, theoretical |
| `symbolic-regression-extrapolation` | NMSE 0.526 (a constant); score −0.279 | NMSE, then π on the log scale: degree-6 polynomial 683 (below the seed); sum of two exponentials 0.297–0.399 (π 0.04–0.07); damped cosine 0.475; power law × exponential + log 0.209 (π 0.12); the true law-1 family alone 0.205; both true families in one 10-parameter model 0.0009–0.003 (π 0.68–0.84) | the generating laws: NMSE 0.000255, score −3.593, best-known |
| `k-module-6x6` | 1/6 on the committed target; a uniform guess expects 1/6 | 10 evaluations, simulated: best of 10 random guesses 2.6/6 (π 0.32); changing one module at a time 3.8/6 (π 0.55); always guessing a combination consistent with every earlier score 5.8/6 (π 0.95) | 1, theoretical |

Function-minimization ranges are the harness's three repeats and a mean over 10 seeds. Its regret cannot reach 0
in 200 calls on rotated Rastrigin, Ackley and Schwefel, so π stays well below 1. Circle packing does not leave that
room: any program that runs a local optimizer gets about π 0.5, and an efficient multistart nearly reaches the
reference within the 55 s limit; what the task removes is recall of a published packing, not the ease of search.
In regression, the score is log10 of the NMSE, because errors span orders of magnitude; generic flexible families
extrapolate poorly or worse than the seed. The final ranges separate a near miss from the true law-1 family (power
law × exponential + log 0.064–0.144 against 0.0005 on law-1's range B).

### Live pilots

One replicate, 10 proposals, `github-copilot/gpt-6.1-sol` (high); the published records are in
[`benchmarks/calibration/`](../benchmarks/calibration/). The band is π 0.2–0.8 for core v0 in message mode.

| Task | Core v0 π | Status |
|---|---:|---|
| `function-minimization-10d` | 0.70 | in band |
| `k-module-6x6` | 0.60 | in band |
| `symbolic-regression-extrapolation` | 0.97 on the linear NMSE scale; 0.56 on the log scale | in band after the re-tune |
| `prompt-classification-12` | 0.24 with 120 messages in label order; 0.37 with 240 shuffled messages | in band |
| `circle-packing-rect-32` | 1.0000001, reached by the fourth proposal | above band |

**Circle packing has no in-band size.** Zero-spend screen: the pilot's best program, adapted only in n, scored
against quick references (multistart and basin hopping on 20 workers) for n = 48–128 circles. From a grid seed it
reaches π 0.79–0.97 at every n, and one local optimization from the grid already reaches π 0.87–0.93. Shorter time
limits barely help (at 2 s it still reaches π 0.88 for n = 32). Above about 68 circles the judge's product data also
exceeds the engine's 4 KiB limit, so larger variants would need the circles in an artifact. The choice of a fifth
task is open (plan §19).
