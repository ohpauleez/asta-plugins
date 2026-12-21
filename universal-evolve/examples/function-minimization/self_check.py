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
lo, hi, budget = -5.0, 5.0, 20
calls = 0


def sphere(x, y):
    global calls
    calls += 1
    if calls > budget:
        raise SystemExit(f"Exceeded budget: {calls} > {budget} oracle calls")
    if not (math.isfinite(x) and math.isfinite(y) and lo <= x <= hi and lo <= y <= hi):
        raise SystemExit(f"Invalid oracle query outside [{lo}, {hi}]^2: ({x}, {y})")
    return x * x + y * y


pt = mod.minimize(sphere, lo, hi, budget, random.Random(0))
if len(pt) != 2 or any(not math.isfinite(v) or not (lo <= v <= hi) for v in pt):
    raise SystemExit(f"Invalid returned point: {pt}")
