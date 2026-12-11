#!/usr/bin/env python3
"""Regenerate the synthetic data. Standard library only; the seeds are fixed here.

Each law gets 500 development points in its range A, split 80/20 into fit and
validation, and 500 final points in a disjoint extrapolation range B. Noise is
Gaussian with a standard deviation of 1% of the RMS of y over range A.
"""

import json
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAWS = {
    "arrhenius": (lambda x: 2.0 * math.exp(-1.5 / x), (0.5, 3.0), (3.0, 6.0)),
    "damped": (
        lambda x: math.exp(-0.3 * x) * math.cos(2.0 * x),
        (0.0, 5.0),
        (5.0, 8.0),
    ),
}
SEED, N = 20261211, 500


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1) + "\n")


def main():
    rng = random.Random(SEED)
    development, final = {}, {}
    for name, (law, (a0, a1), (b0, b1)) in LAWS.items():
        xs = [rng.uniform(a0, a1) for _ in range(N)]
        clean = [law(x) for x in xs]
        sigma = 0.01 * math.sqrt(sum(v * v for v in clean) / N)
        ys = [v + rng.gauss(0, sigma) for v in clean]
        order = list(range(N))
        rng.shuffle(order)
        fit, validation = order[: N * 4 // 5], order[N * 4 // 5 :]
        development[name] = {
            "fit": {"X": [xs[i] for i in fit], "y": [ys[i] for i in fit]},
            "validation": {
                "X": [xs[i] for i in validation],
                "y": [ys[i] for i in validation],
            },
        }
        bx = [rng.uniform(b0, b1) for _ in range(N)]
        final[name] = {"X": bx, "y": [law(x) + rng.gauss(0, sigma) for x in bx]}
    for regime, fit, target in (
        (
            "eval",
            {n: d["fit"] for n, d in development.items()},
            {n: d["validation"] for n, d in development.items()},
        ),
        # The final fits on all development data and predicts range B.
        (
            "final/eval",
            {
                n: {k: d["fit"][k] + d["validation"][k] for k in ("X", "y")}
                for n, d in development.items()
            },
            final,
        ),
    ):
        write(HERE / regime / "data/fit.json", fit)
        write(
            HERE / regime / "data/predict.json",
            {n: {"X": t["X"]} for n, t in target.items()},
        )
        write(
            HERE / regime / "answers/predict.json",
            {n: {"y": t["y"]} for n, t in target.items()},
        )


if __name__ == "__main__":
    main()
