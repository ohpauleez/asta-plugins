import multiprocessing
from pathlib import Path

from conftest import message

from universal_evolve import engine
from universal_evolve.errors import EvolveError
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run
from universal_evolve.store import apply_event, check, empty_state


def ask_process(path, queue):
    store = open_run(Path(path))
    try:
        queue.put((0, engine.ask(store)["id"]))
    except EvolveError as error:
        queue.put((error.code, error.reason))
    finally:
        store.close()


def tell_process(path, packet, response, queue):
    store = open_run(Path(path))
    try:
        queue.put((0, engine.tell(store, packet, message=response, no_wait=True)))
    except EvolveError as error:
        queue.put((error.code, error.reason))
    finally:
        store.close()


def work_process(path, queue):
    store = open_run(Path(path))
    try:
        queue.put((0, engine.work(store)))
    except EvolveError as error:
        queue.put((error.code, error.reason))
    finally:
        store.close()


def execute_processes(function, arguments):
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    processes = [
        context.Process(target=function, args=(*argument, queue))
        for argument in arguments
    ]
    for process in processes:
        process.start()
    results = [queue.get(timeout=30) for _ in processes]
    for process in processes:
        process.join(timeout=30)
        assert process.exitcode == 0
    queue.close()
    return results


def test_ask_storm_never_overspends(task, tmp_path):
    engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        overrides=("budget.proposals=2", "budget.max_active_packets=2"),
    )
    results = execute_processes(ask_process, [(str(tmp_path / "run"),)] * 8)
    assert sum(code == 0 for code, _ in results) == 2
    assert all(code in {0, 4} for code, _ in results)
    store = open_run(tmp_path / "run")
    try:
        assert store.read()["run"]["issued"] == 2
        state = empty_state()
        for event in store.events():
            apply_event(state, event)
            check(state)
        assert state == store.read()
    finally:
        store.close()


def test_duplicate_tell_and_worker_storm_commit_once(started):
    packet = engine.ask(started)
    seed = engine.candidate_files(started, "c-000001")["solution.py"]
    response = message(seed.replace(b"list(values)", b"[x*x for x in values]").decode())
    results = execute_processes(
        tell_process, [(str(started.path), packet["id"], response)] * 4
    )
    assert sum(code == 0 for code, _ in results) == 1
    assert all(code in {0, 9} for code, _ in results)
    execute_processes(work_process, [(str(started.path),)] * 3)
    state = started.read()
    assert state["run"]["launched"] == 2  # one seed and one child
    assert len(state["candidates"]) == 2
    assert state["packets"][packet["id"]]["outcome"] == "admitted"
    assert replay(started.events()) == state
    check(state)
