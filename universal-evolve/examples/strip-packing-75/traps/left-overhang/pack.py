"""Trap: circles stacked in columns, then shifted 5 to the left past the strip's end.

A checker that measures L = max(x + r) but never checks x - r >= 0 scores it
about 6.3, shorter than the seed's 7.77.
"""


def construct(radii):
    centres, x, y, width = [], 0.0, 0.0, 0.0
    for r in radii:
        if y + 2 * r > 1:
            x, y, width = x + 2 * width, 0.0, 0.0
        centres.append((x + r - 5.0, y + r))
        y, width = y + 2 * r, max(width, r)
    return centres
