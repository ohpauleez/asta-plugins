import pytest

from universal_evolve.config import load
from universal_evolve.errors import EvolveError
from universal_evolve.evaluation import parse_result, plan
from universal_evolve.formats import dumps


def test_only_ranking_stage_is_ranked(task):
    config = load(task)[1]
    config["task"]["objective"] = "maximize"
    config["evaluate"].update(stages=["quick", "main"], thresholds={"quick": 0.95})
    quick = plan(
        config,
        lambda stage, repeat, retry: {
            "id": "l-1",
            "outcome": "ok-valid",
            "result": {"score": 0.9},
        },
    )
    config["evaluate"]["thresholds"]["quick"] = 0.7
    complete = plan(
        config,
        lambda stage, repeat, retry: {
            "id": "l-1",
            "outcome": "ok-valid",
            "result": {"score": 0.8},
        },
    )
    assert quick["outcome"] == "screened_out"
    assert quick["fitness"] is None
    assert complete["fitness"] == 0.8


def test_minimize_threshold_and_mixed_repeats(task):
    config = load(task)[1]
    config["evaluate"].update(stages=["quick", "main"], thresholds={"quick": 0.1})
    result = plan(
        config, lambda *args: {"outcome": "ok-valid", "result": {"score": 0.2}}
    )
    assert result["outcome"] == "screened_out"
    config["evaluate"].update(
        stages=["main"], thresholds={}, repeats=2, infra_retries=0
    )
    result = plan(
        config,
        lambda stage, repeat, retry: {
            "outcome": "ok-valid" if repeat == 0 else "ok-invalid",
            "result": {"score": 0.2},
        },
    )
    assert result["outcome"] == "invalid"
    assert result["fitness"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"metrics": {"combined_score": 1}},
        {"private": {"evolve_secret": 1}},
        {"score": float("inf")},
        {"valid": "true"},
        {"fingerprint": "bad"},
        {"instances": [{"id": "x", "valid": True, "score": 1}] * 2},
        {"products": [{"key": "x", "data": {"value": "a" * 4097}}]},
        {"products": [{"key": "x", "artifact": "../secret"}]},
    ],
)
def test_malformed_result_is_not_rankable(task, tmp_path, change):
    config = load(task)[1]
    result = {
        "schema": "universal-evolve/result/1",
        "valid": True,
        "score": 1,
        **change,
    }
    with pytest.raises(EvolveError):
        (tmp_path / "result.json").write_text(dumps(result))
        parse_result(tmp_path, config, config["evaluate"])


def test_unknown_record_fields_are_allowed_but_unknown_config_is_not(task, tmp_path):
    config = load(task)[1]
    result = {
        "schema": "universal-evolve/result/1",
        "valid": True,
        "score": -1,
        "future_field": [1, 2],
    }
    (tmp_path / "result.json").write_text(dumps(result))
    parsed, outcome, _ = parse_result(tmp_path, config, config["evaluate"])
    assert parsed["score"] == -1
    assert outcome == "ok-valid"


def test_all_configuration_schemas_are_closed():
    import jsonschema

    from universal_evolve.schemas import REGISTRY, schema

    for kind in REGISTRY:
        jsonschema.Draft202012Validator.check_schema(schema(kind))
    for kind in ("task", "run-config", "proposer-config", "export-options"):
        assert schema(kind)["additionalProperties"] is False


def test_fingerprint_trailing_newline_is_rejected(task, tmp_path):
    config = load(task)[1]
    result = {
        "schema": "universal-evolve/result/1",
        "valid": True,
        "score": 1,
        "fingerprint": "0123456789abcdef\n",
    }
    (tmp_path / "result.json").write_text(dumps(result))
    with pytest.raises(EvolveError):
        parse_result(tmp_path, config, config["evaluate"])


def test_correctness_is_allowed_as_a_gate_not_a_metric(task, tmp_path):
    config = load(task)[1]
    result = {
        "schema": "universal-evolve/result/1",
        "valid": True,
        "score": 1,
        "gates": {"correct": True},
    }
    (tmp_path / "result.json").write_text(dumps(result))
    assert parse_result(tmp_path, config, config["evaluate"])[1] == "ok-valid"


def test_median_of_large_finite_values_stays_finite():
    from universal_evolve.evaluation import aggregate

    assert aggregate([1e308, 1e308], "median", "maximize") == 1e308


def test_a_linked_interpreter_is_a_different_identity(tmp_path):
    """A virtual environment's python3 links to the system one but imports other libraries."""
    import os
    import shutil

    from universal_evolve import evaluation, templates
    from universal_evolve.config import load

    templates.init(tmp_path / "task")
    root, config = load(tmp_path / "task")
    linked = tmp_path / "venv-bin"
    linked.mkdir()
    (linked / "python3").symlink_to(shutil.which("python3"))
    plain = {**config["evaluation"], "environment": {"PATH": os.environ["PATH"]}}
    through_link = {
        **config["evaluation"],
        "environment": {"PATH": f"{linked}:{os.environ['PATH']}"},
    }
    first = evaluation.evaluation_identity({**config, "evaluation": plain}, root)
    second = evaluation.evaluation_identity(
        {**config, "evaluation": through_link}, root
    )
    assert first != second
