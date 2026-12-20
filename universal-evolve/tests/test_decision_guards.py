"""Fail-closed analysis eligibility; synthetic data only, no model calls."""

import copy
import hashlib
import json
from pathlib import Path

import pytest
from test_design import SPEC, simulate

from universal_evolve import design
from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps
from universal_evolve.provenance import engine_artifact, task_artifact, valid_artifact


@pytest.fixture
def experiment():
    spec = copy.deepcopy(SPEC)
    spec["proposals"] = 10
    spec["campaigns"]["sol"].update(model="m", effort="high", cost_usd=5)
    arms = design.arms(spec, "sol")
    rows = simulate(
        arms, {"g0": {"t1": 0.2, "t2": 0.2}, "pareto": {"m1": 0.1, "m2": 0.1}}
    )
    for row in rows:
        row.update(model="m", effort="high")
        row["features"].update(
            {name: row["features"].get(name, False) for name in spec["settings"]}
        )
        if row["task"] != "t2":
            row["features"]["promo"] = False
        row["measures"].update(
            reference_fitness=1,
            seed_fitness=0,
            best_fitness=row["measures"]["progress"],
            proposal_budget=10,
        )
    tasks = (
        spec["tasks"]["adoption"]
        + spec["tasks"]["smoke"]
        + spec["tasks"]["multiobjective"]
    )
    manifest = design.manifest(
        spec,
        "sol",
        {
            "schema": "universal-evolve/benchmark/1",
            "mode": "live",
            "tasks": [{"name": t, "path": t, "reference_fitness": 1} for t in tasks],
        },
    )
    assert manifest["authorize"] is False
    manifest["authorize"] = True
    digest = hashlib.sha256(dumps(manifest).encode()).hexdigest()
    matrix = {
        "schema": "universal-evolve/benchmark-matrix/1",
        "manifest_sha256": digest,
        "feature_study": manifest["feature_study"],
        "unknown_usage": False,
        "results": rows,
        "headless_runtime": {"engine_artifact": engine_artifact()},
        "task_artifacts": {
            t: {
                "schema": "universal-evolve/development-artifact/1",
                "files": {"evolve.toml": "0" * 64},
                "sha256": hashlib.sha256(
                    dumps({"evolve.toml": "0" * 64}).encode()
                ).hexdigest(),
            }
            for t in tasks
        },
    }
    return spec, manifest, matrix, digest


@pytest.mark.parametrize("arm", ["ff-05", "mo-01", "cfg-ens"])
def test_an_entire_missing_arm_is_not_inferred_away(experiment, arm):
    spec, manifest, matrix, digest = experiment
    rows = [r for r in matrix["results"] if r["arm"] != arm]
    result = design.analyse(rows, spec, planned=design.planned_cells(manifest["arms"]))
    if arm.startswith("mo-"):
        assert result["decisions"]["pareto"]["decision"] == "insufficient_evidence"
    else:
        assert result["missing_tasks"] == spec["tasks"]["adoption"]
        assert result["decisions"]["g0"]["decision"] == "insufficient_evidence"


def test_duplicate_and_unplanned_cells_are_rejected(experiment):
    spec, manifest, matrix, _ = experiment
    rows = matrix["results"]
    for extra, reason in (
        (rows[0], "duplicate_feature_cell"),
        ({**rows[0], "replicate": 99}, "unplanned_feature_cell"),
        ({**rows[0], "arm": "unknown"}, "unplanned_feature_cell"),
    ):
        with pytest.raises(EvolveError, match=reason):
            design.analyse(
                [*rows, extra], spec, planned=design.planned_cells(manifest["arms"])
            )


