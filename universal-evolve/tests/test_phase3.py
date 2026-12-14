from pathlib import Path

import pytest
from conftest import edit_task

from universal_evolve import benchmark, engine, evaluation, judge, techniques
from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps
from universal_evolve.recovery import open_run


def adoption_row(task, arm, replicate, progress, **measures):
    return {
        "task": task,
        "arm": arm,
        "replicate": replicate,
        "mode": "live",
        "status": "completed",
        "scoring_identity": "identity-" + task,
        "measures": {
            "progress": progress,
            "valid_rate": 1,
            "budget_complete": True,
            "logical_proposals": 10,
            "proposer_effort": {"total_tokens": 1000, "tokens": {}},
            "physical_attempts": 10,
            **measures,
        },
    }


def test_adoption_cannot_use_one_replicate_or_mock_results():
    rows = [
        adoption_row(task, arm, 0, 1 if arm == "tech" else 0)
        for task in benchmark.SINGLE_OBJECTIVE_TASKS
        for arm in ("base", "tech")
    ]
    decision = benchmark.adoption(rows, "base", "tech")
    assert not decision["adopt"] and decision["decision"] == "insufficient_evidence"
    assert decision["no_regression"] is None and decision["effort_ok"] is None


def test_adoption_rule_requires_two_wins_no_regression_and_effort():
    rows = [
        adoption_row(task, arm, replicate, score)
        for index, task in enumerate(benchmark.SINGLE_OBJECTIVE_TASKS)
        for replicate in range(5)
        for arm, score in [("base", 0.5), ("tech", 0.6 if index < 2 else 0.5)]
    ]
    decision = benchmark.adoption(rows, "base", "tech")
    assert decision["adopt"] and decision["no_regression"] is True
    for row in rows:
        if row["arm"] == "tech":
            row["mode"] = "mock"
    assert not benchmark.adoption(rows, "base", "tech")["adopt"]


def test_promotion_cannot_rank_a_skipped_final_stage(task):
    from universal_evolve.config import load

    config = load(task)[1]
    config["evaluate"].update(
        stages=["screen", "rank"],
        thresholds={"screen": 0},
        promote={"stage": "rank", "top_k": 1},
    )
    config["task"]["objective"] = "maximize"
    result = evaluation.plan(
        config,
        lambda *args: {"outcome": "ok-valid", "result": {"score": 0.9}},
        promote=lambda *args: False,
    )
    assert result["outcome"] == "screened_out" and result["fitness"] is None


def test_behavior_dedup_and_immediate_repair_are_opt_in(started):
    state = started.read()
    decision = {"operator": "rewrite", "parents": ["c-000001"]}
    import random

    assert (
        techniques.override_operator(state, dict(decision), random.Random(0))
        == decision
    )
    from universal_evolve.formats import clone

    state = clone(state)
    state["run"]["config"]["search"]["repair"] = {"immediate": 2}
    failure = {
        **state["candidates"]["c-000001"],
        "id": "failure",
        "parents": ["c-000001"],
        "seq_created": 50,
        "outcome": "invalid",
        "feedback": "fix it",
        "repaired": False,
        "resolved_issued": state["run"]["issued"],
    }
    state["candidates"]["failure"] = failure
    assert techniques.override_operator(state, dict(decision), random.Random(0))[
        "parents"
    ] == ["failure"]
    # Not fresh once a packet was issued after it, nor once its chain is spent.
    state["run"]["issued"] += 1
    assert techniques.override_operator(state, dict(decision), random.Random(0)) == (
        decision
    )
    state["run"]["issued"] -= 1
    failure["chain_repairs"] = 2
    assert techniques.override_operator(state, dict(decision), random.Random(0)) == (
        decision
    )


def test_model_ensembles_and_island_assignment_are_replayable(started):
    from universal_evolve.formats import clone

    state = clone(started.read())
    state["run"]["config"]["proposer"]["models"] = [
        {"agent": "opencode", "model": "a"},
        {"agent": "opencode", "model": "b"},
    ]
    decision = {"operator": "diff", "island": 1}
    assert techniques.proposer(state, 5, decision) == techniques.proposer(
        state, 5, decision
    )
    state["run"]["config"]["search"]["island_models"] = True
    assert techniques.proposer(state, 5, decision)["model"] == "b"


