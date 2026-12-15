"""Trusted scoring: normalized MSE on the extrapolated points, one instance per law.

The MSE is divided by the variance of y over the law's whole development range
(``answers/predict.json`` records it), in both phases, so a short, flat stretch
of targets cannot inflate the error. The score is log10 of the mean over the
laws: errors span orders of magnitude, and on a linear scale reducing 0.5 to
0.02 would already count as 96% of the way to zero (plan §17.1).
"""

import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Keeps log10 finite; far below the noise floor (about 2.6e-4).
FLOOR = 1e-12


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
        mse = sum((p - v) ** 2 for p, v in zip(predicted, y)) / len(y)
        nmse = mse / answers[case["id"]]["variance"]
        if not math.isfinite(nmse):
            return {
                "valid": False,
                "feedback": f"Law {case['id']}: the error overflowed.",
            }
        instances.append(
            {
                "id": case["id"],
                "valid": True,
                "score": math.log10(max(nmse, FLOOR)),
                "metrics": {"mse": mse, "nmse": nmse},
            }
        )
    # Predictions rounded to 6 significant digits: equal for functionally identical
    # families (the fit is deterministic), whatever their text.
    canonical = [[float(f"{v:.6g}") for v in r["result"]] for r in records]
    nmse = sum(i["metrics"]["nmse"] for i in instances) / len(instances)
    worst = max(instances, key=lambda i: i["metrics"]["nmse"])
    return {
        "valid": True,
        "score": math.log10(max(nmse, FLOOR)),
        "gates": {"finite_predictions": True},
        "metrics": {"nmse": nmse, "worst_law_nmse": worst["metrics"]["nmse"]},
        "instances": instances,
        "fingerprint": hashlib.sha256(json.dumps(canonical).encode()).hexdigest()[:32],
        "feedback": f"Mean normalized MSE over the laws: {nmse:.4g} "
        f"(log10 {math.log10(max(nmse, FLOOR)):.4f}). "
        f"Worst law: {worst['id']} ({worst['metrics']['nmse']:.4g}).",
    }
