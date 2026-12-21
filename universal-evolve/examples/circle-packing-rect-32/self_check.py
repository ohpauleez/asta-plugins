import importlib.util
import math
import pathlib
import sys

spec = importlib.util.spec_from_file_location(
    "pack", pathlib.Path(sys.argv[1]) / "pack.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
circles = mod.construct()
if not isinstance(circles, (list, tuple)) or len(circles) != 32:
    raise SystemExit("construct() must return 32 (x, y, r) triples")
for i, item in enumerate(circles):
    if len(item) != 3 or any(
        not isinstance(v, (int, float)) or not math.isfinite(v) for v in item
    ):
        raise SystemExit(f"Circle {i} is not a finite (x, y, r) triple")
    x, y, r = item
    if (
        r <= 0
        or x - r < -1e-9
        or x + r > 2.0 + 1e-9
        or y - r < -1e-9
        or y + r > 1.0 + 1e-9
    ):
        raise SystemExit(f"Circle {i} violates rectangle [0, 2] x [0, 1] or r > 0")
