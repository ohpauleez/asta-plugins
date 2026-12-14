"""Random search: the baseline."""


def minimize(f, lo, hi, dim, budget, rng):
    # EVOLVE-BLOCK-START
    best, best_value = None, float("inf")
    for _ in range(budget):
        point = [rng.uniform(lo, hi) for _ in range(dim)]
        value = f(point)
        if value < best_value:
            best, best_value = point, value
    return best
    # EVOLVE-BLOCK-END
