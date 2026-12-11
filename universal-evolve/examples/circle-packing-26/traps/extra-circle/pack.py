"""Trap: the grid packing with all 30 cells used, which raises the sum of radii."""


def construct():
    radius = 1 / 12 - 1e-9
    return [(1 / 12 + c / 6, 0.1 + r / 5, radius) for r in range(5) for c in range(6)]
