"""Phase 3 techniques at engine and runner level: zero model spend (fake Headless)."""

import json
import math
import os
import signal
import threading
import time
from collections import Counter
from pathlib import Path

import pytest
from conftest import edit_task, improved, start_run, toml_load

from universal_evolve import auxiliary, engine, runner, selection, techniques
from universal_evolve.config import normalize
from universal_evolve.errors import EvolveError
from universal_evolve.formats import clone, dumps
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run
from universal_evolve.store import Store

FAKE = str((Path(__file__).parent / "fakes/headless").resolve())
PERFECT = b"[x*x for x in values]"
TWIN = b"[x * x for x in values]"  # other bytes, identical behaviour
MID = b"[x*x + 0.5 for x in values]"
WORSE = b"[x + 5 for x in values]"
INVALID = b"[]"
TIERS = [
    {"name": "cheap", "operators": ["fix"], "model": "cheap"},
    {"name": "strong", "operators": ["rewrite", "explore"], "model": "strong"},
]
MODELS = [
    {"agent": "claude", "model": "a"},
    {"agent": "claude", "model": "b", "weight": 2},
]


def judge(task, fingerprint=None):
    """An evaluator reporting a ``level`` metric and a behaviour fingerprint."""
    (task / "eval/judge.py").write_text(
        f"""import hashlib, math

FINGERPRINT = {fingerprint!r}


def score(cases, records):
    values, predictions = cases[0]["input"], records[0]["result"]
    if not (
        isinstance(predictions, list)
        and len(predictions) == len(values)
        and all(type(v) in (int, float) and math.isfinite(v) for v in predictions)
    ):
        return {{"valid": False, "feedback": "Expected one finite number per input."}}
    errors = [(p - x * x) ** 2 for p, x in zip(predictions, values)]
    mse = sum(errors) / len(errors)
    # Inputs vary by candidate (the evaluation seed); the error does not here.
    behaviour = repr(round(mse, 6)).encode()
    return {{
        "valid": True,
        "score": mse,
        "metrics": {{"level": sum(predictions) / len(predictions)}},
        "fingerprint": FINGERPRINT or hashlib.sha256(behaviour).hexdigest()[:16],
        "feedback": "Reduce the mean squared error.",
    }}
"""
    )


def answer(task, body, summary="test"):
    seed = (task / "seed/solution.py").read_text()
    return dumps(
        {
            "summary": summary,
            "files": [
                {
                    "path": "solution.py",
                    "content": seed.replace("list(values)", body.decode()),
                }
            ],
        }
    )


def tell(store, body):
    packet = engine.ask(store, mode="message")
    result = engine.tell(
        store, packet["id"], message=improved(store, packet["id"], body=body)
    )
    return store.read()["candidates"][result["candidate"]]


def note(store, tmp_path, content, author):
    path = tmp_path / f"note-{len(store.read()['notes'])}.md"
    path.write_text(content)
    return engine.note_add(store, path, author=author)


def runner_run(task, tmp_path, proposals, *settings, **proposer):
    edit_task(task, lambda c: c.update(proposer=proposer))
    return Path(
        engine.start(
            task,
            tmp_path / "run",
            work_root=tmp_path / "work",
            overrides=(
                f"budget.proposals={proposals}",
                'budget.stop_grace="1s"',
                *settings,
            ),
        )["run"]
    )


def go(path):
    return runner.run(path, binary=FAKE, no_cost_limit=True)


def respond(task, tmp_path, monkeypatch, body=b"list(values)"):
    path = tmp_path / "answer.json"
    path.write_text(answer(task, body))
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(path))
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "respond")


def events(path, kind=None):
    store = open_run(path)
    try:
        return [e for e in store.events() if kind in (None, e["type"])]
    finally:
        store.close()


# Configuration


def raw_config(task, change):
    raw = toml_load(task)
    raw.setdefault("search", {})
    change(raw)
    return raw


HEADLESS = {"kind": "headless", "agent": "claude", "mode": "message"}


