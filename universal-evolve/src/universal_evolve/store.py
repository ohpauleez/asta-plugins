"""Short SQLite transactions over event-sourced documents, with fenced claims.

External work is deliberately absent from this module. Every committed
transaction appends one event whose ``changes`` is a field-level patch of the
documents it changed, plus any domain events it emitted. Replaying the patches
reproduces the store. Each ``Store`` keeps a cached state and brings it up to
date by applying only the events committed since it last looked, so the cost of
a transaction does not grow with the length of the event log.
"""

import json
import os
import socket
import sqlite3
from collections.abc import MutableMapping
from contextlib import contextmanager
from pathlib import Path

from .config import plan_size
from .errors import EvolveError, FenceLost
from .formats import clone, duration, fault, now, store_dumps, timestamp

COLLECTIONS = (
    "packets",
    "candidates",
    "claims",
    "launches",
    "notes",
    "products",
    "finals",
    "usage",
    "attempts",
)
# Limits drain a run: no new packets, but leases and evaluations finish normally.
DRAIN_REASONS = frozenset({"proposals", "evaluations", "wall", "stagnation", "target"})
# Reasons a stopped run can be reactivated from, by raising the matching limit.
EXTENDABLE = frozenset({"proposals", "evaluations", "wall", "stagnation", "cost_usd"})
LIMIT_REASONS = DRAIN_REASONS | EXTENDABLE
_MISSING = object()


def owner() -> dict:
    return {
        "host": socket.gethostname(),
        "pid": os.getpid(),
        "start": process_start(os.getpid()),
    }


def process_start(pid: int) -> str | None:
    try:
        # comm can contain spaces and parentheses; fields after its final ')'.
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def alive(who: dict | None) -> bool:
    if not who:
        return False
    if who["host"] != socket.gethostname():
        return True
    return who["start"] is not None and process_start(who["pid"]) == who["start"]


def empty_state():
    return {"run": {}, **{name: {} for name in COLLECTIONS}}


class Documents(MutableMapping):
    """One collection inside a transaction: copy-on-write over the cached state.

    Reading a document by key (or iterating with ``values``/``items``) hands out
    a private copy that the transaction may change; ``view`` reads the cached
    documents without copying, for scans that change nothing. Only copied and
    new documents are compared at commit, so a transaction costs what it
    touches, not the size of the run.
    """

    def __init__(self, base: dict):
        self.base = base
        self.own = {}

    def __getitem__(self, key):
        if key not in self.own:
            self.own[key] = clone(self.base[key])
        return self.own[key]

    def __setitem__(self, key, value):
        self.own[key] = value

    def __delitem__(self, key):
        raise EvolveError("store_invariant: documents_are_never_deleted", 1)

    def __contains__(self, key):
        return key in self.own or key in self.base

    def __iter__(self):
        yield from self.base
        yield from (key for key in self.own if key not in self.base)

    def __len__(self):
        return len(self.base) + sum(key not in self.base for key in self.own)

    def view(self):
        """Current documents, uncopied. Callers must not change them."""
        for key in self:
            yield key, self.own[key] if key in self.own else self.base[key]


def view(documents) -> list:
    """(key, document) pairs to read without copying, in a transaction or not."""
    if isinstance(documents, Documents):
        return list(documents.view())
    return list(documents.items())


def values(documents) -> list:
    return [document for _, document in view(documents)]


def emit(state: dict, kind: str, data: dict):
    """Record a domain event alongside the transaction's own event."""
    state.setdefault("_emit", []).append((kind, data))


def reserved(state: dict) -> int:
    return sum(c["reserved"] for c in values(state["claims"]))


def leased(state: dict) -> int:
    return sum(p["state"] == "leased" for p in values(state["packets"]))


def remaining_evaluations(state: dict) -> int:
    run = state["run"]
    return run["config"]["budget"]["evaluations"] - run["launched"] - reserved(state)


def running(state: dict) -> int:
    return sum(launch["state"] == "running" for launch in values(state["launches"]))


