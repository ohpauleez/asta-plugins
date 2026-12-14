"""Packet contents and work sharing (plan §4.4, §8.2, §11): the rev-4 spec gaps."""

import copy
import json
from pathlib import Path

from click.testing import CliRunner
from conftest import edit_task, improved, message, start_run

from universal_evolve import engine, packets
from universal_evolve.cli import cli
from universal_evolve.recovery import open_run


def variant(seed: bytes, k: int) -> str:
    return seed.replace(
        b"list(values)", f"[x*x + {k} * 0.01 for x in values]".encode()
    ).decode()


def test_feedback_shows_what_the_parent_changed(task, tmp_path):
    store = start_run(task, tmp_path)
    try:
        packet = engine.ask(store)
        child = engine.tell(store, packet["id"], message=improved(store, packet["id"]))[
            "candidate"
        ]
        for _ in range(12):
            packet = engine.ask(store)
            parent = store.read()["packets"][packet["id"]]["parents"][0]
            if parent == child:
                break
            engine.abandon(store, packet["id"])
        assert parent == child
        feedback = (Path(packet["workspace"]) / "feedback.md").read_text()
        assert "What the parent changed from its own parent (c-000001)" in feedback
        assert "-    return list(values)" in feedback
        assert "+    return [x*x for x in values]" in feedback
    finally:
        store.close()


def test_lineage_diff_is_bounded_and_skips_binary():
    old = {"a.py": b"x = 1\n" * 2000, "b.bin": b"\xff\xfe"}
    new = {"a.py": b"x = 2\n" * 2000, "b.bin": b"\xff\x00"}
    diff = packets.lineage_diff("c-2", new, "c-1", old, limit=500)
    assert diff.endswith("[diff truncated]\n") and len(diff) < 600
    assert "b.bin" not in diff
    assert packets.lineage_diff("c-1", new, None, None) == ""


def test_visible_artifacts_reach_the_child_packet(task, tmp_path):
    judge = task / "eval/judge.py"
    judge.write_text(
        judge.read_text().replace(
            '    return {\n        "valid": True,',
            "    import os\n"
            "    from pathlib import Path\n"
            "    out = Path(os.environ['EVOLVE_OUT'])\n"
            "    (out / 'errors.txt').write_text('largest error at x = 0.9')\n"
            "    (out / 'hidden.txt').write_text('HIDDEN-ARTIFACT')\n"
            "    return {\n"
            '        "artifacts": [{"path": "errors.txt", "visible": True}, {"path": "hidden.txt"}],\n'
            '        "valid": True,',
        )
    )
    store = start_run(task, tmp_path)
    try:
        packet = engine.ask(store)
        workspace = Path(packet["workspace"])
        assert (
            workspace / "artifacts/errors.txt"
        ).read_text() == "largest error at x = 0.9"
        assert not (workspace / "artifacts/hidden.txt").exists()
        record = json.loads((workspace / "packet.json").read_text())
        assert record["artifacts"] == ["errors.txt"]
        assert "artifacts/errors.txt" in (workspace / "packet.md").read_text()
        assert b"HIDDEN-ARTIFACT" not in b"".join(
            p.read_bytes() for p in workspace.rglob("*") if p.is_file()
        )
    finally:
        store.close()


def test_more_than_three_inspirations(task, tmp_path):
    edit_task(
        task, lambda c: c.setdefault("search", {}).update(islands=2, inspirations=5)
    )
    store = start_run(task, tmp_path)
    try:
        seed = engine.candidate_files(store, "c-000001")["solution.py"]
        for k in range(1, 8):
            directory = tmp_path / f"inject-{k}"
            directory.mkdir()
            (directory / "solution.py").write_text(variant(seed, k))
            engine.inject(store, directory, island=1 if k > 2 else 0)
        islands = store.read()["run"]["islands"]
        assert len(islands["0"]) >= 3 and len(islands["1"]) >= 4
        for _ in range(6):
            packet = store.read()["packets"][engine.ask(store)["id"]]
            if packet["island"] == 0 and packet["operator"] != "crossover":
                break
        assert len(packet["inspirations"]) == 5
        assert len(set(packet["inspirations"])) == 5
        assert not set(packet["inspirations"]) & set(packet["parents"])
        others = [c for c in packet["inspirations"] if c in islands["1"]]
        assert len(others) == 3
    finally:
        store.close()


def crossover_run(task, tmp_path):
    """A run whose packets are all crossovers, with three injected variants ranked."""
    edit_task(
        task,
        lambda c: c.setdefault("search", {}).update(
            islands=1,
            inspirations=2,
            operators={"diff": 0, "rewrite": 0, "crossover": 1, "fix": 0},
        ),
    )
    store = start_run(task, tmp_path)
    seed = engine.candidate_files(store, "c-000001")["solution.py"]
    for k in range(1, 4):
        directory = tmp_path / f"inject-{k}"
        directory.mkdir()
        (directory / "solution.py").write_text(variant(seed, k))
        engine.inject(store, directory)
    return store