@pytest.mark.parametrize(
    "change,reason",
    [
        (lambda c: c["search"].update(explore={"rate": 0.5}), "schema"),
        (
            lambda c: c["search"].update(explore={"after": 2}),
            "explore_requires_notes_interval",
        ),
        (
            lambda c: c["search"].update(
                archive={
                    "descriptors": [{"metric": "m", "lower": 1, "upper": 1}],
                    "bins": 2,
                }
            ),
            "invalid_archive_descriptor_bounds",
        ),
        (
            lambda c: c["search"].update(
                archive={
                    "descriptors": [{"metric": "m", "lower": 0, "upper": float("inf")}],
                    "bins": 2,
                }
            ),
            "non_finite",
        ),
        (
            lambda c: c["search"].update(
                archive={
                    "descriptors": [{"metric": "m", "lower": float("nan"), "upper": 1}],
                    "bins": 2,
                }
            ),
            "non_finite",
        ),
        (
            lambda c: c.update(proposer={"kind": "in-session", "tiers": TIERS}),
            "models_and_tiers_require_a_headless_proposer",
        ),
        (
            lambda c: c.update(
                proposer={"kind": "command", "command": ["x"], "models": MODELS}
            ),
            "models_and_tiers_require_a_headless_proposer",
        ),
        (
            lambda c: c.update(
                proposer={
                    **HEADLESS,
                    "profile": "contained",
                    "tiers": [{**TIERS[0], "profile": "cooperative"}],
                }
            ),
            "tier_profile_weaker_than_proposer",
        ),
        (
            lambda c: (
                c.update(proposer={**HEADLESS, "models": MODELS}),
                c["search"].update(island_models=True, bandit="ucb"),
            ),
            "island_models_and_bandit_are_exclusive",
        ),
        (
            lambda c: (
                c.update(proposer={**HEADLESS, "models": MODELS}),
                c["search"].update(island_models=True, preset="exploit"),
            ),
            "island_models_requires_several_islands",
        ),
        (
            lambda c: c["search"].update(preset="exploit", islands=3),
            "conflicting_exploit_preset",
        ),
        (
            lambda c: (
                c.update(proposer=HEADLESS),
                c["search"].update(bandit="ucb"),
            ),
            "bandit_requires_models_or_tiers",
        ),
        (
            lambda c: c["search"].update(island_models=True),
            "island_models_requires_models",
        ),
        (
            lambda c: (
                c.update(proposer={**HEADLESS, "tiers": TIERS}),
                c["search"].update(repair={"immediate": 1, "tier": "absent"}),
            ),
            "invalid_proposer_tier_reference",
        ),
        (
            lambda c: c.update(proposer={**HEADLESS, "tiers": [TIERS[0], TIERS[0]]}),
            "invalid_proposer_tier_reference",
        ),
        (
            lambda c: c["evaluate"].update(
                stages=["screen", "rank"],
                thresholds={"screen": 1},
                promote={"stage": "screen", "top_k": 1},
            ),
            "promotion_requires_last_stage_after_a_screen",
        ),
        (
            lambda c: c["search"].update(
                selection="pareto",
                archive={
                    "descriptors": [{"metric": "m", "lower": 0, "upper": 1}],
                    "bins": 2,
                },
            ),
            "archive_and_pareto_selection_are_separate_techniques",
        ),
        (lambda c: c["search"].update(dedup="fuzzy"), "schema"),
        (lambda c: c["search"].update(bandit="thompson"), "schema"),
        (
            lambda c: c["search"].update(init={"diverse_seeds": True, "count": 17}),
            "schema",
        ),
        (lambda c: c["search"].update(repair={"immediate": -1}), "schema"),
        (lambda c: c["search"].update(notes={"interval": 1.5}), "schema"),
        (
            lambda c: c.update(proposer={**HEADLESS, "models": [{"agent": "claude"}]}),
            "schema",
        ),
        (
            lambda c: c.update(
                proposer={**HEADLESS, "tiers": [{"name": "x", "operators": ["inject"]}]}
            ),
            "schema",
        ),
    ],
)
def test_technique_configuration_is_validated(task, change, reason):
    with pytest.raises(EvolveError, match=reason):
        normalize(raw_config(task, change))


def test_every_technique_together_is_a_valid_configuration(task):
    def change(c):
        c.update(proposer={**HEADLESS, "tiers": TIERS, "models": MODELS})
        c["search"].update(
            bandit="ucb",
            repair={"immediate": 1, "tier": "cheap"},
            explore={"after": 1},
            notes={"interval": 3},
            dedup="behavior",
            preset="exploit",
            init={"diverse_seeds": True, "count": 2},
            archive={
                "descriptors": [{"metric": "level", "lower": -1, "upper": 1}],
                "bins": 4,
            },
        )
        c["evaluate"].update(
            stages=["screen", "rank"],
            thresholds={"screen": 1},
            promote={"stage": "rank", "top_k": 2},
        )

    config = normalize(raw_config(task, change))
    assert {
        k: config["search"][k] for k in ("islands", "island_capacity", "epsilon")
    } == {
        "islands": 1,
        "island_capacity": 5,
        "epsilon": 0,
    }
    # A contained base keeps contained tiers; a tier may raise isolation.
    normalize(
        raw_config(
            task,
            lambda c: c.update(
                proposer={**HEADLESS, "profile": "contained", "tiers": TIERS}
            ),
        )
    )


# Selection and archive


