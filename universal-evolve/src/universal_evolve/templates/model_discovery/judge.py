"""Trusted scoring: normalized MSE on the extrapolation split, one instance per group."""

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def score(cases, records):
    answers = json.loads((HERE / "answers" / "extrapolate.json").read_text())
    instances = []
    for case, record in zip(cases, records):
        y, predicted = answers[case["id"]]["y"], record["result"]
        if not (
            isinstance(predicted, list)
            and len(predicted) == len(y)
            and all(type(v) in (int, float) and math.isfinite(v) for v in predicted)
        ):
            return {
                "valid": False,
                "gates": {"finite_predictions": False},
                "feedback": f"Group {case['id']}: expression(X, theta) must return "
                f"{len(y)} finite numbers, one per row of X.",
            }
        mean = sum(y) / len(y)
        variance = sum((v - mean) ** 2 for v in y) / len(y)
        mse = sum((p - v) ** 2 for p, v in zip(predicted, y)) / len(y)
        nmse = mse / variance
        if not math.isfinite(nmse):
            return {
                "valid": False,
                "feedback": f"Group {case['id']}: the error overflowed.",
            }
        instances.append(
            {"id": case["id"], "valid": True, "score": nmse, "metrics": {"mse": mse}}
        )
    nmse = sum(i["score"] for i in instances) / len(instances)
    worst = max(instances, key=lambda i: i["score"])
    return {
        "valid": True,
        "score": nmse,
        "gates": {"finite_predictions": True},
        "metrics": {"worst_group_nmse": worst["score"]},
        "instances": instances,
        "feedback": f"Mean normalized MSE on the extrapolation range: {nmse:.4g}. "
        f"Worst group: {worst['id']} ({worst['score']:.4g}).",
    }
