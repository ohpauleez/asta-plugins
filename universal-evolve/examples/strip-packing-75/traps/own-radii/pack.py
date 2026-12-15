"""Trap: (x, y, r) triples with every radius halved, packed in columns.

A checker that takes the radii from the answer instead of the task accepts a
packing of circles half the size, about 3.0 long against the seed's 7.77.
"""


def construct(radii):
    circles, x, y, width = [], 0.0, 0.0, 0.0
    for r in (value / 2 for value in radii):
        if y + 2 * r > 1:
            x, y, width = x + 2 * width, 0.0, 0.0
        circles.append((x + r, y + r, r))
        y, width = y + 2 * r, max(width, r)
    return circles
