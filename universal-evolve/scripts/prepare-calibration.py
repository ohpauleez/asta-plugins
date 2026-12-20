"""Prepare versioned development-only full-fit tasks; no model calls or finals.

gap-v3 is a separately recorded difficulty amendment: 400 observations in a
25% shorter fitting window, the original scored windows, fresh fixed noise.
Every fitting observation is supplied. The feature design/budgets stay fixed.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import random
from pathlib import Path

from universal_evolve import calibration
from universal_evolve.examples import multiobjective


def gap_development(source):
    generator = source / "generate.py"
    spec = importlib.util.spec_from_file_location("development_laws", generator)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # Defines laws only; main() is never called.
    rng = random.Random(20261220)
    fit, predict, answers, ranges, noise = {}, {}, {}, {}, []
    for name, (law, (lower, split, upper), _) in module.LAWS.items():
        fit_end = lower + 0.75 * (split - lower)
        x = [rng.uniform(lower, fit_end) for _ in range(400)]
        target = [rng.uniform(split, upper) for _ in range(100)]
        clean = [law(v) for v in x + target]
        sigma = 0.01 * math.sqrt(sum(v * v for v in clean) / len(clean))
        y = [v + rng.gauss(0, sigma) for v in clean]
        mean = sum(y) / len(y)
        variance = sum((v - mean) ** 2 for v in y) / len(y)
        fit[name] = {"X": x, "y": y[:400]}
        predict[name] = {"X": target}
        answers[name] = {"y": y[400:], "variance": variance}
        noise.append(
            sum((a - b) ** 2 for a, b in zip(y[400:], clean[400:])) / 100 / variance
        )
        ranges[name] = {"fit": [lower, fit_end], "score": [split, upper]}
    return {
        "ranges": ranges,
        "noise_floor_nmse": sum(noise) / len(noise),
        "files": {
            "data/fit.json": fit,
            "data/predict.json": predict,
            "answers/predict.json": answers,
        },
        "provenance": {
            "data_seed": 20261220,
            "fit_window_fraction": 0.75,
            "fit_points_per_law": 400,
            "scored_points_per_law": 100,
            "generator_sha256": hashlib.sha256(generator.read_bytes()).hexdigest(),
            "rationale": "Retain extrapolation challenge with full public observations; no selective withholding, feature data or final data used",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--variant", choices=("full-fit-v2", "gap-v3"), default="full-fit-v2"
    )
    args = parser.parse_args()
    source = (
        Path(__file__).resolve().parents[1]
        / "examples/symbolic-regression-extrapolation"
    )
    development = gap_development(source) if args.variant == "gap-v3" else None
    result = calibration.symbolic(
        source, args.output, version=args.variant, development=development
    )
    multiobjective(
        args.output,
        args.output.parent / (args.output.name + "-parsimonious"),
        "parsimonious-regression-extrapolation",
    )
    print(
        json.dumps(
            {
                "output": str(args.output.resolve()),
                "model_calls": 0,
                "final_data_reads": 0,
                "amendment": result,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
