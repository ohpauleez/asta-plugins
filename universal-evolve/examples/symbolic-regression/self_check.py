import importlib.util
import pathlib
import sys

import numpy as np

spec = importlib.util.spec_from_file_location(
    "model", pathlib.Path(sys.argv[1]) / "model.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
n = getattr(mod, "N_PARAMS", None)
if type(n) is not int or not 1 <= n <= 12:
    raise SystemExit("N_PARAMS must be an int in 1..12")
x = np.array([1.0, 2.0, 3.0], dtype=float)
y = np.asarray(mod.predict(x, np.ones(n, dtype=float)), dtype=float)
if y.shape != x.shape or not np.all(np.isfinite(y)):
    raise SystemExit("predict(X, params) must return finite values matching X.shape")
