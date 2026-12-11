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

from universal_evolve import engine, finalize, templates, validation
from universal_evolve.compat import openevolve as exporter
from universal_evolve.errors import EvolveError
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
        (
            lambda c: (
                c["task"].pop("objective"),
                c["task"].update(combine="weighted"),
                c.update(
                    objectives=[
                        {"name": "a", "direction": "minimize", "lower": 0, "upper": 1},
                        {"name": "b", "direction": "minimize", "lower": 0, "upper": 1},
                    ]
                ),
            ),
            "multiobjective",
        ),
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