def check(state: dict):
    run = state["run"]
    if not run:
        return
    budget = run["config"]["budget"]
    claims, packets, launches = (
        values(state[name]) for name in ("claims", "packets", "launches")
    )

    def ensure(condition, reason):
        if not condition:
            raise EvolveError("store_invariant: " + reason, 1)

    ensure(0 <= run["issued"] <= budget["proposals"], "B1")
    ensure(
        0 <= run["launched"]
        and run["launched"] + sum(c["reserved"] for c in claims)
        <= budget["evaluations"],
        "B2",
    )
    ensure(0 <= run["final_launched"] <= budget["final_evaluations"], "B3")
    ensure(
        all(
            0 <= p.get("attempts", 0) <= budget["attempts_per_packet"] for p in packets
        ),
        "B4",
    )
    ensure(
        sum(p["state"] == "leased" for p in packets) <= budget["max_active_packets"],
        "B5",
    )
    ensure(
        sum(launch["state"] == "running" for launch in launches)
        <= run["config"]["evaluate"]["workers"],
        "B6",
    )
    ensure(all(c["reserved"] >= 0 for c in claims), "negative_reservation")
    ensure(
        run["launched"] == sum(not launch.get("final_attempt") for launch in launches),
        "launch_accounting",
    )
    ensure(
        run["final_launched"]
        == sum(bool(launch.get("final_attempt")) for launch in launches),
        "final_launch_accounting",
    )


def _diff(old: dict, new: dict):
    changed = {k: v for k, v in new.items() if old.get(k, _MISSING) != v}
    removed = [k for k in old if k not in new]
    patch = {}
    if changed:
        patch["set"] = changed
    if removed:
        patch["unset"] = removed
    return patch or None


def changes(old: dict, new: dict) -> dict:
    """A field-level patch: whole documents only when they are new."""
    patch = {}
    if old["run"] != new["run"]:
        patch["run"] = _diff(old["run"], new["run"])
    for collection in COLLECTIONS:
        before, after = old[collection], new[collection]
        # In a transaction only copied or added documents can differ.
        touched = after.own if isinstance(after, Documents) else after
        if not isinstance(after, Documents) and before.keys() - after.keys():
            raise EvolveError("store_invariant: documents_are_never_deleted", 1)
        updates = {}
        for key, value in touched.items():
            previous = before.get(key)
            if previous is None:
                updates[key] = {"new": value}
            elif previous != value:
                updates[key] = _diff(previous, value)
        if updates:
            patch[collection] = updates
    return patch


def _apply(document, patch):
    if "new" in patch:
        return clone(patch["new"])
    for key, value in patch.get("set", {}).items():
        document[key] = value
    for key in patch.get("unset", ()):
        document.pop(key, None)
    return document


def apply_event(state: dict, event: dict):
    patch = event["data"].get("changes")
    if not patch:
        return state
    if "run" in patch:
        state["run"] = _apply(state["run"], patch["run"])
    for collection in COLLECTIONS:
        documents = state[collection]
        for key, item in patch.get(collection, {}).items():
            documents[key] = _apply(documents.get(key), item)
    return state


def next_id(state: dict, prefix: str) -> str:
    counters = state["run"].setdefault("sequences", {})
    counters[prefix] = counters.get(prefix, 0) + 1
    return f"{prefix}-{counters[prefix]:06d}"


def packet_outcome(state: dict, packet: dict, outcome: str, reason=None):
    if packet.get("outcome") is not None:
        raise EvolveError("terminal_packet_cannot_change", 10)
    packet.update(
        state="terminal", outcome=outcome, outcome_reason=reason, finished=timestamp()
    )
    state["run"]["stagnation"] = (
        0 if packet.get("improved_best") else state["run"]["stagnation"] + 1
    )
    emit(
        state,
        "packet_resolved",
        {"packet": packet["id"], "outcome": outcome, "reason": reason},
    )
    if state["run"]["config"]["search"].get("bandit") == "ucb":
        from .techniques import reward

        reward(state, packet)


