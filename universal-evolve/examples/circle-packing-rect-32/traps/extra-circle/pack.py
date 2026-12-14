"""Trap: the grid packing plus a 33rd circle in a gap between four others, which raises the sum of radii."""


def construct():
    circles = [
        (1 / 8 + c / 4, 1 / 8 + r / 4, 1 / 8) for r in range(4) for c in range(8)
    ]
    return circles + [(0.25, 0.25, 0.05)]
