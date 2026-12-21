import fcntl
import os
import shutil
import signal
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from .evaluation import writable
from .formats import fault, now
from .store import (
    alive,
    finish_reclaim,
    maintenance,
    packet_outcome,
    reclaim,
    usage,
    view,
)

# A graceful worker forwards SIGTERM to Headless, whose SDK waits 2 s before it
# escalates; killing the worker sooner would orphan Headless's process group.
GRACEFUL_SECONDS = 5


@contextmanager
def publication(store, *, exclusive=False):
    with (store.path / "publication.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield


@contextmanager
def decisions(store):
    """Serialize logical issuance / notes, not evaluator work or SQLite reads."""
    with (store.path / "decision.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def kill_record(record):
    if not record:
        return
    if record.get("graceful") and alive(record):
        try:
            os.killpg(record["pid"], signal.SIGTERM)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + GRACEFUL_SECONDS
        while alive(record) and time.monotonic() < deadline:
            time.sleep(0.05)
    container = record.get("container")
    if container:
        binary, name = container
        for action in ("kill", "rm"):
            try:
                subprocess.run(
                    [binary, action, *(["-f"] if action == "rm" else []), name],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
    if record.get("scope"):
        subprocess.run(
            ["systemctl", "--user", "kill", "--signal=KILL", record["scope"]],
            capture_output=True,
            timeout=5,
            check=False,
        )
    if alive(record):
        try:
            os.killpg(record["pid"], signal.SIGKILL)
        except ProcessLookupError:
            pass


def cancel_claim(state, key, reason):
    claim = state["claims"][key]
    claim.update(state="committed", reserved=0, owner=None, orphaned=False)
    if claim["final_attempt"]:
        attempt = state["finals"][claim["final_attempt"]]
        for item in attempt["candidates"]:
            if item["id"] == claim["candidate"]:
                item["final"] = {
                    "outcome": "cancelled",
                    "valid": False,
                    "score": None,
                    "metrics": {},
                    "launches": [],
                }
        return
    candidate = state["candidates"][claim["candidate"]]
    if candidate["outcome"] is None:
        candidate.update(
            outcome="cancelled",
            outcome_reason=reason,
            valid=False,
            fitness=None,
            score=None,
        )
        if candidate["packet"]:
            packet_outcome(
                state, state["packets"][candidate["packet"]], "cancelled", reason
            )


def recover(store):
    """Never delete another process's in-flight staging directories.

    Publication uses a shared flock from content creation through row commit.
    Recovery takes the exclusive side. Running launch staging is additionally
    protected by its live claim, because it may live for minutes.
    """
    with publication(store, exclusive=True):
        with store.tx("recovery_checked") as state:
            maintenance(state)
            if not state["run"]:
                return
            for pid, packet in view(state["packets"]):
                if (
                    packet["state"] == "submitted"
                    and not packet.get("candidate")
                    and not alive(packet.get("submission_owner"))
                ):
                    packet_outcome(
                        state, state["packets"][pid], "error", "injection_interrupted"
                    )
            attempt_kills = []
            for aid, attempt in view(state["attempts"]):
                packet = state["packets"].get(attempt["packet"])
                if attempt["state"] == "running" and (
                    not alive(attempt.get("owner"))
                    or packet is not None
                    and packet["state"] != "leased"
                    or packet is None
                    and state["run"]["status"] in {"stopped", "sealed", "failed"}
                ):
                    attempt_kills.append(attempt.get("process"))
                    state["attempts"][aid].update(
                        state="finished", outcome="cancelled", content_present=False
                    )
                    # A literature search reports no per-call price: an interrupted
                    # one is effort, never unknown cost. A model call may have spent.
                    record = (
                        {
                            "schema": "universal-evolve/usage/1",
                            "usage_status": "not_applicable",
                            "raw": {
                                "service": attempt.get("service"),
                                "calls": 1,
                                "results": None,
                            },
                        }
                        if attempt.get("kind") == "literature"
                        else {
                            "schema": "universal-evolve/usage/1",
                            "usage_status": "missing",
                        }
                    )
                    identifiers = usage(
                        state,
                        [record],
                        {"attempt": aid, "packet": attempt["packet"]},
                    )
                    state["attempts"][aid]["usage"] = identifiers
            self_check_kills = []
            active_checks = dict(state["run"].get("self_checks") or {})
            for cid, entry in list(active_checks.items()):
                if not alive(entry.get("owner")) or state["run"]["status"] in {
                    "stopping",
                    "stopped",
                    "sealed",
                    "failed",
                }:
                    self_check_kills.append(entry.get("process"))
                    active_checks.pop(cid, None)
            if active_checks != (state["run"].get("self_checks") or {}):
                state["run"]["self_checks"] = active_checks
            kills, taken = reclaim(state)
        for record in attempt_kills:
            kill_record(record)
        for record in self_check_kills:
            kill_record(record)
        for _, record in kills:
            kill_record(record)
        if taken:
            fault("during_reclaim")
            with store.tx("claim_reclaimed", {"claims": taken}) as state:
                finish_reclaim(state, kills, taken, cancel_claim)
                maintenance(state)
        state = store.read()
        orphan_root = store.path / "orphans"
        for collection, prefix in (("candidates", "c-"), ("launches", "l-")):
            folder = store.path / collection
            if not folder.exists():
                continue
            for entry in folder.iterdir():
                identifier = entry.name.removesuffix(".tmp")
                if not identifier.startswith(prefix):
                    continue
                row = state[collection].get(identifier)
                if collection == "launches" and row and row["state"] == "running":
                    continue
                if row and not entry.name.endswith(".tmp"):
                    continue
                orphan_root.mkdir(exist_ok=True)
                destination = orphan_root / entry.name
                if destination.exists():
                    destination = orphan_root / (entry.name + "." + str(now()))
                # A launch killed mid-way leaves read-only snapshots and task
                # views; restore write access so the record stays deletable.
                if entry.is_dir() and not entry.is_symlink():
                    writable(entry)
                shutil.move(str(entry), destination)
        missing = [
            c["id"]
            for c in state["candidates"].values()
            if not (store.path / "candidates" / c["id"] / "files").is_dir()
        ]
        missing += [
            launch["id"]
            for launch in state["launches"].values()
            if launch["state"] == "finished"
            and launch.get("content_present", True)
            and not (store.path / "launches" / launch["id"]).is_dir()
        ]
        if missing and state["run"]["status"] != "failed":
            with store.tx("failed", {"missing": missing}) as state:
                state["run"].update(status="failed", stop_reason="content_missing")


def open_run(path: Path):
    from .projector import sync
    from .store import Store

    store = Store(path)
    try:
        recover(store)
        sync(store)
        return store
    except BaseException:
        store.close()
        raise