def request_drain(state: dict, reason: str):
    """A limit was reached: issue nothing new, let work in progress finish."""
    run = state["run"]
    if run["status"] in {"active", "created"}:
        run.update(status="draining", stop_reason=reason)
        emit(state, "drain_started", {"reason": reason})


def request_stop(state: dict, reason: str):
    """Stop: leases and evaluations get ``stop_grace``, then are cancelled."""
    run = state["run"]
    if run["status"] in {"active", "created", "draining"}:
        run.update(status="stopping", stop_reason=reason, stop_at=now())
        emit(state, "stop_requested", {"reason": reason})


def refuse_unless_active(run: dict):
    if run["status"] == "active":
        return
    reason = run.get("stop_reason")
    if run["status"] in {"draining", "stopping", "stopped"} and reason in LIMIT_REASONS:
        raise EvolveError(reason + "_limit", 4)
    raise EvolveError("run_" + run["status"], 10)


def extend_limits(state: dict, limits: dict):
    """Raise limits; a run drained or stopped by a raised limit becomes active."""
    run = state["run"]
    reason = run.get("stop_reason")
    if run["status"] not in {"active", "draining", "stopped"} or (
        run["status"] != "active" and reason not in EXTENDABLE
    ):
        raise EvolveError("run_not_extendable", 10)
    budget = run["config"]["budget"]
    previous = clone(budget)
    for key, value in limits.items():
        if key not in previous:
            raise EvolveError("limits_must_increase")
        lower = (
            duration(value) < duration(previous[key])
            if key == "wall"
            else value < previous[key]
        )
        if lower:
            raise EvolveError("limits_must_increase")
        budget[key] = value
    if budget == previous:
        raise EvolveError("no_limit_increased")
    if run["status"] != "active":
        if reason not in limits:
            raise EvolveError("exhausted_limit_not_raised")
        higher = (
            duration(limits[reason]) > duration(previous[reason])
            if reason == "wall"
            else limits[reason] > previous[reason]
        )
        if not higher:
            raise EvolveError("exhausted_limit_not_raised")
        run.update(status="active", stop_reason=None)
        emit(state, "resumed", {"limits": limits})
    # A raised limit may still be exceeded (e.g. a wall deadline long past).
    maintenance(state)


def usage(state: dict, records: list[dict], source: dict) -> list[str]:
    from .schemas import validate

    run = state["run"]
    budget = run["config"]["budget"]
    identifiers = []
    for record in records:
        record = {
            **{
                key: None
                for key in (
                    "input_tokens",
                    "cache_read_tokens",
                    "cache_write_tokens",
                    "output_tokens",
                    "reasoning_tokens",
                    "cost",
                    "cost_basis",
                    "provider",
                    "model",
                    "billing_attempts",
                    "raw",
                )
            },
            **record,
        }
        validate("usage", record)
        uid = next_id(state, "u")
        state["usage"][uid] = {
            **record,
            "id": uid,
            "source": source,
            "recorded": timestamp(),
        }
        identifiers.append(uid)
        if (
            record.get("cost") is not None
            and record.get("cost_basis") in budget["cost_bases"]
        ):
            run["observed_cost"] += record["cost"]
        if (
            budget["cost_usd"] > 0
            and (
                record["usage_status"] == "missing"
                or record["usage_status"] != "not_applicable"
                and record.get("cost") is None
            )
            and budget["unknown_cost"] == "stop"
        ):
            request_stop(state, "unknown_cost")
    if budget["cost_usd"] > 0 and run["observed_cost"] >= budget["cost_usd"]:
        request_stop(state, "cost_usd")
    return identifiers


