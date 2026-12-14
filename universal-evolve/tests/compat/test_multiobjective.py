"""Fixed-candidate combined-score and front parity across both adapters."""

import importlib.util
import json
import os

import pytest
from conftest import edit_task

from universal_evolve import objectives, validation
from universal_evolve.compat import openevolve, shinkaevolve
from universal_evolve.formats import identity
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run


@pytest.mark.parametrize("backend", ["openevolve", "shinkaevolve"])
@pytest.mark.parametrize("method", ["weighted", "chebyshev", "lexicographic"])
def test_combined_scores_and_imported_front_match_native(
    task, tmp_path, backend, method
):
    if backend == "shinkaevolve":
        if os.environ.get("UE_REQUIRE_COMPAT"):
            pass
        else:
            pytest.importorskip("shinka")
    definitions = [
        {
            "name": "accuracy",
            "direction": "maximize",
            "lower": 0,
            "upper": 1,
            "priority": 1,
        },
        {
            "name": "diversity",
            "direction": "maximize",
            "lower": 0,
            "upper": 1,
            "priority": 2,
        },
    ]
    if method != "lexicographic":
        definitions = [
            {k: v for k, v in row.items() if k != "priority"} for row in definitions
        ]
    edit_task(
        task,
        lambda c: (
            c["task"].pop("objective"),
            c["task"].update(
                combine=method,
                **({"combine_resolution": 0.1} if method == "lexicographic" else {}),
            ),
            c.update(objectives=definitions),
            c["budget"].update(cost_usd=5),
        ),
    )
    for judge in task.glob("**/judge.py"):
        judge.write_text(
            judge.read_text()
            + "\n_previous = score\ndef score(cases, records):\n    result = _previous(cases, records)\n    mse = result.pop('score', 0)\n    if result.get('valid'): result['objectives'] = {'accuracy': 1/(1+mse), 'diversity': .2 if mse == 0 else .9}\n    result['metrics'] = {'public': 1}\n    result['private'] = {'secret': 777}\n    return result\n"
        )
    adapter = openevolve if backend == "openevolve" else shinkaevolve
    exported = tmp_path / "export"
    adapter.export(
        task,
        exported,
        mo_features=backend == "openevolve",
        **({"model": "fake-model"} if backend == "shinkaevolve" else {}),
    )
    seed = (task / "seed/solution.py").read_text()
    codes = [
        seed,
        seed.replace("return list(values)", "return [x*x for x in values]"),
        seed.replace("return list(values)", "return [x*x + .25 for x in values]"),
    ]
    native, metrics = [], []
    spec = importlib.util.spec_from_file_location(
        "exported_mo",
        exported / ("evaluator.py" if backend == "openevolve" else "evaluate.py"),
    )
    evaluator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    for i, code in enumerate(codes):
        candidate = tmp_path / f"candidate-{i}"
        candidate.mkdir()
        (candidate / "solution.py").write_text(code)
        result = validation.eval_once(task, candidate, tmp_path / f"native-{i}")
        assert result["outcome"] == "ranked"
        row = {
            "id": str(i),
            "seq_created": i,
            "fitness": result["fitness"],
            "normalized": result["normalized"],
            "identity": identity({"solution.py": code.encode()}),
        }
        native.append(row)
        mapped, artifacts = evaluator._evaluate(str(candidate / "solution.py"))
        assert mapped["combined_score"] == result["fitness"]
        assert "777" not in json.dumps([mapped, artifacts])
        metrics.append(mapped)
    if backend == "openevolve":
        output = exported / "openevolve_output"
        output.mkdir()
        (output / "bridge-events.jsonl").write_text("")
        trace = [
            {
                "iteration": i,
                "parent_id": "root",
                "child_id": str(i),
                "parent_code": codes[0],
                "child_code": codes[i],
                "parent_metrics": metrics[0],
                "child_metrics": metrics[i],
                "metadata": {"evolution_mode": "full_rewrite"},
            }
            for i in (1, 2)
        ]
        (exported / "evolution_trace.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in trace)
        )
    else:
        from shinka.database import DatabaseConfig, Program, ProgramDatabase

        output = exported / "shinka_output"
        output.mkdir()
        database = ProgramDatabase(
            config=DatabaseConfig(
                db_path=str(output / "programs.sqlite"), num_islands=1
            )
        )
        try:
            for i, code in enumerate(codes):
                database.add(
                    Program(
                        id=str(i),
                        code=code,
                        language="python",
                        generation=i,
                        parent_id="0" if i else None,
                        combined_score=metrics[i]["combined_score"],
                        public_metrics={
                            k: v for k, v in metrics[i].items() if k.startswith("task_")
                        },
                        correct=True,
                        island_idx=0,
                    )
                )
        finally:
            database.close()
    adapter.import_run(exported, tmp_path / "imported", work_root=tmp_path / "work")
    store = open_run(tmp_path / "imported")
    try:
        state = store.read()
        expected = {c["identity"] for c in objectives.front(native)}
        actual = {state["candidates"][cid]["identity"] for cid in state["run"]["front"]}
        assert actual == expected
        assert not json.loads((store.path / "import.json").read_text())[
            "evaluation_mismatches"
        ]
        assert replay(store.events()) == state
    finally:
        store.close()
