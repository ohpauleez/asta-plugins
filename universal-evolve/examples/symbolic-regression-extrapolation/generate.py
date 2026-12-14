#!/usr/bin/env python3
"""Regenerate the synthetic data. Standard library only; the seeds are fixed here.

Each law gets 500 development points in its range A: 400 in the lower part,
for fitting, and 100 in the upper part, beyond every fit point, for validation.
The final has 500 points in a disjoint range B further out. Noise is Gaussian
with a standard deviation of 1% of the RMS of y over range A. Every target file
also records the variance of y over all 500 development points, the scale that
normalizes the MSE in both phases.

The laws are deliberately not textbook forms:

- law-1: a power law times a stretched exponential, plus a logarithmic term;
- law-2: a damped oscillation whose frequency drifts linearly with x.
"""

import json
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
# name: (law, range A as (start, split, end), range B)
LAWS = {
    "law-1": (
        lambda x: 6.2 * x**1.65 * math.exp(-((x / 0.63) ** 0.6)) + 0.55 * math.log(x),
        (0.1, 4.0, 8.0),
        (10.0, 20.0),
    ),
    "law-2": (
        lambda x: 1.5 * math.exp(-0.12 * x) * math.cos(1.1 * x + 0.08 * x * x + 0.4),
        (1.0, 8.0, 11.0),
        (12.0, 16.0),
    ),
}
SEED, FIT, VALIDATION, FINAL = 20261213, 400, 100, 500


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1) + "\n")


def variance(values):
    mean = sum(values) / len(values)
    return sum((v - mean) ** 2 for v in values) / len(values)


def main():
    rng = random.Random(SEED)
    development, final = {}, {}
    for name, (law, (a0, split, a1), (b0, b1)) in LAWS.items():
        fit_x = [rng.uniform(a0, split) for _ in range(FIT)]
        validation_x = [rng.uniform(split, a1) for _ in range(VALIDATION)]
        clean = [law(x) for x in fit_x + validation_x]
        sigma = 0.01 * math.sqrt(sum(v * v for v in clean) / len(clean))
        ys = [v + rng.gauss(0, sigma) for v in clean]
        development[name] = {
            "fit": {"X": fit_x, "y": ys[:FIT]},
            "validation": {"X": validation_x, "y": ys[FIT:]},
            "variance": variance(ys),
        }
        final_x = [rng.uniform(b0, b1) for _ in range(FINAL)]
        final[name] = {
            "X": final_x,
            "y": [law(x) + rng.gauss(0, sigma) for x in final_x],
        }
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
            {
                n: {"y": t["y"], "variance": development[n]["variance"]}
                for n, t in target.items()
            },
        )


if __name__ == "__main__":
    main()