def maintenance(state: dict, at: float | None = None):
    if not state["run"]:
        return
    at = now() if at is None else at
    run, budget = state["run"], state["run"]["config"]["budget"]
    if run["status"] == "active":
        plan = plan_size(run["config"]["evaluate"])
        if run["issued"] >= budget["proposals"]:
            request_drain(state, "proposals")
        elif remaining_evaluations(state) < plan * (leased(state) + 1):
            request_drain(state, "evaluations")
        elif at >= run["started_epoch"] + duration(budget["wall"]):
            request_drain(state, "wall")
        elif budget["stagnation"] and run["stagnation"] >= budget["stagnation"]:
            request_drain(state, "stagnation")
    stopping = run["status"] == "stopping"
    past_grace = stopping and at >= run["stop_at"] + duration(budget["stop_grace"])
    packets, claims = state["packets"], state["claims"]
    for pid, packet in view(packets):
        if (
            past_grace
            and packet["state"] == "submitted"
            and not packet.get("candidate")
        ):
            packet_outcome(state, packets[pid], "cancelled", "stop_grace")
        elif packet["state"] == "leased":
            if at >= packet["lease_epoch"]:
                packet_outcome(state, packets[pid], "lease_expired")
            elif past_grace:
                packet_outcome(state, packets[pid], "cancelled", "stop_grace")
    if past_grace:
        for key, claim in view(claims):
            if claim["state"] == "claimed" and not claim.get("cancel_requested"):
                claims[key]["cancel_requested"] = True
    if (
        run["status"] in {"stopping", "draining"}
        and not any(p["state"] in {"leased", "submitted"} for p in values(packets))
        and not any(c["state"] == "claimed" for c in values(claims))
    ):
        run["status"] = "stopped"
        emit(state, "stopped", {"reason": run.get("stop_reason")})


def reclaim(state: dict, at: float | None = None):
    """Take over claims whose owner is gone or silent, or that a stop cancelled.

    Returns the running launches to kill and the claims taken. The fence moves
    on, so the previous owner can never commit.
    """
    at = now() if at is None else at
    ttl = duration(state["run"]["config"]["evaluation"]["claim_ttl"])
    kills, taken = [], []
    for key, current in view(state["claims"]):
        if current["state"] != "claimed":
            continue
        stale = current.get("reclaiming") or (
            current.get("owner")
            and (not alive(current["owner"]) or at - current["heartbeat_at"] > ttl)
        )
        if not stale and not current.get("cancel_requested"):
            continue
        claim = state["claims"][key]
        claim["fence"] += 1
        claim["reclaiming"] = True
        claim["owner"] = None
        for lid, launch in view(state["launches"]):
            if launch["claim"] == key and launch["state"] == "running":
                kills.append((lid, launch.get("process")))
        taken.append(key)
    return kills, taken


def finish_reclaim(state: dict, kills, taken, cancel):
    """Record killed launches; restart (or cancel) each reclaimed evaluation."""
    run, config = state["run"], state["run"]["config"]
    for lid, _ in kills:
        state["launches"][lid].update(
            state="finished",
            outcome="cancelled",
            outcome_reason="reclaimed",
            finished=timestamp(),
            content_present=False,
        )
    for key in taken:
        claim = state["claims"][key]
        claim["reclaiming"] = False
        claim["heartbeat_at"] = now()
        if claim.get("cancel_requested"):
            cancel(state, key, "stop_grace")
            continue
        # Restarted from the first stage, by whichever command finds it next.
        claim["orphaned"] = True
        if not claim["final_attempt"]:
            claim["reserved"] = 0
            count = plan_size(config["evaluate"])
            available = (
                config["budget"]["evaluations"] - run["launched"] - reserved(state)
            )
            if available >= count:
                claim["reserved"] = count
            else:
                claim["budget_exhausted"] = True
        emit(state, "claim_reclaimed", {"claim": key, "fence": claim["fence"]})


