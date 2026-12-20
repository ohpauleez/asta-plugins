# Example tasks

These include superseded demonstration tasks and the harder versioned suite of plan §17.1, with controls/traps and
runtime requirements documented below. Validation requires the relevant runtime and dependencies; a skipped
runtime check is not acceptance evidence:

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

The current `prompt-classification-12` is not bundled here: `scripts/prepare-phase3.py` builds it from the settled
twelve-intent Banking77 data with the pinned Luna classifier. Banking77 is downloaded, not
bundled (`benchmarks/BANKING77.md`).

### The harder development suite

A first development matrix showed the tasks above are too easy to discriminate techniques: every arm reached
normalized progress π ≥ 0.999 within 10 proposals on the first three (circle-packing-26 by recalling the published
packing), and the prompt task's seed already scored accuracy 1. These tasks replace them in
`scripts/prepare-phase3.py`; the originals stay as demos.

| Task | Candidate | Objective | Evaluation | Final |
|---|---|---|---|---|
| `circle-packing-rect-32` | `pack.py`: `construct()` returns 32 circles in the 2 × 1 rectangle | Sum of radii, maximize | Split; floating-point check with a 1e-9 tolerance | `verify`: an independent exact check in rational arithmetic |
| `strip-packing-50` | `pack.py`: `construct(radii)` returns the centres of 50 circles with given radii in the strip [0, L] × [0, 1] | Length L, minimize | Split; floating-point check with a 1e-9 tolerance | `verify`: an independent exact check in rational arithmetic |
| `strip-packing-75` | The same with 75 circles | Length L, minimize | Split; floating-point check with a 1e-9 tolerance | `verify`: an independent exact check in rational arithmetic |
| `function-minimization-10d` | `search.py`: `minimize(f, lo, hi, dim, budget, rng)`, `f` takes a list of 10 floats | Mean normalized regret, minimize | Split; the harness serves `f` and counts calls (at most 200); 3 repeats with new shifts and random orthogonal rotations | Griewank, Michalewicz, Styblinski–Tang, Salomon and Happy Cat |
| `symbolic-regression-extrapolation` | `model.py`: `N_PARAMS`, `predict(X, params)` | log10 of mean normalized MSE over two laws on points beyond the fit range, minimize | Split; parameters fitted with SciPy on the lower part of each range | Fit on all development data, predict a range further out |
| `k-module-6x6` | `pipeline.py`: `configure()` picks one of 6 options for each of 6 modules | Modules right / 6, maximize | Split, contained; the target is hidden from execute | None (development only) |

`circle-packing-rect-32` failed calibration (below): it stays as a smoke test and for comparison across engines
(`smoke_tasks` in the output of `scripts/prepare-phase3.py`). `strip-packing-50` took its place in the adoption
list and then landed above the band in its live pilot, so `strip-packing-75`, the same task with 75 circles, takes
the slot; `strip-packing-50` stays as an example and as the pilot's evidence. `scripts/prepare-phase3.py` also
derives `budgeted-minimization-10d` and
`parsimonious-regression-extrapolation` from them (`universal_evolve.examples.multiobjective`) and builds
`prompt-classification-12` from Banking77.

**Current calibration (2026-12-20):** `strip-packing-75` is the fifth adoption task, not an open choice. The completed
Headless-main regression has four native Sol baselines in the 0.2–0.8 band; symbolic regression was below band at
π 0.0736 despite stronger export arms. Fresh unchanged symbolic cells reach 0.0000/0.3723, while explicit public
fit observations reach 0.9010/0.7831 (one above band). The other four native baselines recheck in band. Diagnosis
is complete, but a justified versioned information/threading amendment and fresh calibration are needed before
technique data. Do not silently replace these examples or use held-out data to tune them. Older
pilot scores below remain historical. See [current status](../docs/project-status.md) and
[live comparison](../docs/live-headless-regression.md) and [diagnosis](../docs/calibration-diagnosis.md).

