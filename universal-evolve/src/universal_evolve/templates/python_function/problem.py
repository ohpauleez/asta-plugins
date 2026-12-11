"""The task, as the harness sees it. Shared by both phases; candidate code can read it.

- ``CANDIDATE``: the candidate file the child imports.
- ``cases(seed, regime)``: the cases. Only ``case["input"]`` reaches the candidate.
  Derive anything secret from ``seed``, never from constants in this file.
- ``call(candidate, input, oracle, rng)``: runs in the untrusted child.
- Optional: ``oracle(case, args)``, answered in the trusted parent and counted;
  ``MAX_CALLS`` per case; ``CASE_SECONDS`` per case.
"""

import random

CANDIDATE = "solution.py"


def cases(seed, regime):
    rng = random.Random(seed)
    # Final values extrapolate beyond the development range.
    offset = 4 if regime == "final" else -1
    return [{"id": "values", "input": [offset + rng.random() for _ in range(32)]}]


def call(candidate, values, oracle, rng):
    return candidate.transform(values)
