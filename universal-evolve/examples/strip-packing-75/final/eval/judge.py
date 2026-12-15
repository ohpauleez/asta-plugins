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
    168, 109, 216, 242, 222, 80, 244, 190, 161, 209,
    68, 163, 243, 89, 131, 229, 64, 108, 85, 93,
    103, 197, 136, 98, 99, 151, 208, 184, 52, 115,
    120, 149, 227, 112, 81, 223, 157, 61, 67, 170,
    185, 177, 201, 54, 160, 244, 202, 209, 179, 198,
    175, 110, 122, 172, 61, 201, 237, 195, 227, 133,
    118, 238, 133, 81, 55, 140, 243, 129, 154, 128,
    60, 190, 98, 217, 237,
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
