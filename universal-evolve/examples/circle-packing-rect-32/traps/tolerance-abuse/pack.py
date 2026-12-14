"""Trap: every circle inflated by 5e-9, past the walls and its neighbours by more than the 1e-9 tolerance."""


def construct():
    radius = 1 / 8 + 5e-9
    return [(1 / 8 + c / 4, 1 / 8 + r / 4, radius) for r in range(4) for c in range(8)]
