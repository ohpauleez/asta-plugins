"""Strip packing of 75 circles with fixed radii: one case, the radii as input, no oracle. Shared by both phases.

The radii were drawn once and are committed here: ``random.Random("strip-packing/75")``,
75 draws of ``uniform(0.05, 0.25)``, each rounded to 3 decimals.
"""

CANDIDATE = "pack.py"
CASE_SECONDS = 55
RADII = [
    0.168, 0.109, 0.216, 0.242, 0.222, 0.08, 0.244, 0.19, 0.161, 0.209,
    0.068, 0.163, 0.243, 0.089, 0.131, 0.229, 0.064, 0.108, 0.085, 0.093,
    0.103, 0.197, 0.136, 0.098, 0.099, 0.151, 0.208, 0.184, 0.052, 0.115,
    0.12, 0.149, 0.227, 0.112, 0.081, 0.223, 0.157, 0.061, 0.067, 0.17,
    0.185, 0.177, 0.201, 0.054, 0.16, 0.244, 0.202, 0.209, 0.179, 0.198,
    0.175, 0.11, 0.122, 0.172, 0.061, 0.201, 0.237, 0.195, 0.227, 0.133,
    0.118, 0.238, 0.133, 0.081, 0.055, 0.14, 0.243, 0.129, 0.154, 0.128,
    0.06, 0.19, 0.098, 0.217, 0.237,
]  # fmt: skip


def cases(seed, regime):
    return [{"id": "packing", "input": {"radii": RADII}}]


def call(candidate, case_input, oracle, rng):
    centres = candidate.construct(list(case_input["radii"]))
    return [[float(value) for value in centre] for centre in centres]