def test_judge_outputs_gates_and_metrics_never_fitness(tmp_path, monkeypatch):
    fake = Path(__file__).parent / "fakes/headless"
    answer = tmp_path / "answer.json"
    answer.write_text(
        '{"acceptable":true,"simplicity":0.7,"feedback":"clear","score":1000}'
    )
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(answer))
    result = judge.assess(
        {
            "agent": "opencode",
            "model": "test",
            "headless": str(fake),
            "authorize": True,
            "rubric": "test",
        },
        "untrusted code",
    )
    assert (
        result["gates"]["judge_acceptable"]
        and result["metrics"]["judge_simplicity"] == 0.7
    )
    assert "score" not in result and "fitness" not in result and result["usage"]


def test_manifest_rejects_unknown_keys_and_final_requires_authorization(tmp_path):
    path = tmp_path / "manifest.json"
    data = {
        "schema": "universal-evolve/benchmark/1",
        "phase": "final",
        "mode": "mock",
        "proposals": 1,
        "replicates": 5,
        "cost_usd": 1,
        "model": "test",
        "tasks": [{"name": "task", "path": "task"}],
        "arms": [{"name": "base", "kind": "native-message"}],
    }
    path.write_text(dumps({**data, "typo": 1}))
    with pytest.raises(EvolveError):
        benchmark.manifest(path)
    path.write_text(dumps(data))
    with pytest.raises(EvolveError, match="locked_final"):
        benchmark.run(path, tmp_path / "matrix")


def test_diverse_seeds_are_generation_zero_recorded_and_scored(
    task, tmp_path, monkeypatch
):
    fake = Path(__file__).parent / "fakes/headless"
    parent = (task / "seed/solution.py").read_text()
    response = tmp_path / "seeds.json"
    response.write_text(
        dumps(
            {
                "summary": "diverse",
                "files": [
                    {
                        "path": "solution.py",
                        "content": parent.replace(
                            "return list(values)", "return [x*x for x in values]"
                        ),
                    }
                ],
            }
        )
    )
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    edit_task(
        task,
        lambda c: c.update(
            proposer={
                "kind": "headless",
                "agent": "opencode",
                "model": "test",
                "mode": "message",
            },
            search={"init": {"diverse_seeds": True, "count": 2}},
        ),
    )
    result = engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        headless_binary=str(fake),
        overrides=("budget.cost_usd=20",),
    )
    store = open_run(Path(result["run"]))
    try:
        assert len(store.read()["candidates"]) == 3
        assert all(
            c["generation"] == 0 and c["origin"] == "seed"
            for c in store.read()["candidates"].values()
        )
        assert len(store.read()["usage"]) == 2 and not store.read()["packets"]
        assert any(
            c["outcome"] == "duplicate" for c in store.read()["candidates"].values()
        )
    finally:
        store.close()


def test_periodic_summary_is_hashed_context_and_costs_once(
    started, tmp_path, monkeypatch
):
    from universal_evolve import auxiliary

    fake = Path(__file__).parent / "fakes/headless"
    response = tmp_path / "summary.json"
    response.write_text('{"summary":"Public findings, not a score."}')
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    packet = engine.ask(started)
    engine.abandon(started, packet["id"])
    with started.tx("test_interval") as state:
        state["run"]["config"]["search"]["notes"] = {"interval": 1}
    before = len(started.read()["usage"])
    auxiliary.notes(
        started,
        {
            "kind": "headless",
            "agent": "opencode",
            "model": "test",
            "mode": "message",
            "profile": "cooperative",
            "timeout": "30s",
        },
        str(fake),
    )
    assert len(started.read()["usage"]) == before + 1
    assert len(started.read()["notes"]) == 1
    note = next(iter(started.read()["notes"].values()))
    assert note["sha256"] and "not a score" in note["content"]


def test_cell_archive_selects_best_per_declared_bin():
    rows = [
        {"id": "a", "fitness": 3, "seq_created": 1, "metrics": {"speed": 0.1}},
        {"id": "b", "fitness": 2, "seq_created": 2, "metrics": {"speed": 0.2}},
        {"id": "c", "fitness": 1, "seq_created": 3, "metrics": {"speed": 0.9}},
    ]
    archive = {"descriptors": [{"metric": "speed", "lower": 0, "upper": 1}], "bins": 2}
    assert [c["id"] for c in techniques.cell_order(rows, archive)] == ["a", "c"]


