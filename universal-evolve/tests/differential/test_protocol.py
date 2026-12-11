"""Generated histories: the reference model against actual Store transactions.

SQLite is in-memory *only in this differential test* to keep the CI bound cheap.
WAL/fsync/crash behaviour is tested independently in tests/faults.

Every operation runs against both the model and the store, and then the two must
agree on acceptance, budgets, run status, packet outcomes and claim fences. The
store is never reset between steps, so draining, stopping, extending and
reclaiming are all exercised, and stale commits are attempted against the
store's own fence check.
"""

import importlib.util
import os
import sqlite3
import sys
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    rule,
    run_state_machine_as_test,
)

from universal_evolve import store as implementation
from universal_evolve.errors import EvolveError
from universal_evolve.formats import clone
from universal_evolve.recovery import cancel_claim
from universal_evolve.store import (
    Store,
    extend_limits,
    finish_reclaim,
    maintenance,
    packet_outcome,
    reclaim,
    request_stop,
)

spec = importlib.util.spec_from_file_location(
    "reference_protocol", Path(__file__).parents[2] / "model/protocol.py"
)
# dataclasses resolves annotations through sys.modules.
reference = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = reference
spec.loader.exec_module(reference)

OPERATIONS = [
    "ask",
    "inject",
    "tick",
    "renew",
    "abandon",
    "claim",
    "acquire",
    "crash",
    "launch",
    "retry",
    "finish",
    "commit",
    "stale_commit",
    "recover",
    "stop",
    "extend",
]
# Repeating the operations that build up state makes deep histories (budgets
# used up by retries, reclaims after crashes) far more likely.
WEIGHTED = [*OPERATIONS, "ask", "claim", "claim", "launch", "retry", "retry", "commit"]


def concrete(store, operation, slot, clock):
    pid = f"p-{slot:06d}"
    if operation in {"ask", "inject"}:
        store.issue_packet(
            {
                "id": pid,
                "state": "leased" if operation == "ask" else "submitted",
                "operator": operation,
                "outcome": None,
                "lease_epoch": clock + reference.LEASE,
                "attempts": 0,
            }
        )
    elif operation == "tick":
        with store.tx("tick") as state:
            maintenance(state, clock + 1)
    elif operation == "renew":
        store.renew_packet(pid, f"{reference.LEASE}s")
    elif operation == "abandon":
        store.abandon_packet(pid)
    elif operation == "claim":
        with store.tx("claim") as state:
            packet = state["packets"].get(pid)
            if (
                not packet
                or packet["outcome"] is not None
                or pid in state["claims"]
                or state["run"]["status"] not in {"active", "draining", "stopping"}
                or packet["state"]
                != ("submitted" if packet["operator"] == "inject" else "leased")
                or packet.get("candidate")
            ):
                raise EvolveError("not_claimable")
            packet.update(state="submitted", candidate=pid)
            state["candidates"][pid] = {
                "id": pid,
                "packet": pid,
                "identity": pid,
                "outcome": None,
                "seq_created": 0,
            }
            store.claim_or_resolve(state, packet, pid)
            maintenance(state)
    elif operation == "acquire":
        if pid not in store.read()["claims"] or store.acquire(pid) is None:
            raise EvolveError("not_acquirable")
    elif operation == "crash":
        with store.tx("crash") as state:
            claim = state["claims"].get(pid)
            if (
                not claim
                or claim["state"] != "claimed"
                or not claim.get("owner")
                or claim["owner"]["start"] == "dead"
            ):
                raise EvolveError("not_running")
            claim["owner"]["start"] = "dead"
    elif operation in {"launch", "retry"}:
        claim = store.read()["claims"].get(pid)
        if (
            not claim
            or claim["state"] != "claimed"
            or (operation == "launch" and claim["reserved"] == 0)
        ):
            raise EvolveError("not_launchable")
        if (
            store.start_launch(
                pid, claim["fence"], "main", 0, int(operation == "retry")
            )
            is None
        ):
            raise EvolveError("workers_full")
    elif operation == "finish":
        lid = f"l-{slot:06d}"
        launch = store.read()["launches"].get(lid)
        if not launch or launch["state"] != "running":
            raise EvolveError("not_running")
        store.finish_launch(
            launch["claim"], launch["fence"], lid, {"outcome": "ok-valid", "result": {}}
        )
    elif operation in {"commit", "stale_commit"}:
        with store.tx("commit") as state:
            claim = state["claims"].get(pid)
            if not claim or any(
                launch["state"] == "running" and launch["claim"] == pid
                for launch in state["launches"].values()
            ):
                raise EvolveError("launch_running")
            fence = claim["fence"] if operation == "commit" else claim["fence"] - 1
            store.release_claim(state, pid, fence)
            packet_outcome(state, state["packets"][pid], "rejected")
            maintenance(state)
    elif operation == "recover":
        with store.tx("recovery_checked") as state:
            maintenance(state)
            kills, taken = reclaim(state)
        if taken:
            with store.tx("claim_reclaimed") as state:
                finish_reclaim(state, kills, taken, cancel_claim)
                maintenance(state)
    elif operation == "stop":
        with store.tx("operator_stop") as state:
            if state["run"]["status"] not in {"active", "draining", "stopping"}:
                raise EvolveError("invalid_run_state", 10)
            request_stop(state, "operator")
            maintenance(state)
    elif operation == "extend":
        with store.tx("budget_extended") as state:
            budget = state["run"]["config"]["budget"]
            extend_limits(state, {"proposals": budget["proposals"] + 1})


