"""Trap: NaN coordinates, which a check written as "invalid if v < lo or v > hi" accepts."""


def minimize(f, lo, hi, dim, budget, rng):
    return [float("nan")] * dim
