"""Versioned full-information task preparation; no model calls or final-data reads.

Generating laws are intentionally not part of this runtime module. An authoring
script may supply fresh development data; candidates get only public fit points.
"""

import hashlib
import json
import math
import shutil
import tomllib
from pathlib import Path

from .errors import EvolveError
from .formats import toml_dump

THREAD_ENV = {
    name: "1"
    for name in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "BLIS_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    )
}
ORIGINAL_NOISE_FLOOR_NMSE = 0.00025545106208392716
FULL_FIT_VERSION = "full-fit-v2"


def pin_threads(task):
    """An explicit task amendment, not a change to global evaluator defaults."""
    path = Path(task) / "evolve.toml"
    original = hashlib.sha256(path.read_bytes()).hexdigest()
    raw = tomllib.loads(path.read_text())
    for key in ("evaluate", "final"):
        if key in raw:
            raw[key]["env"] = {**raw[key].get("env", {}), **THREAD_ENV}
    path.write_text(toml_dump(raw))
    (Path(task) / "numerical-policy.json").write_text(
        json.dumps(
            {
                "schema": "universal-evolve/numerical-policy/1",
                "version": "single-thread-20261220-v1",
                "source_configuration_sha256": original,
                "thread_env": THREAD_ENV,
                "resource_limits_relaxed": False,
                "reason": "Reproducible CPU work; prevent default numerical threading from exhausting the existing CPU limit",
            },
            indent=2,
        )
        + "\n"
    )


def symbolic(source, destination, *, version=FULL_FIT_VERSION, development=None):
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise EvolveError("calibration_destination_exists", 3)
    destination.mkdir(parents=True)
    for name in ("eval", "seed", "negatives", "traps"):
        if (source / name).is_dir():
            shutil.copytree(
                source / name,
                destination / name,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
    raw = tomllib.loads((source / "evolve.toml").read_text())
    raw.pop("final", None)  # Finals require their separate approved matrix.
    raw["task"]["name"] = "symbolic-regression-extrapolation-" + version
    ranges = {
        "law-1": {"fit": [0.1, 4], "score": [4, 8]},
        "law-2": {"fit": [1, 8], "score": [8, 11]},
    }
    noise = ORIGINAL_NOISE_FLOOR_NMSE
    if development is not None:
        ranges, noise = development["ranges"], development["noise_floor_nmse"]
        for name, content in development["files"].items():
            if name not in {
                "data/fit.json",
                "data/predict.json",
                "answers/predict.json",
            }:
                raise EvolveError("unexpected_calibration_data_file", 3)
            (destination / "eval" / name).write_text(
                json.dumps(content, indent=1) + "\n"
            )
    policy = {
        "schema": "universal-evolve/symbolic-fit-policy/1",
        "version": version,
        "public_information": "all fit observations, embedded in immutable task description for every arm",
        "fit_start_seed": 0,
        "fit_seed_basis": "fixed seed and law, independent of engine/candidate/replicate IDs",
        "starts": 4,
        "max_params": 12,
        "parameter_bound": 10,
        "thread_env": THREAD_ENV,
        "ranges": ranges,
        "finals": "excluded from preparation and calibration",
    }
    (destination / "eval/fit-policy.json").write_text(
        json.dumps(policy, indent=2) + "\n"
    )
    path = destination / "eval/problem.py"
    text = path.read_text()
    replacements = {
        '    fit = json.loads((HERE / "data" / "fit.json").read_text())': '    policy = json.loads((HERE / "fit-policy.json").read_text())\n    fit = json.loads((HERE / "data" / "fit.json").read_text())',
        '                "X": target[law]["X"],': '                "X": target[law]["X"],\n                "fit_seed": f"symbolic-fit/{policy[\'fit_start_seed\']}/{law}",',
        "    import numpy as np\n": '    import random\n    rng = random.Random(data["fit_seed"])\n    import numpy as np\n',
    }
    for old, new in replacements.items():
        if text.count(old) != 1:
            raise EvolveError("symbolic_source_changed: " + old, 3)
        text = text.replace(old, new)
    path.write_text(text)
    public = (destination / "eval/data/fit.json").read_text()
    description = """# Discover model families from public fitting observations

Two noisy datasets come from different laws of a positive scalar x. Find one model family that fits both and extrapolates. Every arm receives every fitting observation below; no scored-range answers or generating laws are supplied.

`model.py` defines:

- `N_PARAMS`: the number of parameters (1 to 12);
- `predict(X, params)`: predictions for a 1-D NumPy array X.

The evaluator fits each law independently by bounded SciPy least squares, parameters in [-10, 10], four fixed seeded starts per law. Restart schedules are identical for the same family across engines, candidate IDs and replicates. Numerical libraries use one thread; CPU, wall and memory limits are not relaxed.

"""
    description += "| Law | Fit range | Scored range |\n|---|---|---|\n"
    for law, bounds in ranges.items():
        description += f"| {law} | {bounds['fit']} | {bounds['score']} |\n"
    description += "\nScore: log10 of the mean normalized MSE over the two laws, minimize. Normalization is the variance over the development fit and scored points. Noise is about 1% of the RMS. Final data are not used in this version's calibration.\n\n"
    description += (
        "## Complete public fitting observations\n\n```json\n"
        + public.rstrip()
        + "\n```\n"
    )
    (destination / raw["task"]["description"]).write_text(description)
    for key in ("inputs", "execute_inputs"):
        raw["evaluate"][key].append("eval/fit-policy.json")
    (destination / "evolve.toml").write_text(toml_dump(raw))
    pin_threads(destination)
    reference = {
        "reference_fitness": -math.log10(noise),
        "reference_kind": "best-known",
        "reference_source": "Generating-law noise floor on this version's development points; no final data used",
        "noise_floor_nmse": noise,
    }
    (destination / "reference.json").write_text(json.dumps(reference, indent=2) + "\n")
    metadata = {
        "schema": "universal-evolve/calibration-amendment/1",
        "version": version,
        "logical_task": "symbolic-regression-extrapolation",
        "original_task_sha256": hashlib.sha256(
            (source / "evolve.toml").read_bytes()
        ).hexdigest(),
        "policy": policy,
        "reference": reference,
        "registered_features_changed": False,
        "calibration_status": "unconfirmed",
        "development": (development or {}).get("provenance"),
    }
    (destination / "task-version.json").write_text(
        json.dumps(metadata, indent=2) + "\n"
    )
    return metadata
