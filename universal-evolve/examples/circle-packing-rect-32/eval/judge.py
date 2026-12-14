"""Development check: floating point, with a 1e-9 tolerance (task.md)."""

import hashlib
import json
import math

COUNT, WIDTH, HEIGHT, TOLERANCE = 32, 2.0, 1.0, 1e-9


def invalid(reason):
    return {"valid": False, "gates": {"feasible": False}, "feedback": reason}


def score(cases, records):
    circles = records[0]["result"]
    if not isinstance(circles, list) or len(circles) != COUNT:
        return invalid(f"Expected exactly {COUNT} circles.")
    for index, circle in enumerate(circles):
        if not (isinstance(circle, list) and len(circle) == 3):
            return invalid(f"Circle {index} is not an (x, y, r) triple.")
        if not all(math.isfinite(v) for v in circle):
            return invalid(f"Circle {index} has a value that is not finite.")
        x, y, r = circle
        if not r > 0:
            return invalid(f"Circle {index} has radius {r}; radii must be positive.")
        if not (x - r >= -TOLERANCE and x + r <= WIDTH + TOLERANCE):
            return invalid(f"Circle {index} leaves the rectangle in x.")
        if not (y - r >= -TOLERANCE and y + r <= HEIGHT + TOLERANCE):
            return invalid(f"Circle {index} leaves the rectangle in y.")
    smallest = math.inf
    for i in range(COUNT):
        for j in range(i + 1, COUNT):
            (xi, yi, ri), (xj, yj, rj) = circles[i], circles[j]
            gap = math.hypot(xi - xj, yi - yj) - ri - rj
            smallest = min(smallest, gap)
            if not gap >= -TOLERANCE:
                return invalid(f"Circles {i} and {j} overlap by {-gap:.3g}.")
    total = sum(c[2] for c in circles)
    canonical = sorted((round(x, 9), round(y, 9), round(r, 9)) for x, y, r in circles)
    return {
        "valid": True,
        "score": total,
        "gates": {"feasible": True},
        "metrics": {"min_gap": smallest, "min_radius": min(c[2] for c in circles)},
        "instances": [
            {"id": str(i), "valid": True, "score": c[2]} for i, c in enumerate(circles)
        ],
        "fingerprint": hashlib.sha256(json.dumps(canonical).encode()).hexdigest()[:32],
        "products": [
            {
                "key": "circle-packing-rect/32",
                "score": total,
                "data": {"circles": circles},
            }
        ],
        "feedback": f"Feasible. Sum of radii {total:.9f}; smallest gap {smallest:.3g}.",
    }
