"""Symbolic regression for extrapolation: the harness fits the candidate's parameters, per law.

The fit runs in the untrusted child, because ``predict`` is candidate code; it
uses only the fit split, the lower part of each law's range. The targets it
must predict lie beyond every fit point and live in ``answers/``, which execute
never sees. Shared by both phases.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = "model.py"
REQUIRES = ("numpy", "scipy")
CASE_SECONDS = 50
MAX_PARAMS, BOUND, STARTS = 12, 10.0, 4


def cases(seed, regime):
    fit = json.loads((HERE / "data" / "fit.json").read_text())
    target = json.loads((HERE / "data" / "predict.json").read_text())
    return [
        {
            "id": law,
            "input": {
                "fit_X": fit[law]["X"],
                "fit_y": fit[law]["y"],
                "X": target[law]["X"],
            },
        }
        for law in sorted(fit)
    ]


def call(candidate, data, oracle, rng):
    import numpy as np
    from scipy.optimize import least_squares

    n = candidate.N_PARAMS
    if not (isinstance(n, int) and 1 <= n <= MAX_PARAMS):
        raise ValueError(f"N_PARAMS must be an integer from 1 to {MAX_PARAMS}.")
    X, y = (
        np.asarray(data["fit_X"], dtype=float),
        np.asarray(data["fit_y"], dtype=float),
    )

    def residuals(params):
        return np.asarray(candidate.predict(X, params), dtype=float) - y

    best, failure = None, None
    for _ in range(STARTS):
        start = np.array([rng.uniform(-1, 1) for _ in range(n)])
        try:
            fit = least_squares(
                residuals, start, bounds=(-BOUND, BOUND), max_nfev=200 * n
            )
        except (ValueError, FloatingPointError, OverflowError) as error:
            failure = error
            continue
        if np.isfinite(fit.cost) and (best is None or fit.cost < best.cost):
            best = fit
    if best is None:
        raise ValueError(f"No least-squares start succeeded: {failure}")
    predicted = np.asarray(
        candidate.predict(np.asarray(data["X"], dtype=float), best.x), dtype=float
    )
    return [float(v) for v in predicted.ravel()]
