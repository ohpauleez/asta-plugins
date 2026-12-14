import json
import os
import subprocess
import sys
from dataclasses import fields
from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import edit_task

from universal_evolve import shim, validation
from universal_evolve.cli import cli
from universal_evolve.compat import openevolve
from universal_evolve.compat import shinkaevolve as adapter
from universal_evolve.errors import EvolveError
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run
from universal_evolve.store import check

if os.environ.get("UE_REQUIRE_COMPAT"):
    import shinka
else:
    shinka = pytest.importorskip("shinka")

FAKE = Path(__file__).resolve().parents[1] / "fakes/headless"
ROUTE = "headless/opencode@test-model"


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    """Workspaces and imports go under the test's own cache, never the user's."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    return tmp_path / "cache"


def export(task, tmp_path, *, overrides=("budget.cost_usd=5",), **options):
    out = tmp_path / "export"
    adapter.export(
        task,
        out,
        headless=str(FAKE),
        model=options.pop("model", "test-model"),
        overrides=overrides,
        **options,
    )
    return out


def seed_code(task):
    return (task / "seed/solution.py").read_text()


def variant(task, body):
    return seed_code(task).replace("return list(values)", "return " + body)


def database(out, programs, events=(), islands=1):
    """A Shinka database written by Shinka's own ProgramDatabase (island copies included)."""
    from shinka.database import DatabaseConfig, Program, ProgramDatabase

    output = out / "shinka_output"
    output.mkdir(exist_ok=True)
    db = ProgramDatabase(
        config=DatabaseConfig(
            db_path=str(output / "programs.sqlite"), num_islands=islands
        )
    )
    try:
        for program in programs:
            if callable(program):
                program = program(db)
            if program is None:
                continue
            db.add(
                Program(
                    language="python",
                    **{
                        "metadata": {"patch_type": "full", "model_name": ROUTE},
                        **program,
                    },
                )
            )
        for generation, details in events:
            db.record_attempt_event(
                generation,
                "proposal",
                "failed",
                {"node_kind": "failed_proposal", **details},
            )
    finally:
        db.close()
    return output


def copies_of(db, original):
    return {
        row["id"]: row["island_idx"]
        for row in db.cursor.execute(
            "SELECT id, island_idx, metadata FROM programs"
        ).fetchall()
        if json.loads(row["metadata"]).get("_original_program_id") == original
        or json.loads(row["metadata"]).get("_spawned_from_program_id") == original
    }


def imported(out, tmp_path, name="imported", **options):
    result = adapter.import_run(out, tmp_path / name, **options)
    store = open_run(tmp_path / name)
    return result, store


def test_generated_configuration_loads_in_pinned_shinka(task, tmp_path):
    from shinka.cli.run_config import load_optional_yaml_config
    from shinka.core import EvolutionConfig
    from shinka.database import DatabaseConfig
    from shinka.launch import LocalJobConfig
    from shinka.llm.providers.headless import parse_headless_model

    edit_task(
        task,
        lambda c: c.setdefault("evaluation", {}).update(pass_env=["EXAMPLE_API_KEY"]),
    )
    out = export(task, tmp_path)
    allowed = {
        key: {field.name: field.type for field in fields(cls)}
        for key, cls in [
            ("evo", EvolutionConfig),
            ("db", DatabaseConfig),
            ("job", LocalJobConfig),
        ]
    }
    loaded, _ = load_optional_yaml_config(
        task_dir=out, config_fname="shinka.yaml", allowed_field_types=allowed
    )
    assert loaded["evo"]["num_generations"] == 21
    assert loaded["evo"]["embedding_model"] is None
    assert "max_api_costs" not in loaded["evo"]
    # The task's islands, not Shinka's default of 2.
    assert loaded["db"]["num_islands"] == 3
    assert loaded["job"]["eval_env_passthrough"] == ["EXAMPLE_API_KEY"]
    assert parse_headless_model(loaded["evo"]["llm_models"][0]).agent_model == (
        "test-model"
    )
    assert "shim headless" in (out / "run.sh").read_text()
    # Only Shinka's own files: nothing OpenEvolve would read.
    assert sorted(p.name for p in out.iterdir()) == [
        "evaluate.py",
        "export.json",
        "initial.py",
        "run.sh",
        "shim.toml",
        "shinka.yaml",
    ]
    manifest = json.loads((out / "export.json").read_text())
    assert manifest["seeds"][0]["file"] == "initial.py"
    assert set(manifest["files"]) == {
        "evaluate.py",
        "initial.py",
        "run.sh",
        "shim.toml",
        "shinka.yaml",
    }


