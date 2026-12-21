import importlib.util
import math
import pathlib
import sys

spec = importlib.util.spec_from_file_location(
    "pack", pathlib.Path(sys.argv[1]) / "pack.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
radii = [0.1] * 8
centres = mod.construct(radii)
if not isinstance(centres, (list, tuple)) or len(centres) != len(radii):
    raise SystemExit("construct(radii) must return one (x, y) centre per radius")
for i, (item, r) in enumerate(zip(centres, radii)):
    if len(item) != 2 or any(
        not isinstance(v, (int, float)) or not math.isfinite(v) for v in item
    ):
        raise SystemExit(f"Centre {i} is not a finite (x, y) pair")
    x, y = item
    if x < r - 1e-9 or y < r - 1e-9 or y > 1.0 - r + 1e-9:
        raise SystemExit(f"Circle {i} leaves the strip")