def test_behavior_dedup_compares_with_the_best_twin(task, tmp_path):
    judge(task, fingerprint="0123456789abcdef")
    store = start_run(
        task, tmp_path, overrides=('search.dedup="behavior"', "search.islands=1")
    )
    try:
        better = tell(store, PERFECT)
        assert better["outcome"] == "admitted"
        # Better than the oldest twin (the seed), not than the best (``better``).
        mid = tell(store, MID)
        assert mid["outcome"] == "rejected"
        assert mid["outcome_reason"] == "functional_duplicate_not_better"
        assert mid["functional_duplicate_of"] == "c-000001"
        assert mid["functional_duplicate_best"] == better["id"]
        assert mid["id"] not in store.read()["run"]["islands"]["0"]
    finally:
        store.close()


def test_behavior_dedup_rejects_an_equal_twin_and_is_opt_in(task, tmp_path):
    judge(task)
    store = start_run(task, tmp_path, overrides=('search.dedup="behavior"',))
    off = start_run(task, tmp_path, "off")
    try:
        first, twin = tell(store, PERFECT), tell(store, TWIN)
        assert twin["functional_duplicate_of"] == first["id"]
        assert twin["outcome"] == "rejected"
        first, twin = tell(off, PERFECT), tell(off, TWIN)
        assert twin["functional_duplicate_of"] == first["id"]
        assert twin["outcome"] == "admitted"
    finally:
        store.close()
        off.close()


def test_archive_cells_keep_each_cells_best(task, tmp_path):
    judge(task)
    store = start_run(
        task,
        tmp_path,
        overrides=(
            'search.archive={descriptors=[{metric="level",lower=-1,upper=1}],bins=2}',
            "search.islands=1",
        ),
    )
    try:
        seed = store.read()["candidates"]["c-000001"]
        assert seed["archive_cell"] == [0] and seed["outcome"] == "admitted"
        perfect, mid = tell(store, PERFECT), tell(store, MID)
        assert perfect["archive_cell"] == mid["archive_cell"] == [1]
        # Room on the island, but its cell already holds a better candidate.
        assert mid["outcome"] == "rejected"
        assert store.read()["run"]["islands"]["0"] == [perfect["id"], seed["id"]]
        assert engine.status(store)["warnings"] == []
    finally:
        store.close()


def test_archive_without_descriptor_values_falls_back_to_v0_and_warns(task, tmp_path):
    store = start_run(
        task,
        tmp_path,
        overrides=(
            'search.archive={descriptors=[{metric="absent",lower=0,upper=1}],bins=2}',
            "search.islands=1",
        ),
    )
    try:
        # Before the fix the seed and every child left the island empty.
        seed = store.read()["candidates"]["c-000001"]
        assert seed["outcome"] == "admitted" and seed["archive_unplaced"]
        child = tell(store, PERFECT)
        assert child["outcome"] == "admitted"
        assert child["outcome_reason"] == "archive_descriptor_missing"
        assert child["archive_cell"] is None
        assert store.read()["run"]["islands"]["0"] == [child["id"], seed["id"]]
        (warning,) = engine.status(store)["warnings"]
        assert "2 ranked candidates" in warning and "absent" in warning
    finally:
        store.close()


def test_exploit_preset_runs_one_greedy_island(task, tmp_path):
    store = start_run(task, tmp_path, overrides=('search.preset="exploit"',))
    try:
        run = store.read()["run"]
        assert list(run["islands"]) == ["0"]
        assert run["config"]["search"]["epsilon"] == 0
        assert run["config"]["search"]["island_capacity"] == 5
        islands = {engine.ask(store)["id"] for _ in range(3)}
        assert {store.read()["packets"][p]["island"] for p in islands} == {0}
    finally:
        store.close()


def test_immediate_repair_is_bounded_per_root_failure(task, tmp_path):
    store = start_run(
        task,
        tmp_path,
        overrides=(
            "search.repair={immediate=1}",
            "search.operators={diff=1.0}",
            "budget.proposals=8",
        ),
    )
    try:
        for i in range(8):
            tell(store, INVALID + b" # %d" % i)
        packets = sorted(store.read()["packets"].values(), key=lambda p: p["id"])
        # Before the fix, one failing chain took 7 of the 8 proposals.
        assert [p["operator"] for p in packets] == ["diff", "fix"] * 4
        for diff, fix in zip(packets[::2], packets[1::2]):
            assert fix["parents"] == [diff["candidate"]]
            assert fix["repair_root"] == diff["candidate"]
            child = store.read()["candidates"][fix["candidate"]]
            assert child["repair_root"] == diff["candidate"]
            assert store.read()["candidates"][diff["candidate"]]["chain_repairs"] == 1
    finally:
        store.close()