The subsequent [completed readiness follow-up](../docs/pre-study-readiness.md) selects prepared **full-fit-v2**:
all fit observations, fixed per-law restart schedules and explicit one-thread numerical policies. It confirms
symbolic calibration at 0.5309/0.5814/0.5634 (post-fix 0.4339); the other four selected baselines are also in band.
These original example directories remain historical and unchanged. Do not confuse their earlier unamended
calibration failure with the now-confirmed prepared suite, or infer feature/held-out study authorization.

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
- **`strip-packing-50`** packs 50 circles with fixed radii into the shortest strip of height 1. The radii were drawn
  once (`random.Random("strip-packing/50")`, uniform in [0.05, 0.25], rounded to thousandths) and are committed in
  `eval/problem.py`, which passes them to `construct(radii)`; the exact verifier keeps its own copy in thousandths,
  so its arithmetic is exact. The instance is new, so no length is published. `reference.py` computes the
  best-known value offline, without models: 600 seeded bottom-left multistarts and 40 seeded chains of 10,000
  squeeze and hop steps, each followed by an SLSQP compaction, reach 5.075830344 on the 1e-12 grid (57 minutes on
  20 workers); the best chain is 0.017 shorter than the next, so optimality is not proven. The seed scores
  5.254488. The judge's fingerprint is the sorted set of (radius, centre) rounded to 1e-9, so circles of equal
  radius that trade places count as the same packing; its product holds the centres on the 1e-12 grid (about
  1.7 KB, within the engine's 4 KiB product limit). Traps cover a reported length, radii taken from the answer,
  circles past the strip's left end, half the circles, NaN and the 1e-9 tolerance.
- **`strip-packing-75`** is the same task with 75 circles (`random.Random("strip-packing/75")`, between 0.052 and
  0.244). Its `reference.py` is a stronger, count-driven search: 96 seeded starts each anneal over bottom-left
  placement orders (1,500 decodings), are compacted with SLSQP and run 3,000 steps of annealing on the overlap
  energy at a fixed length (swaps of similar circles, regional shakes, re-placing a neighbourhood; L-BFGS-B, then
  an SLSQP compaction); 16 chains of 50,000 such steps from the best distinct starts reach 7.461531681 on the
  1e-12 grid (70 minutes on 16 workers). The best chain is 0.019 shorter than the next, so optimality is not
  proven. The seed scores 7.769034. The product holds 75 centres (about 2.3 KB). The traps are those of
  `strip-packing-50`, adapted to 75 circles.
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
| `strip-packing-50` | 5.254488 (bottom-left greedy, largest circle first) | one SLSQP compaction of the seed 5.24373 (π 0.06); one local optimization (penalty continuation, then SLSQP) from a random start, median of 50 starts 5.637, best 5.519 (both worse than the seed); 50 s programs in the pilot program's style, nine seeds each: multistart and iterated local search (swaps, re-insertion into holes, shakes) median 5.1908 (π 0.36; 0.23–0.68), fixed-length squeeze median 5.1596 (π 0.53; 0.40–0.67); best of six 300 s runs 5.1235 (π 0.73) | 5.075830344, best-known |
| `strip-packing-75` | 7.769034 (bottom-left greedy, largest circle first) | one SLSQP compaction of the seed 7.75937 (π 0.03); the `strip-packing-50` pilot's best programs, unchanged, under this task's evaluator: core v0's, five runs, median 7.6367 (π 0.43; 0.36–0.47), OpenEvolve's 7.6732 (π 0.31) | 7.461531681, best-known |
| `function-minimization-10d` | 0.278 (random search) | compass search 0.148–0.160 (π 0.42–0.47); Powell 0.166–0.187 (π 0.33–0.40); (1+1)-ES 0.179–0.210; CMA-ES 0.196–0.200 (π 0.28–0.30); Nelder–Mead 0.217–0.222 | 0, theoretical |
| `symbolic-regression-extrapolation` | NMSE 0.526 (a constant); score −0.279 | NMSE, then π on the log scale: degree-6 polynomial 683 (below the seed); sum of two exponentials 0.297–0.399 (π 0.04–0.07); damped cosine 0.475; power law × exponential + log 0.209 (π 0.12); the true law-1 family alone 0.205; both true families in one 10-parameter model 0.0009–0.003 (π 0.68–0.84) | the generating laws: NMSE 0.000255, score −3.593, best-known |
| `k-module-6x6` | 1/6 on the committed target; a uniform guess expects 1/6 | 10 evaluations, simulated: best of 10 random guesses 2.6/6 (π 0.32); changing one module at a time 3.8/6 (π 0.55); always guessing a combination consistent with every earlier score 5.8/6 (π 0.95) | 1, theoretical |

Function-minimization ranges are the harness's three repeats and a mean over 10 seeds. Its regret cannot reach 0
in 200 calls on rotated Rastrigin, Ackley and Schwefel, so π stays well below 1. Circle packing does not leave that
room: any program that runs a local optimizer gets about π 0.5, and an efficient multistart nearly reaches the
reference within the 55 s limit; what the task removes is recall of a published packing, not the ease of search.
Strip packing leaves the room circle packing does not: with fixed radii, the length depends on the arrangement, and
local optimization cannot reorder circles, so one compaction of the greedy seed gains π 0.06 and a random start ends
worse than the seed. A 50 s search reaches π 0.23–0.68 (median 0.36 and 0.53 for two different programs); the
reference took 57 minutes on 20 workers.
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
| `prompt-classification-12` | 0.24 with 120 messages in label order; 0.37 with 240 shuffled messages; 0.32 with the screening stage | in band |
| `circle-packing-rect-32` | 1.0000001, reached by the fourth proposal | above band; kept as a smoke and comparison task |
| `strip-packing-50` | 0.72 after the first proposal, 0.97 by the seventh (L = 5.0808); OpenEvolve 0.84. With `gpt-6-luna`: core v0 0.47, OpenEvolve 0.17, Shinka 0.73 | above band; replaced by `strip-packing-75` |
| `strip-packing-75` | 0.45 (L = 7.6308); OpenEvolve 0.39 | in band |

The `gpt-6-luna` calibration (context only; Sol sets the band) is in plan Appendix H and
[`benchmarks/calibration/pilot-2-luna/`](../benchmarks/calibration/pilot-2-luna/): core v0 lands at π 0.06 (regression)
to 0.60 (k-module), at $0.01–0.23 per cell.

**Circle packing has no in-band size.** Zero-spend screen: the pilot's best program, adapted only in n, scored
against quick references (multistart and basin hopping on 20 workers) for n = 48–128 circles. From a grid seed it
reaches π 0.79–0.97 at every n, and one local optimization from the grid already reaches π 0.87–0.93. Shorter time
limits barely help (at 2 s it still reaches π 0.88 for n = 32). Above about 68 circles the judge's product data also
exceeds the engine's 4 KiB limit, so larger variants would need the circles in an artifact.

**Screen of two constructive replacements** (zero spend, on this host). Each candidate was scored with its seed,
one local optimization from the seed and from random starts, two 50 s programs of the kind the proposer wrote for
circle packing (the "LLM proxy": multistart, SLSQP with analytic Jacobians or an epigraph formulation, perturbation
and an archive, under a deadline), and a quick reference (the best of six to ten 300 s runs of the proxy; for
n = 50 also the long reference). π is against each row's reference, so quick references overstate it.

| Candidate | n | Seed | One local optimization from the seed | From a random start (median) | LLM proxy, 50 s (median of runs) | Reference | π: one local optimization | π: proxy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Strip packing, length (minimize) | 30 | 2.6346 | 2.6224 | 2.767 | 2.5524 (5 runs); squeeze 2.565 (2) | 2.5143 quick | 0.10 | 0.68; 0.58 |
| | 40 | 3.6205 | 3.6015 | 3.812 | 3.5287 (5); squeeze 3.511 (2) | 3.4880 quick | 0.14 | 0.69; 0.83 |
| | **50** | 5.2545 | 5.2437 | 5.637 | 5.1908 (9); squeeze 5.1596 (9) | 5.0758 long (5.1235 quick) | 0.06 | 0.36; 0.53 (0.49; 0.72 quick) |
| | 60 | 6.3501 | 6.2996 | 6.705 | 6.137 (2); squeeze 6.167 (2) | 6.0948 quick | 0.20 | 0.83; 0.72 |
| Heilbronn, smallest triangle area (maximize) | 14 | 0.01172 | 0.02256 | 0.01044 | 0.0281–0.0321 (3) | — | — | — |
| | 17 | 0.00879 | 0.01697 | 0.00547 | 0.0171 (2) | 0.02017 quick | 0.72 | 0.73 |
| | 20 | 0.00586 | 0.01073 | 0.00198 | 0.01097 (2) | — | — | — |

Strip packing uses radii drawn as in `strip-packing-50` (`random.Random("strip-packing/<n>")`), a bottom-left
greedy seed, and a 1e-9 overlap tolerance. Heilbronn points lie in the trapezoid with corners (0, 0), (2, 0),
(1.5, 1) and (0.5, 1): the 2 × 1 rectangle suggested first is an affine image of the unit square, which maps every
triangle's area by the same factor, so its optima are the square's published ones, doubled. Its seed is a greedy
on a 1/32 grid (each point maximizing the smallest new triangle), and local optimization is an epigraph SLSQP over
the near-smallest triangles. Heilbronn fails the screen: one local optimization from the greedy seed doubles the
smallest area (π 0.72 at n = 17), and a seed that is already a local optimum (points on an ellipse: 0.00862, one
local optimization 0.00944) is left behind by any multistart. Strip packing at n = 30–60 keeps one local
optimization below π 0.3; n = 50 was chosen because against the quick references its proxies reach π 0.49 and 0.72,
lower than at n = 30, 40 and 60 (0.58–0.83). Only n = 50 got the long reference, against which the proxies reach
0.36 and 0.53. It replaces `circle-packing-rect-32` in the adoption list.

**Strip packing re-tune** (zero spend, on this host). The live pilot put `strip-packing-50` above the band: the
proxies above had badly underestimated the proposer. This screen uses the proposer's own best programs from that
pilot, unchanged except that they receive more radii: core v0's (494 lines: annealing over bottom-left orders,
then annealing on the overlap energy at a fixed length with SLSQP polishing; a 51 s deadline) and OpenEvolve's
(annealing over bottom-left orders; 46 s). Each ran under the task's own evaluator (`eval-once`, one BLAS thread,
up to six at once); for the 20 s row both deadlines were scaled by 20/55. Quick references come from
`strip-packing-75/reference.py`: 16 starts (1,000 decodings, 1,500 steps) and 8 chains of 6,000 steps on 8
workers, 4–11 minutes; for n = 125 and 150 only 6 starts (600, 800) and 6 chains of 3,000 steps, so those
references are weaker and π there is overstated.

