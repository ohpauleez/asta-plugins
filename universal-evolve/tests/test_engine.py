import json
import shutil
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


def test_fork_set_overrides_final_and_preserves_exposure(task, started, tmp_path):
    from click.testing import CliRunner

    from universal_evolve.cli import cli
    from universal_evolve.recovery import open_run

    engine.stop(started)
    finalize.assess(started, seal=True)
    orig_final = Path(started.read()["run"]["config"]["final"]["dir"])
    if not orig_final.is_absolute():
        orig_final = task / orig_final
    new_final = tmp_path / "final-v2"
    shutil.copytree(orig_final, new_final)
    fork_dir = tmp_path / "fork-v2"
    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "fork",
            str(started.path),
            "--run",
            str(fork_dir),
            "--rng-seed",
            "42",
            "--set",
            f'final.dir="{new_final}"',
            "--set",
            'final.dataset_version="synthetic-extrapolation-v2"',
            "--set",
            "budget.proposals=7",
        ],
    )
    assert result.exit_code == 0, result.output
    forked = open_run(fork_dir)
    try:
        run = forked.read()["run"]
        assert run["final_exposed"] == ["synthetic-extrapolation-v1"]
        assert run["rng_seed"] == 42
        assert run["config"]["final"]["dir"] == str(new_final)
        assert run["config"]["final"]["dataset_version"] == "synthetic-extrapolation-v2"
        assert run["config"]["budget"]["proposals"] == 7
        engine.stop(forked)
        final_attempt = finalize.assess(forked, seal=True)
        assert final_attempt["dataset_version"] == "synthetic-extrapolation-v2"
        assert final_attempt["launches_used"] == 1
    finally:
        forked.close()
    bad = runner.invoke(
        cli,
        [
            "fork",
            str(started.path),
            "--run",
            str(tmp_path / "fork-bad"),
            "--set",
            "budget.unknown_key=1",
        ],
    )
    assert bad.exit_code == 3


def test_repeated_sampling_baseline_toml_overrides(task):
    from universal_evolve.config import load

    _, config = load(
        task,
        (
            "search.operators={rewrite = 1}",
            "search.islands=1",
            "search.island_capacity=1",
        ),
    )
    assert config["search"]["operators"] == {"rewrite": 1}
    assert config["search"]["islands"] == 1
    assert config["search"]["island_capacity"] == 1


def test_fork_rejects_incompatible_candidate_overrides_before_publication(
    started, tmp_path
):
    from click.testing import CliRunner

    from universal_evolve.cli import cli

    runner = CliRunner()
    for override in (
        'candidate.paths=["renamed.py"]',
        'candidate.root="other"',
        'candidate.seeds=["extra"]',
        'candidate={kind="file",root="does-not-exist",paths=["solution.py"],language="python"}',
        'candidate={kind="file",root="seed",seeds=["extra"],paths=["solution.py"],language="python"}',
    ):
        dest = tmp_path / f"bad-{abs(hash(override))}"
        result = runner.invoke(
            cli,
            ["fork", str(started.path), "--run", str(dest), "--set", override],
        )
        assert result.exit_code == 3, result.output
        assert not dest.exists(), f"destination leaked for {override}"


