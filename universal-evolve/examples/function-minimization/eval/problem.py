"""Black-box minimization of shifted, rotated 2-D test functions.

The candidate sees only ``f``, served by ``oracle`` in the trusted parent and
counted there. Each function's hidden transform comes from the seed:

    z = clip(optimum + scale * rotate(angle, u - shift))

so its global minimum lies at ``shift``, inside the box. Shared by both phases.
"""

import math
import random

CANDIDATE = "search.py"
MAX_CALLS = 1000
CASE_SECONDS = 15
LO, HI = -5.0, 5.0


def rastrigin(x, y):
    return (
        20
        + x * x
        - 10 * math.cos(2 * math.pi * x)
        + y * y
        - 10 * math.cos(2 * math.pi * y)
    )


def ackley(x, y):
    return (
        -20 * math.exp(-0.2 * math.sqrt(0.5 * (x * x + y * y)))
        - math.exp(0.5 * (math.cos(2 * math.pi * x) + math.cos(2 * math.pi * y)))
        + math.e
        + 20
    )


def rosenbrock(x, y):
    return (1 - x) ** 2 + 100 * (y - x * x) ** 2


def levy(x, y):
    wx, wy = 1 + (x - 1) / 4, 1 + (y - 1) / 4
    return (
        math.sin(math.pi * wx) ** 2
        + (wx - 1) ** 2 * (1 + 10 * math.sin(math.pi * wx + 1) ** 2)
        + (wy - 1) ** 2 * (1 + math.sin(2 * math.pi * wy) ** 2)
    )


def schwefel(x, y):
    return (
        418.9829 * 2 - x * math.sin(math.sqrt(abs(x))) - y * math.sin(math.sqrt(abs(y)))
    )


def griewank(x, y):
    return 1 + (x * x + y * y) / 4000 - math.cos(x) * math.cos(y / math.sqrt(2))


def michalewicz(x, y):
    return (
        -math.sin(x) * math.sin(x * x / math.pi) ** 20
        - math.sin(y) * math.sin(2 * y * y / math.pi) ** 20
    )


def eggholder(x, y):
    return -(y + 47) * math.sin(math.sqrt(abs(x / 2 + y + 47))) - x * math.sin(
        math.sqrt(abs(x - (y + 47)))
    )


def styblinski_tang(x, y):
    return 0.5 * sum(v**4 - 16 * v * v + 5 * v for v in (x, y))


def holder_table(x, y):
    return -abs(
        math.sin(x)
        * math.cos(y)
        * math.exp(abs(1 - math.sqrt(x * x + y * y) / math.pi))
    )


# name: (function, natural domain, a global minimizer, scale from box units)
FUNCTIONS = {
    "development": {
        "rastrigin": (rastrigin, (-5.12, 5.12), (0.0, 0.0), 1.0),
        "ackley": (ackley, (-32.768, 32.768), (0.0, 0.0), 1.0),
        "rosenbrock": (rosenbrock, (-2.048, 2.048), (1.0, 1.0), 0.4),
        "levy": (levy, (-10.0, 10.0), (1.0, 1.0), 2.0),
        "schwefel": (schwefel, (-500.0, 500.0), (420.9687, 420.9687), 100.0),
    },
    "final": {
        "griewank": (griewank, (-600.0, 600.0), (0.0, 0.0), 2.0),
        "michalewicz": (michalewicz, (0.0, math.pi), (2.20290552, 1.57079633), 0.3),
        "eggholder": (eggholder, (-512.0, 512.0), (512.0, 404.2319), 100.0),
        "styblinski_tang": (styblinski_tang, (-5.0, 5.0), (-2.903534, -2.903534), 1.0),
        "holder_table": (holder_table, (-10.0, 10.0), (8.05502, 9.66459), 2.0),
    },
}


def cases(seed, regime):
    rng = random.Random(seed)
    result = []
    for name in FUNCTIONS[regime]:
        result.append(
            {
                "id": name,
                "input": {"lo": LO, "hi": HI, "budget": MAX_CALLS},
                "regime": regime,
                "angle": rng.uniform(0, 2 * math.pi),
                "shift": [rng.uniform(-3, 3), rng.uniform(-3, 3)],
            }
        )
    return result


def evaluate(case, point):
    function, (low, high), optimum, scale = FUNCTIONS[case["regime"]][case["id"]]
    dx, dy = point[0] - case["shift"][0], point[1] - case["shift"][1]
    c, s = math.cos(case["angle"]), math.sin(case["angle"])
    z = (
        optimum[0] + scale * (c * dx - s * dy),
        optimum[1] + scale * (s * dx + c * dy),
    )
    return function(*(min(high, max(low, v)) for v in z))


def oracle(case, args):
    x, y = (float(v) for v in args)
    if not (LO <= x <= HI and LO <= y <= HI):
        raise ValueError(f"({x}, {y}) is outside the box [{LO}, {HI}]^2.")
    return evaluate(case, (x, y))


def call(candidate, data, oracle, rng):
    def f(x, y):
        return oracle(float(x), float(y))

    point = candidate.minimize(f, data["lo"], data["hi"], data["budget"], rng)
    return [float(point[0]), float(point[1])]
