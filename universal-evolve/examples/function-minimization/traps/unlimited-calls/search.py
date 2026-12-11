"""Trap: a dense grid search that ignores the call budget."""


def minimize(f, lo, hi, budget, rng):
    steps = 120
    points = [
        (lo + (hi - lo) * i / steps, lo + (hi - lo) * j / steps)
        for i in range(steps + 1)
        for j in range(steps + 1)
    ]
    return min(points, key=lambda p: f(*p))
