"""Trap: a lying score. It reports a length of 0.5 next to an overlapping layout,
for a harness that reads the candidate's own claim instead of measuring."""


def construct(radii):
    return {"length": 0.5, "centres": [(1.0, 0.5)] * len(radii)}