@pytest.mark.parametrize(
    "bad",
    [
        "mock",
        "history",
        "usage",
        "identity",
        "valid_rate",
        "tokens",
        "missing_accounting",
    ],
)
def test_ineligible_or_missing_required_data_cannot_adopt(experiment, bad):
    spec, manifest, matrix, _ = experiment
    for row in matrix["results"]:
        if row["task"] != "t1":
            continue
        if bad == "mock":
            row["mode"] = "mock"
        if bad == "history":
            row["measures"]["history_complete"] = False
        if bad == "usage":
            row["measures"]["usage"]["unknown_cost_records"] = 1
        if bad == "identity" and row["arm"] == "ff-05":
            row["scoring_identity"] = "different"
        if bad == "valid_rate":
            row["measures"]["valid_rate"] = None
        if bad == "tokens":
            row["measures"]["proposer_total_tokens_per_proposal"] = None
        if bad == "missing_accounting":
            row["measures"]["usage"].pop("unknown_cost_records")
    result = design.analyse(
        matrix["results"], spec, planned=design.planned_cells(manifest["arms"])
    )
    assert result["decisions"]["g0"]["decision"] == "insufficient_evidence"


@pytest.mark.parametrize(
    "measure",
    [
        "best_combined_score",
        "hypervolume",
        "valid_rate",
        "proposer_total_tokens_per_proposal",
    ],
)
def test_pareto_requires_all_quality_estimates(experiment, measure):
    spec, manifest, matrix, _ = experiment
    for row in matrix["results"]:
        if row["task"] in spec["tasks"]["multiobjective"]:
            row["measures"][measure] = None
    result = design.analyse(
        matrix["results"], spec, planned=design.planned_cells(manifest["arms"])
    )
    assert result["decisions"]["pareto"]["decision"] == "insufficient_evidence"


def test_binding_and_partial_matrix(experiment):
    spec, manifest, matrix, digest = experiment
    planned = design.validate_decision_input(matrix, spec, manifest, digest)
    assert planned == design.planned_cells(manifest["arms"])
    matrix["results"] = [r for r in matrix["results"] if r["arm"] != "ff-05"]
    matrix["complete"] = False
    planned = design.validate_decision_input(matrix, spec, manifest, digest)
    assert design.analyse(matrix["results"], spec, planned=planned)["missing_tasks"]


@pytest.mark.parametrize(
    "bad",
    [
        "manifest_hash",
        "design_hash",
        "wrong_model",
        "mock",
        "final",
        "unknown_usage",
        "flags",
        "progress",
        "proposals",
        "artifact",
    ],
)
def test_binding_rejects_wrong_campaign_contract(experiment, bad):
    spec, manifest, matrix, digest = experiment
    if bad == "manifest_hash":
        digest = "different"
    if bad == "design_hash":
        matrix["feature_study"]["design_sha256"] = "different"
    if bad == "wrong_model":
        matrix["results"][0]["model"] = "other"
    if bad == "mock":
        manifest["mode"] = "mock"
    if bad == "final":
        matrix["results"][0]["phase"] = "final"
    if bad == "unknown_usage":
        matrix["unknown_usage"] = True
    if bad == "flags":
        matrix["results"][0]["features"]["g0"] = True
    if bad == "progress":
        matrix["results"][0]["measures"]["progress"] = 999
    if bad == "proposals":
        manifest["proposals"] = 11
    if bad == "artifact":
        matrix["headless_runtime"]["engine_artifact"]["files"]["defaults.py"] = (
            "tampered"
        )
    with pytest.raises(EvolveError):
        design.validate_decision_input(matrix, spec, manifest, digest)


def test_full_engine_provenance_and_development_only_task(task):
    record = engine_artifact()
    assert valid_artifact(record)
    assert {
        "defaults.py",
        "design.py",
        "packets.py",
        "reference-pins.json",
        "headless-patch.json",
    } <= set(record["files"])
    before = task_artifact(task)
    final = task / "final/private-never-read"
    final.write_text("held-out-canary")
    assert task_artifact(task) == before
    (task / "task.md").write_text((task / "task.md").read_text() + "\nchanged context")
    assert task_artifact(task)["sha256"] != before["sha256"]


