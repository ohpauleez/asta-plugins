"""The OpenEvolve bridge on its own (plan §10.3): no OpenEvolve, the fake Headless."""

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from universal_evolve.compat.bridge import Bridge, settings_from

FAKE = Path(__file__).resolve().parents[1] / "fakes" / "headless"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    FAKE.chmod(0o755)
    for name in list(os.environ):
        if name.startswith("FAKE_HEADLESS_"):
            monkeypatch.delenv(name)


def task(
    queue: Path, task_id: str, user="Improve the program.", system="You evolve code."
):
    queue.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": task_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S") + f".{task_id}",
        "model": "headless/opencode/default",
        "display_prompt": f"### SYSTEM\n{system}\n\n### USER\n{user}\n",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "meta": {},
    }
    temporary = queue / f".{task_id}.json.tmp"
    temporary.write_text(json.dumps(payload))
    temporary.replace(queue / f"{task_id}.json")


def answer(queue: Path, task_id: str, timeout=20):
    path = queue / f"{task_id}.answer.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return json.loads(path.read_text())["answer"]
        time.sleep(0.05)
    raise AssertionError(f"no answer for {task_id}")


def start(bridge):
    result = {}
    thread = threading.Thread(target=lambda: result.update(bridge.run()), daemon=True)
    thread.start()
    return thread, result


def events(output):
    path = output / "bridge-events.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def make(tmp_path, idle="2s", **settings):
    return Bridge(
        tmp_path / "out",
        settings_from(None, {"concurrency": 1, **settings}),
        binary=str(FAKE),
        work_root=tmp_path / "work",
        idle=idle,
        poll=0.05,
    )


def test_preflight_is_recorded(tmp_path):
    bridge = make(tmp_path)
    record = bridge.check()
    saved = json.loads((tmp_path / "out/bridge.json").read_text())
    assert (
        saved["preflight"]["effective"]["agent"]
        == "opencode"
        == record["agent"]["agent"]
    )


def test_a_late_queue_is_answered_and_the_bridge_goes_idle(tmp_path, monkeypatch):
    response = tmp_path / "answer.txt"
    response.write_text("<<<<<<< SEARCH\na\n=======\nb\n>>>>>>> REPLACE\n")
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    bridge = make(tmp_path)
    thread, result = start(bridge)
    time.sleep(0.5)  # OpenEvolve recreates the queue when it starts
    queue = tmp_path / "out/manual_tasks_queue"
    task(queue, "t1")
    assert answer(queue, "t1") == response.read_text().strip()
    thread.join(timeout=20)
    assert not thread.is_alive() and result["requests"] == 1
    kinds = [e["event"] for e in events(tmp_path / "out")]
    assert kinds == ["started", "answered", "idle", "stopped"]
    rows = (tmp_path / "out/bridge-usage.jsonl").read_text().splitlines()
    row = json.loads(rows[0])
    assert row["kind"] == "auxiliary" and row["usage"]["usage_status"] == "reported"
    assert not any((tmp_path / "work").rglob("packet.md"))  # workspaces are removed


def test_failures_oversize_and_garbage_get_empty_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "fail")
    bridge = make(tmp_path, max_prompt_bytes=400)
    thread, _ = start(bridge)
    queue = tmp_path / "out/manual_tasks_queue"
    task(queue, "failing")
    task(queue, "large", user="x" * 1000)
    queue.joinpath("garbage.json").write_text("{not json")
    for name in ("failing", "large", "garbage"):
        assert answer(queue, name) == ""
    thread.join(timeout=20)
    seen = {e["task"]: e for e in events(tmp_path / "out") if e.get("task")}
    assert seen["failing"]["reason"] == "failed"
    assert seen["large"]["reason"] == "packet_too_large"
    assert seen["garbage"]["event"] == "unreadable"
    attempts = [
        json.loads(r)
        for r in (tmp_path / "out/bridge-usage.jsonl").read_text().splitlines()
    ]
    assert [a["attempt"] for a in attempts] == [1, 2]  # retried, then given up


def test_the_cost_threshold_stops_spending(tmp_path):
    # The fake reports 0.0098 USD per attempt, as an API list-price estimate.
    bridge = make(tmp_path, cost_usd=0.015, cost_bases=["api-list-price-estimate"])
    thread, result = start(bridge)
    queue = tmp_path / "out/manual_tasks_queue"
    for name in ("a", "b", "c"):
        task(queue, name, user=f"Request {name}")
        answer(queue, name)
    thread.join(timeout=20)
    assert result["spending_stopped"] == "cost_usd"
    assert result["observed_cost"] == pytest.approx(0.0196)
    stopped = [e for e in events(tmp_path / "out") if e.get("reason") == "cost_usd"]
    assert [e["task"] for e in stopped] == ["c"]


def test_unknown_cost_stops_spending_when_a_threshold_is_set(tmp_path, monkeypatch):
    # The empty mode still reports usage; a missing usage line makes it unknown.
    script = tmp_path / "usage-less"
    script.write_text(f'#!/bin/sh\n{FAKE} "$@" | grep -v \'"usage"\'\n')
    script.chmod(0o755)
    bridge = Bridge(
        tmp_path / "out",
        settings_from(None, {"concurrency": 1, "cost_usd": 5}),
        binary=str(script),
        work_root=tmp_path / "work",
        idle="2s",
        poll=0.05,
    )
    thread, result = start(bridge)
    queue = tmp_path / "out/manual_tasks_queue"
    task(queue, "a")
    answer(queue, "a")
    task(queue, "b", user="Another")
    assert answer(queue, "b") == ""
    thread.join(timeout=20)
    assert result["spending_stopped"] == "unknown_cost"


def test_evaluator_model_usage_also_stops_bridge_spending(tmp_path):
    bridge = make(tmp_path, cost_usd=0.01, cost_bases=["native-reported"])
    journal = tmp_path / "evaluation-usage.jsonl"
    journal.write_text(
        json.dumps(
            {
                "usage": [
                    {
                        "usage_status": "reported",
                        "cost": 0.02,
                        "cost_basis": "native-reported",
                    }
                ]
            }
        )
        + "\n"
    )
    assert bridge._spending_allowed() == "cost_usd"
    assert bridge.evaluation_cost == 0.02
    assert bridge._spending_allowed() == "cost_usd" and bridge.evaluation_cost == 0.02


def test_the_bridge_exits_with_the_watched_process(tmp_path):
    watched = subprocess.Popen(["sleep", "1"])
    bridge = Bridge(
        tmp_path / "out",
        settings_from(None, {}),
        binary=str(FAKE),
        work_root=tmp_path / "work",
        pid=watched.pid,
        idle="10m",
        poll=0.05,
    )
    thread, _ = start(bridge)
    watched.wait()
    thread.join(timeout=10)
    assert not thread.is_alive()


def test_spending_needs_a_threshold_or_an_explicit_opt_out(tmp_path):
    from universal_evolve.compat.bridge import bridge_openevolve
    from universal_evolve.errors import EvolveError

    options = {"binary": str(FAKE), "work_root": tmp_path / "work", "idle": "1s"}
    with pytest.raises(EvolveError) as error:
        bridge_openevolve(tmp_path / "out", overrides={}, **options)
    assert error.value.code == 7 and "cost_limit_required" in error.value.reason
    # The preflight alone spends nothing and stays available.
    assert bridge_openevolve(
        tmp_path / "out", check_only=True, overrides={}, **options
    )["checked"]
