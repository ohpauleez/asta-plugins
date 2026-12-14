def minimize(f, lo, hi, dim, budget, rng):
    points = [[rng.uniform(lo, hi) for _ in range(dim)] for _ in range(budget + 1)]
    return min(points, key=f)