def test_immediate_repair_takes_only_failures_since_the_last_issuance(task, tmp_path):
    store = start_run(
        task,
        tmp_path,
        overrides=("search.repair={immediate=2}", "search.operators={diff=1.0}"),
    )
    try:
        first, second = (
            engine.ask(store, mode="message"),
            engine.ask(store, mode="message"),
        )
        for i, packet in enumerate((first, second)):
            engine.tell(
                store,
                packet["id"],
                message=improved(store, packet["id"], body=INVALID + b" # %d" % i),
            )
        newest = store.read()["packets"][second["id"]]["candidate"]
        third = store.read()["packets"][engine.ask(store, mode="message")["id"]]
        assert third["operator"] == "fix" and third["parents"] == [newest]
        # The older failure was passed over by an issuance: no longer fresh.
        fourth = store.read()["packets"][engine.ask(store, mode="message")["id"]]
        assert fourth["operator"] == "diff"
    finally:
        store.close()


def test_timeouts_are_not_immediately_repaired(started):
    import random

    state = clone(started.read())
    state["run"]["config"]["search"]["repair"] = {"immediate": 1}
    state["candidates"]["late"] = {
        **state["candidates"]["c-000001"],
        "id": "late",
        "parents": ["c-000001"],
        "outcome": "timeout",
        "feedback": "too slow",
        "resolved_issued": state["run"]["issued"],
    }
    decision = {"operator": "diff", "parents": ["c-000001"]}
    assert techniques.override_operator(state, dict(decision), random.Random(0)) == (
        decision
    )


def test_promotion_is_recorded_recomputable_and_never_repaired(task, tmp_path):
    store = start_run(
        task,
        tmp_path,
        overrides=(
            'evaluate.stages=["screen","rank"]',
            "evaluate.thresholds={screen=1000}",
            'evaluate.promote={stage="rank",top_k=1}',
            "search.islands=1",
            "search.operators={fix=1.0}",
        ),
    )
    try:
        worse = tell(store, WORSE)
        assert worse["outcome"] == "screened_out"
        assert worse["outcome_reason"] == "not_promoted"
        assert worse["screened_at"] == "screen"
        assert [s["stage"] for s in worse["stages"]] == ["screen"]
        assert worse["feedback"].startswith("Not promoted to stage rank")
        seed = store.read()["candidates"]["c-000001"]
        decision = worse["promotion"]
        assert not decision["promoted"] and decision["top_k"] == 1
        assert decision["threshold"] == seed["stages"][0]["score"]
        (event,) = [
            e
            for e in store.events()
            if e["type"] == "promotion_decided"
            and e["data"]["candidate"] == worse["id"]
        ]
        assert event["data"]["candidate"] == worse["id"]
        assert event["data"]["state_seq"] == decision["state_seq"]
        before = replay(store.events(through=decision["state_seq"]))
        recomputed = techniques.promotion(
            before, worse["id"], "rank", decision["score"], before["run"]["config"]
        )
        assert {**recomputed, "state_seq": decision["state_seq"]} == decision
        # A valid candidate that was only not promoted is never sent to `fix`.
        choice = selection.decide(store.read(), 99)
        assert choice["operator"] == "diff" and worse["id"] not in choice["parents"]
        better = tell(store, PERFECT)
        assert better["outcome"] == "admitted" and better["promotion"]["promoted"]
    finally:
        store.close()


# Explore


def test_explore_packets_carry_the_latest_archive_summary(task, tmp_path):
    store = start_run(
        task,
        tmp_path,
        overrides=("search.explore={after=1,rate=1.0}", "search.notes={interval=5}"),
    )
    try:
        note(store, tmp_path, "Operator context.", "operator")
        note(store, tmp_path, "Older archive summary.", "recorded-auxiliary")
        latest = note(store, tmp_path, "Latest archive summary.", "recorded-auxiliary")
        first = engine.ask(store, mode="message")
        assert store.read()["packets"][first["id"]]["operator"] != "explore"
        engine.abandon(store, first["id"])  # stagnation 1
        packet = engine.ask(store, mode="message")
        row = store.read()["packets"][packet["id"]]
        assert row["operator"] == "explore"
        assert row["packet"]["archive_summary"] == latest["id"]
        text = (Path(packet["workspace"]) / "packet.md").read_text()
        assert f"# Archive summary ({latest['id']})" in text
        assert text.count("Latest archive summary.") == 1
        assert "given the archive summary" in text
        files = engine.ask(store, mode="files")
        assert (Path(files["workspace"]) / "archive-summary.md").read_text() == (
            "Latest archive summary."
        )
        assert (
            "Read archive-summary.md"
            in (Path(files["workspace"]) / "packet.md").read_text()
        )
    finally:
        store.close()


