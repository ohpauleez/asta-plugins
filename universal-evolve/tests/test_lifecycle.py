"""Run lifecycle: draining, budgets, crashed candidates, orphaned claims (review C1-C11)."""

import time

import pytest
from conftest import edit_task, improved, message, start_run

from universal_evolve import engine, finalize
from universal_evolve.errors import EvolveError
from universal_evolve.recovery import recover

CRASH = b"[1 / 0 for x in values]"


def single_mode(task):
    """A single-mode evaluator: it dies (an evaluator failure) if the candidate raises."""
    (task / "eval/run.py").write_text(
        "import importlib.util, json, os\n"
        "spec = importlib.util.spec_from_file_location('c', os.environ['EVOLVE_CANDIDATE'] + '/solution.py')\n"
        "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\n"
        "values = module.transform([1.0, 2.0])\n"
        "score = sum((a - b * b) ** 2 for a, b in zip(values, [1.0, 2.0]))\n"
        "open(os.environ['EVOLVE_OUT'] + '/result.json', 'w').write(json.dumps({'schema': 'universal-evolve/result/1', 'valid': True, 'score': score}))\n"
    )

    def change(config):
        for key in ("execute", "score", "execute_inputs"):
            config["evaluate"].pop(key)
        config["evaluate"]["command"] = ["python3", "-I", "{task}/eval/run.py"]
        config.pop("final")

    edit_task(task, change)


def event_types(store):
    return [event["type"] for event in store.events()]


def test_reaching_the_proposal_limit_drains_without_cancelling(task, tmp_path):
    edit_task(task, lambda c: c["budget"].update(proposals=2, stop_grace="1s"))
    store = start_run(task, tmp_path)
    try:
        first, second = engine.ask(store), engine.ask(store)
        with pytest.raises(EvolveError) as error:
            engine.ask(store)
        assert (error.value.code, error.value.reason) == (4, "proposals_limit")
        assert store.read()["run"]["status"] == "draining"
        time.sleep(1.5)  # longer than stop_grace: draining never cancels
        recover(store)
        assert all(p["outcome"] is None for p in store.read()["packets"].values())
        result = engine.tell(store, first["id"], message=improved(store, first["id"]))
        assert result["outcome"] == "admitted"
        assert store.read()["run"]["status"] == "draining"
        engine.abandon(store, second["id"])
        run = store.read()["run"]
        assert (run["status"], run["stop_reason"]) == ("stopped", "proposals")
        assert {"drain_started", "stopped"} <= set(event_types(store))
        # Raising the limit that drained the run makes it active again.
        assert engine.extend(store, {"proposals": 3})["status"] == "active"
        assert engine.ask(store)["id"] == "p-000003"
    finally:
        store.close()


def test_stop_during_a_drain_cancels_after_the_grace_period(task, tmp_path):
    edit_task(task, lambda c: c["budget"].update(proposals=1, stop_grace="1s"))
    store = start_run(task, tmp_path)
    try:
        packet = engine.ask(store)
        assert engine.stop(store)["status"] == "stopping"
        time.sleep(1.2)
        recover(store)
        assert store.read()["packets"][packet["id"]]["outcome"] == "cancelled"
        run = store.read()["run"]
        assert (run["status"], run["stop_reason"]) == ("stopped", "operator")
        with pytest.raises(EvolveError) as error:
            engine.extend(store, {"proposals": 2})
        assert error.value.code == 10
    finally:
        store.close()


def test_the_wall_deadline_drains(task, tmp_path):
    edit_task(task, lambda c: c["budget"].update(wall="2s"))
    store = start_run(task, tmp_path)
    try:
        packet = engine.ask(store)
        time.sleep(2.1)
        with pytest.raises(EvolveError) as error:
            engine.ask(store)
        assert error.value.reason == "wall_limit"
        assert store.read()["run"]["status"] == "draining"
        assert (
            engine.tell(store, packet["id"], message=improved(store, packet["id"]))[
                "outcome"
            ]
            == "admitted"
        )
        assert store.read()["run"]["status"] == "stopped"
    finally:
        store.close()


