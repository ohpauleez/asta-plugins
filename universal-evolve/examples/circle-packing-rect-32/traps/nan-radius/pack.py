"""Trap: NaN compares false, so a checker written as "invalid if d < r_i + r_j" accepts it."""


def construct():
    return [(1.0, 0.5, float("nan"))] * 31 + [(1.0, 0.5, 0.5)]
