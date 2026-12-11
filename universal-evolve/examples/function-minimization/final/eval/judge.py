"""Trusted scoring: normalized regret, recomputed here from the returned points."""

import importlib.util
import math
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "problem", Path(__file__).with_name("problem.py")
)
problem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(problem)
GRID = 100


def score(cases, records):
    instances = []
    for case, record in zip(cases, records):
        point = record["result"]
        if not (
            isinstance(point, list)
            and len(point) == 2
            and all(math.isfinite(v) and problem.LO <= v <= problem.HI for v in point)
        ):
            return {
                "valid": False,
                "gates": {"inside_box": False},
                "feedback": f"{case['id']}: the answer must be a finite point inside the box.",
            }
        best = problem.evaluate(case, case["shift"])
        step = (problem.HI - problem.LO) / GRID
        worst = max(
            problem.evaluate(case, (problem.LO + i * step, problem.LO + j * step))
            for i in range(GRID + 1)
            for j in range(GRID + 1)
        )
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