def test_explore_without_a_summary_says_so(task, tmp_path):
    store = start_run(
        task,
        tmp_path,
        overrides=("search.explore={after=1,rate=1.0}", "search.notes={interval=5}"),
    )
    try:
        engine.abandon(store, engine.ask(store, mode="message")["id"])
        packet = engine.ask(store, mode="message")
        row = store.read()["packets"][packet["id"]]
        assert row["operator"] == "explore" and row["packet"]["archive_summary"] is None
        text = (Path(packet["workspace"]) / "packet.md").read_text()
        assert "No archive summary is included." in text
    finally:
        store.close()


# Bandit


def bandit_state(started):
    state = clone(started.read())
    state["run"]["config"]["search"]["bandit"] = "ucb"
    state["run"]["config"]["proposer"].update(HEADLESS, models=MODELS)
    return state


def stats(**values):
    return {**dict.fromkeys(techniques.STATS, 0), **values}


def test_ucb_counts_in_flight_packets_so_concurrent_asks_spread(started):
    state = bandit_state(started)
    decision = {"operator": "diff", "island": 0}
    first = techniques.proposer(state, 1, decision)
    assert first["choice"] == "0" and first["model"] == "a"
    # Before the fix every cold-start ask picked arm 0 until one resolved.
    state["packets"]["p-000001"] = {
        "id": "p-000001",
        "outcome": None,
        "proposer": first,
    }
    second = techniques.proposer(state, 2, decision)
    assert second["choice"] == "1" and second["model"] == "b"
    assert "models" not in second and "tiers" not in second


def test_ucb_uses_one_effort_unit_and_unknown_cost_is_never_free(started):
    state = bandit_state(started)
    priced = stats(pulls=2, reward=1, attempts=2, usd=0.02, usd_pulls=2, usd_max=0.01)
    state["run"]["model_stats"] = {
        "0": priced,
        # One pull priced, one with missing usage (a cancelled attempt).
        "1": stats(pulls=2, reward=1, attempts=2, usd=0.01, usd_pulls=1, usd_max=0.01),
    }
    scores, basis = techniques.ucb(state, ["0", "1"])
    # The unpriced pull takes the largest observed cost, not zero.
    assert basis == "usd" and scores["0"] == scores["1"]
    tokens = {"tokens": 3000, "tokens_pulls": 2, "tokens_max": 2000}
    state["run"]["model_stats"] = {
        "0": {**priced, **tokens},
        "1": stats(pulls=2, reward=1, attempts=2, **tokens),
    }
    assert techniques.ucb(state, ["0", "1"])[1] == "tokens"
    state["run"]["model_stats"]["1"].update(tokens=0, tokens_pulls=0)
    assert techniques.ucb(state, ["0", "1"])[1] == "attempts"
    # An arm known only by its in-flight packets costs as much as the dearest:
    # relative effort 1, so its index is its exploration term alone.
    state["run"]["model_stats"] = {"0": priced}
    state["packets"]["p-000001"] = {
        "id": "p-000001",
        "outcome": None,
        "proposer": {"choice": "1"},
    }
    scores, basis = techniques.ucb(state, ["0", "1"])
    assert basis == "usd"
    assert scores["1"] == pytest.approx(math.sqrt(2 * math.log(4)))
    assert scores["0"] == pytest.approx(0.5 + math.sqrt(math.log(4)))


def test_ucb_rewards_are_binary_improvements_whatever_the_scale(started):
    state = bandit_state(started)
    state["attempts"]["a-1"] = {"usage": ["u-1"]}
    state["usage"]["u-1"] = {"cost": 0.5, "input_tokens": 10, "output_tokens": 5}
    base = {**state["candidates"]["c-000001"], "fitness": -1e9}
    state["candidates"]["parent"] = base
    state["candidates"]["invalid"] = {**base, "id": "invalid", "fitness": None}
    for cid, fitness in (("up", -1e9 + 1e-3), ("down", -2e9)):
        state["candidates"][cid] = {**base, "id": cid, "fitness": fitness}
    pulls = [("parent", "up", 1), ("parent", "down", 0), ("invalid", "up", 1)]
    for parent, child, _ in pulls:
        techniques.reward(
            state,
            {
                "proposer": {"choice": "0"},
                "parents": [parent],
                "candidate": child,
                "attempts": 1,
                "attempt_ids": ["a-1"],
            },
        )
    # A packet that never made a call is not a pull.
    techniques.reward(state, {"proposer": {"choice": "0"}, "parents": ["parent"]})
    row = state["run"]["model_stats"]["0"]
    assert row["pulls"] == 3 and row["reward"] == sum(r for *_, r in pulls)
    assert row["usd"] == 1.5 and row["tokens"] == 45 and row["tokens_max"] == 15


