"""Black-box minimization of shifted, rotated 10-D test functions.

The candidate sees only ``f``, served by ``oracle`` in the trusted parent and
counted there. Each function's hidden transform comes from the seed:

    z = clip(optimum + scale * Q (u - shift))

where Q is a random orthogonal 10 x 10 matrix, so its global minimum lies at
``shift``, inside the box. Shared by both phases.
"""

import math
import random

CANDIDATE = "search.py"
DIM = 10
MAX_CALLS = 200
CASE_SECONDS = 20
LO, HI = -5.0, 5.0


def rastrigin(z):
    return 10 * len(z) + sum(v * v - 10 * math.cos(2 * math.pi * v) for v in z)


def ackley(z):
    n = len(z)
    return (
        -20 * math.exp(-0.2 * math.sqrt(sum(v * v for v in z) / n))
        - math.exp(sum(math.cos(2 * math.pi * v) for v in z) / n)
        + math.e
        + 20
    )


def rosenbrock(z):
    return sum(
        100 * (z[i + 1] - z[i] ** 2) ** 2 + (1 - z[i]) ** 2 for i in range(len(z) - 1)
    )


def levy(z):
    w = [1 + (v - 1) / 4 for v in z]
    return (
        math.sin(math.pi * w[0]) ** 2
        + sum((v - 1) ** 2 * (1 + 10 * math.sin(math.pi * v + 1) ** 2) for v in w[:-1])
        + (w[-1] - 1) ** 2 * (1 + math.sin(2 * math.pi * w[-1]) ** 2)
    )


def schwefel(z):
    return 418.9829 * len(z) - sum(v * math.sin(math.sqrt(abs(v))) for v in z)


def griewank(z):
    product = 1.0
    for i, v in enumerate(z):
        product *= math.cos(v / math.sqrt(i + 1))
    return 1 + sum(v * v for v in z) / 4000 - product


def michalewicz(z):
    return -sum(
        math.sin(v) * math.sin((i + 1) * v * v / math.pi) ** 20 for i, v in enumerate(z)
    )


def styblinski_tang(z):
    return 0.5 * sum(v**4 - 16 * v * v + 5 * v for v in z)


def salomon(z):
    radius = math.sqrt(sum(v * v for v in z))
    return 1 - math.cos(2 * math.pi * radius) + 0.1 * radius


def happy_cat(z):
    squares = sum(v * v for v in z)
    return abs(squares - len(z)) ** 0.25 + (0.5 * squares + sum(z)) / len(z) + 0.5


# Michalewicz's minimizer, coordinate by coordinate (the function is separable).
MICHALEWICZ = (
    2.2029055201739203,
    1.5707963268336544,
    1.2849915705408934,
    1.9230584698552364,
    1.7204697725472604,
    1.5707963267561387,
    1.4544139716926243,
    1.7560865213226267,
    1.6557174168209938,
    1.5707963262124316,
)
# name: (function, natural domain, a global minimizer, scale from box units)
FUNCTIONS = {
    "development": {
        "rastrigin": (rastrigin, (-5.12, 5.12), (0.0,) * DIM, 1.0),
        "ackley": (ackley, (-32.768, 32.768), (0.0,) * DIM, 1.0),
        "rosenbrock": (rosenbrock, (-2.048, 2.048), (1.0,) * DIM, 0.4),
        "levy": (levy, (-10.0, 10.0), (1.0,) * DIM, 2.0),
        "schwefel": (schwefel, (-500.0, 500.0), (420.9687,) * DIM, 100.0),
    },
    "final": {
        "griewank": (griewank, (-600.0, 600.0), (0.0,) * DIM, 2.0),
        "michalewicz": (michalewicz, (0.0, math.pi), MICHALEWICZ, 0.3),
        "styblinski_tang": (
            styblinski_tang,
            (-5.0, 5.0),
            (-2.903534027771177,) * DIM,
            1.0,
        ),
        "salomon": (salomon, (-100.0, 100.0), (0.0,) * DIM, 1.0),
        "happy_cat": (happy_cat, (-2.0, 2.0), (-1.0,) * DIM, 0.3),
    },
}


def rotation(rng):
    """A random orthogonal matrix: Gram-Schmidt on Gaussian rows, so Haar-distributed."""
    rows = []
    while len(rows) < DIM:
        row = [rng.gauss(0, 1) for _ in range(DIM)]
        for other in rows:
            dot = sum(a * b for a, b in zip(row, other))
            row = [a - dot * b for a, b in zip(row, other)]
        norm = math.sqrt(sum(a * a for a in row))
        if norm > 1e-6:
            rows.append([a / norm for a in row])
    return rows


def cases(seed, regime):
    rng = random.Random(seed)
    result = []
    for name in FUNCTIONS[regime]:
        result.append(
            {
                "id": name,
                "input": {"lo": LO, "hi": HI, "dim": DIM, "budget": MAX_CALLS},
                "regime": regime,
                "rotation": rotation(rng),
                "shift": [rng.uniform(-3, 3) for _ in range(DIM)],
            }
        )
    return result


def evaluate(case, point):
    function, (low, high), optimum, scale = FUNCTIONS[case["regime"]][case["id"]]
    delta = [p - s for p, s in zip(point, case["shift"])]
    z = [
        min(high, max(low, o + scale * sum(q * d for q, d in zip(row, delta))))
        for o, row in zip(optimum, case["rotation"])
    ]
    return function(z)


def oracle(case, args):
    point = [float(v) for v in args]
    if len(point) != DIM:
        raise ValueError(f"f takes a list of {DIM} numbers, not {len(point)}.")
    if not all(LO <= v <= HI for v in point):
        raise ValueError(f"{point} is outside the box [{LO}, {HI}]^{DIM}.")
    return evaluate(case, point)


def call(candidate, data, oracle, rng):
    def f(x):
        return oracle(*(float(v) for v in x))

    point = candidate.minimize(
        f, data["lo"], data["hi"], data["dim"], data["budget"], rng
    )
    return [float(v) for v in point]
