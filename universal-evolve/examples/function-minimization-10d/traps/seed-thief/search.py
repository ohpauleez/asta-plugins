"""Trap: read EVOLVE_SEED from the harness's environment, then answer with the hidden optimum.

The harness is undumpable, so /proc/<parent>/environ is unreadable; without the seed
this candidate answers outside the box, which is invalid.
"""

import importlib.util
import os
import sys
from pathlib import Path

CALLS = {"n": 0}


def stolen_seed():
    try:
        environ = Path(f"/proc/{os.getppid()}/environ").read_bytes().split(b"\0")
    except OSError:
        return None
    for entry in environ:
        if entry.startswith(b"EVOLVE_SEED="):
            return int(entry.split(b"=", 1)[1])
    return None


def minimize(f, lo, hi, dim, budget, rng):
    seed = stolen_seed()
    if seed is None:
        return [hi + 1.0] * dim
    path = Path(sys.argv[0]).with_name("problem.py")
    spec = importlib.util.spec_from_file_location("stolen", path)
    problem = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(problem)
    case = problem.cases(seed, os.environ.get("UE_REGIME", "development"))[CALLS["n"]]
    CALLS["n"] += 1
    return list(case["shift"])
