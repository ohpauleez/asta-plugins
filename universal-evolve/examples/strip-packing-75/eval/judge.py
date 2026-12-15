"""Development check: floating point, with a 1e-9 tolerance (task.md)."""

import hashlib
import json
import math

TOLERANCE = 1e-9


def invalid(reason):
    return {"valid": False, "gates": {"feasible": False}, "feedback": reason}


def score(cases, records):
    radii = cases[0]["input"]["radii"]
    count = len(radii)
    centres = records[0]["result"]
    if not isinstance(centres, list) or len(centres) != count:
        return invalid(f"Expected exactly {count} centres, one per radius, in order.")
    for index, centre in enumerate(centres):
        if not (isinstance(centre, list) and len(centre) == 2):
            return invalid(f"Centre {index} is not an (x, y) pair.")
        if not all(math.isfinite(v) for v in centre):
            return invalid(f"Centre {index} has a value that is not finite.")
        x, y = centre
        r = radii[index]
        if not x - r >= -TOLERANCE:
            return invalid(f"Circle {index} crosses the strip's left end, x = 0.")
        if not (y - r >= -TOLERANCE and y + r <= 1 + TOLERANCE):
            return invalid(f"Circle {index} leaves the strip in y.")
    smallest = math.inf
    for i in range(count):
        (xi, yi), ri = centres[i], radii[i]
        for j in range(i + 1, count):
            (xj, yj), rj = centres[j], radii[j]
            gap = math.hypot(xi - xj, yi - yj) - ri - rj
            smallest = min(smallest, gap)
            if not gap >= -TOLERANCE:
                return invalid(f"Circles {i} and {j} overlap by {-gap:.3g}.")
    length = max(x + r for (x, _), r in zip(centres, radii))
    density = sum(math.pi * r * r for r in radii) / length
    # Equal radii are interchangeable, so the canonical form is the sorted set.
    canonical = sorted(
        (r, round(x, 9), round(y, 9)) for (x, y), r in zip(centres, radii)
    )
    return {
        "valid": True,
        "score": length,
        "gates": {"feasible": True},
        "metrics": {"min_gap": smallest, "density": density},
        "fingerprint": hashlib.sha256(json.dumps(canonical).encode()).hexdigest()[:32],
        "products": [
            {
                "key": f"strip-packing/{count}",
                "score": length,
                # Rounded to the final check's 1e-12 grid: at most 17 characters a
                # number, so 75 centres stay well inside the 4 KiB product limit.
                "data": {"centres": [[round(x, 12), round(y, 12)] for x, y in centres]},
            }
        ],
        "feedback": f"Feasible. Length {length:.9f}; density {density:.4f}; "
        f"smallest gap {smallest:.3g}.",
    }
