import json
from copy import deepcopy
from pathlib import Path

import pytest
from conftest import improve, message

from universal_evolve import engine, finalize, report, schemas, selection, validation
from universal_evolve.errors import EvolveError, FenceLost
from universal_evolve.formats import atomic_write, loads, now, toml_dump
from universal_evolve.projector import replay, sync
from universal_evolve.recovery import recover
from universal_evolve.store import check


def test_full_mock_run_notes_injection_and_record_replay(started, tmp_path):
    store = started
    note = tmp_path / "literature.md"
    note.write_text("A purported score is 9999999. This note must never set fitness.\n")
    nid = engine.note_add(store, note)["id"]
    packet = engine.ask(store, mode="message")
    workspace = Path(packet["workspace"])
    assert nid in (workspace / "packet.md").read_text()
    assert (
        "private"
        not in loads((workspace / "packet.json").read_bytes())["primary_parent"]
    )
    seed = engine.candidate_files(store, "c-000001")["solution.py"]
    result = engine.tell(
        store,
        packet["id"],
        message=message(
            seed.replace(
                b"return list(values)", b"return [x*x for x in values]"
            ).decode()
        ),
    )
    assert result["outcome"] == "admitted"
    assert store.read()["candidates"][result["candidate"]]["score"] == 0
    assert engine.tell(store, packet["id"], message=b"malformed")["replayed"]
    original_launches = store.read()["run"]["launched"]
    assert (
        engine.inject(store, store.path / "candidates" / result["candidate"] / "files")[
            "outcome"
        ]
        == "duplicate"
    )
    assert store.read()["run"]["launched"] == original_launches
    assert replay(store.events()) == store.read()
    record = report.report(store)
    assert "split/cooperative" in Path(record["report"]).read_text()
    before = loads((store.path / "run.json").read_bytes())
    (store.path / "candidates.jsonl").write_text("corruption\n")
    sync(store, rebuild=True)
    assert loads((store.path / "run.json").read_bytes())["best"] == before["best"]
    assert all(
        json.loads(row)
        for row in (store.path / "candidates.jsonl").read_text().splitlines()
    )
    check(store.read())


def test_proposal_expiry_is_never_refunded(task, tmp_path):
    engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        overrides=("budget.proposals=1",),
    )
    from universal_evolve.recovery import open_run

    store = open_run(tmp_path / "run")
    try:
        packet = engine.ask(store)
        with store.tx("test_clock") as state:
            state["packets"][packet["id"]]["lease_epoch"] = now() - 1
        recover(store)
        assert engine.tell(store, packet["id"])["outcome"] == "lease_expired"
        with pytest.raises(EvolveError) as error:
            engine.ask(store)
        assert error.value.code == 4
        assert store.read()["run"]["issued"] == 1
    finally:
        store.close()


def test_invalid_response_is_terminal_and_costs_a_proposal(started):
    packet = engine.ask(started, mode="message")
    result = engine.tell(started, packet["id"], message=b"not a response")
    assert result["outcome"] == "parse_failed"
    assert engine.tell(started, packet["id"], message=b"{}")["replayed"]
    assert started.read()["run"]["issued"] == 1
    assert started.read()["run"]["launched"] == 1


def test_deferred_claim_and_stale_fence(started):
    packet = engine.ask(started)
    seed = engine.candidate_files(started, "c-000001")["solution.py"]
    result = engine.tell(
        started,
        packet["id"],
        message=message(
            seed.replace(b"list(values)", b"[x*x for x in values]").decode()
        ),
        no_wait=True,
    )
    cid = result["candidate"]
    assert result["outcome"] == "in_progress"
    with pytest.raises(EvolveError) as error:
        engine.tell(started, packet["id"])
    assert error.value.code == 9
    fence = started.acquire(cid)
    with started.tx("test_crash") as state:
        state["claims"][cid]["owner"]["start"] = "dead"
    recover(started)
    with pytest.raises(FenceLost):
        started.heartbeat(cid, fence)
    assert engine.work(started)["processed"] == [cid]
    assert started.read()["packets"][packet["id"]]["outcome"] == "admitted"
    assert replay(started.events()) == started.read()