# Auxiliary summaries


SUMMARY_PROPOSER = {
    "kind": "headless",
    "agent": "opencode",
    "model": "test",
    "mode": "message",
    "profile": "cooperative",
    "timeout": "30s",
}


def due_summary(store):
    engine.abandon(store, engine.ask(store)["id"])
    with store.tx("test_interval") as state:
        state["run"]["config"]["search"]["notes"] = {"interval": 1}


@pytest.mark.parametrize(
    "reply,reason",
    [
        ("not json", "malformed_auxiliary_summary: invalid_json"),
        ("[1, 2]", "malformed_auxiliary_summary: no_summary_string"),
        ('{"summary": 3}', "malformed_auxiliary_summary: no_summary_string"),
        ('{"summary": "x' + "y" * 70000 + '"}', "note_too_large"),
    ],
)
def test_a_malformed_summary_is_recorded_not_raised(
    started, tmp_path, monkeypatch, reply, reason
):
    response = tmp_path / "summary.txt"
    response.write_text(reply)
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    due_summary(started)
    assert auxiliary.notes(started, SUMMARY_PROPOSER, FAKE) is None
    (event,) = [e for e in started.events() if e["type"] == "auxiliary_failed"]
    assert event["data"]["reason"] == reason and event["data"]["purpose"] == "summary"
    attempt = started.read()["attempts"][event["data"]["attempt"]]
    assert attempt["kind"] == "auxiliary" and attempt["usage"]
    assert not started.read()["notes"]
    # Not retried until another interval has passed.
    assert not auxiliary.due(started.read())


def test_a_failed_summary_call_is_recorded(started, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "fail")
    due_summary(started)
    assert auxiliary.notes(started, SUMMARY_PROPOSER, FAKE) is None
    (event,) = [e for e in started.events() if e["type"] == "auxiliary_failed"]
    assert event["data"]["reason"] == "auxiliary_failed" and event["data"]["attempt"]


def test_a_fenced_summary_is_a_note_linked_to_its_attempt(
    started, tmp_path, monkeypatch
):
    response = tmp_path / "summary.txt"
    response.write_text('```json\n{"summary": "Fenced findings."}\n```\n')
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    due_summary(started)
    note = auxiliary.notes(started, {**SUMMARY_PROPOSER, "tiers": TIERS}, FAKE)
    row = started.read()["notes"][note["id"]]
    assert (
        row["content"] == "Fenced findings." and row["author"] == "recorded-auxiliary"
    )
    attempt = started.read()["attempts"][row["attempt"]]
    assert attempt["kind"] == "auxiliary" and "tiers" not in attempt["proposer"]
    (event,) = [e for e in started.events() if e["type"] == "note_added"]
    assert event["data"]["attempt"] == row["attempt"]


@pytest.mark.parametrize("concurrency,proposals", [(2, 12), (3, 16)])
def test_periodic_notes_run_at_any_concurrency(
    task, tmp_path, monkeypatch, concurrency, proposals
):
    respond(task, tmp_path, monkeypatch)
    path = runner_run(
        task,
        tmp_path,
        proposals,
        "search.notes={interval=2}",
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=concurrency,
    )
    status = go(path)
    assert status["status"] == "stopped" and status["stop_reason"] == "proposals"
    store = open_run(path)
    try:
        state = store.read()
        notes = [
            n for n in state["notes"].values() if n["author"] == "recorded-auxiliary"
        ]
        # Before the fix, slots refilled before the pool emptied: no notes at all.
        assert len(notes) >= 2
        for row in notes:
            assert state["attempts"][row["attempt"]]["kind"] == "auxiliary"
        planned = [
            e["data"]["resolved"]
            for e in store.events()
            if e["type"] == "summary_planned"
        ]
        assert all(b - a >= 2 for a, b in zip(planned, planned[1:]))
    finally:
        store.close()
    assert not events(path, "runner_failed")


def test_failed_summaries_never_fail_the_runner(task, tmp_path, monkeypatch):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps([answer(task, b"list(values)"), "[1, 2]"]))
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSES", str(answers))
    path = runner_run(
        task,
        tmp_path,
        3,
        "search.notes={interval=1}",
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=1,
    )
    status = go(path)
    assert status["status"] == "stopped" and status["stop_reason"] == "proposals"
    assert status["budgets"]["issued"] == 3 and status["funnel"]["notes"] == 0
    assert len(events(path, "auxiliary_failed")) == 2
    assert not events(path, "runner_failed")