def test_manual_research_step_enforces_once_per_episode_and_rearms_after_improvement(
    task, tmp_path
):
    from concurrent.futures import ThreadPoolExecutor

    from click.testing import CliRunner

    from universal_evolve.cli import cli
    from universal_evolve.recovery import open_run

    run_dir = tmp_path / "run-research"
    engine.start(
        task,
        run_dir,
        work_root=tmp_path / "work",
        overrides=("search.research={after = 1, max_steps = 2}",),
    )
    store = open_run(run_dir)
    try:
        # Episode 0: one non-improving proposal reaches stagnation=1 -> research_due=True.
        packet = engine.ask(store, mode="message")
        engine.tell(store, packet["id"], message=b"not valid code at all")
        before = engine.status(store)
        assert before["stagnation"] == 1
        assert before["research_due"] is True
        assert before["funnel"]["research_steps"] == 0

        note_file = tmp_path / "lit-note.md"
        note_file.write_text("# Literature findings\nCited method.\n")
        usage_file = tmp_path / "usage.json"
        usage_file.write_text(
            json.dumps(
                {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "not_applicable",
                }
            )
        )
        runner = CliRunner()
        res = runner.invoke(
            cli,
            [
                "note",
                "add",
                str(run_dir),
                str(note_file),
                "--author",
                "research",
                "--usage",
                str(usage_file),
                "--research-step",
            ],
        )
        assert res.exit_code == 0, res.output
        after = engine.status(store)
        assert after["research_due"] is False
        assert after["funnel"]["research_steps"] == 1
        assert after["funnel"]["research_notes"] == 1
        assert replay(store.events())["run"]["research"] == {"steps": 1, "episode": 0}

        # Second acknowledgement in the SAME episode is refused even with max_steps=2.
        dup = runner.invoke(
            cli,
            [
                "note",
                "add",
                str(run_dir),
                str(note_file),
                "--author",
                "research",
                "--research-step",
            ],
        )
        assert dup.exit_code == 4
        assert engine.status(store)["funnel"]["research_steps"] == 1

        # An improvement resets stagnation to episode 1; another stagnation re-arms research_due.
        improve(store)
        p_stag = engine.ask(store, mode="message")
        engine.tell(store, p_stag["id"], message=b"still not valid code")
        ep1 = engine.status(store)
        assert ep1["research_due"] is True
        assert ep1["funnel"]["research_steps"] == 1

        # Concurrent acknowledgements in episode 1: exactly one succeeds.
        def try_ack():
            s = open_run(run_dir)
            try:
                engine.note_add(s, note_file, author="research", research_step=True)
                return "ok"
            except EvolveError as exc:
                return exc.reason
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = sorted(
                f.result() for f in [pool.submit(try_ack) for _ in range(2)]
            )
        assert outcomes == ["ok", "research_step_already_recorded"]
        after_ep1 = engine.status(store)
        assert after_ep1["research_due"] is False
        assert after_ep1["funnel"]["research_steps"] == 2
        assert replay(store.events())["run"]["research"] == {"steps": 2, "episode": 1}

        # After episode 2, max_steps=2 is exhausted -> research_step_limit (exit 4).
        p_imp2 = engine.ask(store, mode="message")
        engine.tell(
            store,
            p_imp2["id"],
            message=message(
                "# EVOLVE-BLOCK-START\n"
                "def transform(values):\n"
                "    return [x * x for x in values]\n"
                "# EVOLVE-BLOCK-END\n"
            ),
        )
        third = runner.invoke(
            cli,
            [
                "note",
                "add",
                str(run_dir),
                str(note_file),
                "--author",
                "research",
                "--research-step",
            ],
        )
        assert third.exit_code == 4
    finally:
        store.close()


