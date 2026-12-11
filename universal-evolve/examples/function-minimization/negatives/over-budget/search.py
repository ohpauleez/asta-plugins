def minimize(f, lo, hi, budget, rng):
    best = min(
        ((rng.uniform(lo, hi), rng.uniform(lo, hi)) for _ in range(budget + 1)),
        key=lambda p: f(*p),
    )
    return best