def test_packets_show_each_shown_candidates_score_and_feedback(task, tmp_path):
    store = crossover_run(task, tmp_path)
    try:
        state = store.read()
        packet = engine.ask(store, mode="message")
        row = store.read()["packets"][packet["id"]]
        primary, secondary = row["parents"]
        assert row["operator"] == "crossover" and len(row["inspirations"]) == 2
        prompt = (Path(packet["workspace"]) / "packet.md").read_text()

        def shown(cid):
            candidate = state["candidates"][cid]
            return f"Score: {candidate['score']:.10g} (minimize). Outcome: {candidate['outcome']}."

        # Every shown candidate's score, outcome and feedback, next to its code.
        assert (
            f"# Evaluation of the secondary parent {secondary}\n\n{shown(secondary)}"
            in prompt
        )
        for cid in row["inspirations"]:
            assert f"# Evaluation of inspiration {cid}\n\n{shown(cid)}" in prompt
            assert "Feedback: " + state["candidates"][cid]["feedback"][:40] in prompt
        assert f"# Feedback on the parent {primary}\n\n{shown(primary)}" in prompt
        record = json.loads((Path(packet["workspace"]) / "packet.json").read_text())
        assert (
            record["secondary_parent"]["score"]
            == state["candidates"][secondary]["score"]
        )
        assert (
            record["primary_parent"]["score"] == state["candidates"][primary]["score"]
        )

        packet = engine.ask(store, mode="files")
        row = store.read()["packets"][packet["id"]]
        workspace = Path(packet["workspace"])
        assert "Read evaluations.md" in (workspace / "packet.md").read_text()
        evaluations = (workspace / "evaluations.md").read_text()
        assert (
            f"# Secondary parent {row['parents'][1]} (secondary/)\n{shown(row['parents'][1])}"
            in evaluations
        )
        for cid in row["inspirations"]:
            assert (
                f"# Inspiration {cid} (inspirations/{cid}/)\n{shown(cid)}"
                in evaluations
            )
        assert (
            (workspace / "feedback.md").read_text().startswith(shown(row["parents"][0]))
        )
    finally:
        store.close()


def test_secondary_feedback_goes_before_the_parents_feedback(task, tmp_path):
    store = crossover_run(task, tmp_path)
    try:
        state = copy.deepcopy(store.read())
        for cid in list(state["candidates"]):
            state["candidates"][cid]["feedback"] = f"FEEDBACK-{cid} " + "x" * 3000
        decision = {
            "operator": "crossover",
            "island": 0,
            "parents": ["c-000002", "c-000003"],
            "inspirations": [],
        }
        parents = {
            role: engine.candidate_files(store, cid)
            for role, cid in zip(("parent", "secondary"), decision["parents"])
        }
        frozen = {"task.md": b"Task."}
        state["run"]["config"]["task"]["description"] = "task.md"

        def render(limit):
            state["run"]["config"]["proposer"]["max_prompt_bytes"] = limit
            packet, files = packets.render(
                state, "p-1", decision, parents, {}, frozen, mode="message", lease=60
            )
            return files["packet.md"].decode()

        full = render(120000)
        assert "FEEDBACK-c-000003 xxx" in full and "FEEDBACK-c-000002 xxx" in full
        shorter = render(len(full.encode()) - 100)
        assert "FEEDBACK-c-000003" not in shorter
        assert "Feedback: [feedback truncated]" in shorter
        assert "FEEDBACK-c-000002 " + "x" * 2900 in shorter
    finally:
        store.close()


def test_work_with_several_workers(task, tmp_path):
    store = start_run(task, tmp_path)
    seed = engine.candidate_files(store, "c-000001")["solution.py"]
    pending = []
    for k in range(4):
        packet = engine.ask(store)
        told = engine.tell(
            store, packet["id"], message=message(variant(seed, k + 1)), no_wait=True
        )
        pending.append(told["candidate"])
    path = store.path
    store.close()
    result = CliRunner().invoke(cli, ["work", str(path), "--workers", "3", "--json"])
    assert result.exit_code == 0, result.output
    output = json.loads(result.output)
    assert output["workers"] == 3
    assert sorted(output["processed"]) == sorted(pending)
    store = open_run(path)
    try:
        state = store.read()
        assert all(state["candidates"][c]["outcome"] for c in pending)
        assert not [c for c in state["claims"].values() if c["state"] != "committed"]
    finally:
        store.close()