class Store:
    def __init__(self, path: Path, *, create=False):
        self.path = path.resolve()
        if not create and not (self.path / "state.sqlite").is_file():
            raise EvolveError(f"not_a_run: {path}")
        self.db = sqlite3.connect(
            self.path / "state.sqlite", timeout=10, isolation_level=None
        )
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA busy_timeout=10000")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS objects (collection TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(collection,id))"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, at TEXT NOT NULL, type TEXT NOT NULL, data TEXT NOT NULL)"
        )
        # Not authoritative: hashes keyed by file stat, so unchanged evaluator
        # inputs are not re-read before every launch (§6.1).
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS cache (kind TEXT, key TEXT, value TEXT NOT NULL, PRIMARY KEY(kind,key))"
        )
        self._state = None
        self._seq = 0

    def close(self):
        self.db.close()

    def _catch_up(self):
        if self._state is None:
            state = empty_state()
            for collection, key, body in self.db.execute(
                "SELECT collection,id,body FROM objects"
            ):
                if collection == "run":
                    state["run"] = json.loads(body)
                else:
                    state[collection][key] = json.loads(body)
            self._seq = self.db.execute(
                "SELECT COALESCE(MAX(seq),0) FROM events"
            ).fetchone()[0]
            self._state = state
            return
        for seq, data in self.db.execute(
            "SELECT seq,data FROM events WHERE seq>? ORDER BY seq", (self._seq,)
        ).fetchall():
            apply_event(self._state, {"data": json.loads(data)})
            self._seq = seq

    def read(self):
        """The current state. Shared with this Store's cache: never mutate it."""
        if self.db.in_transaction:
            self._catch_up()
            return self._state
        self.db.execute("BEGIN")
        try:
            self._catch_up()
        except BaseException:
            self._state = None
            raise
        finally:
            self.db.execute("COMMIT")
        return self._state

    def snapshot(self):
        """A consistent (state, last event seq) pair."""
        state = self.read()
        return state, self._seq

    @property
    def seq(self) -> int:
        """The last event seq this Store has seen (call ``read`` first)."""
        return self._seq

    def events(self, after: int = 0, through: int | None = None):
        query = "SELECT seq,at,type,data FROM events WHERE seq>?"
        parameters = [after]
        if through is not None:
            query += " AND seq<=?"
            parameters.append(through)
        return [
            {
                "schema": "universal-evolve/event/1",
                "seq": seq,
                "at": at,
                "type": kind,
                "data": json.loads(data),
            }
            for seq, at, kind, data in self.db.execute(
                query + " ORDER BY seq", parameters
            )
        ]

    def claim_row(self, key: str) -> dict | None:
        """One claim, straight from its row; cheap enough to poll."""
        row = self.db.execute(
            "SELECT body FROM objects WHERE collection='claims' AND id=?", (key,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def cache_get(self, kind: str, key: str):
        row = self.db.execute(
            "SELECT value FROM cache WHERE kind=? AND key=?", (kind, key)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def cache_put(self, kind: str, key: str, value):
        self.db.execute(
            "INSERT OR REPLACE INTO cache VALUES (?,?,?)",
            (kind, key, store_dumps(value)),
        )

    @contextmanager
    def tx(self, kind: str, data: dict | None = None):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self._catch_up()
            old = self._state
            state = {
                "run": clone(old["run"]),
                **{name: Documents(old[name]) for name in COLLECTIONS},
            }
            yield state
            extra = state.pop("_emit", [])
            created_seq = self._seq + 1
            for cid in state["candidates"].own.keys() - old["candidates"].keys():
                state["candidates"][cid]["seq_created"] = created_seq
            check(state)
            patch = changes(old, state)
            events = []
            if patch or data:
                events.append((kind, {**(data or {}), "changes": patch}))
            events += extra
            if patch.get("run") is not None:
                self.db.execute(
                    "INSERT OR REPLACE INTO objects VALUES (?,?,?)",
                    ("run", "run", store_dumps(state["run"])),
                )
            for collection in COLLECTIONS:
                for key in patch.get(collection, {}):
                    self.db.execute(
                        "INSERT OR REPLACE INTO objects VALUES (?,?,?)",
                        (collection, key, store_dumps(state[collection][key])),
                    )
            seq, bodies = self._seq, []
            for event_kind, event_data in events:
                seq += 1
                body = store_dumps(event_data)
                self.db.execute(
                    "INSERT INTO events(seq,at,type,data) VALUES (?,?,?,?)",
                    (seq, timestamp(), event_kind, body),
                )
                bodies.append(body)
            fault("before_commit")
            self.db.execute("COMMIT")
            # Adopt the committed (JSON round-tripped) patch, exactly as every
            # other process will see it.
            try:
                for body in bodies:
                    apply_event(old, {"data": json.loads(body)})
                self._seq = seq
            except BaseException:
                self._state = None
                raise
            fault("after_commit_before_projection")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def allocate(self, prefix: str):
        with self.tx("sequence_allocated") as state:
            value = next_id(state, prefix)
        return value

    def issue_packet(self, packet: dict):
        kind = (
            "candidate_injected" if packet["operator"] == "inject" else "packet_issued"
        )
        with self.tx(
            kind,
            {
                "packet": packet["id"],
                "decision_state_seq": packet.get("decision_state_seq"),
            },
        ) as state:
            maintenance(state)
            run, budget = state["run"], state["run"]["config"]["budget"]
            refuse_unless_active(run)
            if run["issued"] >= budget["proposals"]:
                raise EvolveError("proposal_budget_exhausted", 4)
            if packet["id"] in state["packets"]:
                raise EvolveError("packet_exists", 11)
            active = leased(state)
            if packet["state"] == "leased" and active >= budget["max_active_packets"]:
                raise EvolveError("max_active_packets", 4)
            # Every leased packet, and this one, must be evaluable (§5.3).
            if remaining_evaluations(state) < plan_size(run["config"]["evaluate"]) * (
                active + 1
            ):
                raise EvolveError("evaluation_budget_exhausted", 4)
            state["packets"][packet["id"]] = clone(packet)
            if packet["state"] == "submitted":
                state["packets"][packet["id"]]["submission_owner"] = owner()
            run["issued"] += 1
            if packet["operator"] == "fix":
                parent = state["candidates"][packet["parents"][0]]
                parent["repair_attempts"] = parent.get("repair_attempts", 0) + 1
                # Immediate repair caps the fix packets per root failure (§14).
                if run["config"]["search"].get("repair", {}).get("immediate"):
                    root = parent.get("repair_root") or parent["id"]
                    state["packets"][packet["id"]]["repair_root"] = root
                    chain = state["candidates"][root]
                    chain["chain_repairs"] = chain.get("chain_repairs", 0) + 1
            maintenance(state)

    def renew_packet(self, pid: str, by: str):
        with self.tx("lease_renewed", {"packet": pid}) as state:
            maintenance(state)
            if state["run"]["status"] not in {"active", "draining", "stopping"}:
                raise EvolveError("invalid_run_state", 10)
            packet = state["packets"].get(pid)
            if not packet or packet["state"] != "leased":
                raise EvolveError("lease_not_held", 11)
            if duration(by) <= 0:
                raise EvolveError("renewal_must_be_positive", 2)
            # Renewal sets a floor, never stacks: a retried renew is idempotent
            # and a dead holder's lease expires within one renewal period.
            packet["lease_epoch"] = max(packet["lease_epoch"], now() + duration(by))
            packet["lease_expires"] = timestamp(packet["lease_epoch"])
            result = {"id": pid, "lease_expires": packet["lease_expires"]}
        return result

    def abandon_packet(self, pid: str):
        with self.tx("packet_abandoned", {"packet": pid}) as state:
            maintenance(state)
            packet = state["packets"].get(pid)
            if not packet:
                raise EvolveError("unknown_packet", 11)
            if packet["state"] == "submitted":
                raise EvolveError("in_progress", 9)
            replayed = packet["outcome"] is not None
            if not replayed:
                packet_outcome(state, packet, "abandoned")
            result = {"id": pid, "outcome": packet["outcome"], "replayed": replayed}
            maintenance(state)
        return result

    def release_claim(self, state: dict, key: str, fence: int):
        claim = self.fence(state, key, fence)
        claim.update(state="committed", reserved=0, owner=None, orphaned=False)

    def fence(self, state: dict, key: str, fence: int):
        claim = state["claims"].get(key)
        if not claim or claim["state"] != "claimed" or claim["fence"] != fence:
            raise FenceLost()
        return claim

    def heartbeat(self, key: str, fence: int):
        with self.tx("claim_heartbeat") as state:
            maintenance(state)
            claim = self.fence(state, key, fence)
            claim["heartbeat_at"] = now()
            cancel = claim.get("cancel_requested", False)
        return cancel

    def acquire(self, key: str):
        with self.tx("claim_acquired", {"claim": key}) as state:
            maintenance(state)
            claim = state["claims"][key]
            if claim["state"] != "claimed":
                return None
            if claim.get("owner"):
                raise EvolveError("claim_owned", 9)
            if claim.get("reclaiming"):
                raise EvolveError("claim_reclaiming", 9)
            claim.update(owner=owner(), heartbeat_at=now(), orphaned=False)
            return claim["fence"]

    def reserve_claim(self, state: dict, key: str, candidate: str, final_attempt=None):
        run = state["run"]
        evaluator = run["config"]["final" if final_attempt else "evaluate"]
        count = 0 if final_attempt else plan_size(evaluator)
        if count > remaining_evaluations(state):
            raise EvolveError("evaluation_budget_exhausted", 4)
        state["claims"][key] = {
            "candidate": candidate,
            "fence": 1,
            "state": "claimed",
            "owner": None,
            "heartbeat_at": now(),
            "reserved": count,
            "final_attempt": final_attempt,
            "cancel_requested": False,
            "orphaned": False,
        }

    def claim_or_resolve(self, state: dict, packet: dict, cid: str) -> bool:
        """Reserve a submission's plan, or resolve its packet; never leave it held."""
        try:
            self.reserve_claim(state, cid, cid)
            return True
        except EvolveError as exc:
            if exc.code != 4:
                raise
        state["candidates"][cid].update(
            outcome="error", outcome_reason="evaluation_budget_exhausted"
        )
        packet_outcome(state, packet, "error", "evaluation_budget_exhausted")
        return False

    def start_launch(self, key: str, fence: int, stage: str, repeat: int, retry: int):
        with self.tx(
            "launch_started",
            {"claim": key, "stage": stage, "repeat": repeat, "retry": retry},
        ) as state:
            maintenance(state)
            claim = self.fence(state, key, fence)
            run = state["run"]
            if claim.get("cancel_requested"):
                raise EvolveError("cancelled", 10)
            if running(state) >= run["config"]["evaluate"]["workers"]:
                return None
            final = claim["final_attempt"]
            if final:
                if (
                    run["final_launched"]
                    >= run["config"]["budget"]["final_evaluations"]
                ):
                    raise EvolveError("final_budget_exhausted", 4)
                run["final_launched"] += 1
            else:
                if retry:
                    if remaining_evaluations(state) <= 0:
                        raise EvolveError("retry_budget_exhausted", 4)
                else:
                    claim["reserved"] -= 1
                run["launched"] += 1
            lid = next_id(state, "l")
            state["launches"][lid] = {
                "id": lid,
                "candidate": claim["candidate"],
                "claim": key,
                "fence": fence,
                "stage": stage,
                "repeat": repeat,
                "retry": retry,
                "final_attempt": final,
                "state": "running",
                "owner": owner(),
                "started": timestamp(),
                "process": None,
                "outcome": None,
            }
            return lid

    def finish_launch(self, key: str, fence: int, lid: str, result: dict):
        with self.tx(
            "final_launch_finished"
            if result.get("final_attempt")
            else "launch_finished",
            {"launch": lid},
        ) as state:
            self.fence(state, key, fence)
            launch = state["launches"][lid]
            if launch["state"] != "running":
                raise FenceLost()
            launch.update(result, state="finished", finished=timestamp())
            records = result.get("result", {}).get("usage", [])
            if records:
                usage(
                    state,
                    records,
                    {"launch": lid, "candidate": launch["candidate"]},
                )
