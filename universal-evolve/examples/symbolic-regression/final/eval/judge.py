"""Trusted scoring: normalized MSE on the prediction split, one instance per law."""

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def score(cases, records):
    answers = json.loads((HERE / "answers" / "predict.json").read_text())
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
                "feedback": f"Law {case['id']}: predict(X, params) must return "
                f"{len(y)} finite numbers, one per row of X.",
            }
        mean = sum(y) / len(y)
        variance = sum((v - mean) ** 2 for v in y) / len(y)
        mse = sum((p - v) ** 2 for p, v in zip(predicted, y)) / len(y)
        nmse = mse / variance
        if not math.isfinite(nmse):
            return {
                "valid": False,
                "feedback": f"Law {case['id']}: the error overflowed.",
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
        "metrics": {"worst_law_nmse": worst["score"]},
        "instances": instances,
        "feedback": f"Mean normalized MSE over the laws: {nmse:.4g}. "
        f"Worst law: {worst['id']} ({worst['score']:.4g}).",
    }