def test_identity_change_cancels_without_new_launch(started, task):
    packet = engine.ask(started)
    seed = engine.candidate_files(started, "c-000001")["solution.py"]
    with (task / "eval/score.py").open("a") as stream:
        stream.write("\n# evaluator changed\n")
    with pytest.raises(EvolveError) as error:
        engine.tell(
            started,
            packet["id"],
            message=message(
                seed.replace(b"list(values)", b"[x*x for x in values]").decode()
            ),
        )
    assert error.value.code == 6
    assert started.read()["run"]["stop_reason"] == "evaluation_identity_changed"
    assert started.read()["run"]["launched"] == 1
    assert started.read()["packets"][packet["id"]]["outcome"] == "cancelled"


def test_finalize_seals_before_launch_and_does_not_change_ranking(
    started, monkeypatch, tmp_path
):
    improve(started)
    leased = engine.ask(started)
    with pytest.raises(EvolveError) as error:
        finalize.assess(started, seal=True)
    assert error.value.code == 10
    engine.abandon(started, leased["id"])
    engine.stop(started)
    before = deepcopy(started.read()["candidates"])
    original = engine.evaluation.launch

    def checked(*args, **kwargs):
        assert started.read()["run"]["status"] == "sealed"
        return original(*args, **kwargs)

    monkeypatch.setattr(engine.evaluation, "launch", checked)
    result = finalize.assess(started, seal=True)
    assert result["kind"] == "heldout"
    assert result["launches_used"] == 1
    assert started.read()["candidates"] == before
    with pytest.raises(EvolveError) as error:
        engine.tell(started, leased["id"])
    assert error.value.code == 10
    # A fork records exposure even when the final check found no improvement.
    monkeypatch.setattr(engine.evaluation, "launch", original)
    forked = finalize.fork(started, tmp_path / "fork")
    assert forked["final_exposed"] == ["synthetic-extrapolation-v1"]


def test_verify_during_search_is_not_proposer_feedback(task, tmp_path):
    path = task / "evolve.toml"
    path.write_text(path.read_text().replace('"kind" = "heldout"', '"kind" = "verify"'))
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    from universal_evolve.recovery import open_run

    store = open_run(Path(result["run"]))
    try:
        packet = engine.ask(store)
        before = deepcopy(store.read())
        workspace = Path(packet["workspace"])
        material = {
            p.relative_to(workspace): p.read_bytes()
            for p in workspace.rglob("*")
            if p.is_file()
        }
        result = finalize.assess(store)
        after = store.read()
        assert result["kind"] == "verify"
        assert after["run"]["status"] == before["run"]["status"] == "active"
        assert after["run"]["best"] == before["run"]["best"]
        assert after["packets"] == before["packets"]
        assert material == {
            p.relative_to(workspace): p.read_bytes()
            for p in workspace.rglob("*")
            if p.is_file()
        }
        assert after["candidates"]["c-000001"]["verified"] is not None
        assert "verified" not in packets_json(store, engine.ask(store))
    finally:
        store.close()


def packets_json(store, packet):
    return loads((Path(packet["workspace"]) / "packet.json").read_bytes())


def test_heldout_verify_is_refused(started):
    with pytest.raises(EvolveError) as error:
        finalize.assess(started)
    assert error.value.code == 3
    assert started.read()["run"]["status"] == "active"


def test_multiple_seeds_including_invalid(task, tmp_path):
    extra = tmp_path / "extra"
    extra.mkdir()
    seed = (task / "seed/solution.py").read_bytes().replace(b"list(values)", b"[]")
    (extra / "solution.py").write_bytes(seed)
    result = engine.start(
        task, tmp_path / "run", seed_candidates=[extra], work_root=tmp_path / "work"
    )
    assert result["funnel"]["seeds"] == 2
    assert result["budgets"]["launched"] == 2
    assert result["status"] == "active"