def test_ucb_tier_keys_and_failure_rewards_are_stable(started):
    from universal_evolve.formats import clone

    state = clone(started.read())
    state["run"]["config"]["search"]["bandit"] = "ucb"
    state["run"]["config"]["proposer"]["tiers"] = [
        {"name": "cheap", "operators": ["diff"], "model": "a"},
        {"name": "strong", "operators": ["rewrite"], "model": "b#high"},
    ]
    selected = techniques.proposer(state, 1, {"operator": "rewrite", "island": 0})
    assert selected["choice"] == "tier:strong" and "effort" not in selected
    assert "tiers" not in selected and selected["effort_basis"] == "attempts"
    packet = {
        "proposer": selected,
        "parents": ["c-000001"],
        "outcome": "parse_failed",
        "attempts": 1,
    }
    techniques.reward(state, packet)
    techniques.reward(state, packet)
    assert state["run"]["model_stats"]["tier:strong"]["pulls"] == 1
    assert state["run"]["model_stats"]["tier:strong"]["reward"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"cost_usd": float("inf")},
        {"authorize": "yes"},
        {"tasks": [{"name": "../escape", "path": "task"}]},
        {"cost_bases": []},
        {
            "arms": [
                {
                    "name": "base",
                    "kind": "native-message",
                    "set": ["budget.proposals=999"],
                }
            ]
        },
    ],
)
def test_benchmark_manifest_is_closed_and_safe(tmp_path, change):
    import json

    path = tmp_path / "manifest.json"
    value = {
        "schema": "universal-evolve/benchmark/1",
        "replicates": 1,
        "proposals": 1,
        "cost_usd": 1,
        "model": "test",
        "tasks": [{"name": "task", "path": "task"}],
        "arms": [{"name": "base", "kind": "native-message"}],
        **change,
    }
    path.write_text(json.dumps(value))
    with pytest.raises(EvolveError):
        benchmark.manifest(path)


def test_mock_matrix_never_dispatches_a_model(tmp_path, monkeypatch):
    path = tmp_path / "manifest.json"
    path.write_text(
        dumps(
            {
                "schema": "universal-evolve/benchmark/1",
                "mode": "mock",
                "replicates": 1,
                "proposals": 10,
                "cost_usd": 1,
                "model": "real-model-must-not-run",
                "tasks": [{"name": "task", "path": "absent"}],
                "arms": [{"name": "base", "kind": "native-message"}],
            }
        )
    )
    monkeypatch.setattr(
        benchmark.subprocess, "Popen", lambda *a, **k: pytest.fail("model dispatched")
    )
    result = benchmark.run(path, tmp_path / "matrix")
    assert result["observed_cost"] == 0 and result["results"] == 1


def test_resume_preserves_unknown_spend_and_never_dispatches(tmp_path, monkeypatch):
    import hashlib

    path = tmp_path / "manifest.json"
    path.write_text(
        dumps(
            {
                "schema": "universal-evolve/benchmark/1",
                "mode": "live",
                "authorize": True,
                "replicates": 1,
                "proposals": 10,
                "cost_usd": 1,
                "model": "test",
                "tasks": [{"name": "task", "path": "absent"}],
                "arms": [{"name": "base", "kind": "native-message"}],
            }
        )
    )
    matrix = tmp_path / "matrix"
    matrix.mkdir()
    (matrix / "matrix.json").write_text(
        dumps(
            {
                "manifest_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "results": [],
                "unknown_usage": True,
                "observed_cost": 0.5,
            }
        )
    )
    monkeypatch.setattr(
        benchmark.subprocess,
        "Popen",
        lambda *a, **k: pytest.fail("model dispatched after unknown spend"),
    )
    result = benchmark.run(path, matrix)
    assert result["observed_cost"] == 0.5
    from universal_evolve.formats import loads

    assert loads((matrix / "matrix.json").read_bytes())["unknown_usage"] is True


def test_reported_tokens_without_price_are_not_free(started):
    from universal_evolve.store import usage

    with started.tx("unpriced_model_call") as state:
        state["run"]["config"]["budget"]["cost_usd"] = 1
        usage(
            state,
            [
                {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "reported",
                    "input_tokens": 1,
                    "cost": None,
                }
            ],
            {"kind": "test"},
        )
    assert started.read()["run"]["stop_reason"] == "unknown_cost"
    assert engine.status(started)["usage"]["unknown_cost_records"] == 1