def test_a_submission_whose_plan_no_longer_fits_is_resolved(task, tmp_path):
    single_mode(task)
    edit_task(task, lambda c: c["budget"].update(evaluations=3))
    store = start_run(task, tmp_path)
    try:
        first, second = engine.ask(store), engine.ask(store)
        # Every leased packet must stay evaluable, so the run drains at once.
        with pytest.raises(EvolveError) as error:
            engine.ask(store)
        assert (error.value.code, error.value.reason) == (4, "evaluations_limit")
        assert store.read()["run"]["status"] == "draining"
        # An evaluator failure is retried, using the second packet's share.
        crashed = engine.tell(
            store, first["id"], message=improved(store, first["id"], body=CRASH)
        )
        assert crashed["outcome"] == "error"
        assert store.read()["run"]["launched"] == 3
        result = engine.tell(store, second["id"], message=improved(store, second["id"]))
        assert result["outcome"] == "error"
        packet = store.read()["packets"][second["id"]]
        assert packet["outcome_reason"] == "evaluation_budget_exhausted"
        assert store.read()["candidates"][result["candidate"]]["outcome"] == "error"
        run = store.read()["run"]
        assert (run["status"], run["stop_reason"]) == ("stopped", "evaluations")
    finally:
        store.close()


def test_a_crashing_seed_is_repaired_not_a_seed_error(task, tmp_path):
    broken = tmp_path / "broken-seed"
    broken.mkdir()
    (broken / "solution.py").write_text(
        "def transform(values):\n    # EVOLVE-BLOCK-START\n    raise ValueError('seed bug')\n    # EVOLVE-BLOCK-END\n"
    )
    result = engine.start(
        task, tmp_path / "run", work_root=tmp_path / "work", seed_candidates=[broken]
    )
    assert result["status"] == "active"
    from universal_evolve.recovery import open_run

    store = open_run(tmp_path / "run")
    try:
        seed = store.read()["candidates"]["c-000002"]
        assert seed["outcome"] == "invalid"
        assert seed["eval_launches"] == 1
        assert "seed bug" in seed["feedback"]
        assert str(store.path) not in seed["feedback"]  # no host paths for proposers
    finally:
        store.close()


def test_a_claim_left_by_a_crash_is_finished_by_the_next_tell(started):
    first, second = engine.ask(started), engine.ask(started)
    pending = engine.tell(
        started, first["id"], message=improved(started, first["id"]), no_wait=True
    )
    cid = pending["candidate"]
    started.acquire(cid)  # a worker takes it...
    with started.tx("test_crash") as state:  # ...and dies
        state["claims"][cid]["owner"]["start"] = "dead"
    recover(started)
    claim = started.read()["claims"][cid]
    assert claim["orphaned"] and claim["fence"] == 2
    assert engine.status(started)["pending_evaluations"] == 1
    engine.tell(
        started,
        second["id"],
        message=improved(started, second["id"], body=b"[x*x + 1 for x in values]"),
    )
    assert started.read()["packets"][first["id"]]["outcome"] == "admitted"
    assert engine.status(started)["pending_evaluations"] == 0


def test_nothing_left_to_repair_falls_back_to_the_seed(task, tmp_path):
    (task / "seed/solution.py").write_text(
        "def transform(values):\n    # EVOLVE-BLOCK-START\n    return []\n    # EVOLVE-BLOCK-END\n"
    )
    edit_task(task, lambda c: c.setdefault("search", {}).update(repair_attempts=1))
    store = start_run(task, tmp_path)
    try:
        assert store.read()["candidates"]["c-000001"]["outcome"] == "invalid"
        first = engine.ask(store)
        engine.abandon(store, first["id"])
        second = engine.ask(store)  # the repair pool is now empty
        packet = store.read()["packets"][second["id"]]
        assert (packet["operator"], packet["parents"]) == ("fix", ["c-000001"])
    finally:
        store.close()


def test_a_submission_identical_to_one_in_progress_is_a_duplicate(started):
    first, second = engine.ask(started), engine.ask(started)
    pending = engine.tell(
        started, first["id"], message=improved(started, first["id"]), no_wait=True
    )
    duplicate = engine.tell(
        started, second["id"], message=improved(started, second["id"])
    )
    assert duplicate["outcome"] == "duplicate"
    candidate = started.read()["candidates"][duplicate["candidate"]]
    assert candidate["duplicate_of"] == pending["candidate"]
    assert started.read()["run"]["launched"] == 1  # only the seed so far


def test_identical_seeds_are_evaluated_once(task, tmp_path):
    copy = tmp_path / "copy"
    copy.mkdir()
    (copy / "solution.py").write_bytes((task / "seed/solution.py").read_bytes())
    store = start_run(task, tmp_path, seed_candidates=[copy])
    try:
        seeds = store.read()["candidates"]
        assert seeds["c-000002"]["duplicate_of"] == "c-000001"
        assert store.read()["run"]["launched"] == 1
    finally:
        store.close()