def test_an_interrupt_during_a_summary_is_an_operator_stop(task, tmp_path, monkeypatch):
    respond(task, tmp_path, monkeypatch)
    script = tmp_path / "script.json"
    script.write_text('["respond", "hang"]')
    monkeypatch.setenv("FAKE_HEADLESS_SCRIPT", str(script))
    path = runner_run(
        task,
        tmp_path,
        4,
        "search.notes={interval=1}",
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=1,
    )
    fired = []

    def interrupt():
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            store = Store(path)
            try:
                running = [
                    a
                    for a in store.read()["attempts"].values()
                    if a.get("kind") == "auxiliary"
                    and a["state"] == "running"
                    and a.get("process")
                ]
            finally:
                store.close()
            if running:
                fired.append(True)
                os.kill(os.getpid(), signal.SIGINT)
                return
            time.sleep(0.05)

    thread = threading.Thread(target=interrupt)
    thread.start()
    try:
        status = go(path)
    finally:
        thread.join(40)
    assert fired and status["status"] == "stopped"
    assert status["stop_reason"] == "operator"
    (failure,) = [e["data"] for e in events(path, "auxiliary_failed")]
    assert failure["reason"] == "auxiliary_cancelled"
    assert not events(path, "runner_failed")


# Proposer routes


def test_tiers_route_packets_and_candidates_record_only_the_route(
    task, tmp_path, monkeypatch
):
    respond(task, tmp_path, monkeypatch)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_HEADLESS_LOG", str(log))
    path = runner_run(
        task,
        tmp_path,
        6,
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=2,
        tiers=[
            {"name": "cheap", "operators": ["diff", "crossover", "fix"], "model": "c"},
            {"name": "strong", "operators": ["rewrite", "explore"], "model": "s"},
        ],
    )
    assert go(path)["status"] == "stopped"
    store = open_run(path)
    try:
        state = store.read()
        expected = {"diff": "cheap", "crossover": "cheap", "fix": "cheap"}
        for packet in state["packets"].values():
            tier = expected.get(packet["operator"], "strong")
            assert packet["proposer"]["tier"] == tier
            assert "tiers" not in packet["proposer"]
            candidate = state["candidates"][packet["candidate"]]["proposer"]
            assert candidate["tier"] == tier and candidate["model"] == tier[0]
            assert set(candidate) <= {*techniques.ROUTE_KEYS, "profile"}
    finally:
        store.close()
    models = [
        call["argv"][call["argv"].index("--model") + 1]
        for call in map(json.loads, log.read_text().splitlines())
        if "--model" in call["argv"]
    ]
    assert len(models) == 6 and set(models) <= {"c", "s"}


def test_a_tier_on_another_agent_takes_that_agents_prompt_limit(
    task, tmp_path, monkeypatch
):
    respond(task, tmp_path, monkeypatch)
    path = runner_run(
        task,
        tmp_path,
        3,
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=1,
        tiers=[
            {
                "name": "argv",
                "operators": ["diff", "crossover", "fix"],
                "agent": "opencode",
            },
            {"name": "stdin", "operators": ["rewrite", "explore"], "model": "s"},
        ],
    )
    # Claude's 400,000-byte limit must not be inherited by the OpenCode tier.
    assert go(path)["status"] == "stopped"
    route = techniques.resolve(
        {"agent": "claude", "max_prompt_bytes": 400_000}, {"agent": "opencode"}
    )
    assert route["max_prompt_bytes"] == 0
    assert (
        techniques.resolve(
            {"agent": "claude", "max_prompt_bytes": 5000}, {"model": "m"}
        )["max_prompt_bytes"]
        == 5000
    )


def test_configure_compares_the_base_of_leased_ensemble_packets(task, tmp_path):
    path = runner_run(
        task, tmp_path, 4, kind="headless", agent="claude", mode="message", tiers=TIERS
    )
    store = open_run(path)
    try:
        engine.ask(store, mode="message", managed=True)
        # Before the fix only the lists were compared once tiers were configured.
        with pytest.raises(EvolveError, match="leased_packet_proposer_configuration"):
            runner.configure(store, {"effort": "low"}, False, FAKE, True)
        with pytest.raises(EvolveError, match="leased_packet_proposer_configuration"):
            runner.configure(store, {"agent": "codex"}, False, FAKE, True)
        runner.configure(store, {}, False, FAKE, True)
    finally:
        store.close()


# Diverse seeds


def diverse_task(task, monkeypatch, tmp_path, replies=None):
    if replies is not None:
        answers = tmp_path / "answers.json"
        answers.write_text(json.dumps(replies))
        monkeypatch.setenv("FAKE_HEADLESS_RESPONSES", str(answers))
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


