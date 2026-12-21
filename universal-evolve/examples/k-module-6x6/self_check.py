import importlib.util
import pathlib
import sys

spec = importlib.util.spec_from_file_location(
    "pipeline", pathlib.Path(sys.argv[1]) / "pipeline.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
cfg = mod.configure()
expected = {"loader", "parser", "model", "output", "cache", "scheduler"}
if (
    not isinstance(cfg, dict)
    or set(cfg) != expected
    or not all(isinstance(v, str) for v in cfg.values())
):
    raise SystemExit(
        f"configure() must return a dict with string values for {sorted(expected)}"
    )
