import importlib.util
import math
import pathlib
import random
import sys

spec = importlib.util.spec_from_file_location(
    "search", pathlib.Path(sys.argv[1]) / "search.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
lo, hi, dim, budget = -5.0, 5.0, 10, 20
calls = 0


def sphere(x):
    global calls
    calls += 1
    if calls > budget:
        raise SystemExit(f"Exceeded budget: {calls} > {budget} oracle calls")
    if len(x) != dim or any(not math.isfinite(v) or not (lo <= v <= hi) for v in x):
        raise SystemExit(f"Invalid oracle query outside [{lo}, {hi}]^{dim}: {x}")
    return sum(v * v for v in x)


pt = mod.minimize(sphere, lo, hi, dim, budget, random.Random(0))
if len(pt) != dim or any(not math.isfinite(v) or not (lo <= v <= hi) for v in pt):
    raise SystemExit(f"Invalid returned point: {pt}")
