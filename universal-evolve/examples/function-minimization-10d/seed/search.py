"""Random search: the baseline."""

import random
from collections.abc import Callable


def minimize(
    f: Callable[[list[float]], float],
    lo: float,
    hi: float,
    dim: int,
    budget: int,
    rng: random.Random,
) -> list[float]:
    # EVOLVE-BLOCK-START
    best, best_value = None, float("inf")
    for _ in range(budget):
        point = [rng.uniform(lo, hi) for _ in range(dim)]
        value = f(point)
        if value < best_value:
            best, best_value = point, value
    return best
    # EVOLVE-BLOCK-END