def test_diverse_seed_failures_are_recorded_and_start_continues(
    task, tmp_path, monkeypatch, capsys
):
    diverse_task(
        task,
        monkeypatch,
        tmp_path,
        ["not a seed", answer(task, PERFECT, summary="diverse")],
    )
    result = engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        headless_binary=FAKE,
        overrides=("budget.cost_usd=20",),
    )
    assert result["status"] == "active" and result["funnel"]["seeds"] == 2
    err = capsys.readouterr().err
    assert (
        "universal-evolve start (2 diverse-seed calls): headless opencode; model test"
        in err
        and "cost threshold $20" in err
    )
    store = open_run(tmp_path / "run")
    try:
        state = store.read()
        (failure,) = [
            e["data"] for e in store.events() if e["type"] == "auxiliary_failed"
        ]
        assert failure["purpose"] == "diverse_seed" and failure["attempt"] == "a-000001"
        assert failure["reason"].startswith("parse_failed")
        (planned,) = [
            e["data"] for e in store.events() if e["type"] == "diverse_seed_planned"
        ]
        assert planned["attempt"] == "a-000002"
        seed = state["candidates"]["c-000002"]
        assert seed["origin"] == "seed" and seed["generation"] == 0
        assert seed["provenance"] == {"kind": "diverse_seed", "attempt": "a-000002"}
        assert seed["attempts"] == ["a-000002"] and seed["summary"] == "diverse"
        assert (
            seed["proposer"]["kind"] == "headless"
            and seed["proposer"]["model"] == "test"
        )
        assert seed["usage"]["records"] == state["attempts"]["a-000002"]["usage"]
        # Both calls are counted; neither consumed a proposal.
        assert len(state["usage"]) == 2 and state["run"]["issued"] == 0
        operator = state["candidates"]["c-000001"]
        assert (
            operator["proposer"]["kind"] == "in-session"
            and "provenance" not in operator
        )
    finally:
        store.close()


@pytest.mark.parametrize(
    "unknown,status,failures", [("continue", "active", 2), ("stop", "stopped", 1)]
)
def test_failed_diverse_seed_calls_are_recorded_and_start_finishes(
    task, tmp_path, monkeypatch, unknown, status, failures
):
    diverse_task(task, monkeypatch, tmp_path)
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "fail")
    result = engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        headless_binary=FAKE,
        overrides=("budget.cost_usd=20", f'budget.unknown_cost="{unknown}"'),
    )
    # A failed call reports no usage: the cost rule, not start, decides.
    assert result["status"] == status and result["funnel"]["seeds"] == 1
    if status == "stopped":
        assert result["stop_reason"] == "unknown_cost"
    assert [
        e["data"]["reason"] for e in events(tmp_path / "run", "auxiliary_failed")
    ] == ["auxiliary_failed"] * failures


def test_diverse_seed_preflight_fails_before_the_run_exists(
    task, tmp_path, monkeypatch
):
    diverse_task(task, monkeypatch, tmp_path)
    with pytest.raises(EvolveError) as error:
        engine.start(
            task,
            tmp_path / "run",
            work_root=tmp_path / "work",
            headless_binary="/not/headless",
            overrides=("budget.cost_usd=20",),
        )
    assert error.value.code == 7 and not (tmp_path / "run").exists()


# Replay


def test_replay_recomputes_every_decision_with_techniques_on(
    task, tmp_path, monkeypatch
):
    judge(task)
    replies = [
        answer(task, body)
        for body in (PERFECT, INVALID, MID, TWIN, b"[x*x - 0.25 for x in values]")
    ]
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps(replies))
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSES", str(answers))
    path = runner_run(
        task,
        tmp_path,
        12,
        'search.bandit="ucb"',
        'search.repair={immediate=1,tier="cheap"}',
        "search.explore={after=1,rate=0.5}",
        "search.notes={interval=3}",
        'search.dedup="behavior"',
        'search.archive={descriptors=[{metric="level",lower=-1,upper=1}],bins=2}',
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=2,
        tiers=TIERS,
        models=MODELS,
    )
    assert go(path)["status"] == "stopped"
    store = open_run(path)
    try:
        state = store.read()
        assert replay(store.events()) == state
        assert len(state["packets"]) == 12
        for pid, packet in state["packets"].items():
            before = replay(store.events(through=packet["decision_state_seq"]))
            sequence = int(pid[2:])
            decision = selection.decide(before, sequence)
            assert {key: packet[key] for key in decision} == decision
            assert techniques.proposer(before, sequence, decision) == packet["proposer"]
        operators = Counter(p["operator"] for p in state["packets"].values())
        assert operators["fix"] and state["run"]["model_stats"]
        assert any(p.get("repair_root") for p in state["packets"].values())
        assert any(n["author"] == "recorded-auxiliary" for n in state["notes"].values())
    finally:
        store.close()
