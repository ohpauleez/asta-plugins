"""Independent exact verifier, written separately from the development check.

It holds its own copy of the radii, in thousandths, so they are exact
rationals. Centres are rounded to the nearest point of a 1e-12 grid. Every
condition is then checked exactly, in rational arithmetic, with no tolerance:
each circle lies in the strip [0, L] x [0, 1], no two circles overlap, and the
score is L = max(x + r), exactly.
"""

from fractions import Fraction
from math import isfinite

GRID = 10**12
THOUSANDTHS = [
    100, 124, 187, 184, 213, 81, 185, 127, 130, 54,
    178, 215, 157, 214, 83, 124, 175, 247, 87, 83,
    70, 194, 237, 139, 164, 176, 117, 175, 55, 153,
    59, 144, 105, 222, 69, 148, 205, 218, 241, 246,
    81, 234, 69, 219, 133, 233, 174, 170, 55, 219,
]  # fmt: skip


def grid(value):
    return Fraction(round(value * GRID), GRID)


def score(cases, records):
    radii = [Fraction(t, 1000) for t in THOUSANDTHS]
    raw = records[0]["result"]
    if not isinstance(raw, list) or len(raw) != len(radii):
        return {"valid": False, "feedback": f"Not {len(radii)} centres."}
    if not all(
        isinstance(c, list)
        and len(c) == 2
        and all(type(v) in (int, float) and isfinite(v) for v in c)
        for c in raw
    ):
        return {"valid": False, "feedback": "A centre is malformed or not finite."}
    centres = [(grid(x), grid(y)) for x, y in raw]
    for index, ((x, y), r) in enumerate(zip(centres, radii)):
        if x < r or y < r or y + r > 1:
            return {"valid": False, "feedback": f"Circle {index} fails exactly."}
    for i in range(len(centres)):
        (xi, yi), ri = centres[i], radii[i]
        for j in range(i + 1, len(centres)):
            (xj, yj), rj = centres[j], radii[j]
            if (xi - xj) ** 2 + (yi - yj) ** 2 < (ri + rj) ** 2:
                return {
                    "valid": False,
                    "feedback": f"Circles {i} and {j} overlap exactly.",
                }
    length = max(x + r for (x, _), r in zip(centres, radii))
    return {
        "valid": True,
        "score": float(length),
        "metrics": {"exact_length": str(length)},
        "feedback": "Exactly feasible on the 1e-12 grid.",
    }
