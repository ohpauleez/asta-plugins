"""Strip packing of 50 circles with fixed radii: one case, the radii as input, no oracle. Shared by both phases.

The radii were drawn once and are committed here: ``random.Random("strip-packing/50")``,
50 draws of ``uniform(0.05, 0.25)``, each rounded to 3 decimals.
"""

CANDIDATE = "pack.py"
CASE_SECONDS = 55
RADII = [
    0.1, 0.124, 0.187, 0.184, 0.213, 0.081, 0.185, 0.127, 0.13, 0.054,
    0.178, 0.215, 0.157, 0.214, 0.083, 0.124, 0.175, 0.247, 0.087, 0.083,
    0.07, 0.194, 0.237, 0.139, 0.164, 0.176, 0.117, 0.175, 0.055, 0.153,
    0.059, 0.144, 0.105, 0.222, 0.069, 0.148, 0.205, 0.218, 0.241, 0.246,
    0.081, 0.234, 0.069, 0.219, 0.133, 0.233, 0.174, 0.17, 0.055, 0.219,
]  # fmt: skip


def cases(seed, regime):
    return [{"id": "packing", "input": {"radii": RADII}}]


def call(candidate, case_input, oracle, rng):
    centres = candidate.construct(list(case_input["radii"]))
    return [[float(value) for value in centre] for centre in centres]
