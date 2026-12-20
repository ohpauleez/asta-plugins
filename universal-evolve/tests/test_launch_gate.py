"""Evaluator launches from runner threads must never execute Python after fork."""

import json
import os
import resource
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from universal_evolve import evaluation


@pytest.mark.parametrize("container_client", [False, True])
def test_threaded_launch_applies_limits_after_exec_without_preexec(
    tmp_path, monkeypatch, container_client
):
    parent = os.getpid()
    original = resource.setrlimit

    def poisoned_after_fork(kind, bounds):
        # Deterministic counterexample: old preexec_fn calls this in the forked
        # interpreter and exits 91. The new gate imports a fresh resource module.
        if os.getpid() != parent:
            os._exit(91)
        original(kind, bounds)

    inherited = {
        name: list(resource.getrlimit(getattr(resource, name)))
        for name in ("RLIMIT_CPU", "RLIMIT_AS", "RLIMIT_FSIZE")
    }
    monkeypatch.setattr(resource, "setrlimit", poisoned_after_fork)
    limits = {
        "cpu_seconds": 2,
        "memory_mb": 128,
        "file_bytes": 1048576,
        "open_files": 64,
        "output_bytes": 4096,
    }
    command = [
        sys.executable,
        "-I",
        "-c",
        "import json,resource; print(json.dumps({name:resource.getrlimit(getattr(resource,name)) for name in ('RLIMIT_CPU','RLIMIT_AS','RLIMIT_FSIZE','RLIMIT_NOFILE','RLIMIT_CORE')}))",
    ]
    ticks = []
    registered = []
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    with ThreadPoolExecutor(max_workers=1) as pool:
        status, elapsed = pool.submit(
            evaluation.process,
            command,
            {"PATH": os.defpath, "HOME": str(tmp_path), "LANG": "C.UTF-8"},
            scratch,
            5,
            limits,
            tmp_path / "logs",
            lambda: ticks.append(True) or False,
            container=("unused-container-client", "unused-name")
            if container_client
            else None,
            started=registered.append,
        ).result(timeout=10)
    assert status == "ok" and elapsed < 5
    assert ticks and len(registered) == 1
    observed = json.loads((tmp_path / "logs/stdout.log").read_text())
    assert observed["RLIMIT_NOFILE"] == [64, 64]
    assert observed["RLIMIT_CORE"] == [0, 0]
    if container_client:
        assert {key: observed[key] for key in inherited} == inherited
    else:
        assert observed["RLIMIT_CPU"] == [2, 7]
        assert observed["RLIMIT_AS"] == [128 * 1024**2] * 2
        assert observed["RLIMIT_FSIZE"] == [1048576] * 2


def test_gate_waits_for_registration_before_evaluator_runs(tmp_path):
    marker = tmp_path / "evaluator-started"
    limits = {
        "cpu_seconds": 2,
        "memory_mb": 0,
        "file_bytes": 1048576,
        "open_files": 64,
        "output_bytes": 4096,
    }

    def registered(process):
        assert not marker.exists()
        assert process["pid"] > 0

    status, _ = evaluation.process(
        [
            sys.executable,
            "-c",
            f"from pathlib import Path; Path({str(marker)!r}).write_text('ran')",
        ],
        {"PATH": os.defpath, "HOME": str(tmp_path), "LANG": "C.UTF-8"},
        tmp_path,
        5,
        limits,
        tmp_path / "logs",
        lambda: False,
        started=registered,
    )
    assert status == "ok" and marker.read_text() == "ran"


def test_threaded_evaluator_heartbeats_through_concurrent_recovery(task, tmp_path):
    from conftest import edit_task, message

    from universal_evolve import engine
    from universal_evolve.recovery import open_run, recover

    edit_task(
        task,
        lambda config: (
            config["evaluate"].update(timeout="5s"),
            config.setdefault("evaluation", {}).update(claim_ttl="2s"),
            config["budget"].update(proposals=1),
        ),
    )
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(Path(result["run"]))
    packet = engine.ask(store)
    candidate = "def transform(values):\n    # EVOLVE-BLOCK-START\n    import time\n    time.sleep(3)\n    return [x*x for x in values]\n    # EVOLVE-BLOCK-END\n"

    def tell():
        worker = open_run(store.path)
        try:
            return engine.tell(worker, packet["id"], message=message(candidate))
        finally:
            worker.close()

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(tell)
            deadline = time.monotonic() + 15
            while not future.done() and time.monotonic() < deadline:
                recover(store)
                time.sleep(0.1)
            outcome = future.result(timeout=1)
        assert outcome["outcome"] == "admitted"
        state = store.read()
        assert state["claims"][outcome["candidate"]]["fence"] == 1
        assert sum(event["type"] == "claim_heartbeat" for event in store.events()) >= 2
        assert not any(event["type"] == "claim_reclaimed" for event in store.events())
    finally:
        store.close()
