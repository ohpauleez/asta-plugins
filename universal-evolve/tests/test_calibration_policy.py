"""Full-information, fixed-fitting and threading task amendments; no model calls."""

import importlib.util
import json
import os
import sys
import tomllib
from pathlib import Path

import pytest

from universal_evolve import calibration, config, engine, validation
from universal_evolve.compat import openevolve, shinkaevolve
from universal_evolve.examples import multiobjective
from universal_evolve.formats import toml_dump
from universal_evolve.recovery import open_run

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/symbolic-regression-extrapolation"


@pytest.fixture
def amended(tmp_path):
    task = tmp_path / "symbolic"
    calibration.symbolic(SOURCE, task)
    raw = tomllib.loads((task / "evolve.toml").read_text())
    raw["evaluation"] = {
        "environment": {
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
        }
    }
    (task / "evolve.toml").write_text(toml_dump(raw))
    return task


def test_full_observations_are_immutable_task_description_for_every_arm(
    amended, tmp_path
):
    _, c = config.load(amended)
    data = (amended / "eval/data/fit.json").read_text().rstrip()
    assert data in (amended / "task.md").read_text()
    assert not (amended / "final").exists() and "final" not in c
    assert c["evaluate"]["env"] == calibration.THREAD_ENV
    started = engine.start(amended, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(Path(started["run"]))
    try:
        packet = engine.ask(store, mode="message")
        assert data in (Path(packet["workspace"]) / "packet.md").read_text()
    finally:
        store.close()
    openevolve.export(amended, tmp_path / "oe", model="test", no_cost_limit=True)
    shinkaevolve.export(amended, tmp_path / "shinka", model="test", no_cost_limit=True)
    assert (
        data in (tmp_path / "oe/config.yaml").read_text()
        or __import__("yaml")
        .safe_load((tmp_path / "oe/config.yaml").read_text())["prompt"][
            "system_message"
        ]
        .find(data)
        >= 0
    )
    import yaml

    assert (
        data
        in yaml.safe_load((tmp_path / "shinka/shinka.yaml").read_text())["evo"][
            "task_sys_msg"
        ]
    )


def test_fitting_is_invariant_to_engine_seed_and_candidate_id(amended, tmp_path):
    first = validation.eval_once(
        amended, amended / "seed", tmp_path / "one", rng_seed=0, candidate_id="c-000001"
    )
    second = validation.eval_once(
        amended,
        amended / "seed",
        tmp_path / "two",
        rng_seed=55,
        candidate_id="c-000009",
    )
    assert first["valid"] and second["valid"]
    assert (
        first["score"] == second["score"] and first["instances"] == second["instances"]
    )
    metadata = json.loads((amended / "task-version.json").read_text())
    assert metadata["policy"]["fit_start_seed"] == 0
    assert not metadata["registered_features_changed"]


def test_nonlinear_fitting_is_invariant_to_engine_seed_and_candidate_id(
    amended, tmp_path
):
    candidate = tmp_path / "nonlinear"
    candidate.mkdir()
    (candidate / "model.py").write_text("""# EVOLVE-BLOCK-START
import numpy as np
N_PARAMS = 4
def predict(X, params):
    level, amplitude, frequency, decay = params
    x = np.asarray(X, dtype=float)
    return level + amplitude*np.sin(frequency*x)*np.exp(-abs(decay)*x/10)
# EVOLVE-BLOCK-END
""")
    a = validation.eval_once(
        amended, candidate, tmp_path / "a", rng_seed=0, candidate_id="c-000001"
    )
    b = validation.eval_once(
        amended, candidate, tmp_path / "b", rng_seed=99, candidate_id="c-000017"
    )
    assert a["valid"] and b["valid"]
    assert a["score"] == b["score"] and a["instances"] == b["instances"]


def test_gap_version_has_fresh_development_only_data_and_all_fit_points(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "prepare", ROOT / "scripts/prepare-calibration.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = module.gap_development(SOURCE)
    assert data == module.gap_development(SOURCE)
    assert data["ranges"]["law-1"]["fit"] == [0.1, 3.025]
    assert data["ranges"]["law-2"]["fit"] == [1, 6.25]
    target = tmp_path / "gap"
    calibration.symbolic(SOURCE, target, version="gap-v3", development=data)
    assert not (target / "final").exists()
    fit = json.loads((target / "eval/data/fit.json").read_text())
    assert all(len(v["X"]) == 400 for v in fit.values())
    assert (target / "eval/data/fit.json").read_text().rstrip() in (
        target / "task.md"
    ).read_text()
    assert (
        json.loads((target / "reference.json").read_text())["noise_floor_nmse"]
        == data["noise_floor_nmse"]
    )
    multiobjective(target, tmp_path / "mo", "parsimonious-regression-extrapolation")
    _, c = config.load(tmp_path / "mo")
    assert c["context"] == config.load(target)[1]["context"]
    assert c["evaluate"]["env"] == calibration.THREAD_ENV
    assert "fit_seed" in (tmp_path / "mo/eval/problem.py").read_text()
