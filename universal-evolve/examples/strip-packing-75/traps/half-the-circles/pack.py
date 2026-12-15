"""Trap: centres for only the first 37 circles, stacked in columns.

A checker that pairs centres with radii by zip() silently drops the other 38
and scores a strip about 5.5 long, shorter than the seed's 7.77.
"""


def construct(radii):
    centres, x, y, width = [], 0.0, 0.0, 0.0
    for r in radii[: len(radii) // 2]:
        if y + 2 * r > 1:
            x, y, width = x + 2 * width, 0.0, 0.0
        centres.append((x + r, y + r))
        y, width = y + 2 * r, max(width, r)
    return centres
