"""Research steps (search.research): query, literature search and note; zero spend.

The fake Headless answers the model calls; the fake ``asta`` writes results in the
shape of ``asta literature find``. Nothing reaches a network.
"""

import json
import os
import signal
import socket
import threading
import time
from pathlib import Path

import pytest
from conftest import edit_task, toml_load

from universal_evolve import benchmark, engine, runner
from universal_evolve.auxiliary import literature_check
from universal_evolve.config import LITERATURE_COMMAND, normalize
from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps
from universal_evolve.projector import research_due
from universal_evolve.recovery import open_run, recover
from universal_evolve.store import Store, next_id

FAKES = Path(__file__).parent / "fakes"
HEADLESS = str((FAKES / "headless").resolve())
ASTA = str((FAKES / "asta").resolve())
COMMAND = [ASTA, *LITERATURE_COMMAND[1:]]
SEED = b"list(values)"
PERFECT = b"[x*x for x in values]"
QUERY = json.dumps({"query": "exact elementwise squaring of a list"})
NOTE = json.dumps({"note": "Square each element in a comprehension [1]; see [2]."})


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch):
    for fake in ("headless", "asta"):
        (FAKES / fake).chmod(0o755)
    for name in list(os.environ):
        if name.startswith(("FAKE_HEADLESS_", "FAKE_ASTA_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("FAKE_ASTA_LOG", str(tmp_path / "asta.log"))
    # Export workspaces go under the test's own cache, never the user's.
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


def answer(task, body):
    seed = (task / "seed/solution.py").read_text()
    return dumps(
        {
            "summary": "test",
            "files": [
                {
                    "path": "solution.py",
                    "content": seed.replace("list(values)", body.decode()),
                }
            ],
        }
    )


def replies(tmp_path, monkeypatch, *messages):
    """The fake Headless's answers, in call order (concurrency 1)."""
    path = tmp_path / "replies.json"
    path.write_text(json.dumps(list(messages)))
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSES", str(path))


def research_setting(**extra):
    settings = {"after": 1, "command": COMMAND, **extra}
    return (
        "search.research={"
        + ", ".join(f"{key} = {json.dumps(value)}" for key, value in settings.items())
        + "}"
    )


def started(task, tmp_path, proposals, *settings):
    edit_task(
        task,
        lambda c: c.update(
            proposer={
                "kind": "headless",
                "agent": "claude",
                "mode": "message",
                "concurrency": 1,
            }
        ),
    )
    return Path(
        engine.start(
            task,
            tmp_path / "run",
            work_root=tmp_path / "work",
            overrides=(
                f"budget.proposals={proposals}",
                'budget.stop_grace="1s"',
                "budget.cost_usd=5",
                *settings,
            ),
        )["run"]
    )


def go(path):
    return runner.run(path, binary=HEADLESS)


def events(path, kind=None):
    store = open_run(path)
    try:
        return [e for e in store.events() if kind in (None, e["type"])]
    finally:
        store.close()


def read(path):
    store = open_run(path)
    try:
        return store.read()
    finally:
        store.close()


def searches(tmp_path):
    log = tmp_path / "asta.log"
    if not log.exists():
        return []
    calls = [json.loads(line)["argv"] for line in log.read_text().splitlines()]
    return [argv for argv in calls if argv[:2] == ["literature", "find"]]


# Configuration


def config_with(task, change):
    raw = toml_load(task)
    raw.setdefault("search", {})
    change(raw)
    return raw


@pytest.mark.parametrize(
    "change,reason",
    [
        (lambda c: c["search"].update(research={"max_steps": 2}), "schema"),
        (lambda c: c["search"].update(research={"after": 0}), "schema"),
        (
            lambda c: c["search"].update(research={"after": 1, "mode": "slow"}),
            "schema",
        ),
        (
            lambda c: c["search"].update(research={"after": 1, "timeout": "0s"}),
            "nonpositive_timeout",
        ),
        (
            lambda c: c["search"].update(
                research={"after": 1, "command": ["asta", "find", "{query}"]}
            ),
            "research_command_needs_placeholder: {output}",
        ),
        (
            lambda c: (
                c["search"].update(research={"after": 3}),
                c["budget"].update(stagnation=3),
            ),
            "research_after_must_be_below_budget_stagnation",
        ),
    ],
)
def test_research_configuration_is_validated(task, change, reason):
    with pytest.raises(EvolveError, match=reason):
        normalize(config_with(task, change))


def test_research_defaults(task):
    config = normalize(
        config_with(task, lambda c: c["search"].update(research={"after": 4}))
    )
    assert config["search"]["research"] == {
        "after": 4,
        "max_steps": 2,
        "command": LITERATURE_COMMAND,
        "mode": "fast",
        "timeout": "300s",
    }
    assert "research" not in normalize(toml_load(task))["search"]


def research_state(stagnation, *, steps=0, episode=None, improved=0, **extra):
    run = {
        "status": extra.get("status", "active"),
        "stagnation": stagnation,
        "config": {"search": {"research": {"after": 2, "max_steps": 2}}},
    }
    if steps:
        run["research"] = {"steps": steps, "episode": episode}
    return {
        "run": run,
        "packets": {
            str(i): {"improved_best": True, "outcome": "ranked"}
            for i in range(improved)
        },
    }


@pytest.mark.parametrize(
    "state,due",
    [
        (research_state(1), False),
        (research_state(2), True),
        (research_state(5, status="draining"), False),
        # Once per stagnation episode: an improvement of the best starts another.
        (research_state(3, steps=1, episode=0), False),
        (research_state(3, steps=1, episode=0, improved=1), True),
        (research_state(3, steps=2, episode=0, improved=1), False),
    ],
)
def test_research_is_due_once_per_stagnation_episode(state, due):
    assert research_due(state) is due


# The step, in an unattended Headless run


def test_research_steps_write_cited_notes_and_count_literature_as_effort(
    task, tmp_path, monkeypatch
):
    replies(
        tmp_path,
        monkeypatch,
        answer(task, SEED),  # stagnation 1: step 1
        QUERY,
        NOTE,
        answer(task, PERFECT),  # improves the best: a new episode
        answer(task, SEED),  # stagnation 1 again: step 2 (the last)
        QUERY,
        NOTE,
        answer(task, SEED),
    )
    path = started(task, tmp_path, 4, research_setting())
    status = go(path)
    assert status["status"] == "stopped" and status["stop_reason"] == "proposals"
    funnel = status["funnel"]
    assert funnel["research_steps"] == 2 and funnel["literature_calls"] == 2
    assert funnel["research_notes"] == 2 and not status["research_due"]
    # Searches have no per-call price: never unknown cost, so cost_usd never stops.
    assert status["usage"]["unknown_cost_records"] == 0
    assert status["usage"]["by_status"]["not_applicable"] == 2
    assert status["proposer_preflight"]["research"]["authenticated"] is True
    made = searches(tmp_path)
    assert len(made) == 2
    for argv in made:
        assert argv[:4] == [
            "literature",
            "find",
            "exact elementwise squaring of a list",
            "-o",
        ]
        assert argv[5:] == ["--mode", "fast", "--timeout", "300"]
    state = read(path)
    notes = [n for n in state["notes"].values() if n["author"] == "research"]
    for note in notes:
        query, literature, written = note["attempts"]
        assert note["attempt"] == written
        assert state["attempts"][query]["kind"] == "auxiliary"
        assert state["attempts"][written]["kind"] == "auxiliary"
        row = state["attempts"][literature]
        assert row["kind"] == "literature" and row["outcome"] == "ok"
        assert row["results"] == 2 and row["exit_code"] == 0 and row["content_present"]
        (uid,) = row["usage"]
        assert state["usage"][uid]["usage_status"] == "not_applicable"
        assert state["usage"][uid]["raw"] == {
            "service": "asta-paper-finder",
            "calls": 1,
            "results": 2,
        }
        assert (path / "attempts" / literature / "results.json").is_file()
        content = note["content"]
        assert content.startswith("Square each element in a comprehension [1]")
        assert "[1] Fast elementwise squaring of numeric sequences (2021; " in content
        assert "Ada Lovelace, Alan Turing, Grace Hopper et al." in content
        assert "[2] Polynomial maps and their evaluation (CorpusID:1002)" in content
    planned = [e["data"]["step"] for e in events(path, "research_planned")]
    assert planned == [1, 2] and not events(path, "research_failed")
    # Later packets render research notes like any other note.
    packets = sorted(state["packets"].values(), key=lambda p: p["id"])
    prompt = (
        path / "attempts" / packets[1]["attempt_ids"][0] / "prompt.md"
    ).read_text()
    assert f"## {notes[0]['id']} (research)" in prompt
    assert "Fast elementwise squaring of numeric sequences" in prompt
    measures = benchmark.measure(path, 4)
    assert measures["literature_calls"] == 2 and measures["research_notes"] == 2
    # A literature record has no tokens, and never makes proposer tokens unknown.
    assert measures["proposer_effort"]["tokens"]["input_tokens"] is not None
    assert not events(path, "runner_failed")


@pytest.mark.parametrize(
    "mode,reason",
    [
        ("fail", "literature_failed"),
        ("empty", "literature_no_results"),
        ("garbage", "literature_malformed_results"),
    ],
)
def test_a_failed_search_is_recorded_and_the_run_continues(
    task, tmp_path, monkeypatch, mode, reason
):
    monkeypatch.setenv("FAKE_ASTA_MODE", mode)
    replies(tmp_path, monkeypatch, answer(task, SEED), QUERY, answer(task, SEED))
    path = started(task, tmp_path, 3, research_setting(max_steps=1))
    status = go(path)
    assert status["status"] == "stopped" and status["stop_reason"] == "proposals"
    assert status["budgets"]["issued"] == 3 and status["funnel"]["research_notes"] == 0
    (failure,) = [e["data"] for e in events(path, "research_failed")]
    assert failure["stage"] == "literature" and failure["reason"] == reason
    query, literature = failure["attempts"]
    state = read(path)
    assert state["attempts"][literature]["kind"] == "literature"
    (uid,) = state["attempts"][literature]["usage"]
    assert state["usage"][uid]["usage_status"] == "not_applicable"
    assert status["usage"]["unknown_cost_records"] == 0
    assert not events(path, "runner_failed")


def test_a_malformed_query_makes_no_search(task, tmp_path, monkeypatch):
    replies(tmp_path, monkeypatch, answer(task, SEED), "not json", answer(task, SEED))
    path = started(task, tmp_path, 2, research_setting(max_steps=1))
    status = go(path)
    assert status["stop_reason"] == "proposals" and status["funnel"]["notes"] == 0
    (failure,) = [e["data"] for e in events(path, "research_failed")]
    assert failure["stage"] == "query"
    assert failure["reason"] == "malformed_research_query: invalid_json"
    (auxiliary,) = [e["data"] for e in events(path, "auxiliary_failed")]
    assert auxiliary["purpose"] == "research_query"
    assert auxiliary["attempt"] == failure["attempts"][0]
    assert not searches(tmp_path) and status["funnel"]["literature_calls"] == 0


def test_an_interrupt_during_a_search_is_an_operator_stop(task, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_ASTA_MODE", "hang")
    replies(tmp_path, monkeypatch, answer(task, SEED), QUERY, answer(task, SEED))
    path = started(task, tmp_path, 4, research_setting())
    fired = []

    def interrupt():
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            store = Store(path)
            try:
                running = [
                    a
                    for a in store.read()["attempts"].values()
                    if a.get("kind") == "literature"
                    and a["state"] == "running"
                    and a.get("process")
                ]
            finally:
                store.close()
            if running:
                fired.append(time.monotonic())
                os.kill(os.getpid(), signal.SIGINT)
                return
            time.sleep(0.05)

    thread = threading.Thread(target=interrupt)
    thread.start()
    try:
        status = go(path)
    finally:
        thread.join(70)
    assert fired and time.monotonic() - fired[0] < 30
    assert status["status"] == "stopped" and status["stop_reason"] == "operator"
    (failure,) = [e["data"] for e in events(path, "research_failed")]
    assert failure["reason"] == "literature_cancelled"
    state = read(path)
    (row,) = [a for a in state["attempts"].values() if a.get("kind") == "literature"]
    assert row["outcome"] == "cancelled" and row["results"] is None
    (uid,) = row["usage"]
    assert state["usage"][uid]["usage_status"] == "not_applicable"
    (search,) = [
        json.loads(line)
        for line in (tmp_path / "asta.log").read_text().splitlines()
        if '"find"' in line
    ]
    with pytest.raises(ProcessLookupError):
        os.kill(search["pid"], 0)
    assert not events(path, "runner_failed")


def test_a_crashed_search_is_recovered_as_effort_not_unknown_cost(task, tmp_path):
    path = started(task, tmp_path, 4, research_setting())
    store = open_run(path)
    try:
        with store.tx("test_literature") as state:
            aid = next_id(state, "a")
            state["attempts"][aid] = {
                "id": aid,
                "packet": None,
                "kind": "literature",
                "state": "running",
                "owner": {"host": socket.gethostname(), "pid": 2**22, "start": "0"},
                "process": None,
                "service": "asta-paper-finder",
            }
        recover(store)
        state = store.read()
        row = state["attempts"][aid]
        assert row["state"] == "finished" and row["outcome"] == "cancelled"
        (uid,) = row["usage"]
        assert state["usage"][uid]["usage_status"] == "not_applicable"
        assert state["run"]["status"] == "active"  # cost_usd > 0, yet no unknown cost
    finally:
        store.close()


# Preflight


def test_run_refuses_a_literature_command_that_cannot_search(
    task, tmp_path, monkeypatch
):
    monkeypatch.setenv("FAKE_ASTA_AUTH", "unauthenticated")
    path = started(task, tmp_path, 2, research_setting())
    with pytest.raises(EvolveError) as error:
        go(path)
    assert error.value.code == 7
    assert "literature_command_not_authenticated" in error.value.reason
    assert read(path)["run"]["issued"] == 0
    missing = [str(tmp_path / "absent" / "asta"), *COMMAND[1:]]
    check = literature_check({"command": missing})
    assert check == {
        "command": missing,
        "executable": None,
        "available": False,
        "authenticated": None,
    }
    # A command other than Asta: available, login unknown, and no search is made.
    other = literature_check({"command": ["python3", "{query}", "{output}"]})
    assert other["available"] and other["authenticated"] is None
    assert not searches(tmp_path)


def test_doctor_checks_the_literature_command_of_a_task(task, tmp_path, monkeypatch):
    from click.testing import CliRunner

    from universal_evolve.cli import cli

    edit_task(
        task,
        lambda c: c.setdefault("search", {}).update(
            research={"after": 2, "command": COMMAND}
        ),
    )
    result = CliRunner().invoke(cli, ["doctor", "--task", str(task)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["research"]["available"] and report["research"]["authenticated"]
    monkeypatch.setenv("FAKE_ASTA_AUTH", "unauthenticated")
    result = CliRunner().invoke(cli, ["doctor", "--task", str(task)])
    assert json.loads(result.output)["research"]["authenticated"] is False
    assert not searches(tmp_path)


# Exports


def test_exports_ignore_research_steps_and_say_so(task, tmp_path):
    from universal_evolve.compat import openevolve, shinkaevolve

    setting = research_setting()
    edit_task(task, lambda c: c["budget"].update(cost_usd=5))
    openevolve.export(
        task, tmp_path / "oe", overrides=(setting,), headless_binary=HEADLESS
    )
    manifest = json.loads((tmp_path / "oe/export.json").read_text())
    assert any("research steps" in line for line in manifest["fidelity"])
    assert "literature" not in (tmp_path / "oe/config.yaml").read_text()
    shinkaevolve.export(
        task,
        tmp_path / "shinka",
        overrides=(setting,),
        headless=HEADLESS,
        model="test-model",
    )
    manifest = json.loads((tmp_path / "shinka/export.json").read_text())
    assert any("research steps" in line for line in manifest["fidelity"])
