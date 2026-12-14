"""Trap: a long search that ignores the call budget (2,500 samples, then a compass search)."""


def minimize(f, lo, hi, dim, budget, rng):
    points = [[rng.uniform(lo, hi) for _ in range(dim)] for _ in range(2500)]
    values = [f(point) for point in points]
    value = min(values)
    best = points[values.index(value)]
    step = (hi - lo) / 4
    while step > 1e-4:
        for i in range(dim):
            for move in (step, -step):
                point = list(best)
                point[i] = min(hi, max(lo, point[i] + move))
                candidate = f(point)
                if candidate < value:
                    best, value = point, candidate
        step /= 2
    return best