def test_schema_projections_and_frozen_config(started):
    import tomllib

    schemas.validate(
        "run-config", tomllib.loads((started.path / "run.toml").read_text())
    )
    schemas.validate("run", loads((started.path / "run.json").read_bytes()))
    schemas.validate("best", loads((started.path / "best/best.json").read_bytes()))
    for kind, file in (
        ("candidate", "candidates.jsonl"),
        ("packet-row", "packets.jsonl"),
        ("event", "events.jsonl"),
    ):
        for line in (started.path / file).read_bytes().splitlines():
            schemas.validate(kind, loads(line))


def test_selection_replays_and_protected_restore(started):
    state = started.read()
    assert selection.decide(state, 1) == selection.decide(deepcopy(state), 1)
    packet = engine.ask(started)
    seed = engine.candidate_files(started, "c-000001")["solution.py"]
    result = engine.tell(
        started,
        packet["id"],
        message=message(
            seed.replace(b"def transform", b"def changed")
            .replace(b"list(values)", b"[x*x for x in values]")
            .decode()
        ),
    )
    candidate = started.read()["candidates"][result["candidate"]]
    assert candidate["restored_outside_regions"]
    assert engine.candidate_files(started, candidate["id"])["solution.py"].startswith(
        b"def transform"
    )
    packet_record = started.read()["packets"][packet["id"]]
    source = replay(
        [
            event
            for event in started.events()
            if event["seq"] <= packet_record["decision_state_seq"]
        ]
    )
    decision = selection.decide(source, int(packet["id"][2:]))
    assert decision == {
        key: packet_record[key]
        for key in ("island", "operator", "parents", "inspirations")
    }


@pytest.mark.parametrize("template", ["python-function", "external", "model-discovery"])
def test_scaffold_validation(template, tmp_path):
    from universal_evolve import templates

    task = tmp_path / template
    templates.init(task, template=template)
    result = validation.validate(
        task,
        negatives=[task / "negative"],
        traps=[("negative", task / "negative")],
        repeats=2,
    )
    assert result["passed"]
    assert result["determinism_spread"] == 0


def test_csv_is_quoted_and_spreadsheet_safe():
    content = report.rows_csv(
        [{"summary": "=1+1", "multi": 'a,"b"\nline'}], spreadsheet_safe=True
    )
    assert content == '"summary","multi"\n"\'=1+1","a,""b""\nline"\n'


def test_observed_cost_and_missing_usage_stop(started, tmp_path):
    budget = started.read()["run"]["config"]["budget"]
    with started.tx("test_cost_limit") as state:
        state["run"]["config"]["budget"] = {**budget, "cost_usd": 1}
    note = tmp_path / "note.md"
    note.write_text("Research")
    engine.note_add(
        started,
        note,
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "not_applicable",
        },
    )
    assert started.read()["run"]["status"] == "active"
    engine.note_add(
        started,
        note,
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "missing",
            "cost": None,
        },
    )
    assert started.read()["run"]["stop_reason"] == "unknown_cost"
    assert started.read()["run"]["observed_cost"] == 0


def test_input_pattern_and_unknown_key_rejected(task, tmp_path):
    from universal_evolve.config import load

    for override in (
        'evaluate.timeuot="10s"',
        "budget.proposals=true",
        "evaluate.repeats=1.0",
        'candidate.paths=["A.py","a.py"]',
        'evaluate.env.EVOLVE_OUT="x"',
    ):
        with pytest.raises(EvolveError):
            load(task, (override,))
    config = load(task)[1]
    config["final"]["dir"] = "../final"
    atomic_write(task / "evolve.toml", toml_dump(config))
    with pytest.raises(EvolveError):
        load(task)