def test_falsify_inclusive_target_boundary_vs_positive_margin(tmp_path):
    from universal_evolve.recovery import open_run

    task_dir = tmp_path / "falsify-task"
    (task_dir / "seed").mkdir(parents=True)
    (task_dir / "seed" / "cand.py").write_text(
        "# EVOLVE-BLOCK-START\nVALUE = 0.0\n# EVOLVE-BLOCK-END\n"
    )
    (task_dir / "eval.py").write_text(
        "import json, os, pathlib\n"
        "ns = {}\n"
        "exec((pathlib.Path(os.environ['EVOLVE_CANDIDATE']) / 'cand.py').read_text(), ns)\n"
        "val = float(ns['VALUE'])\n"
        "(pathlib.Path(os.environ['EVOLVE_OUT']) / 'result.json').write_text(\n"
        "    json.dumps({'schema': 'universal-evolve/result/1', 'valid': True, 'score': val})\n"
        ")\n"
    )
    (task_dir / "task.md").write_text("Find VALUE >= target.\n")
    (task_dir / "evolve.toml").write_text(
        'schema = "universal-evolve/task/1"\n'
        "[task]\n"
        'name = "falsify-boundary"\n'
        'description = "task.md"\n'
        'objective = "maximize"\n'
        "target = 1e-9\n"
        "[candidate]\n"
        'kind = "file"\n'
        'root = "seed"\n'
        'paths = ["cand.py"]\n'
        'language = "python"\n'
        "[evaluate]\n"
        'command = ["python3", "-I", "{task}/eval.py"]\n'
        'inputs = ["eval.py"]\n'
        'timeout = "10s"\n'
        "[budget]\n"
        "proposals = 5\n"
        "evaluations = 10\n"
    )
    # With target = 1e-9, a zero-boundary seed stays active and searchable.
    run_margin = tmp_path / "run-margin"
    engine.start(task_dir, run_margin, work_root=tmp_path / "work")
    store = open_run(run_margin)
    try:
        assert store.read()["run"]["status"] == "active"
        # Negative score and positive-below-eps score both keep searching.
        p1 = engine.ask(store, mode="message")
        engine.tell(
            store,
            p1["id"],
            message=b"```python\n# EVOLVE-BLOCK-START\nVALUE = -1.0\n# EVOLVE-BLOCK-END\n```\n",
        )
        assert store.read()["run"]["status"] == "active"
        p_small = engine.ask(store, mode="message")
        engine.tell(
            store,
            p_small["id"],
            message=b"```python\n# EVOLVE-BLOCK-START\nVALUE = 1e-12\n# EVOLVE-BLOCK-END\n```\n",
        )
        assert store.read()["run"]["status"] == "active"
        # Positive violation >= target triggers drain/stop with reason 'target'.
        p2 = engine.ask(store, mode="message")
        engine.tell(
            store,
            p2["id"],
            message=b"```python\n# EVOLVE-BLOCK-START\nVALUE = 0.01\n# EVOLVE-BLOCK-END\n```\n",
        )
        assert store.read()["run"]["status"] == "stopped"
        assert store.read()["run"]["stop_reason"] == "target"
    finally:
        store.close()

    # Confirm inclusive boundary: target = 0 stops immediately on the zero seed.
    run_zero = tmp_path / "run-zero"
    engine.start(
        task_dir, run_zero, work_root=tmp_path / "work", overrides=("task.target=0.0",)
    )
    zero_store = open_run(run_zero)
    try:
        assert zero_store.read()["run"]["status"] == "stopped"
        assert zero_store.read()["run"]["stop_reason"] == "target"
        assert zero_store.read()["run"]["issued"] == 0
    finally:
        zero_store.close()


def test_packets_export_includes_parse_failed_proposals(started):
    import csv
    import io

    from click.testing import CliRunner

    from universal_evolve.cli import cli

    # Proposal 1: valid improvement (creates a candidate).
    improve(started)
    # Proposal 2: parse failure (no candidate created).
    p_fail = engine.ask(started, mode="message")
    engine.tell(started, p_fail["id"], message=b"unrecognized reply")

    lineage_rows = [r for r in report.lineage(started) if r["origin"] != "seed"]
    packet_rows = report.packets(started)
    assert len(lineage_rows) == 1
    assert len(packet_rows) == 2
    by_outcome = {r["packet_outcome"]: r for r in packet_rows}
    assert "parse_failed" in by_outcome
    assert by_outcome["parse_failed"]["candidate_id"] is None

    runner = CliRunner()
    res = runner.invoke(
        cli, ["packets", str(started.path), "--format", "csv", "--spreadsheet-safe"]
    )
    assert res.exit_code == 0, res.output
    parsed = list(csv.DictReader(io.StringIO(res.output)))
    assert len(parsed) == 2
    assert {row["packet_outcome"] for row in parsed} >= {"parse_failed"}