def test_shinka_run_dry_run_accepts_the_export_and_its_set_overrides(
    task, tmp_path, monkeypatch
):
    from shinka.cli import run as shinka_run

    out = export(task, tmp_path)
    captured = {}

    class Dry:
        def run(self):
            captured["ran"] = True

    def build(**kwargs):
        captured.update(kwargs)
        return Dry()

    monkeypatch.setattr(shinka_run, "_build_runner", build)
    base = [
        "--task-dir",
        str(out),
        "--results_dir",
        str(tmp_path / "results"),
        "--num_generations",
        "21",
        "--config-fname",
        str(out / "shinka.yaml"),
    ]
    assert (
        shinka_run.main(
            [
                *base,
                "--set",
                "db.num_islands=4",
                "--set",
                'job.eval_env_passthrough=["EXAMPLE_API_KEY"]',
            ]
        )
        == 0
    )
    assert captured["ran"]
    assert captured["evo_config"].llm_models == [ROUTE]
    assert captured["evo_config"].num_generations == 21
    assert captured["db_config"].num_islands == 4
    assert captured["job_config"].eval_env_passthrough == ["EXAMPLE_API_KEY"]
    assert captured["job_config"].eval_program_path == str(out / "evaluate.py")
    with pytest.raises(SystemExit):
        shinka_run.main([*base, "--set", "db.not_a_field=1"])


@pytest.mark.parametrize(
    "kind,suffix,seeds,reason",
    [
        ("prompt", ".md", [], "shinka_rejects_kind_prompt"),
        ("files", ".py", [], "shinka_rejects_kind_files"),
        ("file", ".java", [], "shinka_rejects_extension: .java"),
        ("file", ".py", ["extra"], "shinka_takes_one_initial_program"),
    ],
)
def test_shinka_rejects_unfaithful_task_kinds(
    task, tmp_path, kind, suffix, seeds, reason
):
    edit_task(
        task,
        lambda c: c["candidate"].update(
            kind=kind,
            paths=["solution" + suffix],
            seeds=seeds,
            language="text" if kind == "prompt" else "python",
            **({"editable": "whole"} if kind == "prompt" else {}),
        ),
    )
    with pytest.raises(EvolveError) as error:
        export(task, tmp_path)
    assert error.value.code == 3
    assert error.value.reason.startswith(reason)
    assert not (tmp_path / "export").exists()


@pytest.mark.parametrize(
    "options,code,reason",
    [
        ({"mo_features": True}, 3, "shinka_has_no_feature_dimensions"),
        ({"agent": "claude", "billing": "api"}, 3, "shinka_strips_anthropic_api_key"),
        ({"llm": "openai"}, 3, "shinka_export_supports_only_llm_headless"),
        ({"model": ""}, 2, "shinka_export_requires_a_pinned_model"),
    ],
)
def test_shinka_rejects_unfaithful_options(task, tmp_path, options, code, reason):
    with pytest.raises(EvolveError) as error:
        export(task, tmp_path, **options)
    assert (error.value.code, error.value.reason.split(":")[0]) == (code, reason)


