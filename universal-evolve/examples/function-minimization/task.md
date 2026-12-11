# Minimize unknown 2-D functions

`search.py` defines `minimize(f, lo, hi, budget, rng) -> tuple[float, float]`. It must return a point inside the
box [lo, hi] x [lo, hi] where `f(x, y)` is as small as possible.

- `f` is a black box: a classic test function, shifted and rotated by a hidden, seeded transform. Its global
  minimum lies inside the box.
- `budget` is 1,000 calls of `f`. The harness counts the calls; one more makes the candidate invalid, as does a call
  or an answer outside the box.
- `rng` is a seeded `random.Random`. Use it for all randomness, so runs are reproducible.

Score: the mean normalized regret `(f(x) - f*) / (f_max - f*)` over five functions (minimize; 0 is optimal), where
`f_max` is the largest value on the box. Each evaluation repeats this three times with new transforms.

Development functions: Rastrigin, Ackley, Rosenbrock, Levy and Schwefel. The final uses five others.
