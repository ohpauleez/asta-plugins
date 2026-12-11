"""Deadlines with real processes (Phase 0.5, L2/L3): stops, stale workers, containers.

- A stop during a hung launch cancels it within ``stop_grace`` plus polling.
- A worker frozen with SIGSTOP loses its claim after ``claim_ttl``, and its launch
  is killed; once resumed, it cannot commit (fencing).
- A container left running by a killed engine is killed on recovery, by its
  name, which is unique to the run and launch.
"""

import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
from conftest import edit_task, message

from universal_evolve import engine, templates, validation
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run, recover
from universal_evolve.store import check

ROOT = Path(__file__).resolve().parents[1]
HUNG = "def transform(values):\n    # EVOLVE-BLOCK-START\n    while True:\n        pass\n    # EVOLVE-BLOCK-END\n"
WORK = r"""
import sys
from pathlib import Path
from universal_evolve import engine
from universal_evolve.recovery import open_run
store = open_run(Path(sys.argv[1]))
try:
    print(engine.work(store), flush=True)
except Exception as error:
    print(type(error).__name__, error, flush=True)
    raise SystemExit(7)
"""
PYTHON_IMAGE = "docker.io/library/python:3.12-slim@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217"


def hung_submission(task, tmp_path, **budget):
    edit_task(
        task,
        lambda c: (
            c["evaluate"].update(timeout="120s", infra_retries=0),
            c["budget"].update(budget),
            c.setdefault("evaluation", {}).update(claim_ttl="3s"),
        ),
    )
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(Path(result["run"]))
    packet = engine.ask(store)
    told = engine.tell(store, packet["id"], message=message(HUNG), no_wait=True)
    return store, packet["id"], told["candidate"]


def spawn_worker(path):
    return subprocess.Popen(
        [sys.executable, "-c", WORK, str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "ASTA_EVOLVE_FAULT"},
    )


def wait_for(predicate, timeout, interval=0.1):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def running_launch(store, candidate):
    """A launch of the candidate whose process is registered."""
    return any(
        launch["candidate"] == candidate
        and launch["state"] == "running"
        and launch.get("process")
        for launch in store.read()["launches"].values()
    )


def alive(pid):
    """Running, not merely unreaped: a killed child of a frozen parent stays a zombie."""
    try:
        status = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return status.rsplit(")", 1)[1].split()[0] != "Z"


def test_stop_cancels_a_hung_launch_within_the_grace_period(task, tmp_path):
    store, pid, candidate = hung_submission(task, tmp_path, stop_grace="2s")
    worker = spawn_worker(store.path)
    try:
        assert wait_for(lambda: running_launch(store, candidate), 15)
        launch = next(
            row
            for row in store.read()["launches"].values()
            if row["candidate"] == candidate
        )
        child = launch["process"]["pid"]
        stopped_at = time.monotonic()
        engine.stop(store)
        # L3: the worker sees the cancellation at its next poll after the grace period.
        assert wait_for(lambda: worker.poll() is not None, 2 + 5)
        elapsed = time.monotonic() - stopped_at
        recover(store)
        state = store.read()
        assert state["packets"][pid]["outcome"] in {"cancelled", "error"}
        assert state["launches"][launch["id"]]["outcome"] == "cancelled"
        assert wait_for(lambda: not alive(child), 3)
        assert elapsed < 7, elapsed
        assert state["run"]["status"] == "stopped"
        assert state == replay(store.events())
        check(state)
    finally:
        if worker.poll() is None:
            worker.kill()
        store.close()


