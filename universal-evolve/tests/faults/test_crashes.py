"""Crashes at random times, I/O errors at every write, and concurrent starts (Phase 0.4).

After each fault the run must recover to a consistent record (S7): the state
equals a replay of the event log, the store invariants hold, every committed
candidate's content exists, and the run keeps working.
"""

import errno
import json
import multiprocessing
import os
import random
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import improved

from universal_evolve import engine, templates
from universal_evolve.errors import EvolveError
from universal_evolve.projector import replay, sync
from universal_evolve.recovery import open_run
from universal_evolve.store import check, view

WORKLOAD = r"""
import random
import sys
from pathlib import Path
from universal_evolve import engine
from universal_evolve.formats import dumps
from universal_evolve.recovery import open_run

store = open_run(Path(sys.argv[1]))
note = Path(sys.argv[2])
for index in range(10_000):
    state = store.read()["run"]
    if state["status"] != "active":
        break
    packet = engine.ask(store)
    seed = engine.candidate_files(store, "c-000001")["solution.py"]
    # Mostly new candidates (each evaluated), some duplicates.
    body = f"[x*x + {random.randrange(50)} * 0.01 for x in values]".encode()
    content = seed.replace(b"list(values)", body).decode()
    response = dumps({"summary": "w", "files": [{"path": "solution.py", "content": content}]}).encode()
    engine.tell(store, packet["id"], message=response, no_wait=index % 2 == 1)
    if index % 3 == 0:
        engine.note_add(store, note)
    if index % 2 == 1:
        engine.work(store)
"""


