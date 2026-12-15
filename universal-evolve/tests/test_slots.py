"""The cross-process call-slot limiter (zero spend)."""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from universal_evolve import slots
from universal_evolve.errors import EvolveError

SRC = Path(__file__).resolve().parents[1] / "src"

HOLDER = """
import json, os, sys, time
sys.path.insert(0, {src!r})
from universal_evolve import slots
model, hold, log = sys.argv[1], float(sys.argv[2]), sys.argv[3]
with slots.call_slot(model) as slot:
    began = time.monotonic()
    time.sleep(hold)
    ended = time.monotonic()
with open(log, "a") as stream:
    stream.write(json.dumps([model, slot and slot[0], began, ended]) + "\\n")
"""


def holders(tmp_path, variable, calls, hold=0.4):
    """Start one process per model in ``calls``; return their (pool, start, end)."""
    script = tmp_path / "holder.py"
    script.write_text(HOLDER.format(src=str(SRC)))
    log = tmp_path / "log.jsonl"
    log.unlink(missing_ok=True)
    env = {**os.environ, slots.ENV: variable}
    env.pop(slots.HELD, None)
    processes = [
        subprocess.Popen(
            [sys.executable, str(script), model, str(hold), str(log)], env=env
        )
        for model in calls
    ]
    for process in processes:
        assert process.wait(timeout=60) == 0
    return [json.loads(line) for line in log.read_text().splitlines()]


def peak(intervals):
    events = sorted(
        [(start, 1) for start, _ in intervals] + [(end, -1) for _, end in intervals],
        key=lambda e: (e[0], e[1]),
    )
    level = best = 0
    for _, change in events:
        level += change
        best = max(best, level)
    return best


def test_without_the_variable_a_call_slot_does_nothing(monkeypatch):
    monkeypatch.delenv(slots.ENV, raising=False)
    with slots.call_slot("any/model") as slot:
        assert slot is None


@pytest.mark.parametrize(
    "pools, timeout",
    [(3, None), (3, 1.5), ({"default": 4, "github-copilot/gpt-6-luna": 2}, 600)],
)
def test_the_variable_round_trips(tmp_path, pools, timeout):
    raw = slots.value(tmp_path, pools, timeout)
    directory, parsed, parsed_timeout = slots.parse(raw)
    assert directory == tmp_path.resolve()
    assert parsed == (pools if isinstance(pools, dict) else {"default": pools})
    assert parsed_timeout == timeout


@pytest.mark.parametrize(
    "raw",
    [
        "/tmp/x",
        "/tmp/x:0",
        "/tmp/x:two",
        '{"directory": "/tmp/x", "pools": {"m#high": 2}}',
        '{"directory": "/tmp/x", "pools": {}}',
        '{"directory": "/tmp/x", "pools": {"default": 2}, "other": 1}',
    ],
)
def test_malformed_variables_are_refused(raw):
    with pytest.raises(EvolveError, match="invalid_UNIVERSAL_EVOLVE_CALL_SLOTS"):
        slots.parse(raw)


def test_a_call_takes_its_models_pool_without_the_variant():
    pools = {"default": 4, "github-copilot/gpt-6-luna": 2}
    assert slots.pool(pools, "github-copilot/gpt-6-luna#low") == (
        "github-copilot/gpt-6-luna"
    )
    assert slots.pool(pools, "github-copilot/gpt-6.1-sol#high") == "default"
    assert slots.pool(pools, None) == "default"
    # Without a default pool, other models are not limited.
    assert slots.pool({"github-copilot/gpt-6-luna": 2}, "other/model") is None


def test_processes_never_hold_more_slots_than_the_pool(tmp_path):
    variable = slots.configure(tmp_path / "slots", 2)
    started = time.monotonic()
    rows = holders(tmp_path, variable, ["m"] * 6)
    assert len(rows) == 6 and {row[1] for row in rows} == {"default"}
    # Six calls of 0.4 s through two slots: three rounds, and they did overlap.
    assert peak([(row[2], row[3]) for row in rows]) == 2
    assert time.monotonic() - started >= 3 * 0.4


def test_each_model_has_its_own_pool_across_processes(tmp_path):
    variable = slots.configure(tmp_path / "slots", {"default": 3, "p/luna": 1})
    rows = holders(tmp_path, variable, ["p/luna#x", "p/sol", "p/luna", "p/sol"])
    luna = [(r[2], r[3]) for r in rows if r[1] == "p/luna"]
    sol = [(r[2], r[3]) for r in rows if r[1] == "default"]
    assert len(luna) == 2 and len(sol) == 2
    assert peak(luna) == 1 and peak(sol) == 2
    assert peak(luna + sol) == 3


def test_threads_of_one_process_are_counted_too(tmp_path):
    variable = slots.configure(tmp_path / "slots", 1)
    intervals, lock = [], threading.Lock()

    def call():
        with slots.call_slot("m", environ={slots.ENV: variable}):
            began = time.monotonic()
            time.sleep(0.1)
            with lock:
                intervals.append((began, time.monotonic()))

    threads = [threading.Thread(target=call) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(intervals) == 4 and peak(intervals) == 1


def test_a_full_pool_times_out_and_cancels(tmp_path):
    variable = slots.configure(tmp_path / "slots", 1)
    environ = {slots.ENV: variable}
    with slots.call_slot("m", environ=environ):
        assert slots.in_use(variable) == {"default": 1}
        began = time.monotonic()
        with pytest.raises(EvolveError, match="model_call_slot_timeout") as raised:
            with slots.call_slot("m", environ=environ, timeout=0.3, poll=0.05):
                pass
        assert raised.value.code == 4 and time.monotonic() - began >= 0.3
        cancel = threading.Event()
        cancel.set()
        with pytest.raises(EvolveError, match="cancelled"):
            with slots.call_slot("m", environ=environ, cancel=cancel, poll=0.05):
                pass
    assert slots.in_use(variable) == {"default": 0}


def test_a_dead_holder_frees_its_slot(tmp_path):
    variable = slots.configure(tmp_path / "slots", 1)
    ready = tmp_path / "ready"
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            f"import sys, time; sys.path.insert(0, {str(SRC)!r})\n"
            "from universal_evolve import slots\n"
            "with slots.call_slot('m'):\n"
            f"    open({str(ready)!r}, 'w').close(); time.sleep(60)\n",
        ],
        env={**os.environ, slots.ENV: variable},
    )
    deadline = time.monotonic() + 30
    while not ready.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert slots.in_use(variable) == {"default": 1}
    process.send_signal(signal.SIGKILL)
    process.wait()
    assert slots.in_use(variable) == {"default": 0}


def test_a_child_of_a_holder_does_not_take_a_second_slot(tmp_path):
    variable = slots.configure(tmp_path / "slots", {"default": 1, "p/luna": 1})
    environ = {slots.ENV: variable}
    with slots.call_slot("p/sol", environ=environ):
        child = slots.held(environ, "p/sol")
        with slots.call_slot("p/sol", environ=child, timeout=0.2) as slot:
            assert slot is None
        # The marker covers only the pool the parent holds.
        with slots.call_slot("p/luna", environ=child, timeout=0.2) as slot:
            assert slot == ("p/luna", 0)


def test_a_missing_directory_is_an_error_not_an_unlimited_call(tmp_path):
    variable = slots.value(tmp_path / "absent", 2)
    with pytest.raises(EvolveError, match="call_slot_directory_unavailable") as raised:
        with slots.call_slot("m", environ={slots.ENV: variable}):
            pass
    assert raised.value.code == 5