def test_cli_export_flags(task, tmp_path):
    runner = CliRunner()
    base = ["export", str(task), "--model", "m", "--headless", str(FAKE), "--json"]
    result = runner.invoke(
        cli,
        [*base, "--to", "shinkaevolve", "--out", str(tmp_path / "a"), "--mo-features"],
    )
    assert result.exit_code == 3, result.output
    result = runner.invoke(
        cli,
        [*base, "--to", "openevolve", "--out", str(tmp_path / "b"), "--no-cost-limit"],
    )
    # Both Headless exports take the same explicit opt-out.
    assert result.exit_code == 0, result.output
    result = runner.invoke(
        cli, [*base, "--to", "shinkaevolve", "--out", str(tmp_path / "c")]
    )
    assert result.exit_code == 7, result.output
    result = runner.invoke(
        cli,
        [
            *base,
            "--to",
            "shinkaevolve",
            "--out",
            str(tmp_path / "d"),
            "--no-cost-limit",
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads((tmp_path / "d/export.json").read_text())["no_cost_limit"] is True


def test_evaluator_is_self_contained_and_matches_native(task, tmp_path):
    out = export(task, tmp_path)
    destination = tmp_path / "elsewhere"
    destination.mkdir()
    evaluator = destination / "evaluate.py"
    evaluator.write_bytes((out / "evaluate.py").read_bytes())
    result = tmp_path / "result"
    process = subprocess.run(
        [
            sys.executable,
            str(evaluator),
            "--program_path",
            str(out / "initial.py"),
            "--results_dir",
            str(result),
        ],
        cwd=destination,
        capture_output=True,
        text=True,
    )
    assert process.returncode == 0, process.stderr
    native = validation.eval_once(task, task / "seed", tmp_path / "native")
    metrics = json.loads((result / "metrics.json").read_text())
    assert metrics["combined_score"] == native["fitness"]
    assert json.loads((result / "correct.json").read_text())["correct"] is True
    assert metrics["private"] == {}


def test_evaluations_keep_credentials_named_in_pass_env(task, tmp_path, monkeypatch):
    """Shinka withholds *_API_KEY from evaluations unless eval_env_passthrough names it."""
    from shinka.launch.eval_env import evaluation_env

    edit_task(
        task,
        lambda c: (
            c.setdefault("evaluation", {}).update(pass_env=["EXAMPLE_API_KEY"]),
            c["evaluate"].update(infra_retries=0),
        ),
    )
    judge = task / "eval/judge.py"
    judge.write_text(
        judge.read_text()
        + "\n_previous = score\ndef score(cases, records):\n    import os\n"
        "    if os.environ.get('EXAMPLE_API_KEY') != 'secret':\n"
        "        raise RuntimeError('no key')\n"
        "    return _previous(cases, records)\n"
    )
    monkeypatch.setenv("EXAMPLE_API_KEY", "secret")
    assert validation.eval_once(task, task / "seed", tmp_path / "native")[
        "outcome"
    ] == ("ranked")
    out = export(task, tmp_path)
    passthrough = json.loads((out / "shinka.yaml").read_text())["job"][
        "eval_env_passthrough"
    ]
    for names, correct in ((passthrough, True), ([], False)):
        result = tmp_path / f"result-{correct}"
        process = subprocess.run(
            [
                sys.executable,
                str(out / "evaluate.py"),
                "--program_path",
                str(out / "initial.py"),
                "--results_dir",
                str(result),
            ],
            env=evaluation_env(os.environ, names),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert process.returncode == 0, process.stderr
        assert json.loads((result / "correct.json").read_text())["correct"] is correct


def test_shinka_database_keeps_valid_negative_scores_above_failures(tmp_path):
    from shinka.database import DatabaseConfig, Program, ProgramDatabase

    database = ProgramDatabase(
        config=DatabaseConfig(db_path=str(tmp_path / "programs.sqlite"), num_islands=1)
    )
    try:
        for name, score, correct in [
            ("negative", -2.0, True),
            ("worse", -3.0, True),
            ("invalid", 0.0, False),
            ("timeout", 0.0, False),
        ]:
            database.add(
                Program(
                    id=name,
                    code="x=1\n",
                    language="python",
                    combined_score=score,
                    correct=correct,
                    island_idx=0,
                )
            )
        assert database.get_best_program().id == "negative"
    finally:
        database.close()


@pytest.mark.parametrize("outcome", ["invalid", "screened_out", "error", "timeout"])
def test_nonranking_outcomes_stay_ineligible_and_import_as_native(
    task, tmp_path, outcome
):
    from shinka.core.evaluation_results import validate_evaluation_results
    from shinka.utils import load_results

    candidate = tmp_path / "candidate"
    candidate.mkdir()
    code = seed_code(task)
    if outcome == "invalid":
        code = code.replace("return list(values)", "return None")
    elif outcome == "timeout":
        code = code.replace("return list(values)", "while True: pass")
        edit_task(task, lambda c: c["evaluate"].update(timeout="1s", infra_retries=0))
    elif outcome == "screened_out":
        code = code.replace("return list(values)", "return list(values)  # variant")
        edit_task(
            task,
            lambda c: c["evaluate"].update(
                stages=["screen", "rank"], thresholds={"screen": 0}, infra_retries=0
            ),
        )
    else:
        code = code.replace("return list(values)", "return list(values)  # variant")
        (task / "eval/judge.py").write_text(
            "def score(cases, records):\n    raise RuntimeError('infrastructure failure')\n"
        )
        edit_task(task, lambda c: c["evaluate"].update(infra_retries=0))
    (candidate / "solution.py").write_text(code)
    native = validation.eval_once(task, candidate, tmp_path / "native")
    assert native["outcome"] == outcome
    out = export(task, tmp_path)
    result = tmp_path / "result"
    process = subprocess.run(
        [
            sys.executable,
            str(out / "evaluate.py"),
            "--program_path",
            str(candidate / "solution.py"),
            "--results_dir",
            str(result),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert process.returncode == 0, process.stderr
    assert json.loads((result / "correct.json").read_text())["correct"] is False
    assert json.loads((result / "metrics.json").read_text())["combined_score"] == 0
    # The row Shinka stores from these files imports with the native outcome.
    row = validate_evaluation_results(
        load_results(str(result)), exit_status=process.returncode
    )
    database(
        out,
        [
            {"id": "seed", "code": seed_code(task), "correct": True},
            {
                "id": "child",
                "code": code,
                "generation": 1,
                "parent_id": "seed",
                "correct": row.correct,
                "combined_score": row.combined_score,
                "public_metrics": row.public_metrics,
                "text_feedback": row.text_feedback,
            },
        ],
    )
    record, store = imported(out, tmp_path)
    try:
        state = store.read()
        child = state["candidates"][record["id_map"]["child"]]
        assert child["outcome"] == outcome
        stored = next((out / "evaluations").glob("*.json"))
        assert child["outcome_reason"] == (
            json.loads(stored.read_text()).get("outcome_reason") or None
        )
        assert child["fitness"] is None
        assert record["evaluation_mismatches"] == []
        packet = state["packets"][child["packet"]]
        assert packet["outcome"] == outcome
    finally:
        store.close()


def test_island_copies_are_dropped_and_their_children_reparented(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=5", "budget.proposals=3"))
    ids = {}

    def child_of_copy(db):
        copies = copies_of(db, "seed")
        ids["copy"] = next(cid for cid, island in copies.items() if island == 1)
        return {
            "id": "a",
            "code": variant(task, "[x*x for x in values]"),
            "generation": 1,
            "parent_id": ids["copy"],
            "correct": True,
            "combined_score": 1.0,
        }

    def spawn(db):
        assert db.island_manager.spawn_new_island()
        ids["spawned"] = next(
            row["id"]
            for row in db.cursor.execute("SELECT id, metadata FROM programs")
            if json.loads(row["metadata"]).get("_spawned_island")
        )
        return {
            "id": "c",
            "code": variant(task, "[x*x + 1 for x in values]"),
            "generation": 3,
            "parent_id": ids["spawned"],
            "correct": True,
            "combined_score": 3.0,
        }

    database(
        out,
        [
            {"id": "seed", "code": seed_code(task), "correct": True},
            child_of_copy,
            {
                "id": "b",
                "code": variant(task, "[x*x + 0.5 for x in values]"),
                "generation": 2,
                "parent_id": "a",
                "correct": True,
                "combined_score": 2.0,
                "metadata": {"patch_type": "cross", "model_name": ROUTE},
            },
            spawn,
        ],
        islands=3,
    )
    record, store = imported(out, tmp_path)
    try:
        state = store.read()
        id_map = record["id_map"]
        assert set(id_map) == {"seed", "a", "b", "c"}
        assert id_map["seed"] == "c-000001"
        assert ids["copy"] in record["island_copies"]
        assert len(record["island_copies"]) == 3  # islands 1, 2 and the spawned 3
        candidates = state["candidates"]
        assert candidates[id_map["a"]]["parents"] == [id_map["seed"]]
        assert candidates[id_map["a"]]["island"] == 1
        assert candidates[id_map["b"]]["parents"] == [id_map["a"]]
        assert candidates[id_map["b"]]["operator"] == "crossover"
        assert candidates[id_map["c"]]["parents"] == [id_map["seed"]]
        assert candidates[id_map["c"]]["island"] == 3
        assert [candidates[id_map[k]]["import"]["iteration"] for k in "abc"] == [
            1,
            2,
            3,
        ]
        assert sum(c["origin"] == "seed" for c in candidates.values()) == 1
        assert len(state["packets"]) == 3
        assert record["unresolved_parents"] == []
        assert replay(store.events()) == state
        check(state)
    finally:
        store.close()


def test_a_parent_from_a_later_generation_resolves(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=5", "budget.proposals=2"))
    database(
        out,
        [
            {"id": "seed", "code": seed_code(task), "correct": True},
            {
                "id": "late",
                "code": variant(task, "[x*x for x in values]"),
                "generation": 2,
                "parent_id": "seed",
                "correct": True,
                "combined_score": 1.0,
            },
            {
                "id": "early",
                "code": variant(task, "[x*x + 1 for x in values]"),
                "generation": 1,
                "parent_id": "late",
                "correct": True,
                "combined_score": 2.0,
            },
        ],
    )
    record, store = imported(out, tmp_path)
    try:
        state = store.read()
        early = state["candidates"][record["id_map"]["early"]]
        assert early["parents"] == [record["id_map"]["late"]]
        assert state["packets"][early["packet"]]["import"]["iteration"] == 1
        assert record["unresolved_parents"] == []
    finally:
        store.close()


def test_failed_proposals_map_shinka_failure_classes(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=5", "budget.proposals=4"))
    database(
        out,
        [{"id": "seed", "code": seed_code(task), "correct": True}],
        events=[
            (
                1,
                {
                    "failure_class": "llm_output_invalid",
                    "failure_reason": "Could not extract code from response",
                    "parent_id": "seed",
                },
            ),
            (
                2,
                {
                    "failure_class": "llm_output_invalid",
                    "failure_reason": "LLM response content was None.",
                    "parent_id": "seed",
                },
            ),
            (
                3,
                {
                    "failure_class": "patch_apply_failed",
                    "failure_reason": "Search text not found",
                },
            ),
            (
                4,
                {
                    "failure_class": "llm_endpoint_error",
                    "failure_reason": "HTTP 401",
                },
            ),
        ],
    )
    record, store = imported(out, tmp_path)
    try:
        packets = {
            p["import"]["iteration"]: p for p in store.read()["packets"].values()
        }
        assert [packets[g]["outcome"] for g in (1, 2, 3, 4)] == [
            "parse_failed",
            "error",
            "parse_failed",
            "error",
        ]
        assert packets[1]["outcome_reason"].startswith("llm_output_invalid: ")
        assert packets[1]["parents"] == [record["id_map"]["seed"]]
        assert packets[4]["outcome_reason"].endswith("llm_endpoint_error: HTTP 401")
        # Every generation is accounted for; no call is recorded, so none is free.
        assert record["generations_without_usage"] == [1, 2, 3, 4]
        usage = store.read()["usage"].values()
        assert sum(u["source"].get("generation") is not None for u in usage) == 4
    finally:
        store.close()


def test_generation_gaps_and_unpinned_models_make_history_incomplete(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=5", "budget.proposals=10"))
    database(
        out,
        [
            {"id": "seed", "code": seed_code(task), "correct": True},
            {
                "id": "seven",
                "code": variant(task, "[x*x for x in values]"),
                "generation": 7,
                "parent_id": "seed",
                "correct": True,
                "combined_score": 1.0,
                # A --set evo.llm_models=... route that bypassed the shim.
                "metadata": {"patch_type": "diff", "model_name": "gpt-5"},
            },
        ],
    )
    (out / "usage-sidecar.jsonl").write_text(
        json.dumps(
            {
                "schema": "universal-evolve/shim-usage/1",
                "prompt": "prompt_x.md",
                "prompt_key": "0" * 64,
                "outcome": "ok",
                "exit_code": 0,
                "usage": {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "reported",
                    "cost": 0.01,
                    "cost_basis": "api-list-price-estimate",
                },
            }
        )
        + "\n"
    )
    record, store = imported(out, tmp_path)
    try:
        assert record["history_complete"] is False
        reasons = " | ".join(record["history_incomplete_reasons"])
        assert "1, 2, 3, 4, 5, 6, 8, 9, 10" in reasons
        assert "7 (gpt-5)" in reasons
        assert "no recorded call: 7" in reasons
        assert adapter.PENDING not in reasons
        assert record["unpinned_model_generations"] == {"7": "gpt-5"}
        state = store.read()
        assert state["run"]["history_complete"] is False
        [packet] = state["packets"].values()
        usage = [u for u in state["usage"].values() if u["source"].get("packet")]
        assert [u["usage_status"] for u in usage] == ["missing"]
        assert usage[0]["source"]["packet"] == packet["id"]
        # The unjoined sidecar call is auxiliary, with its usage.
        [auxiliary] = state["attempts"].values()
        assert auxiliary["kind"] == "auxiliary"
        assert auxiliary["content_present"] is False
        assert len(state["packets"]) == 1 and state["run"]["issued"] == 1
    finally:
        store.close()


def attempt(output, generation, *, prompt=b"prompt\n", response=b"answer\n"):
    folder = output / f"gen_{generation}/attempts/novelty_1/resample_1/patch_1"
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text(
        json.dumps(
            {
                "generation": generation,
                "success": True,
                "timestamp": f"2026-01-01T00:00:0{generation}",
                "llm_model": ROUTE,
            }
        )
    )
    if prompt is not None:
        (folder / "headless_prompt.md").write_bytes(prompt)
    (folder / "llm_response.txt").write_bytes(response)
    return folder


def test_attempt_files_are_never_read_through_links(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=5", "budget.proposals=1"))
    output = database(
        out,
        [
            {"id": "seed", "code": seed_code(task), "correct": True},
            {
                "id": "one",
                "code": variant(task, "[x*x for x in values]"),
                "generation": 1,
                "parent_id": "seed",
                "correct": True,
                "combined_score": 1.0,
            },
        ],
    )
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-CONTENT")
    folder = attempt(output, 1, prompt=None)
    (folder / "headless_prompt.md").symlink_to(secret)
    record, store = imported(out, tmp_path)
    try:
        assert record["skipped_files"]
        assert "gen_1/attempts" in record["skipped_files"][0]
        assert record["history_complete"] is False
        assert not store.read()["attempts"]
        for path in store.path.rglob("*"):
            if path.is_file() and not path.is_symlink():
                assert b"TOP-SECRET-CONTENT" not in path.read_bytes(), path
    finally:
        store.close()


def test_failed_import_leaves_nothing_behind(task, tmp_path, monkeypatch):
    out = export(task, tmp_path)
    database(out, [{"id": "seed", "code": seed_code(task), "correct": True}])

    def fail(*args, **kwargs):
        raise RuntimeError("injected")

    monkeypatch.setattr(openevolve, "_populate", fail)
    with pytest.raises(RuntimeError, match="injected"):
        adapter.import_run(out, tmp_path / "imported")
    assert sorted(p.name for p in tmp_path.iterdir() if "import" in p.name) == []
    monkeypatch.undo()
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    # A sidecar row without a prompt key (or any corrupt line) is unknown usage, and
    # so is a corrupt evaluator-usage line.
    (out / "usage-sidecar.jsonl").write_text('{"usage": {}}\nnot json\n')
    (out / "evaluation-usage.jsonl").write_text('{"cut short\n')
    record, store = imported(out, tmp_path)
    try:
        assert record["unjoined_sidecar_attempts"] == 2
        assert record["corrupt_evaluation_usage_lines"] == 1
        usage = list(store.read()["usage"].values())
        assert [u["usage_status"] for u in usage].count("missing") >= 3
        assert any(u["source"] == {"engine_evaluation": None} for u in usage)
        assert json.loads((store.path / "import.json").read_text())["engine"] == (
            "shinkaevolve"
        )
    finally:
        store.close()
    with pytest.raises(EvolveError, match="run_path_exists"):
        adapter.import_run(out, tmp_path / "imported")


def test_import_checks_the_task_and_uses_the_cache_root(task, tmp_path, cache):
    out = export(task, tmp_path)
    database(out, [{"id": "seed", "code": seed_code(task), "correct": True}])
    other = tmp_path / "other"
    from universal_evolve import templates

    templates.init(other)
    edit_task(other, lambda c: c["task"].update(name="another-task"))
    with pytest.raises(EvolveError) as error:
        adapter.import_run(out, tmp_path / "imported", task=other)
    assert error.value.code == 3 and error.value.reason == "import_task_mismatch"
    judge = task / "eval/judge.py"
    judge.write_text(judge.read_text() + "\n# changed after the export\n")
    record, store = imported(out, tmp_path)
    try:
        assert any(
            "evaluator changed" in reason
            for reason in record["history_incomplete_reasons"]
        )
        work = store.read()["run"]["config"]["engine"]["work_root"]
        assert work == str((cache / "universal-evolve/work").resolve())
    finally:
        store.close()


def test_ten_generation_fake_headless_roundtrip_with_islands(
    task, tmp_path, monkeypatch
):
    import sqlite3

    answer = tmp_path / "answer.txt"
    answer.write_text(
        "```python\n" + variant(task, "[x*x for x in values]") + "\n```\n"
    )
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(answer))
    monkeypatch.setenv(
        "PATH", str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    )
    out = export(task, tmp_path, overrides=("budget.proposals=10", "budget.cost_usd=5"))
    process = subprocess.run(
        ["sh", str(out / "run.sh")], capture_output=True, text=True, timeout=300
    )
    assert (out / "run/state.sqlite").exists(), (
        process.stdout[-3000:] + process.stderr[-3000:]
    )
    with sqlite3.connect(out / "shinka_output/programs.sqlite") as db:
        rows = db.execute(
            "SELECT id, parent_id, generation, island_idx, metadata FROM programs"
        ).fetchall()
    shinka_copies = {
        r[0]: json.loads(r[4]).get("_original_program_id")
        for r in rows
        if json.loads(r[4]).get("_is_island_copy")
    }
    # Pinned Shinka copies the seed to every island: num_islands = search.islands.
    assert len(shinka_copies) == 2
    store = open_run(out / "run")
    try:
        state = store.read()
        record = json.loads((out / "run/import.json").read_text())
        assert state["run"]["stop_reason"] == "imported"
        assert state["run"]["import"]["engine"] == "shinkaevolve"
        assert record["history_complete"] is True, record["history_incomplete_reasons"]
        assert record["island_copies"] == shinka_copies
        originals = {r[0]: r for r in rows if r[0] not in shinka_copies}
        assert set(record["id_map"]) == set(originals)
        [seed] = [r for r in originals.values() if r[2] == 0]
        assert record["id_map"][seed[0]] == "c-000001"
        # Lineage: every Shinka parent, through its island copy, is the candidate's.
        for sid, parent, generation, island, _ in originals.values():
            candidate = state["candidates"][record["id_map"][sid]]
            assert candidate["import"]["iteration"] == generation
            assert candidate["island"] == (island or 0)
            if parent:
                original = shinka_copies.get(parent, parent)
                assert candidate["parents"] == [record["id_map"][original]]
        assert record["unresolved_parents"] == []
        assert len(state["packets"]) == 10
        assert sorted(p["import"]["iteration"] for p in state["packets"].values()) == (
            list(range(1, 11))
        )
        sidecar = shim.parse_sidecar((out / "usage-sidecar.jsonl").read_bytes())
        assert record["physical_attempts"] == len(sidecar)
        assert record["unjoined_sidecar_attempts"] == 0
        assert all(p["attempts"] >= 1 for p in state["packets"].values())
        assert state["usage"]
        assert replay(store.events()) == state
        check(state)
    finally:
        store.close()


def test_shinka_applies_claudes_plain_text_answers(task, tmp_path, monkeypatch):
    """Through Shinka's own shell invocation for Claude: --allow none, no schema."""
    # Distinct answers: Shinka may pick the first child as the second parent, and
    # an identical whole file would then be "No changes applied".
    answers = tmp_path / "answers.json"
    answers.write_text(
        json.dumps(
            [
                "```python\n" + variant(task, body) + "\n```\n"
                for body in ("[x*x for x in values]", "[x**2 for x in values]")
            ]
        )
    )
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSES", str(answers))
    monkeypatch.setenv("FAKE_HEADLESS_LOG", str(tmp_path / "headless.log"))
    monkeypatch.setenv(
        "PATH", str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    )
    out = export(
        task,
        tmp_path,
        agent="claude",
        overrides=("budget.proposals=2", "budget.cost_usd=5"),
    )
    # Shinka draws diff/full/cross per generation without a seed; a fenced whole
    # file is the `full` form, so pin it (a diff draw would not apply it).
    config = json.loads((out / "shinka.yaml").read_text())
    config["evo"].update(patch_types=["full"], patch_type_probs=[1.0])
    (out / "shinka.yaml").write_text(json.dumps(config))
    process = subprocess.run(
        ["sh", str(out / "run.sh")], capture_output=True, text=True, timeout=300
    )
    assert process.returncode == 0, process.stdout[-3000:] + process.stderr[-3000:]
    calls = [
        json.loads(line)
        for line in (tmp_path / "headless.log").read_text().splitlines()
    ]
    assert calls and all("--output-schema" not in c["argv"] for c in calls)
    assert all(c["argv"][c["argv"].index("--allow") + 1] == "none" for c in calls)
    store = open_run(out / "run")
    try:
        state = store.read()
        assert {p["outcome"] for p in state["packets"].values()} <= {
            "ranked",
            "duplicate",
            "admitted",
        }
        assert sum(c["origin"] == "packet" for c in state["candidates"].values()) == 2
    finally:
        store.close()
