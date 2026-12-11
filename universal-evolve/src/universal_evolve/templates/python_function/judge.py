"""Trusted scoring for the task; execute never sees this file.

``score(cases, records)`` gets the cases from ``problem.cases`` and one record
per case, ``{id, result, calls, error}``, with ``error`` always empty: failed
cases never reach it. It returns the ``result.json`` fields.
"""

import math


def score(cases, records):
    values, predictions = cases[0]["input"], records[0]["result"]
    if not (
        isinstance(predictions, list)
        and len(predictions) == len(values)
        and all(type(v) in (int, float) and math.isfinite(v) for v in predictions)
    ):
        return {
            "valid": False,
            "gates": {"complete_finite_predictions": False},
            "feedback": f"Expected {len(values)} finite numbers, one per input.",
        }
    errors = [(p - x * x) ** 2 for p, x in zip(predictions, values)]
    mse = sum(errors) / len(errors)
    if not math.isfinite(mse):
        return {"valid": False, "feedback": "The squared error overflowed."}
    return {
        "valid": True,
        "score": mse,
        "gates": {"complete_finite_predictions": True},
        "instances": [
            {"id": str(i), "valid": True, "score": e} for i, e in enumerate(errors)
        ],
        "feedback": "All predictions were finite; reduce mean squared error.",
    }
