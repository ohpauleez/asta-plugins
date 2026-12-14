"""Independent exact verifier, written separately from the development check.

Centres are rounded to the nearest point of a 1e-12 grid and radii are rounded
down to it. Every condition is then checked exactly, in rational arithmetic,
with no tolerance, against the rectangle [0, 2] x [0, 1]. The score is the sum
of the rounded radii.
"""

from fractions import Fraction
from math import floor, isfinite

GRID = 10**12
WIDTH, HEIGHT = Fraction(2), Fraction(1)


def centre(value):
    return Fraction(round(value * GRID), GRID)


def radius(value):
    return Fraction(floor(value * GRID), GRID)


def score(cases, records):
    raw = records[0]["result"]
    if not isinstance(raw, list) or len(raw) != 32:
        return {"valid": False, "feedback": "Not 32 circles."}
    if not all(
        isinstance(c, list) and len(c) == 3 and all(isfinite(v) for v in c) for c in raw
    ):
        return {"valid": False, "feedback": "A circle is malformed or not finite."}
    circles = [(centre(x), centre(y), radius(r)) for x, y, r in raw]
    for index, (x, y, r) in enumerate(circles):
        if r <= 0 or x - r < 0 or y - r < 0 or x + r > WIDTH or y + r > HEIGHT:
            return {"valid": False, "feedback": f"Circle {index} fails exactly."}
    for i, (xi, yi, ri) in enumerate(circles):
        for j in range(i + 1, len(circles)):
            xj, yj, rj = circles[j]
            if (xi - xj) ** 2 + (yi - yj) ** 2 < (ri + rj) ** 2:
                return {
                    "valid": False,
                    "feedback": f"Circles {i} and {j} overlap exactly.",
                }
    total = sum(r for _, _, r in circles)
    return {
        "valid": True,
        "score": float(total),
        "metrics": {"exact_sum": str(total)},
        "feedback": "Exactly feasible on the 1e-12 grid.",
    }