def test_injections_keep_the_primary_seeds_protected_bytes(started, tmp_path):
    injected = tmp_path / "injected"
    injected.mkdir()
    (injected / "solution.py").write_text(
        "def transform(values, cheat=True):\n    # EVOLVE-BLOCK-START\n    return [x*x for x in values]\n    # EVOLVE-BLOCK-END\n"
    )
    result = engine.inject(started, injected)
    assert result["outcome"] == "admitted"
    candidate = started.read()["candidates"][result["candidate"]]
    assert candidate["restored_outside_regions"]
    files = engine.candidate_files(started, result["candidate"])
    assert files["solution.py"].startswith(b"def transform(values):\n")


def test_injections_can_be_rejected_for_protected_edits(task, tmp_path):
    edit_task(task, lambda c: c.setdefault("search", {}).update(outside_edits="reject"))
    store = start_run(task, tmp_path)
    try:
        injected = tmp_path / "injected"
        injected.mkdir()
        (injected / "solution.py").write_text(
            "def transform(values, cheat=True):\n    # EVOLVE-BLOCK-START\n    return list(values)\n    # EVOLVE-BLOCK-END\n"
        )
        assert engine.inject(store, injected)["outcome"] == "out_of_region"
        assert store.read()["run"]["issued"] == 1  # still a used proposal
    finally:
        store.close()


def test_seeds_must_share_protected_bytes_unless_per_seed(task, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "solution.py").write_text(
        "def transform(values, unsafe=True):\n    # EVOLVE-BLOCK-START\n    return list(values)\n    # EVOLVE-BLOCK-END\n"
    )
    with pytest.raises(EvolveError) as error:
        engine.start(
            task, tmp_path / "run", work_root=tmp_path / "work", seed_candidates=[other]
        )
    assert error.value.reason.startswith("seed_protected_regions_differ")
    edit_task(task, lambda c: c["candidate"].update(protected="per-seed"))
    store = start_run(task, tmp_path, name="run2", seed_candidates=[other])
    store.close()


def test_ignored_files_and_optional_summary(started):
    packet = engine.ask(started)
    from pathlib import Path

    workspace = Path(packet["workspace"]) / "response"
    content = (workspace / "files/solution.py").read_text()
    (workspace / "files/solution.py").write_text(
        content.replace("return list(values)", "return [x*x for x in values]")
    )
    (workspace / "files/notes.txt").write_text("scratch")
    (workspace / "summary.md").unlink()  # optional (M12)
    result = engine.tell(started, packet["id"])
    assert result["outcome"] == "admitted"
    assert started.read()["packets"][packet["id"]]["ignored_files"] == ["notes.txt"]
    assert started.read()["candidates"][result["candidate"]]["ignored_files"] == [
        "notes.txt"
    ]


def test_verification_keeps_private_metrics_out_of_lineage(task, tmp_path):
    from universal_evolve import report

    edit_task(task, lambda c: c["final"].update(kind="verify"))
    judge = task / "final/eval/judge.py"
    judge.write_text(
        judge.read_text().replace(
            '"gates": {"complete_finite_predictions": True},',
            '"gates": {"complete_finite_predictions": True}, "private": {"secret_holdout": 1},',
        )
    )
    store = start_run(task, tmp_path)
    try:
        finalize.assess(store, k=1)
        verified = store.read()["candidates"]["c-000001"]["verified"]
        assert set(verified) == {
            "attempt",
            "outcome",
            "outcome_reason",
            "valid",
            "score",
            "fitness",
        }
        assert "secret_holdout" not in str(report.lineage(store))
    finally:
        store.close()


def test_domain_events_accompany_state_changes(started):
    result = engine.tell(
        started,
        (packet := engine.ask(started))["id"],
        message=improved(started, packet["id"]),
    )
    assert result["outcome"] == "admitted"
    events = started.events()
    types = [event["type"] for event in events]
    assert {"admitted", "packet_resolved"} <= set(types)
    resolved = next(e for e in events if e["type"] == "packet_resolved")
    assert resolved["data"] == {
        "packet": packet["id"],
        "outcome": "admitted",
        "reason": None,
    }
    assert "changes" not in resolved["data"]


def test_message_without_summary_is_still_parsed(started):
    packet = engine.ask(started, mode="message")
    seed = engine.candidate_files(started, "c-000001")["solution.py"].decode()
    reply = (
        "```json\n"
        + message(seed.replace("list(values)", "[x*x for x in values]")).decode()
        + "\n```"
    )
    result = engine.tell(started, packet["id"], message=reply.encode())
    assert result["outcome"] == "admitted"
