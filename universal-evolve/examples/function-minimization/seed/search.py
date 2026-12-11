"""Random search: the baseline."""


def minimize(f, lo, hi, budget, rng):
    # EVOLVE-BLOCK-START
    best, best_value = None, float("inf")
    for _ in range(budget):
        point = (rng.uniform(lo, hi), rng.uniform(lo, hi))
        value = f(*point)
        if value < best_value:
            best, best_value = point, value
    return best
    # EVOLVE-BLOCK-END