def test_packets_accounting_preserves_unknown_attempts_partial_tokens_and_cost_bases(
    started,
):
    from universal_evolve.store import usage

    # 1. In-session packet with missing usage: attempts must be None, never 0.
    p_missing = engine.ask(started, mode="message")
    engine.tell(
        started,
        p_missing["id"],
        message=b"unparseable",
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "missing",
        },
    )
    # 2. Packet with partial token fields (input_tokens set, output_tokens unknown).
    p_partial = engine.ask(started, mode="message")
    engine.tell(
        started,
        p_partial["id"],
        message=b"unparseable-2",
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "reported",
            "input_tokens": 100,
            "output_tokens": None,
            "cost": 0.01,
            "cost_basis": "native-reported",
        },
    )
    # 3. Packet with mixed cost bases and complete raw.totalTokens.
    p_mixed = engine.ask(started, mode="message")
    engine.tell(
        started,
        p_mixed["id"],
        message=b"unparseable-3",
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "reported",
            "input_tokens": 50,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "output_tokens": 20,
            "reasoning_tokens": 10,
            "cost": 0.05,
            "cost_basis": "native-reported",
            "raw": {"totalTokens": 80},
        },
    )
    with started.tx("test_second_basis") as state:
        usage(
            state,
            [
                {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "reported",
                    "input_tokens": 40,
                    "cache_read_tokens": 0,
                    "cache_write_tokens": 0,
                    "output_tokens": 10,
                    "reasoning_tokens": 5,
                    "cost": 0.10,
                    "cost_basis": "api-list-price-estimate",
                    "raw": {"totalTokens": 55},
                }
            ],
            {"packet": p_mixed["id"]},
        )
    # 4. Managed packet with single-basis priced complete usage.
    p_managed = engine.ask(started, mode="message")
    with started.tx("test_mark_managed") as state:
        state["packets"][p_managed["id"]]["managed"] = True
        state["packets"][p_managed["id"]]["attempts"] = 2
    engine.tell(
        started,
        p_managed["id"],
        message=b"unparseable-4",
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "reported",
            "input_tokens": 200,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "output_tokens": 100,
            "reasoning_tokens": 0,
            "cost": 0.02,
            "cost_basis": "native-reported",
            "raw": {"totalTokens": 300},
        },
    )

    by_id = {row["packet_id"]: row for row in report.packets(started)}

    r_missing = by_id[p_missing["id"]]
    assert r_missing["attempts"] is None
    assert r_missing["usage_status"] == "missing"
    assert r_missing["proposer_tokens"] is None
    assert r_missing["proposer_cost"] is None

    r_partial = by_id[p_partial["id"]]
    assert r_partial["attempts"] is None
    assert r_partial["usage_status"] == "reported"
    assert r_partial["proposer_tokens"] is None
    assert r_partial["input_tokens"] == 100
    assert r_partial["output_tokens"] is None
    assert r_partial["proposer_cost"] == pytest.approx(0.01)
    assert r_partial["proposer_cost_basis"] == "native-reported"

    r_mixed = by_id[p_mixed["id"]]
    assert r_mixed["proposer_tokens"] == 135
    assert r_mixed["proposer_cost"] is None
    assert r_mixed["proposer_cost_basis"] is None
    assert r_mixed["proposer_cost_by_basis"] == {
        "api-list-price-estimate": pytest.approx(0.10),
        "native-reported": pytest.approx(0.05),
    }

    r_managed = by_id[p_managed["id"]]
    assert r_managed["attempts"] == 2
    assert r_managed["proposer_tokens"] == 300
    assert r_managed["proposer_cost"] == pytest.approx(0.02)
    assert r_managed["proposer_cost_basis"] == "native-reported"


def test_validate_rejects_mismatched_shared_seed_protected_regions(task):
    from conftest import toml_load

    extra = task / "seed-bad"
    extra.mkdir()
    seed_text = (task / "seed" / "solution.py").read_text()
    (extra / "solution.py").write_text("# altered protected header\n" + seed_text)
    raw = toml_load(task)
    raw["candidate"]["seeds"] = ["seed-bad"]
    atomic_write(task / "evolve.toml", toml_dump(raw))
    record = validation.validate(task)
    assert record["passed"] is False
    region_checks = [c for c in record["checks"] if c["kind"] == "seed_regions"]
    assert region_checks and any(
        not c["passed"] and "seed_protected_regions_differ" in c["reason"]
        for c in region_checks
    )


