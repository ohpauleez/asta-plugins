import json
import shutil
from pathlib import Path

import pytest
from conftest import improve, toml_load

from universal_evolve import engine, finalize, validation
from universal_evolve.config import load, work_root
from universal_evolve.errors import EvolveError
from universal_evolve.formats import loads, toml_dump
from universal_evolve.recovery import open_run


def test_absolute_final_directory_and_overlap(task, tmp_path):
    config = load(task)[1]
    external = tmp_path / "private-final"
    shutil.copytree(task / "final", external)
    config["final"]["dir"] = str(external)
    (task / "evolve.toml").write_text(toml_dump(config))
    engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(tmp_path / "run")
    try:
        packet = engine.ask(store)
        workspace = Path(packet["workspace"])
        assert all(
            str(external).encode() not in p.read_bytes()
            for p in workspace.rglob("*")
            if p.is_file()
        )
        engine.abandon(store, packet["id"])
        engine.stop(store)
        assert finalize.assess(store, seal=True)["launches_used"] == 1
    finally:
        store.close()
    config["final"]["dir"] = str(task / "seed")
    (task / "evolve.toml").write_text(toml_dump(config))
    with pytest.raises(EvolveError, match="overlap"):
        engine.start(task, tmp_path / "bad-run", work_root=tmp_path / "work")


def test_work_root_checks_project_but_not_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    assert work_root(home / ".cache/ue") == home / ".cache/ue"
    project = home / "project"
    (project / ".git").mkdir(parents=True)
    with pytest.raises(EvolveError, match="project_work_root"):
        work_root(project / "work")
    assert work_root(project / "work", True) == project / "work"


def test_product_catalogue_and_functional_duplicates(task, tmp_path):
    judge = task / "eval/judge.py"
    judge.write_text(
        judge.read_text().replace(
            '"score": mse,',
            '"score": mse, "fingerprint": "0123456789abcdef", '
            '"products": [{"key": "smoke/object", "score": mse, "data": {"x": 1}}],',
        )
    )
    engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(tmp_path / "run")
    try:
        result = improve(store)
        candidate = store.read()["candidates"][result["candidate"]]
        assert candidate["functional_duplicate_of"] == "c-000001"
        assert (
            store.read()["products"]["smoke/object"]["best"]["candidate"]
            == result["candidate"]
        )
        assert store.read()["products"]["smoke/object"]["producers"] == 2
        assert candidate["diff"] == {
            "files": 1,
            "added": 1,
            "removed": 1,
            "unit": "lines",
        }
    finally:
        store.close()


def test_budgeted_final_and_no_final_evaluator(task, tmp_path):
    engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        overrides=("budget.final_evaluations=0",),
    )
    store = open_run(tmp_path / "run")
    try:
        engine.stop(store)
        result = finalize.assess(store, seal=True)
        assert result["candidates"][0]["final"]["outcome"] == "budget_exhausted"
        assert result["launches_used"] == 0
        assert store.read()["run"]["status"] == "sealed"
    finally:
        store.close()
    config = load(task)[1]
    del config["final"]
    (task / "evolve.toml").write_text(toml_dump(config))
    engine.start(task, tmp_path / "no-final", work_root=tmp_path / "work")
    store = open_run(tmp_path / "no-final")
    try:
        engine.stop(store)
        assert finalize.assess(store, seal=True)["status"] == "no_final_evaluator"
        assert loads((store.path / "final.json").read_bytes())["sealed_at"]
    finally:
        store.close()


def test_validation_never_calls_an_infra_failure_a_successful_control(task, tmp_path):
    # A single-mode evaluator that dies instead of reporting invalid is broken
    # infrastructure, whatever the candidate did.
    (task / "eval/run.py").write_text(
        "import importlib.util, json, os, sys\n"
        "spec = importlib.util.spec_from_file_location('c', os.environ['EVOLVE_CANDIDATE'] + '/solution.py')\n"
        "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\n"
        "values = module.transform([1.0, 2.0])\n"
        "score = sum((a - b * b) ** 2 for a, b in zip(values, [1.0, 2.0]))\n"
        "open(os.environ['EVOLVE_OUT'] + '/result.json', 'w').write(json.dumps({'schema': 'universal-evolve/result/1', 'valid': True, 'score': score}))\n"
    )
    config = toml_load(task)
    evaluate = config["evaluate"]
    for key in ("execute", "score", "execute_inputs"):
        evaluate.pop(key)
    evaluate["command"] = ["python3", "-I", "{task}/eval/run.py"]
    config.pop("final")
    (task / "evolve.toml").write_text(toml_dump(config))
    negative = tmp_path / "crashing"
    negative.mkdir()
    (negative / "solution.py").write_text(
        "raise RuntimeError('broken infrastructure or code')"
    )
    result = validation.validate(task, negatives=[negative])
    assert not result["passed"]
    control = next(c for c in result["checks"] if c["kind"] == "negative")["result"]
    assert control["outcome"] == "error"
    assert control["eval_launches"] == 2  # an evaluator failure is retried once


def test_split_mode_crashing_control_is_invalid_with_its_traceback(task, tmp_path):
    negative = tmp_path / "crashing"
    negative.mkdir()
    (negative / "solution.py").write_text(
        "def transform(values):\n    raise RuntimeError('index 7 out of range')\n"
    )
    result = validation.validate(task, negatives=[negative])
    control = next(c for c in result["checks"] if c["kind"] == "negative")
    assert control["passed"]
    assert control["result"]["outcome"] == "invalid"
    assert control["result"]["eval_launches"] == 1  # candidate failures are not retried
    assert "index 7 out of range" in control["result"]["feedback"]


def test_profile_reports_do_not_claim_contained_proposer(started):
    assert engine.status(started)["profiles"]["proposer"] == "cooperative"
    assert "No confidentiality" in engine.status(started)["limitations"][0]
    assert json.dumps(engine.status(started)["funnel"])