def test_a_frozen_worker_loses_its_claim_and_cannot_commit(task, tmp_path):
    store, pid, candidate = hung_submission(task, tmp_path)
    # The first worker evaluates the hung candidate and is then frozen.
    worker = spawn_worker(store.path)
    try:
        assert wait_for(lambda: running_launch(store, candidate), 15)
        first = next(
            row
            for row in store.read()["launches"].values()
            if row["candidate"] == candidate
        )
        fence = store.read()["claims"][candidate]["fence"]
        os.kill(worker.pid, signal.SIGSTOP)
        # Its heartbeats stop; after claim_ttl (3 s) recovery reclaims the claim
        # and kills the launch it left running.
        assert wait_for(
            lambda: (
                recover(store),
                store.read()["claims"][candidate]["fence"] > fence,
            )[1],
            3 + 6,
            0.5,
        )
        assert wait_for(lambda: not alive(first["process"]["pid"]), 3)
        reclaimed = store.read()["launches"][first["id"]]
        assert (reclaimed["outcome"], reclaimed["outcome_reason"]) == (
            "cancelled",
            "reclaimed",
        )
        # Resumed, the stale worker finds its fence gone and commits nothing.
        os.kill(worker.pid, signal.SIGCONT)
        worker.wait(timeout=15)
        state = store.read()
        assert state["launches"][first["id"]] == reclaimed
        assert state["claims"][candidate]["fence"] > fence
        assert state == replay(store.events())
        check(state)
        recover(store)
        assert list((store.path / "orphans").iterdir())
    finally:
        if worker.poll() is None:
            os.kill(worker.pid, signal.SIGCONT)
            worker.kill()
        store.close()
    # The killed launch's read-only staging tree is now an orphan; it is deletable.
    import shutil

    shutil.rmtree(tmp_path / "run")


def podman_ready():
    if not __import__("shutil").which("podman"):
        return False
    probe = subprocess.run(
        ["podman", "image", "exists", PYTHON_IMAGE.split("@")[0]],
        capture_output=True,
        check=False,
        timeout=60,
    )
    return probe.returncode == 0


@pytest.fixture
def container_task(monkeypatch):
    """A python-function task that runs contained in Podman, under the repository.

    Podman's service may not see this process's /tmp, so everything lives in
    ``.scratch/`` (ignored by git).
    """
    if not podman_ready():
        pytest.skip("Podman (and the pinned python:3.12-slim image) is unavailable")
    scratch = ROOT / ".scratch"
    scratch.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="containers-", dir=scratch))
    monkeypatch.setattr(tempfile, "tempdir", str(directory))
    task = directory / "task"
    templates.init(task)
    edit_task(
        task,
        lambda c: (
            c.setdefault("evaluation", {}).update(
                profile="contained", runtime="podman"
            ),
            c["evaluate"].update(container={"image": PYTHON_IMAGE}),
            c["final"].update(container={"image": PYTHON_IMAGE}),
        ),
    )
    yield task
    import shutil

    shutil.rmtree(directory, ignore_errors=True)


def test_podman_runs_the_scaffold_and_blocks_the_attacks(container_task):
    record = validation.validate(
        container_task,
        negatives=[container_task / "negative"],
        adversarial=True,
        overrides=('evaluate.timeout="20s"',),
    )
    failed = [c for c in record["checks"] if not c["passed"]]
    assert record["passed"], failed
    attacks = {c["attack"] for c in record["checks"] if c["kind"] == "adversarial"}
    assert len(attacks) == 6


def containers(label):
    listed = subprocess.run(
        ["podman", "ps", "-a", "--filter", f"label={label}", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    return listed.stdout.split()


def test_recovery_kills_an_orphaned_container(container_task):
    work = container_task.parent
    edit_task(
        container_task,
        lambda c: (
            c["evaluate"].update(timeout="300s", infra_retries=0),
            c["evaluation"].update(claim_ttl="3s"),
        ),
    )
    result = engine.start(
        container_task,
        work / "run",
        work_root=work / "packets",
        allow_project_work_root=True,
    )
    store = open_run(Path(result["run"]))
    try:
        packet = engine.ask(store)
        told = engine.tell(store, packet["id"], message=message(HUNG), no_wait=True)
        label = f"universal-evolve.run={store.read()['run']['id']}"
        worker = spawn_worker(store.path)
        assert wait_for(lambda: bool(containers(label)), 60, 0.5)
        # The engine dies; with a remote Podman service, the container lives on.
        worker.kill()
        worker.wait()
        assert containers(label)
        assert wait_for(lambda: (recover(store), not containers(label))[1], 3 + 30, 1)
        state = store.read()
        launches = [
            row
            for row in state["launches"].values()
            if row["candidate"] == told["candidate"]
        ]
        assert launches[0]["outcome_reason"] == "reclaimed"
        check(state)
    finally:
        store.close()