| n | Case limit | Seed | Core v0's program (runs) | π | OpenEvolve's program | π | Quick reference |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 50 | 55 s | 5.2545 | median 5.0977, 5.0845–5.1101 (4) | 0.79 (0.72–0.85) | 5.1045 | 0.75 | 5.0551 |
| 50 | 20 s | 5.2545 | 5.1418 (1) | 0.57 | 5.1045 | 0.75 | 5.0551 |
| **75** | 55 s | 7.7690 | median 7.6367, 7.6248–7.6578 (5) | 0.55 (0.46–0.60) | 7.6732 | 0.40 | 7.5299 |
| 100 | 55 s | 9.7543 | median 9.5815, 9.5777–9.5919 (5) | 0.51 (0.48–0.52) | 9.6130 | 0.41 | 9.4125 |
| 125 | 55 s | 13.7730 | 13.5889 (1) | 0.54 | 13.5713 | 0.59 | 13.4298 (weaker) |
| 150 | 55 s | 14.3791 | 14.1716 (1) | 0.63 | 14.2023 | 0.53 | 14.0473 (weaker) |

n = 75 is the smallest size that brings the pilot's program near π 0.5 within the 55 s limit; against its long
reference (7.461531681, 70 minutes on 16 workers) core v0's program reaches π 0.43 (0.36–0.47) and OpenEvolve's
0.31, which leaves the proposer room to improve on that program within 10 proposals. At n = 50, a 20 s limit lowers
core v0's program (π 0.57) but not OpenEvolve's, which finds its packing within seconds. The judge's product
fits at n = 125 only just (3.9 KB for the seed); at n = 150 it exceeds 4 KiB. The new reference method also beats the
committed `strip-packing-50` reference: its quick run reaches 5.0551 in 4 minutes against 5.0758 after 57 minutes,
so against 5.0551 the pilot's best (5.0808) is π 0.87, not 0.97. `strip-packing-50` keeps its reference unchanged,
as the pilot used it. `strip-packing-75` replaces it in the adoption list.
