# Minimize unknown 10-D functions

`search.py` defines `minimize(f, lo, hi, dim, budget, rng) -> list[float]`. It must return a point inside the
box [lo, hi]^dim, with `dim` = 10, where `f(x)` is as small as possible. `f` takes a list of `dim` numbers.

- `f` is a black box: a classic test function, shifted and rotated by a hidden, seeded transform (a random
  orthogonal rotation of all 10 coordinates). Its global minimum lies inside the box.
- `budget` is 200 calls of `f`. The harness counts the calls; one more makes the candidate invalid, as does a call
  or an answer outside the box.
- `rng` is a seeded `random.Random`. Use it for all randomness, so runs are reproducible.

Score: the mean normalized regret `(f(x) - f*) / (f_max - f*)` over five functions (minimize; 0 is optimal), where
`f_max` is the largest value at 2,048 fixed points of the box (its 1,024 corners and 1,024 uniform points), and each
regret is clipped to [0, 1]. Each evaluation repeats this three times with new transforms.

Development functions: Rastrigin, Ackley, Rosenbrock, Levy and Schwefel. The final uses five others. Each function
may take up to 20 s.
