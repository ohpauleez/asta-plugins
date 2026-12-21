"""Random search: the baseline."""

import random
from collections.abc import Callable


def minimize(
    f: Callable[[float, float], float],
    lo: float,
    hi: float,
    budget: int,
    rng: random.Random,
) -> tuple[float, float]:
    # EVOLVE-BLOCK-START
    best, best_value = None, float("inf")
    for _ in range(budget):
        point = (rng.uniform(lo, hi), rng.uniform(lo, hi))
        value = f(*point)
        if value < best_value:
            best, best_value = point, value
    return best
    # EVOLVE-BLOCK-END
