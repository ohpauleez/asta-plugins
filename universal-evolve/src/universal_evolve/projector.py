"""Rebuildable public projections, kept up to date incrementally.

The JSONL projections are append-only. Each sync appends the events committed
since the last one, plus one row (the current document) for every candidate,
packet and product those events changed, all stamped with the sync's ``seq``.
A reader takes, for each key, the last row whose ``seq`` is at most
``run.json``'s ``projection_seq``. ``.projection.json`` records how far each file
was written; anything beyond that (a sync that crashed part-way) is truncated
and rewritten. ``record sync --rebuild`` compacts every file to one row per key.
"""

import fcntl
import hashlib
import os
import secrets
import shutil
from collections import Counter

from . import objectives
from .errors import EvolveError
from .formats import (
    atomic_write,
    dumps,
    fault,
    fsync_dir,
    loads,
    publish_files,
    read_tree,
    store_dumps,
    timestamp,
)
from .store import apply_event, empty_state, values

ROWS = {"candidates": "candidate", "packets": "packet-row", "products": "product"}
PROGRESS = ".projection.json"
# The author of the notes a research step writes (auxiliary.research).
RESEARCH_AUTHOR = "research"


def improvements(state) -> int:
    """How many resolved packets improved the best; each resets ``stagnation``."""
    return sum(
        bool(p.get("improved_best")) and p.get("outcome") is not None
        for p in values(state["packets"])
    )


def research_due(state) -> bool:
    """Whether a research step is owed (``search.research``).

    The run is active, its stagnation has reached ``after``, fewer than
    ``max_steps`` steps have run, and none ran since the best last improved.
    """
    run = state["run"]
    research = run["config"]["search"].get("research")
    if not research or run["status"] != "active":
        return False
    done = run.get("research") or {}
    return (
        run["stagnation"] >= research["after"]
        and done.get("steps", 0) < research.get("max_steps", 2)
        and done.get("episode") != improvements(state)
    )


def replay(events):
    state = empty_state()
    for event in events:
        apply_event(state, event)
    return state


