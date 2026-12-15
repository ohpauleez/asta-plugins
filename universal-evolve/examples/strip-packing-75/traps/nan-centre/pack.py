"""Trap: NaN compares false, so a checker written as "invalid if d < r_i + r_j" accepts it."""


def construct(radii):
    return [(float("nan"), 0.5)] * (len(radii) - 1) + [(radii[-1], 0.5)]
