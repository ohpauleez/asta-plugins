"""Model discovery: the candidate fits a law on one range and predicts another.

Each case is one group of data. The candidate's ``fit(X, y)`` sees only the fit
split; ``expression(X, theta)`` then predicts the extrapolation split, whose
targets live in ``answers/``, which execute never sees. Shared by both phases.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = "law.py"
CASE_SECONDS = 20


def cases(seed, regime):
    fit = json.loads((HERE / "data" / "fit.json").read_text())
    target = json.loads((HERE / "data" / "extrapolate.json").read_text())
    return [
        {
            "id": group,
            "input": {
                "fit_X": fit[group]["X"],
                "fit_y": fit[group]["y"],
                "X": target[group]["X"],
            },
        }
        for group in sorted(fit)
    ]


def call(candidate, data, oracle, rng):
    theta = candidate.fit(data["fit_X"], data["fit_y"])
    return candidate.expression(data["X"], theta)