def run_record(state: dict, seq: int):
    run = state["run"]
    candidates = list(state["candidates"].values())
    packets = list(state["packets"].values())
    launches = list(state["launches"].values())
    external_proposals = any(
        p["operator"] != "inject" and not p.get("managed") for p in packets
    )
    funnel = dict(Counter(c["outcome"] for c in candidates if c["outcome"]))
    funnel.update(
        {
            "issued": run["issued"],
            "injected": sum(p["operator"] == "inject" for p in packets),
            "seeds": sum(c["origin"] == "seed" for c in candidates),
            "notes": len(state["notes"]),
            "research_steps": (run.get("research") or {}).get("steps", 0),
            "research_notes": sum(
                n["author"] == RESEARCH_AUTHOR for n in state["notes"].values()
            ),
            "literature_calls": sum(
                a.get("kind") == "literature" for a in state["attempts"].values()
            ),
            "submissions": sum(p.get("submitted") is not None for p in packets),
            "evaluator_launches": run["launched"],
            "final_launches": run["final_launched"],
            "functional_duplicates": sum(
                bool(c.get("functional_duplicate_of")) for c in candidates
            ),
            "valid": sum(c.get("fitness") is not None for c in candidates),
            "improved_best": sum(c.get("improved_best", False) for c in candidates),
            "proposer_attempts": None
            if external_proposals
            else sum(p.get("attempts", 0) for p in packets)
            + sum(a.get("kind") == "auxiliary" for a in state["attempts"].values()),
            "by_stage": dict(
                Counter(
                    launch["stage"]
                    for launch in launches
                    if not launch.get("final_attempt")
                )
            ),
            "retries": sum(launch.get("retry", 0) > 0 for launch in launches),
            "final_by_kind": dict(
                Counter(
                    state["finals"][launch["final_attempt"]]["kind"]
                    for launch in launches
                    if launch.get("final_attempt")
                )
            ),
        }
    )
    for outcome in (
        "parse_failed",
        "unsafe_response",
        "out_of_region",
        "lease_expired",
        "abandoned",
        "cancelled",
        "duplicate",
    ):
        funnel[outcome] = sum(p.get("outcome") == outcome for p in packets)
    if run.get("funnel_import"):
        funnel["proposer_attempts"] = run["funnel_import"].get(
            "physical_proposer_attempts"
        )
    if run.get("import"):
        funnel["evaluator_launches"] = run.get("import_evaluator_launches")
    usage = list(state["usage"].values())
    budget = run["config"]["budget"]
    warnings = []
    uncounted = Counter(
        u["cost_basis"]
        for u in usage
        if u.get("cost") is not None
        and u.get("cost_basis")
        and u["cost_basis"] not in budget["cost_bases"]
    )
    if budget["cost_usd"] and uncounted:
        warnings.append(
            f"{sum(uncounted.values())} usage records report cost with bases not counted "
            f"toward budget.cost_usd ({', '.join(sorted(uncounted))}); "
            "add them to budget.cost_bases or the threshold cannot stop on them."
        )
    unplaced = sum(bool(c.get("archive_unplaced")) for c in candidates)
    if unplaced:
        metrics = [
            d["metric"] for d in run["config"]["search"]["archive"]["descriptors"]
        ]
        warnings.append(
            f"{unplaced} ranked candidates lack finite values for the search.archive "
            f"descriptors ({', '.join(metrics)}); they are placed by fitness, outside "
            "the MAP-Elites cells. Check that the evaluator reports these metrics."
        )
    proposer_profiles = sorted(
        {
            p.get("proposer", {}).get("profile", "cooperative")
            for p in packets
            if p["operator"] != "inject"
        }
        or {run["profiles"]["proposer"]}
    )
    return {
        "schema": "universal-evolve/run/1",
        "id": run["id"],
        "status": run["status"],
        "created": run["started"],
        "stop_reason": run.get("stop_reason"),
        "evaluation_identity": run["evaluation_identity"],
        "best": run.get("best"),
        **(
            {
                "front": run.get("front", []),
                "hypervolume": objectives.hypervolume(
                    [
                        objectives.vector(state["candidates"][cid])
                        for cid in run.get("front", [])
                    ]
                ),
            }
            if run["config"].get("objectives")
            else {}
        ),
        "integrity": run["integrity"],
        "profiles": run["profiles"],
        "proposer_profiles_used": proposer_profiles,
        "proposer_preflight": run.get("proposer_preflight"),
        "proposer_configurations": len(run.get("proposer_preflights", [])),
        "trust_local": run.get("trust_local", False),
        "warnings": warnings,
        "limitations": [
            *run["limitations"],
            *(
                [
                    "Cooperative proposers have no confidentiality or host isolation; their read restrictions are instructions only."
                ]
                if "cooperative" in proposer_profiles
                else []
            ),
        ],
        "record_level": run.get("record_level", "resumable"),
        "history_complete": run["history_complete"]
        if "history_complete" in run
        else not external_proposals
        and all(a.get("content_present") for a in state["attempts"].values()),
        "history_incomplete_reasons": run["history_incomplete_reasons"]
        if "history_incomplete_reasons" in run
        else [
            "In-session physical proposer attempts are unknown; supply --usage for observed effort."
        ]
        if external_proposals
        else [
            "Some physical attempt outputs were interrupted or are not yet published."
        ]
        if any(not a.get("content_present") for a in state["attempts"].values())
        else [],
        "import": run.get("import"),
        "final_exposed": run.get("final_exposed", []),
        "budgets": {
            "limits": budget,
            "issued": run["issued"],
            "launched": run["launched"],
            "reserved": sum(c["reserved"] for c in state["claims"].values()),
            "final_launched": run["final_launched"],
            "observed_cost": run["observed_cost"],
            "cost_overshoot": max(0, run["observed_cost"] - budget["cost_usd"])
            if budget["cost_usd"]
            else 0,
        },
        "usage": {
            "records": len(usage),
            "by_status": dict(Counter(u["usage_status"] for u in usage)),
            "unknown_cost_records": sum(
                u["usage_status"] == "missing"
                or u["usage_status"] != "not_applicable"
                and u.get("cost") is None
                for u in usage
            ),
            "cost_by_basis": {
                basis: sum(
                    u["cost"]
                    for u in usage
                    if u.get("cost_basis") == basis and u.get("cost") is not None
                )
                for basis in sorted(
                    {u["cost_basis"] for u in usage if u.get("cost_basis")}
                )
            },
        },
        "funnel": funnel,
        "stagnation": run["stagnation"],
        "research_due": research_due(state),
        "pending_evaluations": sum(
            c["state"] == "claimed" and not c.get("owner")
            for c in state["claims"].values()
        ),
        "best_verification": {
            key: value
            for key, value in (
                state["candidates"][run["best"]].get("verified") or {}
            ).items()
            if key in {"attempt", "outcome", "valid"}
        }
        if run.get("best")
        else None,
        "projection_seq": seq,
    }


def _rows(state, collection, keys, seq):
    kind = ROWS[collection]
    return "".join(
        store_dumps(
            {
                "schema": f"universal-evolve/{kind}/1",
                **state[collection][key],
                "seq": seq,
            }
        )
        + "\n"
        for key in keys
    )


def _append(path, keep: int, content: str) -> int:
    """Truncate to the recorded length, then append and fsync. Returns the new size."""
    with path.open("a+b") as stream:
        stream.truncate(keep)
        stream.seek(keep)
        stream.write(content.encode())
        stream.flush()
        os.fsync(stream.fileno())
        return stream.tell()


def _progress(store):
    path = store.path / PROGRESS
    try:
        progress = loads(path.read_bytes())
        sizes = progress["sizes"]
        progress["seq"] + 0
    except (OSError, EvolveError, KeyError, TypeError):
        return None
    for name in ("events.jsonl", *(f"{name}.jsonl" for name in ROWS)):
        target = store.path / name
        if (
            not isinstance(sizes.get(name), int)
            or not target.exists()
            or target.stat().st_size < sizes[name]
        ):
            return None
    return progress


