"""OpenEvolve compatibility at the pinned commit (plan §10.2–10.4, §10.7; tasks 1.1–1.4).

These are the `compat` release gate. They need OpenEvolve installed at the pinned
commit, and run it for real against the fake Headless binary at zero spend.
"""

import dataclasses
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import edit_task

from universal_evolve import engine, finalize, objectives, templates, validation
from universal_evolve.compat import openevolve as exporter
from universal_evolve.errors import EvolveError
from universal_evolve.formats import identity
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run
from universal_evolve.store import check

if os.environ.get("UE_REQUIRE_COMPAT"):
    import openevolve  # the compat job must not skip
else:
    openevolve = pytest.importorskip("openevolve")
ROOT = Path(__file__).resolve().parents[2]
FAKES = ROOT / "tests" / "fakes"
SQUARE = """<<<<<<< SEARCH
    return list(values)
=======
    return [x*x for x in values]
>>>>>>> REPLACE
"""
NEAR = SQUARE.replace("[x*x for x in values]", "[x*x + 0.25 for x in values]")


@pytest.fixture
def task(tmp_path):
    path = tmp_path / "task"
    templates.init(path)
    # A Headless export needs an observed-cost threshold (or --no-cost-limit).
    edit_task(path, lambda c: c["budget"].update(cost_usd=5))
    return path


@pytest.fixture
def environment(tmp_path, monkeypatch):
    """The fake Headless first on PATH, and this venv's openevolve-run."""
    (FAKES / "headless").chmod(0o755)
    path = f"{FAKES}:{Path(sys.executable).parent}:{os.environ['PATH']}"
    monkeypatch.setenv("PATH", path)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    for name in list(os.environ):
        if name.startswith("FAKE_HEADLESS_"):
            monkeypatch.delenv(name)
    return dict(os.environ)


def responses(tmp_path, answers):
    path = tmp_path / "responses.json"
    path.write_text(json.dumps(answers))
    return path


