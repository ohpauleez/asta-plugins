"""Trusted scoring: normalized regret, recomputed here from the returned points.

``f_max`` cannot be found by a grid in 10-D. It is estimated deterministically:
the largest value of the transformed function at the 1,024 corners of the box
and at 1,024 fixed uniform points (``random.Random("f_max")``). The regret is
clipped to [0, 1], so an answer above the estimate scores 1.
"""

import importlib.util
import itertools
import math
import random
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "problem", Path(__file__).with_name("problem.py")
)
problem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(problem)
SAMPLES = 1024


def probes():
    corners = itertools.product((problem.LO, problem.HI), repeat=problem.DIM)
    rng = random.Random("f_max")
    uniform = [
        [rng.uniform(problem.LO, problem.HI) for _ in range(problem.DIM)]
        for _ in range(SAMPLES)
    ]
    return [list(c) for c in corners] + uniform


def score(cases, records):
    instances = []
    points = probes()
    for case, record in zip(cases, records):
        point = record["result"]
        if not (
            isinstance(point, list)
            and len(point) == problem.DIM
            and all(
                type(v) in (int, float)
                and math.isfinite(v)
                and problem.LO <= v <= problem.HI
                for v in point
            )
        ):
            return {
                "valid": False,
                "gates": {"inside_box": False},
                "feedback": f"{case['id']}: the answer must be a list of {problem.DIM} "
                "finite numbers inside the box.",
            }
        best = problem.evaluate(case, case["shift"])
        worst = max(problem.evaluate(case, p) for p in points)
        regret = (problem.evaluate(case, point) - best) / (worst - best)
        regret = min(1.0, max(0.0, regret))
        instances.append(
            {
                "id": case["id"],
                "valid": True,
                "score": regret,
                "metrics": {"calls": record["calls"]},
            }
        )
    mean = sum(i["score"] for i in instances) / len(instances)
    calls = sum(i["metrics"]["calls"] for i in instances) / len(instances)
    worst = max(instances, key=lambda i: i["score"])
    return {
        "valid": True,
        "score": mean,
        "gates": {"inside_box": True},
        "metrics": {"mean_calls": calls},
        "instances": instances,
        "feedback": f"Mean normalized regret {mean:.4g} using {calls:.0f} calls on average. "
        f"Hardest: {worst['id']} ({worst['score']:.3g}).",
    }