def _write_notes(store, state, keys):
    for nid in keys:
        note = state["notes"][nid]
        metadata = {k: v for k, v in note.items() if k != "content"}
        path = store.path / "notes" / (nid + ".md")
        if not path.exists():
            atomic_write(path, "---\n" + dumps(metadata) + "\n---\n" + note["content"])


def _publish_best(store, state):
    best = state["run"].get("best")
    best_record = {
        "schema": "universal-evolve/best/1",
        "candidate": best,
        "score": None,
        "fitness": None,
    }
    best_files = {}
    if best:
        candidate = state["candidates"][best]
        files, _ = read_tree(
            store.path / "candidates" / best / "files",
            state["run"]["config"]["candidate"]["paths"],
            state["run"]["config"]["candidate"]["max_bytes"],
        )
        best_files = {"files/" + name: content for name, content in files.items()}
        best_record.update(
            score=candidate["score"],
            fitness=candidate["fitness"],
            identity=candidate["identity"],
            verified=candidate.get("verified"),
        )
    # A symlink switches the *entire* best snapshot atomically. Updating
    # individual files first could expose a mixture of two candidates.
    best_files["best.json"] = (dumps(best_record) + "\n").encode()
    version = (
        (best or "empty")
        + "-"
        + hashlib.sha256(dumps(best_record).encode()).hexdigest()[:12]
    )
    current_best = store.path / "best"
    target = ".best/" + version
    if current_best.is_symlink() and os.readlink(current_best) == target:
        return
    previous = os.readlink(current_best) if current_best.is_symlink() else None
    version_path = store.path / ".best" / version
    if not version_path.exists():
        temporary = version_path.with_name(version_path.name + ".tmp")
        if temporary.exists():
            # The projector lock excludes live writers; this is our own
            # interrupted projection, not authoritative candidate content.
            shutil.rmtree(temporary)
        publish_files(version_path, best_files)
    link = store.path / (".best-link-" + secrets.token_hex(6) + ".tmp")
    os.symlink(target, link)
    if current_best.exists() and not current_best.is_symlink():
        os.rename(
            current_best, store.path / ".best" / ("legacy-" + secrets.token_hex(6))
        )
    os.replace(link, current_best)
    fsync_dir(store.path)
    # Keep the current snapshot and the one before it, for readers mid-switch.
    keep = {version, (previous or "").removeprefix(".best/")}
    for entry in (store.path / ".best").iterdir():
        if entry.name not in keep and not entry.name.endswith(".tmp"):
            shutil.rmtree(entry, ignore_errors=True)


def _write_final(store, state):
    if not (state["finals"] or state["run"].get("sealed_at")):
        return
    content = (
        dumps(
            {
                "schema": "universal-evolve/final/1",
                "sealed_at": state["run"].get("sealed_at"),
                "attempts": list(state["finals"].values()),
            }
        )
        + "\n"
    )
    path = store.path / "final.json"
    if not path.exists() or path.read_text() != content:
        atomic_write(path, content)


def sync(store, *, rebuild=False):
    with (store.path / "projection.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if rebuild:
            state, seq = store.snapshot()
            if state["run"]:
                with store.tx(
                    "projection_rebuilt", {"through": seq, "at": timestamp()}
                ):
                    pass
        state, seq = store.snapshot()
        if not state["run"]:
            return
        progress = None if rebuild else _progress(store)
        if progress is None:
            # Full, compacted rewrite: one row per key.
            sizes = {}
            for collection in ROWS:
                path = store.path / f"{collection}.jsonl"
                atomic_write(path, _rows(state, collection, state[collection], seq))
                sizes[path.name] = path.stat().st_size
            events = store.events(through=seq)
            path = store.path / "events.jsonl"
            atomic_write(path, "".join(dumps(event) + "\n" for event in events))
            sizes[path.name] = path.stat().st_size
            fault("mid_projection")
            _write_notes(store, state, state["notes"])
        elif progress["seq"] < seq:
            sizes = dict(progress["sizes"])
            events = store.events(after=progress["seq"], through=seq)
            changed = {collection: set() for collection in (*ROWS, "notes")}
            for event in events:
                patch = event["data"].get("changes", {})
                for collection in changed:
                    changed[collection].update(patch.get(collection, {}))
            for collection in ROWS:
                name = f"{collection}.jsonl"
                sizes[name] = _append(
                    store.path / name,
                    sizes[name],
                    _rows(state, collection, sorted(changed[collection]), seq),
                )
            sizes["events.jsonl"] = _append(
                store.path / "events.jsonl",
                sizes["events.jsonl"],
                "".join(dumps(event) + "\n" for event in events),
            )
            fault("mid_projection")
            _write_notes(store, state, sorted(changed["notes"]))
        else:
            sizes = progress["sizes"]
        atomic_write(store.path / PROGRESS, dumps({"seq": seq, "sizes": sizes}) + "\n")
        _publish_best(store, state)
        _write_final(store, state)
        atomic_write(store.path / "run.json", dumps(run_record(state, seq)) + "\n")