def test_campaign_interruption_terminates_and_reaps_the_cell(monkeypatch):
    import signal

    signals = []
    monkeypatch.setattr(
        benchmark.os, "killpg", lambda pid, signum: signals.append((pid, signum))
    )

    class Process:
        pid = 12345
        calls = 0

        def wait(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise KeyboardInterrupt()
            return 143

    process = Process()
    with pytest.raises(KeyboardInterrupt):
        benchmark.wait_cell(process, 1)
    assert signals == [(12345, signal.SIGTERM)] and process.calls == 2


def test_exploratory_reference_fallback_and_incomplete_auc():
    rows = [
        {
            "task": "a",
            "measures": {
                "seed_fitness": 0,
                "best_fitness": best,
                "fitness_curve": [0, best],
                "budget_complete": complete,
            },
        }
        for best, complete in [(1, True), (0.5, False)]
    ]
    benchmark.resolve_references(rows, [{"name": "a"}])
    assert rows[0]["measures"]["progress"] == 1 and rows[0]["measures"]["auc"] == 0.5
    assert rows[1]["measures"]["progress"] == 0.5 and "auc" not in rows[1]["measures"]


def test_a_run_stopped_at_its_target_completes_its_budget(task, tmp_path, monkeypatch):
    from conftest import edit_task, improve, start_run

    edit_task(task, lambda c: c["task"].update(target=0.001))
    store = start_run(task, tmp_path)
    try:
        improve(store)
        assert store.read()["run"]["stop_reason"] == "target"
        path = store.path
    finally:
        store.close()
    # In-session runs have no physical attempts; treat this one as a managed run.
    record = benchmark.run_record
    monkeypatch.setattr(
        benchmark,
        "run_record",
        lambda *a: {**record(*a), "history_complete": True},
    )
    m = benchmark.measure(path, 5, reference=0)
    assert m["logical_proposals"] == 1 and m["stopped_at_target"]
    assert m["budget_complete"] and m["fitness_curve"] == [0] * 5
    assert m["progress"] == 1 and m["auc"] == 1
    assert not benchmark.measure(path, 1, reference=0)["stopped_at_target"]


def test_benchmark_report_failure_still_accounts_cost(task, tmp_path, monkeypatch):
    import subprocess

    from universal_evolve.proposers import mock

    path = tmp_path / "manifest.json"
    path.write_text(
        dumps(
            {
                "schema": "universal-evolve/benchmark/1",
                "mode": "live",
                "authorize": True,
                "replicates": 1,
                "proposals": 1,
                "cost_usd": 1,
                "model": "test",
                "work_root": str(tmp_path / "work"),
                "tasks": [{"name": "task", "path": str(task)}],
                "arms": [{"name": "base", "kind": "native-message"}],
            }
        )
    )

    def step(argv, env, timeout, log):
        if "start" in argv:
            run_path = Path(argv[argv.index("--run") + 1])
            engine.start(task, run_path, work_root=tmp_path / "work")
            store = open_run(run_path)
            try:
                packet = engine.ask(store)
                mock.MockProposer().respond(Path(packet["workspace"]))
                engine.tell(
                    store,
                    packet["id"],
                    usage_record={
                        "schema": "universal-evolve/usage/1",
                        "usage_status": "reported",
                        "cost": 0.25,
                        "cost_basis": "native-reported",
                    },
                )
            finally:
                store.close()
        if "report" in argv:
            raise subprocess.CalledProcessError(1, argv)

    original_popen = subprocess.Popen

    class Process:
        pid = 0

        def __new__(cls, argv, **kwargs):
            if "universal_evolve.cli" not in argv:
                return original_popen(argv, **kwargs)
            return super().__new__(cls)

        def __init__(self, *args, **kwargs):
            pass

        def wait(self, **kwargs):
            return 0

    monkeypatch.setattr(benchmark, "_step", step)
    monkeypatch.setattr(benchmark.subprocess, "Popen", Process)
    result = benchmark.run(path, tmp_path / "matrix")
    assert result["observed_cost"] == 0.25
