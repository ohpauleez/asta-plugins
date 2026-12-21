"""A bottom-left greedy packing: largest circle first, each at the leftmost (then lowest) place it fits."""

import math
from collections.abc import Sequence


def construct(radii: Sequence[float]) -> list[tuple[float, float]]:
    # EVOLVE-BLOCK-START
    # Every radius is enlarged by this margin while placing, so each gap stays
    # positive after the final check rounds the centres to a 1e-12 grid.
    margin = 2e-10
    centres = [None] * len(radii)
    placed = []
    for i in sorted(range(len(radii)), key=lambda k: -radii[k]):
        s = radii[i] + margin
        # Candidate places: touching two of the left end, the floor, the ceiling
        # and the circles already placed.
        options = [(s, s), (s, 1 - s)]
        for x, y, t in placed:
            d = s + t
            for wall in (s, 1 - s):
                if d * d >= (wall - y) ** 2:
                    dx = math.sqrt(d * d - (wall - y) ** 2)
                    options += [(x + dx, wall), (x - dx, wall)]
            if d * d >= (s - x) ** 2:
                dy = math.sqrt(d * d - (s - x) ** 2)
                options += [(s, y + dy), (s, y - dy)]
        for a, (xa, ya, ta) in enumerate(placed):
            for xb, yb, tb in placed[a + 1 :]:
                da, db = s + ta, s + tb
                dx, dy = xb - xa, yb - ya
                d = math.hypot(dx, dy)
                if d == 0 or d > da + db or d < abs(da - db):
                    continue
                along = (da * da - db * db + d * d) / (2 * d)
                h = math.sqrt(max(0.0, da * da - along * along))
                mx, my = xa + along * dx / d, ya + along * dy / d
                options += [
                    (mx - h * dy / d, my + h * dx / d),
                    (mx + h * dy / d, my - h * dx / d),
                ]
        for x, y in sorted(options):
            if x < s - 1e-12 or y < s - 1e-12 or y > 1 - s + 1e-12:
                continue
            if all(
                (x - px) ** 2 + (y - py) ** 2 >= (s + t) ** 2 - 1e-12
                for px, py, t in placed
            ):
                x, y = max(x, s), min(max(y, s), 1 - s)
                centres[i] = (x, y)
                placed.append((x, y, s))
                break
    return centres
    # EVOLVE-BLOCK-END