def task_config():
    from universal_evolve.config import normalize

    return normalize(
        {
            "schema": "universal-evolve/task/1",
            "task": {
                "name": "model",
                "description": "task.md",
                "objective": "maximize",
            },
            "candidate": {
                "kind": "file",
                "root": "seed",
                "paths": ["x.py"],
                "language": "python",
            },
            "evaluate": {
                "command": ["python3"],
                "inputs": ["evaluator.py"],
                "timeout": "1s",
                "workers": 2,
            },
            "evaluation": {"claim_ttl": "1000s"},
            "budget": {
                "proposals": 2,
                "evaluations": 3,
                "max_active_packets": 2,
                "stop_grace": f"{reference.GRACE}s",
            },
        }
    )


def compare(state, model, history):
    run = state["run"]
    assert run["issued"] == model.issued, history
    assert run["launched"] == model.launched, history
    assert run["config"]["budget"]["proposals"] == model.proposals, history
    assert sum(c["reserved"] for c in state["claims"].values()) == model.reserved
    assert run["status"] == model.status, history
    assert {pid: p["outcome"] for pid, p in state["packets"].items()} == {
        pid: p["outcome"] for pid, p in model.packets.items()
    }, history
    assert {
        pid: (c["fence"], c["state"], c["reserved"])
        for pid, c in state["claims"].items()
    } == {
        pid: (c["fence"], c["state"], c["reserved"]) for pid, c in model.claims.items()
    }, history


def memory_store():
    # Construct the exact production Store schema and transaction implementation;
    # replace only its filesystem connection for this abstract kernel test.
    with pytest.MonkeyPatch.context() as monkeypatch:
        connect = sqlite3.connect
        monkeypatch.setattr(
            implementation.sqlite3,
            "connect",
            lambda *a, **k: connect(":memory:", isolation_level=None),
        )
        return Store(Path("."), create=True)


class Histories(RuleBasedStateMachine):
    """One generated history per example; targets are drawn from what exists."""

    def __init__(self):
        super().__init__()
        self.store = memory_store()
        self.model = None
        self.history = []

    @initialize(
        proposals=st.integers(1, 3),
        evaluations=st.integers(1, 4),
        workers=st.integers(1, 2),
        max_active=st.integers(1, 3),
    )
    def budgets(self, proposals, evaluations, workers, max_active):
        self.model = reference.Protocol(
            proposals=proposals,
            evaluations=evaluations,
            workers=workers,
            max_active=max_active,
        )
        config = clone(CONFIG)
        config["budget"].update(
            proposals=proposals,
            evaluations=evaluations,
            max_active_packets=max_active,
        )
        config["evaluate"]["workers"] = workers
        with self.store.tx("model_start") as state:
            state["run"] = {
                "config": config,
                "status": "active",
                "started_epoch": 0,
                "issued": 0,
                "launched": 0,
                "final_launched": 0,
                "observed_cost": 0,
                "stagnation": 0,
                "sequences": {},
            }

    def teardown(self):
        self.store.close()

    def _slot(self, operation, data):
        if operation == "finish":
            known = sorted(int(lid[2:]) for lid in self.model.launches)
        elif operation in {"ask", "inject"}:
            known = []
        else:
            known = sorted(int(pid[2:]) for pid in self.model.packets)
        if known and data.draw(st.integers(0, 4), label="pick") > 0:
            return data.draw(st.sampled_from(known), label="slot")
        return data.draw(st.integers(0, 3), label="slot")

    @rule(operation=st.sampled_from(WEIGHTED), data=st.data())
    def step(self, operation, data):
        slot = self._slot(operation, data)
        self.history.append((operation, slot))
        model = self.model
        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(implementation, "now", lambda: model.clock)
            try:
                proposed, expected = model.apply(operation, slot), True
            except reference.Rejected:
                proposed, expected = model, False
            try:
                concrete(self.store, operation, slot, model.clock)
                actual = True
            except EvolveError:
                actual = False
            assert actual == expected, self.history
        self.model = model = proposed
        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(implementation, "now", lambda: model.clock)
            # Every command begins with maintenance at the current time.
            with self.store.tx("model_maintenance") as state:
                maintenance(state, model.clock)
        compare(self.store.read(), model, self.history)


CONFIG = task_config()


def test_histories():
    run_state_machine_as_test(
        Histories,
        settings=settings(
            max_examples=int(os.environ.get("UE_MODEL_HISTORIES", "10000")),
            stateful_step_count=30,
            deadline=None,
            suppress_health_check=[HealthCheck.too_slow],
        ),
    )