def run_export(export, env, timeout=300):
    """run.sh: bridge, OpenEvolve, import. A hang fails the test instead of the suite."""
    return subprocess.run(
        ["sh", str(export / "run.sh")],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def imported_summary(finished):
    """The import's JSON line in run.sh's output (the bridge prints its own too)."""
    lines = [line for line in finished.stdout.splitlines() if '"record_level"' in line]
    return json.loads(lines[-1])


def load_evaluator(export):
    spec = importlib.util.spec_from_file_location("exported", export / "evaluator.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- 1.1 export ------------------------------------------------------------------


def test_field_table_matches_the_pinned_dataclasses():
    from openevolve import config

    sections = {
        "": config.Config,
        "llm": config.LLMConfig,
        "llm.models": config.LLMModelConfig,
        "prompt": config.PromptConfig,
        "database": config.DatabaseConfig,
        "evaluator": config.EvaluatorConfig,
        "evolution_trace": config.EvolutionTraceConfig,
    }
    runtime_only = {"_manual_queue_dir", "init_client", "novelty_llm"}
    for section, cls in sections.items():
        names = {f.name for f in dataclasses.fields(cls)} - runtime_only
        assert exporter.FIELDS[section] == names, section


def test_export_loads_in_openevolve_with_seeds_on_their_islands(task, tmp_path):
    for index in (1, 2):
        seed = task / f"seeds/{index}"
        seed.mkdir(parents=True)
        (seed / "solution.py").write_text(
            (task / "seed/solution.py")
            .read_text()
            .replace("list(values)", f"[v + {index} for v in values]")
        )
    edit_task(task, lambda c: c["candidate"].update(seeds=["seeds/1", "seeds/2"]))
    edit_task(task, lambda c: c.setdefault("search", {}).update(islands=2))
    out = tmp_path / "export"
    exporter.export(task, out)
    generated = json.loads((out / "config.yaml").read_text())
    assert exporter.check_keys(generated) == []
    from openevolve.config import load_config

    loaded = load_config(str(out / "config.yaml"))
    assert loaded.max_iterations == 20
    assert loaded.max_code_length >= 262144
    assert loaded.evaluator.cascade_evaluation is False
    assert loaded.database.embedding_model is None
    assert (
        loaded.evolution_trace.include_failures and loaded.evolution_trace.include_code
    )
    assert loaded.llm.manual_mode is True
    # Seed i starts island i; island 0 is the command line's initial program.
    assert loaded.database.num_islands == 3
    assert loaded.database.island_initial_programs == [
        None,
        str(out / "seeds/1.py"),
        str(out / "seeds/2.py"),
    ]
    manifest = json.loads((out / "export.json").read_text())
    assert [s["file"] for s in manifest["seeds"]] == [
        "initial_program.py",
        "seeds/1.py",
        "seeds/2.py",
    ]
    assert manifest["engine_commit"] == exporter.PINNED_COMMIT
    from universal_evolve.schemas import validate

    validate("export-manifest", manifest)


@pytest.mark.parametrize(
    "change,reason",
    [
        (lambda c: c["candidate"].update(kind="files"), "kind_files"),
    ],
)
def test_unsupported_tasks_are_refused_with_exit_3(task, tmp_path, change, reason):
    edit_task(task, change)
    with pytest.raises(EvolveError) as error:
        exporter.export(task, tmp_path / "export")
    assert error.value.code == 3 and reason in error.value.reason


def test_unknown_llm_and_impossible_headless_combinations_are_refused(task, tmp_path):
    with pytest.raises(EvolveError, match="unknown_llm"):
        exporter.export(task, tmp_path / "a", llm="anthropic")
    with pytest.raises(EvolveError) as error:
        exporter.export(task, tmp_path / "b", agent="opencode", billing="api")
    assert error.value.code == 7


def test_whole_file_candidates_are_wrapped_and_unwrapped(task, tmp_path):
    edit_task(task, lambda c: c["candidate"].update(editable="whole"))
    (task / "seed/solution.py").write_text(
        "def transform(values):\n    return list(values)\n"
    )
    out = tmp_path / "export"
    exporter.export(task, out)
    initial = (out / "initial_program.py").read_text().splitlines()
    assert initial[0] == "# EVOLVE-BLOCK-START" and initial[-1] == "# EVOLVE-BLOCK-END"
    evaluator = load_evaluator(out)
    result = evaluator.evaluate(str(out / "initial_program.py"))
    metrics = getattr(result, "metrics", result)
    assert "error" not in metrics


def test_evaluator_parity_with_eval_once(task, tmp_path):
    edit_task(task, lambda c: c["evaluate"].update(timeout="2s", infra_retries=0))
    out = tmp_path / "export"
    exporter.export(task, out)
    evaluator = load_evaluator(out)
    seed = (task / "seed/solution.py").read_text()
    candidates = {
        "seed": seed,
        "squares": seed.replace("list(values)", "[x*x for x in values]"),
        "invalid": seed.replace("list(values)", "[]"),
        "crashes": seed.replace("list(values)", "1 / 0"),
        "hangs": seed.replace("return list(values)", "while True:\n        pass"),
        "outside": "# an edit outside the block\n" + seed,
    }
    for name, code in candidates.items():
        directory = tmp_path / "candidates" / name
        directory.mkdir(parents=True)
        (directory / "solution.py").write_text(code)
        native = validation.eval_once(
            task, directory, tmp_path / "native" / name, protect=True
        )
        result = evaluator.evaluate(str(directory / "solution.py"))
        metrics = getattr(result, "metrics", result)
        if native["outcome"] == "ranked":
            assert metrics["combined_score"] == native["fitness"], name
            assert "error" not in metrics
        else:
            assert metrics["error"].split(":")[0] == native["outcome"], name
            assert metrics["combined_score"] == 0.0
            from openevolve.utils.metrics_utils import is_failed_evaluation

            assert is_failed_evaluation(metrics), name
        stored = out / "evaluations" / f"{native['candidate_identity']}.json"
        assert json.loads(stored.read_text())["outcome"] == native["outcome"]
    # The protected line was restored before evaluating, as tell does.
    assert native["restored"] is True and native["outcome"] == "ranked"


def test_a_changed_evaluator_is_an_error_not_a_score(task, tmp_path):
    out = tmp_path / "export"
    exporter.export(task, out)
    with (task / "eval/judge.py").open("a") as stream:
        stream.write("\n# changed\n")
    result = load_evaluator(out).evaluate(str(out / "initial_program.py"))
    metrics = getattr(result, "metrics", result)
    assert metrics["error"].startswith("error:eval_once_exit_6")


# --- 1.4 S8: eligibility and ranking inside OpenEvolve ------------------------------


def test_non_ranked_candidates_never_outrank_valid_ones(task, tmp_path):
    from openevolve.config import DatabaseConfig
    from openevolve.database import Program, ProgramDatabase

    from universal_evolve.selection import ranked

    out = tmp_path / "export"
    exporter.export(task, out)
    evaluator = load_evaluator(out)
    native = [
        {
            "id": "error",
            "outcome": "error",
            "outcome_reason": "score_exit:1",
            "fitness": None,
        },
        {
            "id": "timeout",
            "outcome": "timeout",
            "outcome_reason": "timeout",
            "fitness": None,
        },
        {"id": "negative", "outcome": "ranked", "fitness": -5.0, "metrics": {}},
        {
            "id": "invalid",
            "outcome": "invalid",
            "outcome_reason": None,
            "fitness": None,
        },
        {"id": "worse", "outcome": "ranked", "fitness": -7.5, "metrics": {}},
        {
            "id": "screened",
            "outcome": "screened_out",
            "outcome_reason": None,
            "fitness": None,
        },
        {
            "id": "faulted",
            "outcome": "invalid",
            "outcome_reason": "candidate_modified",
            "fitness": None,
        },
    ]
    database = ProgramDatabase(
        DatabaseConfig(num_islands=1, embedding_model=None, random_seed=1)
    )
    for index, row in enumerate(native):
        metrics, _ = evaluator._map(row)
        program = Program(
            id=row["id"], code=f"x = {index}\n" * (index + 1), metrics=metrics
        )
        database.add(program, iteration=index, target_island=0)
    expected = [
        c["id"] for c in ranked(dict(c, seq_created=i) for i, c in enumerate(native))
    ]
    assert database.get_best_program().id == expected[0] == "negative"
    order = sorted(
        database.programs.values(), key=database._program_rank_key, reverse=True
    )
    assert [p.id for p in order][: len(expected)] == expected
    assert all(
        database._program_rank_key(p)[0] == 0
        for p in database.programs.values()
        if p.id not in expected
    )
    assert database.island_best_programs[0] == "negative"
    assert [p.id for p in database.get_top_programs(2)] == expected


# --- 1.2 and 1.3: bridge, OpenEvolve and import ------------------------------------


def test_ten_iterations_through_the_bridge_then_import(task, tmp_path, environment):
    edit_task(task, lambda c: c["budget"].update(proposals=10))
    # One behaviour fingerprint for every valid program: all but the first are
    # functional duplicates, which import must recover from stored evaluations.
    judge = task / "eval/judge.py"
    judge.write_text(
        judge.read_text().replace(
            '"score": mse,', '"score": mse, "fingerprint": "0123456789abcdef",'
        )
    )
    out = tmp_path / "export"
    exporter.export(task, out, rng_seed=3)
    environment["FAKE_HEADLESS_RESPONSES"] = str(
        responses(tmp_path, [SQUARE, "", NEAR, "no diff here", SQUARE])
    )
    environment["FAKE_HEADLESS_LOG"] = str(tmp_path / "headless.log")
    finished = run_export(out, environment)
    assert finished.returncode == 0, finished.stderr[-3000:]
    trace = [
        json.loads(line)
        for line in (out / "evolution_trace.jsonl").read_text().splitlines()
    ]
    failures = [
        json.loads(line)
        for line in (out / "evolution_trace_failures.jsonl").read_text().splitlines()
    ]
    assert len(trace) + len(failures) == 10
    record = json.loads((out / "run/import.json").read_text())
    from universal_evolve.schemas import validate

    validate("import-manifest", record)
    assert record["history_complete"] and not record["unresolved_parents"]
    assert record["bridge_requests_unjoined"] == 0
    assert record["evaluation_mismatches"] == []
    store = open_run(out / "run")
    try:
        state = store.read()
        assert state == replay(store.events())
        check(state)
        assert (
            state["run"]["status"] == "stopped"
            and state["run"]["record_level"] == "finalizable"
        )
        assert state["run"]["issued"] == 10 == len(state["packets"])
        id_map = record["id_map"]
        for row in trace:
            child = state["candidates"][id_map[row["child_id"]]]
            assert child["parents"] == [id_map[row["parent_id"]]]
            files = engine.candidate_files(store, child["id"])
            assert files["solution.py"].decode() == row["child_code"]
            if child["outcome"] == "ranked":
                assert child["fitness"] == row["child_metrics"]["combined_score"]
                assert child["score"] == -child["fitness"]  # a minimize task
        best = state["candidates"][state["run"]["best"]]
        assert best["score"] == 0.0
        ranked = sorted(
            (c for c in state["candidates"].values() if c["fitness"] is not None),
            key=lambda c: c["seq_created"],
        )
        assert ranked[0]["functional_duplicate_of"] is None
        assert all(c["functional_duplicate_of"] == ranked[0]["id"] for c in ranked[1:])
        usage = list(state["usage"].values())
        assert usage and all(u["source"].get("packet") for u in usage)
        assert all(u["cost_basis"] == "api-list-price-estimate" for u in usage)
        # Imported runs are not resumable.
        with pytest.raises(EvolveError) as error:
            engine.ask(store)
        assert error.value.code == 10
        with pytest.raises(EvolveError) as error:
            engine.extend(store, {"proposals": 50})
        assert error.value.code == 10
        # Seal, then the held-out final runs on the imported best.
        attempt = finalize.assess(store, seal=True, k=1)
        assert attempt["status"] == "completed"
        assert store.read()["run"]["status"] == "sealed"
    finally:
        store.close()
    calls = [
        json.loads(line)
        for line in (tmp_path / "headless.log").read_text().splitlines()
    ]
    assert calls and all(
        call["billing"] is None for call in calls
    )  # opencode: native auth
    assert all(
        "--allow" in call["argv"] and "read-only" in call["argv"] for call in calls
    )


def test_oversize_prompts_and_empty_answers_never_hang(task, tmp_path, environment):
    edit_task(task, lambda c: c["budget"].update(proposals=4))
    edit_task(task, lambda c: c.setdefault("proposer", {}).update(max_prompt_bytes=300))
    out = tmp_path / "oversize"
    exporter.export(task, out)
    finished = run_export(out, environment, timeout=180)
    # OpenEvolve exits 1 when no iteration produced a program; run.sh imports anyway.
    assert finished.returncode == 1, finished.stderr[-3000:]
    imported = imported_summary(finished)
    assert imported["iterations"] == 4 and imported["history_complete"]
    events = [
        json.loads(line)
        for line in (out / "openevolve_output/bridge-events.jsonl")
        .read_text()
        .splitlines()
    ]
    empty = [e for e in events if e["event"] == "empty_answer"]
    assert len(empty) == 4 and {e["reason"] for e in empty} == {"packet_too_large"}
    assert not (out / "openevolve_output/bridge-usage.jsonl").exists()
    failures = (out / "evolution_trace_failures.jsonl").read_text().splitlines()
    assert len(failures) == 4
    # An agent that always answers nothing: retried, then an empty answer.
    edit_task(task, lambda c: c["proposer"].update(max_prompt_bytes=0))
    out = tmp_path / "empty"
    exporter.export(task, out)
    environment["FAKE_HEADLESS_MODE"] = "empty"
    finished = run_export(out, environment, timeout=180)
    assert finished.returncode == 1, finished.stderr[-3000:]
    rows = [
        json.loads(line)
        for line in (out / "openevolve_output/bridge-usage.jsonl")
        .read_text()
        .splitlines()
    ]
    assert len(rows) == 8 and {r["outcome"] for r in rows} == {"empty"}
    store = open_run(out / "run")
    try:
        packets = list(store.read()["packets"].values())
        assert {p["outcome"] for p in packets} == {"parse_failed"}
        assert all(p["attempts"] == 2 for p in packets)
    finally:
        store.close()


def test_history_is_incomplete_without_the_failures_file_or_the_trace(
    task, tmp_path, environment
):
    edit_task(task, lambda c: c["budget"].update(proposals=4))
    out = tmp_path / "export"
    exporter.export(task, out)
    environment["FAKE_HEADLESS_RESPONSES"] = str(
        responses(tmp_path, [SQUARE, "nothing"])
    )
    assert run_export(out, environment).returncode == 0
    (out / "evolution_trace_failures.jsonl").unlink()
    result = exporter.import_run(out, tmp_path / "no-failures")
    assert result["history_complete"] is False
    assert any(
        "Iterations missing" in r and "failures file is missing" in r
        for r in result["history_incomplete_reasons"]
    )
    (out / "evolution_trace.jsonl").unlink()
    result = exporter.import_run(out, tmp_path / "checkpoint")
    assert result["history_complete"] is False
    assert any("checkpoint" in r for r in result["history_incomplete_reasons"])
    store = open_run(tmp_path / "checkpoint")
    try:
        assert store.read()["run"]["record_level"] == "finalizable"
        assert store.read()["run"]["best"] is not None
    finally:
        store.close()


def test_bridge_preflight_failure_keeps_openevolve_from_starting(
    task, tmp_path, environment
):
    out = tmp_path / "export"
    exporter.export(task, out)
    environment["FAKE_HEADLESS_UNAVAILABLE"] = "opencode"
    finished = run_export(out, environment, timeout=60)
    assert finished.returncode != 0
    assert "agent_unavailable" in finished.stdout + finished.stderr
    assert not (out / "evolution_trace.jsonl").exists()
    shutil.rmtree(out)


def test_cli_export_and_its_exit_codes(task, tmp_path):
    from click.testing import CliRunner

    from universal_evolve.cli import cli

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "export",
            str(task),
            "--to",
            "openevolve",
            "--out",
            str(tmp_path / "a"),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["iterations"] == 20
    result = runner.invoke(
        cli,
        [
            "export",
            str(task),
            "--to",
            "openevolve",
            "--out",
            str(tmp_path / "a"),
            "--json",
        ],
    )
    assert result.exit_code == 2 and "export_directory_not_empty" in result.output
    edit_task(task, lambda c: c["candidate"].update(kind="files"))
    result = runner.invoke(
        cli,
        [
            "export",
            str(task),
            "--to",
            "openevolve",
            "--out",
            str(tmp_path / "b"),
            "--json",
        ],
    )
    assert result.exit_code == 3
    result = runner.invoke(
        cli,
        [
            "import",
            "--from",
            "openevolve",
            str(tmp_path),
            "--run",
            str(tmp_path / "r"),
            "--json",
        ],
    )
    assert result.exit_code == 3 and "not_an_openevolve_export" in result.output


def test_exports_freeze_the_launch_environment(task, tmp_path, monkeypatch):
    """Evaluations inside OpenEvolve run with the export's PATH, not OpenEvolve's."""
    out = tmp_path / "export"
    exporter.export(task, out)
    manifest = json.loads((out / "export.json").read_text())
    assert any(o.startswith("evaluation.environment=") for o in manifest["overrides"])
    shadow = tmp_path / "shadow"
    shadow.mkdir()
    (shadow / "python3").write_text("#!/bin/sh\nexit 1\n")
    (shadow / "python3").chmod(0o755)
    monkeypatch.setenv("PATH", f"{shadow}:{os.environ['PATH']}")
    result = load_evaluator(out).evaluate(str(out / "initial_program.py"))
    assert "error" not in getattr(result, "metrics", result)


# --- multi-objective exports (plan §10.2, §10.7 check 6) ----------------------------

INVALID = SQUARE.replace("[x*x for x in values]", "[]")
OBJECTIVES = [
    {"name": "accuracy", "direction": "maximize", "lower": 0, "upper": 1},
    {"name": "diversity", "direction": "minimize", "lower": 0, "upper": 1},
]


def multiobjective(task):
    edit_task(
        task,
        lambda c: (
            c["task"].pop("objective"),
            c["task"].update(combine="weighted"),
            c.update(objectives=OBJECTIVES),
        ),
    )
    for judge in task.glob("**/judge.py"):
        judge.write_text(
            judge.read_text()
            + "\n_previous = score\ndef score(cases, records):\n    result = _previous(cases, records)\n    mse = result.pop('score', 0)\n    if result.get('valid'): result['objectives'] = {'accuracy': 1/(1+mse), 'diversity': .8 if mse == 0 else .1}\n    result['metrics'] = {'accuracy': 123.0, 'public': 1}\n    return result\n"
        )


def candidate_file(tmp_path, name, code):
    path = tmp_path / name / "solution.py"
    path.parent.mkdir()
    path.write_text(code)
    return path


def test_mo_features_admit_failures_and_an_invalid_seed(task, tmp_path):
    """--mo-features makes the objectives feature dimensions: pinned OpenEvolve's
    database refuses any program without them, failures included."""
    from openevolve.config import load_config
    from openevolve.database import Program, ProgramDatabase

    multiobjective(task)
    out = tmp_path / "export"
    exporter.export(task, out, mo_features=True)
    config = load_config(str(out / "config.yaml"))
    assert config.database.feature_dimensions == ["task_accuracy", "task_diversity"]
    evaluator = load_evaluator(out)
    seed = (task / "seed/solution.py").read_text()
    invalid, _ = evaluator._evaluate(
        str(candidate_file(tmp_path, "invalid", seed.replace("list(values)", "[]")))
    )
    valid, _ = evaluator._evaluate(
        str(
            candidate_file(
                tmp_path, "valid", seed.replace("list(values)", "[x*x for x in values]")
            )
        )
    )
    # The failure sits at each objective's worst bound, and stays error-flagged.
    assert invalid["error"].startswith("invalid:")
    assert invalid["task_accuracy"] == 0.0 and invalid["task_diversity"] == 1.0
    # An objective's task_ metric is never overwritten by a metric of the same name.
    assert valid["task_accuracy"] == 1.0 and valid["task_public"] == 1.0
    database = ProgramDatabase(config.database)
    database.add(Program(id="seed", code=seed, metrics=invalid), target_island=0)
    database.add(Program(id="valid", code="x = 1\n", metrics=valid), iteration=1)
    database.add(
        Program(id="child", code="x = 2\n", parent_id="valid", metrics=invalid),
        iteration=2,
    )
    assert database.get_best_program().id == "valid"
    assert database._program_rank_key(database.get("child"))[0] == 0
    # Without the placeholders, the pinned database refuses the program.
    with pytest.raises(ValueError, match="Feature dimension"):
        database.add(
            Program(
                id="bare",
                code="x = 3\n",
                metrics={"combined_score": 0.0, "error": "x:"},
            ),
            iteration=3,
        )


def test_mo_features_run_imports_failed_children_with_their_outcome(
    task, tmp_path, environment
):
    multiobjective(task)
    edit_task(task, lambda c: c["budget"].update(proposals=3))
    out = tmp_path / "export"
    exporter.export(task, out, mo_features=True)
    environment["FAKE_HEADLESS_RESPONSES"] = str(
        responses(tmp_path, [SQUARE, INVALID, NEAR])
    )
    finished = run_export(out, environment)
    assert finished.returncode == 0, finished.stderr[-3000:]
    record = json.loads((out / "run/import.json").read_text())
    assert record["history_complete"] and record["evaluation_mismatches"] == []
    store = open_run(out / "run")
    try:
        state = store.read()
        assert state == replay(store.events())
        packets = list(state["packets"].values())
        assert len(packets) == 3 and "parse_failed" not in {
            p["outcome"] for p in packets
        }
        failed = [c for c in state["candidates"].values() if c["outcome"] == "invalid"]
        assert len(failed) == 1 and failed[0]["packet"]
        assert (
            b"return []"
            in engine.candidate_files(store, failed[0]["id"])["solution.py"]
        )
        # The placeholders are not objectives.
        assert "objectives" not in failed[0] and "on_front" not in failed[0]
        ranked = [c for c in state["candidates"].values() if c["fitness"] is not None]
        assert len(ranked) == 3 and all(isinstance(c["on_front"], bool) for c in ranked)
        assert {c["identity"] for c in objectives.front(ranked)} == {
            state["candidates"][cid]["identity"] for cid in state["run"]["front"]
        }
    finally:
        store.close()


def test_import_refuses_missing_objectives_before_creating_the_run(task, tmp_path):
    multiobjective(task)
    out = tmp_path / "export"
    exporter.export(task, out)
    evaluator = load_evaluator(out)
    seed = (task / "seed/solution.py").read_text()
    seed_metrics, _ = evaluator._evaluate(str(out / "initial_program.py"))
    child = seed.replace("list(values)", "[x*x + 2 for x in values]")
    (out / "openevolve_output").mkdir()
    (out / "evolution_trace.jsonl").write_text(
        json.dumps(
            {
                "iteration": 1,
                "parent_id": "root",
                "child_id": "child",
                "parent_code": seed,
                "child_code": child,
                "parent_metrics": seed_metrics,
                # Ranked, but neither task_ objectives nor a stored evaluation.
                "child_metrics": {"combined_score": 0.25},
            }
        )
        + "\n"
    )
    with pytest.raises(EvolveError) as error:
        exporter.import_run(out, tmp_path / "imported", work_root=tmp_path / "work")
    assert (
        error.value.code == 3
        and "import_missing_objectives: child" in error.value.reason
    )
    assert not (tmp_path / "imported").exists()


def test_exports_tell_the_proposer_about_objectives_and_fidelity(task, tmp_path):
    single = tmp_path / "single"
    exporter.export(task, single)
    manifest = json.loads((single / "export.json").read_text())
    message = json.loads((single / "config.yaml").read_text())["prompt"][
        "system_message"
    ]
    assert "minimized" in message and "OpenEvolve shows" not in message
    assert not any("Pareto front" in line for line in manifest["fidelity"])
    multiobjective(task)
    out = tmp_path / "export"
    exporter.export(task, out)
    generated = json.loads((out / "config.yaml").read_text())
    message = generated["prompt"]["system_message"]
    assert "- `accuracy`: maximize, bounds [0, 1], weight 1" in message
    assert "- `diversity`: minimize, bounds [0, 1], weight 1" in message
    assert "task_<name>" in message and "combined score (weighted)" in message
    manifest = json.loads((out / "export.json").read_text())
    assert any(
        "Pareto front, front inspirations and Pareto selection are not preserved"
        in line
        for line in manifest["fidelity"]
    )
    # The evaluator gives up on eval-once before OpenEvolve gives up on it.
    settings = load_evaluator(out).SETTINGS
    assert settings["timeout_seconds"] < generated["evaluator"]["timeout"]
    assert manifest["timeouts"] == {
        "eval_once_seconds": settings["timeout_seconds"],
        "engine_evaluation_seconds": generated["evaluator"]["timeout"],
    }


FAKE_ENGINE = """
import json, os, sys, time
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--out") + 1])
mode = os.environ["FAKE_EVAL_MODE"]
reported = {"schema": "universal-evolve/usage/1", "usage_status": "reported", "cost": 0.5,
            "cost_basis": "native-reported"}
if mode == "refuse":
    print(json.dumps({"reason": "evaluation_identity_changed"}))
    sys.exit(6)
(out / "l-000001").mkdir(parents=True)
if mode == "garbage":
    (out / "l-000001" / "result.json").write_text(json.dumps({"usage": [reported]}))
    (out / "l-000001" / "stdout.log").write_text("")
    print("not json")
    sys.exit(0)
if mode == "write-ahead":
    (out / "l-000001" / "out").mkdir()
    (out / "l-000001" / "out" / "result.json").write_text(
        json.dumps({"usage": [reported, {"schema": "universal-evolve/usage/1", "usage_status": "missing"}]})
    )
time.sleep(60)
"""


def test_failed_evaluations_still_record_evaluator_usage(task, tmp_path, monkeypatch):
    from universal_evolve.schemas import validate

    multiobjective(task)
    out = tmp_path / "export"
    exporter.export(task, out)
    evaluator = load_evaluator(out)
    fake = tmp_path / "fake_engine.py"
    fake.write_text(FAKE_ENGINE)
    evaluator.SETTINGS.update(engine=[sys.executable, str(fake)], timeout_seconds=3)
    journal = out / "evaluation-usage.jsonl"
    expected = {
        # Killed mid-launch with nothing written ahead: usage unknown, never zero.
        "hang": (1, ["missing"]),
        # Killed mid-launch: what the evaluator wrote ahead (a judge does).
        "write-ahead": (1, ["reported", "missing"]),
        # eval-once finished a launch, then printed nothing usable.
        "garbage": (1, ["reported"]),
        # Refused before any launch: nothing could have been spent.
        "refuse": (0, []),
    }
    for mode, (launches, statuses) in expected.items():
        monkeypatch.setenv("FAKE_EVAL_MODE", mode)
        metrics, _ = evaluator._evaluate(str(out / "initial_program.py"))
        assert metrics["error"].startswith("error:") and "task_accuracy" in metrics
        row = json.loads(journal.read_text().splitlines()[-1])
        assert row["outcome"] == "error" and row["launches"] == launches, mode
        assert [u["usage_status"] for u in row["usage"]] == statuses, mode
        for record in row["usage"]:
            validate("usage", record)
    assert len(journal.read_text().splitlines()) == len(expected)


def test_fake_headless_counters_are_atomic(tmp_path):
    """Concurrent fake invocations each take their own answer (the bridge runs two)."""
    answers = [f"answer {i}" for i in range(24)]
    env = {
        **os.environ,
        "FAKE_HEADLESS_RESPONSES": str(responses(tmp_path, answers)),
    }
    (FAKES / "headless").chmod(0o755)
    processes = [
        subprocess.Popen(
            [str(FAKES / "headless"), "opencode", "--prompt", "x"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        for _ in answers
    ]
    outputs = [process.communicate(timeout=60) for process in processes]
    assert [p.returncode for p in processes] == [0] * len(answers), outputs
    assert sorted(out.strip() for out, _ in outputs) == sorted(answers)


# --- cost gate, usage journal, stored evaluations, operators -------------------------


def test_headless_exports_need_a_cost_limit_or_the_flag(tmp_path):
    from click.testing import CliRunner

    from universal_evolve.cli import cli
    from universal_evolve.compat.bridge import settings_from

    task = tmp_path / "task"
    templates.init(task)  # budget.cost_usd = 0
    with pytest.raises(EvolveError) as error:
        exporter.export(task, tmp_path / "refused")
    assert error.value.code == 7
    assert error.value.reason.startswith("cost_limit_required:")
    assert not (tmp_path / "refused").exists()
    # OpenEvolve's own providers do not spend through the bridge.
    exporter.export(task, tmp_path / "openai", llm="openai", model="m")
    out = tmp_path / "unbounded"
    exporter.export(task, out, no_cost_limit=True)
    manifest = json.loads((out / "export.json").read_text())
    assert manifest["no_cost_limit"] is True and manifest["budget"]["no_cost_limit"]
    assert any("--no-cost-limit" in line for line in manifest["fidelity"])
    assert settings_from(out, {})["no_cost_limit"] is True
    runner = CliRunner()
    base = ["export", str(task), "--to", "openevolve", "--json"]
    result = runner.invoke(cli, [*base, "--out", str(tmp_path / "cli-refused")])
    assert result.exit_code == 7 and "cost_limit_required" in result.output
    result = runner.invoke(
        cli, [*base, "--out", str(tmp_path / "cli"), "--no-cost-limit"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads((tmp_path / "cli/export.json").read_text())["no_cost_limit"]


def traced(task, out, tmp_path, children):
    """A trace of the seed and ``children`` (code), evaluated by the export."""
    evaluator = load_evaluator(out)
    seed = (task / "seed/solution.py").read_text()
    metrics = [evaluator._evaluate(str(out / "initial_program.py"))[0]]
    for index, code in enumerate(children):
        metrics.append(
            evaluator._evaluate(str(candidate_file(tmp_path, f"child-{index}", code)))[
                0
            ]
        )
    (out / "openevolve_output").mkdir(exist_ok=True)
    (out / "evolution_trace.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "iteration": index,
                    "parent_id": "root",
                    "child_id": f"child-{index}",
                    "parent_code": seed,
                    "child_code": code,
                    "parent_metrics": metrics[0],
                    "child_metrics": metrics[index],
                    "metadata": {"evolution_mode": "diff"},
                }
            )
            + "\n"
            for index, code in enumerate(children, 1)
        )
    )


def test_malformed_evaluator_usage_is_missing_never_dropped(task, tmp_path):
    out = tmp_path / "export"
    exporter.export(task, out)
    seed = (task / "seed/solution.py").read_text()
    child = seed.replace("list(values)", "[x*x for x in values]")
    traced(task, out, tmp_path, [child])
    journal = out / "evaluation-usage.jsonl"
    valid_rows = len(journal.read_text().splitlines())
    reported = {
        "schema": "universal-evolve/usage/1",
        "usage_status": "reported",
        "cost": 0.25,
        "cost_basis": "native-reported",
    }
    with journal.open("a") as stream:
        for line in (
            "{not json",
            json.dumps(["a", "list"]),
            json.dumps({"candidate_identity": "x", "launches": 1}),
            json.dumps({"candidate_identity": "x", "launches": 1, "usage": "none"}),
            json.dumps(
                {"launches": "two", "usage": [reported, {"usage_status": "bogus"}]}
            ),
        ):
            stream.write(line + "\n")
    # A stored evaluation reached through a link is never read.
    stored = out / "evaluations" / f"{identity({'solution.py': child.encode()})}.json"
    stored.rename(tmp_path / "elsewhere.json")
    stored.symlink_to(tmp_path / "elsewhere.json")
    result = exporter.import_run(out, tmp_path / "run", work_root=tmp_path / "work")
    assert result["malformed_evaluation_usage_rows"] == 5
    assert result["unreadable_evaluations"] == [f"evaluations/{stored.name}"]
    store = open_run(tmp_path / "run")
    try:
        state = store.read()
        evaluator_usage = [
            u for u in state["usage"].values() if "engine_evaluation" in u["source"]
        ]
        statuses = sorted(u["usage_status"] for u in evaluator_usage)
        # One missing record per malformed line or record; the valid record stays.
        assert statuses == ["missing"] * 5 + ["reported"]
        assert state["run"]["observed_cost"] == 0.25
        assert state["run"]["import_evaluator_launches"] is None
        imported = [c for c in state["candidates"].values() if c["origin"] == "packet"]
        assert imported[0]["import"]["evaluation_stored"] is False
        assert valid_rows == 2
    finally:
        store.close()


def test_imported_programs_may_name_their_operator(task, tmp_path, monkeypatch):
    out = tmp_path / "export"
    exporter.export(task, out)
    seed = (task / "seed/solution.py").read_text()
    children = [
        seed.replace("list(values)", f"[x*x + {i} for x in values]") for i in range(3)
    ]
    traced(task, out, tmp_path, children)
    original = exporter._programs

    def programs(*args):
        found, iterations, reasons = original(*args)
        found["child-1"]["operator"] = "crossover"
        found["child-2"]["operator"] = "bogus"  # unknown: the mode decides
        return found, iterations, reasons

    monkeypatch.setattr(exporter, "_programs", programs)
    result = exporter.import_run(out, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(tmp_path / "run")
    try:
        candidates = store.read()["candidates"]
        operators = {
            source: candidates[cid]["operator"]
            for source, cid in result["id_map"].items()
        }
        assert operators == {
            "root": "seed",
            "child-1": "crossover",
            "child-2": "diff",
            "child-3": "diff",
        }
    finally:
        store.close()


def test_imported_packets_reconstruct_ordered_improvements_and_mark_incomplete_unknown(
    task, tmp_path, monkeypatch
):
    from universal_evolve import report

    out = tmp_path / "export"
    exporter.export(task, out)
    seed = (task / "seed/solution.py").read_text()
    # Target is [x*x for x in values]. Seed returns list(values).
    # child-1: partial improvement; child-2: regression; child-3: exact optimum.
    children = [
        seed.replace("list(values)", "[x * x + 0.5 for x in values]"),
        seed.replace("list(values)", "[0 for _ in values]"),
        seed.replace("list(values)", "[x * x for x in values]"),
    ]
    traced(task, out, tmp_path, children)
    exporter.import_run(out, tmp_path / "run-ordered", work_root=tmp_path / "work")
    store = open_run(tmp_path / "run-ordered")
    try:
        rows = report.packets(store)
        assert [row["improved_best"] for row in rows] == [True, False, True]
        assert [row["attempts"] for row in rows] == [None, None, None]
        # Candidate rows also reflect each historical improvement.
        candidates = store.read()["candidates"]
        assert [candidates[row["candidate_id"]]["improved_best"] for row in rows] == [
            True,
            False,
            True,
        ]
    finally:
        store.close()

    # Without an ordered trace (missing iterations), packet improved_best must be None.
    original = exporter._programs

    def incomplete(*args):
        found, iterations, reasons = original(*args)
        reasons.append("No evolution trace; programs come from the latest checkpoint.")
        return found, iterations, reasons

    monkeypatch.setattr(exporter, "_programs", incomplete)
    exporter.import_run(out, tmp_path / "run-incomplete", work_root=tmp_path / "work")
    incomplete_store = open_run(tmp_path / "run-incomplete")
    try:
        rows = report.packets(incomplete_store)
        assert [row["improved_best"] for row in rows] == [None, None, None]
    finally:
        incomplete_store.close()