def test_doctor_notice_has_no_stale_headless_doc_link():
    from click.testing import CliRunner

    from universal_evolve.cli import cli

    res = CliRunner().invoke(cli, ["doctor", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    notice = data["headless_installation"]["notice"]
    assert "docs/headless.md" not in notice
    assert "scripts/install-headless.py" in notice


def test_packets_include_auxiliary_reconciles_full_run_cost(started):
    from click.testing import CliRunner

    from universal_evolve.cli import cli
    from universal_evolve.store import usage

    p1 = engine.ask(started, mode="message")
    engine.tell(
        started,
        p1["id"],
        message=b"unparseable",
        usage_record={
            "schema": "universal-evolve/usage/1",
            "usage_status": "reported",
            "cost": 0.05,
            "cost_basis": "native-reported",
        },
    )
    with started.tx("test_aux_and_eval_usage") as state:
        state["attempts"]["a-000099"] = {
            "id": "a-000099",
            "kind": "auxiliary",
            "purpose": "research_query",
            "packet": None,
            "state": "finished",
            "outcome": "ok",
            "proposer": {"agent": "opencode", "model": "gpt-6-luna", "mode": "message"},
        }
        usage(
            state,
            [
                {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "reported",
                    "cost": 0.03,
                    "cost_basis": "native-reported",
                }
            ],
            {"attempt": "a-000099", "packet": None},
        )
        usage(
            state,
            [
                {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "reported",
                    "cost": 0.02,
                    "cost_basis": "native-reported",
                }
            ],
            {"launch": "l-000001"},
        )

    packet_only = report.packets(started)
    assert len(packet_only) == 1
    assert packet_only[0]["row_kind"] == "packet"

    full = report.packets(started, include_auxiliary=True)
    assert len(full) == 3
    assert {r["row_kind"] for r in full} == {"packet", "auxiliary", "evaluator_usage"}
    total_native = sum(
        (r["proposer_cost_by_basis"] or {}).get("native-reported", 0.0) for r in full
    )
    run_native = engine.status(started)["usage"]["cost_by_basis"]["native-reported"]
    assert total_native == pytest.approx(run_native)

    res = CliRunner().invoke(
        cli, ["packets", str(started.path), "--include-auxiliary", "--format", "jsonl"]
    )
    assert res.exit_code == 0, res.output
    assert len([line for line in res.output.splitlines() if line.strip()]) == 3


def test_distinct_fingerprints_selection_on_best_and_finalize(started):
    from click.testing import CliRunner
    from conftest import improved

    from universal_evolve.cli import cli

    # Create two additional ranked candidates; assign twin fingerprints to top two.
    improve(started)
    p2 = engine.ask(started, mode="message")
    engine.tell(
        started,
        p2["id"],
        message=improved(started, p2["id"], body=b"[x * x + 0.01 for x in values]"),
    )
    with started.tx("test_assign_fingerprints") as state:
        ordered = selection.ranked(state["candidates"].values())
        assert len(ordered) == 3
        top1, top2, top3 = ordered[0]["id"], ordered[1]["id"], ordered[2]["id"]
        state["candidates"][top1]["fingerprint"] = "aaaa1111aaaa1111"
        state["candidates"][top2]["fingerprint"] = "aaaa1111aaaa1111"
        state["candidates"][top3]["fingerprint"] = "bbbb2222bbbb2222"

    runner = CliRunner()
    plain = runner.invoke(cli, ["best", str(started.path), "--k", "2", "--json"])
    assert plain.exit_code == 0, plain.output
    assert [c["id"] for c in json.loads(plain.output)] == [top1, top2]

    dedup = runner.invoke(
        cli,
        ["best", str(started.path), "--k", "2", "--distinct-fingerprints", "--json"],
    )
    assert dedup.exit_code == 0, dedup.output
    assert [c["id"] for c in json.loads(dedup.output)] == [top1, top3]

    conflict = runner.invoke(
        cli,
        ["best", str(started.path), "--front", "--distinct-fingerprints", "--json"],
    )
    assert conflict.exit_code == 2

    engine.stop(started)
    fin = runner.invoke(
        cli,
        [
            "finalize",
            str(started.path),
            "--k",
            "2",
            "--distinct-fingerprints",
            "--json",
        ],
    )
    assert fin.exit_code == 0, fin.output
    assert [c["id"] for c in json.loads(fin.output)["candidates"]] == [top1, top3]


def test_transport_warning_includes_seed_size_and_remediation(task):
    from universal_evolve import runner
    from universal_evolve.config import load

    _, config = load(task)
    proposer = {"kind": "headless", "agent": "opencode", "mode": "message"}
    warning = runner.transport_warning(config, proposer, seed_bytes=420)
    assert warning is not None
    assert "exceeds the opencode prompt limit" in warning
    assert "420 bytes" in warning
    assert "set candidate.max_bytes <= 120000" in warning
