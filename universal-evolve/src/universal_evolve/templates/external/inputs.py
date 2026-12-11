"""Seeded inputs for the external template. Shared by execute and score."""

import random


def values(seed, regime):
    rng = random.Random(seed)
    offset = 4 if regime == "final" else -1
    return [offset + rng.random() for _ in range(32)]
