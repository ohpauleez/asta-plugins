"""Scale and the open record: small events, incremental projections (review P1-P5)."""

import json

from conftest import improved

from universal_evolve import engine
from universal_evolve.projector import sync
from universal_evolve.recovery import open_run


def run_proposals(store, count):
    for index in range(count):
        packet = engine.ask(store)
        engine.tell(
            store,
            packet["id"],
            message=improved(
                store, packet["id"], body=f"[x*x + {index}e-9 for x in values]".encode()
            ),
        )


def latest_rows(path, through):
    """The reader rule: the last row per key whose seq is at most projection_seq."""
    rows = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if row["seq"] <= through:
            rows[row.get("id", row.get("key"))] = row
    return rows


def test_events_do_not_grow_with_the_run(task, tmp_path):
    from conftest import edit_task, start_run

    edit_task(task, lambda c: c["budget"].update(proposals=24))
    store = start_run(task, tmp_path)
    try:
        run_proposals(store, 24)
        sizes = [len(json.dumps(event)) for event in store.events()]
        assert max(sizes) < 16384
        per_proposal = len((store.path / "events.jsonl").read_bytes()) / 24
        assert per_proposal < 20000
        tells = [
            len(json.dumps(e))
            for e in store.events()
            if e["type"] == "submission_received"
        ]
        assert max(tells[-5:]) <= 1.5 * max(tells[:5])
        assert (
            "usage" not in store.read()["run"]
        )  # usage records are their own documents
        assert len(store.read()["usage"]) == 24
    finally:
        store.close()


def test_projections_are_appended_and_readable_at_projection_seq(started):
    for _ in range(3):
        packet = engine.ask(started)
        engine.tell(started, packet["id"], message=improved(started, packet["id"]))
    run = json.loads((started.path / "run.json").read_text())
    seq = run["projection_seq"]
    state = started.read()
    candidates = latest_rows(started.path / "candidates.jsonl", seq)
    assert {
        cid: {k: v for k, v in row.items() if k not in {"schema", "seq"}}
        for cid, row in candidates.items()
    } == {
        cid: {k: v for k, v in c.items() if k != "schema"}
        for cid, c in state["candidates"].items()
    }
    # Appended, not rewritten: some candidates have more than one row.
    rows = (started.path / "candidates.jsonl").read_text().splitlines()
    assert len(rows) > len(state["candidates"])
    events = [
        json.loads(line)
        for line in (started.path / "events.jsonl").read_text().splitlines()
    ]
    assert [e["seq"] for e in events] == list(range(1, seq + 1))
    # A rebuild compacts every file to one row per key.
    sync(started, rebuild=True)
    rows = (started.path / "candidates.jsonl").read_text().splitlines()
    assert len(rows) == len(started.read()["candidates"])


def test_a_partly_written_projection_is_truncated_and_rewritten(started):
    path = started.path / "candidates.jsonl"
    before = path.read_bytes()
    with path.open("ab") as stream:
        stream.write(b'{"partial":')  # a sync that crashed mid-append
    packet = engine.ask(started)
    engine.tell(started, packet["id"], message=improved(started, packet["id"]))
    content = path.read_bytes()
    assert content.startswith(before)
    assert b'{"partial":' not in content
    for line in content.splitlines():
        json.loads(line)


def test_only_the_current_and_previous_best_snapshots_are_kept(started):
    for delta in ("0.5", "0.25", "0.1", "0.0"):  # each one improves the best
        packet = engine.ask(started)
        body = f"[x*x + {delta} for x in values]".encode()
        engine.tell(
            started, packet["id"], message=improved(started, packet["id"], body=body)
        )
    assert started.read()["run"]["best"] == "c-000005"
    assert len(list((started.path / ".best").iterdir())) <= 2
    assert (started.path / "best/best.json").exists()


def test_a_fresh_process_sees_the_same_state(started):
    packet = engine.ask(started)
    engine.tell(started, packet["id"], message=improved(started, packet["id"]))
    other = open_run(started.path)
    try:
        assert other.read() == started.read()
        from universal_evolve.projector import replay

        assert replay(other.events()) == other.read()
    finally:
        other.close()


def test_polling_a_launch_reads_one_claim_row(started, monkeypatch):
    calls = {"read": 0}
    original = started.read

    def counting():
        calls["read"] += 1
        return original()

    from universal_evolve import evaluation

    real_process = evaluation.process

    def watched(*args, **kwargs):
        before = calls["read"]
        result = real_process(*args, **kwargs)
        assert calls["read"] == before  # ticks use claim_row, never a full read
        return result

    monkeypatch.setattr(started, "read", counting)
    monkeypatch.setattr(evaluation, "process", watched)
    packet = engine.ask(started)
    engine.tell(started, packet["id"], message=improved(started, packet["id"]))


def test_transactions_copy_only_what_they_touch(started):
    from universal_evolve.store import COLLECTIONS, maintenance

    for _ in range(2):
        packet = engine.ask(started)
        engine.tell(started, packet["id"], message=improved(started, packet["id"]))
    with started.tx("probe") as state:
        maintenance(state)
        copied = {name: len(state[name].own) for name in COLLECTIONS}
        assert copied == dict.fromkeys(COLLECTIONS, 0)
        state["packets"]["p-000001"]["probe"] = True
        assert len(state["packets"].own) == 1
    assert started.read()["packets"]["p-000001"]["probe"] is True
    assert "probe" not in started.read()["packets"]["p-000002"]
