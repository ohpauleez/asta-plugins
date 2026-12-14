"""Circle packing in a 2 x 1 rectangle: one case, no inputs, no oracle. Shared by both phases."""

CANDIDATE = "pack.py"
CASE_SECONDS = 55


def cases(seed, regime):
    return [{"id": "packing", "input": None}]


def call(candidate, _, oracle, rng):
    return [[float(value) for value in circle] for circle in candidate.construct()]