def consistent(path: Path):
    """Recover the run, check S7, and show it still works."""
    store = open_run(path)
    try:
        engine.work(store)
        sync(store, rebuild=True)
        state = store.read()
        assert state == replay(store.events())
        check(state)
        assert state["run"]["status"] != "failed", state["run"].get("stop_reason")
        for candidate in state["candidates"].values():
            assert (path / "candidates" / candidate["id"] / "files").is_dir()
        for launch in state["launches"].values():
            if launch["state"] == "finished" and launch.get("content_present", True):
                assert (path / "launches" / launch["id"]).is_dir()
        assert not any(path.glob("candidates/*.tmp"))
        return state
    finally:
        store.close()


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_random_kills_always_recover(task, tmp_path, seed):
    rng = random.Random(seed)
    result = engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        overrides=("budget.proposals=100000", "budget.evaluations=100000"),
    )
    path = Path(result["run"])
    note = tmp_path / "note.md"
    note.write_text("A note.\n")
    environment = {k: v for k, v in os.environ.items() if k != "ASTA_EVOLVE_FAULT"}
    for _ in range(4):
        child = subprocess.Popen(
            [sys.executable, "-c", WORKLOAD, str(path), str(note)],
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        time.sleep(rng.uniform(0.3, 2.5))
        if child.poll() is not None:
            pytest.fail(child.stderr.read().decode()[-2000:])
        # SIGKILL the whole session: the workload and any launch it started.
        os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        state = consistent(path)
    assert state["run"]["issued"] > 0
    # Killed launches leave read-only snapshots behind; the record stays deletable.
    shutil.rmtree(path)


class Disk:
    """Fails the n-th fsync with ENOSPC (or EIO): every durable write fsyncs."""

    def __init__(self, monkeypatch, failing, code):
        self.calls, self.failing, self.code = 0, failing, code
        self.real = os.fsync
        monkeypatch.setattr(os, "fsync", self)

    def __call__(self, fd):
        self.calls += 1
        if self.calls == self.failing:
            raise OSError(self.code, os.strerror(self.code))
        return self.real(fd)


def fresh_run(task, tmp_path, name):
    result = engine.start(task, tmp_path / name, work_root=tmp_path / f"work-{name}")
    return Path(result["run"])


def exited(path):
    """A command that hits an I/O error exits; model that for this process's claims."""
    store = open_run(path)
    try:
        with store.tx("simulated_exit") as state:
            for key, claim in view(state["claims"]):
                if (claim.get("owner") or {}).get("pid") == os.getpid():
                    state["claims"][key]["owner"]["start"] = "dead"
    finally:
        store.close()


def one_step(path):
    store = open_run(path)
    try:
        packet = engine.ask(store)
        engine.tell(store, packet["id"], message=improved(store, packet["id"]))
    finally:
        store.close()


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EIO])
def test_io_errors_at_every_durable_write_fail_closed(tmp_path, monkeypatch, code):
    task = tmp_path / "task"
    templates.init(task)
    # How many fsyncs one ask + tell makes; then fail each of them in turn.
    probe = fresh_run(task, tmp_path, "probe")
    with monkeypatch.context() as patch:
        disk = Disk(patch, 0, code)
        one_step(probe)
        total = disk.calls
    assert total > 10
    failures = 0
    for failing in range(1, total + 1, max(1, total // 25)):
        path = fresh_run(task, tmp_path, f"run-{failing}")
        with monkeypatch.context() as patch:
            Disk(patch, failing, code)
            try:
                one_step(path)
            except (OSError, EvolveError):
                failures += 1
                exited(path)
        state = consistent(path)
        # After the disk recovers, the run carries on.
        if state["run"]["status"] == "active":
            one_step(path)
        consistent(path)
    assert failures > 0


ENOSPC_SCRIPT = r"""
import json, os, sys
from pathlib import Path
from universal_evolve import engine
from universal_evolve.formats import dumps
from universal_evolve.recovery import open_run

small, run = Path(sys.argv[1]), Path(sys.argv[2])
ballast = small / "ballast"
with open(ballast, "wb") as stream:
    try:
        while True:
            stream.write(b"x" * 65536)
            stream.flush()
    except OSError:
        pass
# Leave a little room, so the run fills the disk part-way through a step.
os.truncate(ballast, max(0, ballast.stat().st_size - 1_500_000))
error = None
for index in range(2000):
    try:
        store = open_run(run)
        try:
            packet = engine.ask(store)
            seed = engine.candidate_files(store, "c-000001")["solution.py"]
            body = f"[x*x + {index} * 1e-6 for x in values]  # {'pad' * 2000}".encode()
            content = seed.replace(b"list(values)", body).decode()
            response = dumps({"summary": "fill", "files": [{"path": "solution.py", "content": content}]}).encode()
            engine.tell(store, packet["id"], message=response)
        finally:
            store.close()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        break
os.truncate(ballast, 0)
print(json.dumps({"error": error, "steps": index}))
"""


def test_a_full_disk_fails_closed_and_recovers(tmp_path):
    if not shutil.which("bwrap"):
        pytest.skip("needs bubblewrap for a size-limited tmpfs")
    task = tmp_path / "task"
    templates.init(task)
    # A tmpfs of 6 MiB over a directory that exists (/ itself is bound as is).
    small = tmp_path / "small"
    small.mkdir()
    script = tmp_path / "fill.py"
    script.write_text(ENOSPC_SCRIPT)
    check_script = tmp_path / "check.py"
    check_script.write_text(
        "import sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[2])\n"
        "from test_crashes import consistent\nprint(consistent(Path(sys.argv[1]))['run']['issued'])\n"
    )
    start = tmp_path / "start.py"
    start.write_text(
        "import sys\nfrom pathlib import Path\nfrom universal_evolve import engine\n"
        "engine.start(Path(sys.argv[1]), Path(sys.argv[2]), work_root=Path(sys.argv[3]),"
        " overrides=('budget.proposals=5000', 'budget.evaluations=20000'))\n"
    )
    here, tests = Path(__file__).parent, Path(__file__).parent.parent
    python = shlex.quote(sys.executable)
    command = " && ".join(
        [
            f"{python} {start} {task} {small}/run {small}/work",
            f"{python} {script} {small} {small}/run",
            f"PYTHONPATH={here}:{tests} {python} {check_script} {small}/run {here}",
        ]
    )
    result = subprocess.run(
        [
            "bwrap",
            "--dev-bind",
            "/",
            "/",
            "--size",
            str(6 * 1024**2),
            "--tmpfs",
            str(small),
            "--",
            "sh",
            "-c",
            command,
        ],
        capture_output=True,
        text=True,
        timeout=600,
        env={k: v for k, v in os.environ.items() if k != "ASTA_EVOLVE_FAULT"},
    )
    if result.returncode and "Creating new namespace failed" in result.stderr:
        pytest.skip("bubblewrap cannot create namespaces here")
    assert result.returncode == 0, result.stderr[-3000:]
    lines = result.stdout.strip().splitlines()
    filled = json.loads(lines[-2])
    assert filled["error"] and (
        "No space left" in filled["error"] or "disk is full" in filled["error"]
    ), filled
    assert int(lines[-1]) > 0


def start_process(task, destination, work, barrier, queue):
    barrier.wait()
    try:
        engine.start(Path(task), Path(destination), work_root=Path(work))
        queue.put("started")
    except EvolveError as error:
        queue.put(error.reason)


def test_concurrent_starts_on_one_path(task, tmp_path):
    context = multiprocessing.get_context("spawn")
    queue, barrier = context.Queue(), context.Barrier(4)
    destination = tmp_path / "run"
    processes = [
        context.Process(
            target=start_process,
            args=(
                str(task),
                str(destination),
                str(tmp_path / f"work-{i}"),
                barrier,
                queue,
            ),
        )
        for i in range(4)
    ]
    for process in processes:
        process.start()
    results = sorted(queue.get(timeout=60) for _ in processes)
    for process in processes:
        process.join(timeout=30)
    assert results == ["run_path_exists"] * 3 + ["started"]
    consistent(destination)


def open_and_work(path, barrier, queue):
    barrier.wait()
    try:
        store = open_run(Path(path))
        try:
            engine.work(store)
            queue.put("ok")
        finally:
            store.close()
    except Exception as error:  # report, so the parent sees it
        queue.put(repr(error))


def test_concurrent_first_opens_after_a_crash(task, tmp_path):
    """Several processes recover the same crashed run at once."""
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    path = Path(result["run"])
    store = open_run(path)
    packet = engine.ask(store)
    told = engine.tell(
        store, packet["id"], message=improved(store, packet["id"]), no_wait=True
    )
    key = told["candidate"]
    store.acquire(key)
    with store.tx("simulated_crash") as state:
        state["claims"][key]["owner"]["start"] = "dead"
    store.close()
    context = multiprocessing.get_context("spawn")
    queue, barrier = context.Queue(), context.Barrier(4)
    processes = [
        context.Process(target=open_and_work, args=(str(path), barrier, queue))
        for _ in range(4)
    ]
    for process in processes:
        process.start()
    results = [queue.get(timeout=60) for _ in processes]
    for process in processes:
        process.join(timeout=30)
    assert results == ["ok"] * 4
    state = consistent(path)
    assert state["packets"][packet["id"]]["outcome"] == "admitted"