def test_provenance_refuses_final_context_before_reading_it(task):
    import tomllib

    from universal_evolve.formats import toml_dump

    hidden = task / "final/hidden.txt"
    hidden.write_text("do-not-read")
    path = task / "evolve.toml"
    raw = tomllib.loads(path.read_text())
    raw["context"] = {"files": ["final/hidden.txt"]}
    path.write_text(toml_dump(raw))
    with pytest.raises(EvolveError, match="final_data_in_development_provenance"):
        task_artifact(task)


def test_numeric_oracle_against_independent_scipy():
    import numpy as np
    from scipy import stats

    rng = __import__("random").Random(42)
    observations = [
        (r, 0.3 + 0.1 * r["a"] - 0.2 * r["b"] + rng.gauss(0, 0.02))
        for r in design.configurations({"A": "a", "B": "b"})
    ]
    fit = design.ols(observations, ["a", "b"])
    x = np.array([[1, int(r["a"]), int(r["b"])] for r, _ in observations])
    y = np.array([v for _, v in observations])
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    df = len(y) - rank
    variance = float(np.sum((y - x @ beta) ** 2)) / df
    covariance = variance * np.linalg.inv(x.T @ x)
    q = stats.t.ppf(0.95, df)
    for i, name in enumerate(("a", "b"), 1):
        assert fit[name]["effect"] == pytest.approx(beta[i], abs=1e-12)
        assert fit[name]["se"] == pytest.approx(
            float(covariance[i, i]) ** 0.5, abs=1e-12
        )
        assert fit[name]["interval"] == pytest.approx(
            [beta[i] - q * fit[name]["se"], beta[i] + q * fit[name]["se"]], abs=1e-10
        )


def test_preflight_checks_the_entire_registered_design_without_authorizing(
    task, tmp_path
):
    import shutil
    import tomllib

    from universal_evolve.examples import add_objectives
    from universal_evolve.formats import toml_dump

    spec = json.loads(
        (Path(__file__).resolve().parents[1] / "benchmarks/design.json").read_text()
    )
    names = (
        spec["tasks"]["adoption"]
        + spec["tasks"]["multiobjective"]
        + spec["tasks"]["smoke"]
    )
    raw = tomllib.loads((task / "evolve.toml").read_text())
    raw["evaluate"].update(stages=["quick", "main"], thresholds={"quick": 1000})
    (task / "evolve.toml").write_text(toml_dump(raw))
    locations = {name: task for name in names}
    for name in spec["tasks"]["multiobjective"]:
        location = tmp_path / name
        shutil.copytree(task, location)
        add_objectives(location)
        locations[name] = location
    base = {
        "schema": "universal-evolve/benchmark/1",
        "mode": "live",
        "authorize": True,
        "cost_usd": 20,
        "concurrency": 2,
        "max_model_calls": {"default": 4},
        "tasks": [
            {"name": name, "path": str(locations[name]), "reference_fitness": 1}
            for name in names
        ],
    }
    for campaign, total in (("sol", 287 - 95), ("luna", 95)):
        manifest = design.manifest(spec, campaign, base)
        assert (
            manifest["authorize"] is False
            and manifest["cost_usd"] == 20
            and manifest["concurrency"] == 2
        )
        report = design.preflight(spec, manifest, tmp_path)
        assert report["planned_cells"] == total and report["model_calls"] == 0
        assert (
            report["configuration_valid"]
            and not report["authorized"]
            and not report["live_access_verified"]
        )


def test_task_specific_feature_metadata_and_contaminated_baseline(task, tmp_path):
    from universal_evolve import benchmark
    from universal_evolve.config import load

    arm = {
        "techniques": ["promotion"],
        "set_by_task": {"prompt": ['evaluate.promote={stage="main",top_k=2}']},
    }
    assert benchmark.features(arm, "prompt")["promotion"]
    assert not benchmark.features(arm, "other")["promotion"]
    _, c = load(task, ('search.preset="exploit"',))
    assert benchmark.effective_features(c)["exploit-preset"]
    assert not any(benchmark.features({}).values())
