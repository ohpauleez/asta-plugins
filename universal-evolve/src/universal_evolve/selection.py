"""Pure, replayable v0 selection. No model or evaluator calls."""

import hashlib
import random

from .errors import EvolveError
from .store import emit, values


def ranked(candidates):
    return sorted(
        (c for c in candidates if c.get("fitness") is not None),
        key=lambda c: (-c["fitness"], c["seq_created"]),
    )


def decide(state: dict, sequence: int):
    run, candidates = state["run"], state["candidates"]
    config = run["config"]["search"]
    rng = random.Random(
        hashlib.sha256(f"{run['rng_seed']}:{sequence}".encode()).digest()
    )
    island = (run["issued"]) % config["islands"]
    members = [candidates[c] for c in run["islands"][str(island)]]
    archive_ids = {
        cid for island_members in run["islands"].values() for cid in island_members
    }
    archive = ranked(candidates[cid] for cid in archive_ids)
    pool = ranked(members) or archive
    repairs = [
        c
        for c in candidates.values()
        if c.get("outcome") in {"invalid", "screened_out", "error", "timeout"}
        and (c.get("feedback") or c["origin"] == "seed")
        and c.get("repair_attempts", 0) < config["repair_attempts"]
        and not c.get("repaired")
    ]
    repairs = sorted(repairs, key=lambda c: c["seq_created"], reverse=True)[
        : config["repair_pool_size"]
    ]
    operators = config["operators"]
    operator = rng.choices(list(operators), weights=list(operators.values()))[0]
    if pool:
        parent = (
            rng.choice(pool)
            if rng.random() < config["epsilon"]
            else rng.choices(
                pool, weights=[(i + 1) ** -config["alpha"] for i in range(len(pool))]
            )[0]
        )
    elif repairs:
        parent, operator = repairs[0], "fix"
    else:
        # Nothing ranked and nothing left to repair: keep repairing the seeds,
        # the least-repaired first, rather than leaving the run with no parent.
        seeds = sorted(
            (
                c
                for c in candidates.values()
                if c["origin"] == "seed" and c.get("duplicate_of") is None
            ),
            key=lambda c: (c.get("repair_attempts", 0), c["seq_created"]),
        )
        if not seeds:
            raise EvolveError("no_parent_available", 10)
        parent, operator = seeds[0], "fix"
    if operator == "fix" and pool:
        if repairs:
            parent = repairs[0]
        else:
            operator = "diff"
    secondary = None
    if operator == "crossover":
        others = [c for c in archive if c["id"] != parent["id"]]
        if others:
            secondary = rng.choice(others)
            parent, secondary = ranked([parent, secondary])
        else:
            operator = "diff"
    excluded = {parent["id"], secondary["id"] if secondary else None}
    wanted = config["inspirations"]
    inspirations = [c["id"] for c in ranked(members) if c["id"] not in excluded][
        : min(2, wanted)
    ]
    other = [
        c["id"]
        for c in archive
        if c["id"] not in excluded | set(inspirations)
        and c["id"] not in run["islands"][str(island)]
    ]
    if other and wanted > 2:
        inspirations += rng.sample(other, min(wanted - 2, len(other)))
    return {
        "island": island,
        "operator": operator,
        "parents": [parent["id"]] + ([secondary["id"]] if secondary else []),
        "inspirations": inspirations,
    }


def _place(state: dict, island: str, pool, capacity: int):
    """Keep the best ``capacity`` of ``pool`` on ``island``; report who left."""
    run = state["run"]
    before = set(run["islands"][island])
    selected = [
        c["id"] for c in ranked(state["candidates"][cid] for cid in pool)[:capacity]
    ]
    run["islands"][island] = selected
    for cid in sorted(before - set(selected)):
        emit(state, "evicted", {"candidate": cid, "island": int(island)})
    return selected


def admit(state: dict, candidate: dict):
    run = state["run"]
    config = run["config"]["search"]
    island = str(candidate["island"])
    pool = list(dict.fromkeys([*run["islands"][island], candidate["id"]]))
    selected = _place(state, island, pool, config["island_capacity"])
    candidate["admitted_island"] = candidate["id"] in selected
    candidate["outcome"] = "admitted" if candidate["admitted_island"] else "rejected"
    if candidate["admitted_island"]:
        emit(state, "admitted", {"candidate": candidate["id"], "island": int(island)})
    if candidate["packet"] and candidate["admitted_island"]:
        run["admissions"] += 1
        if run["admissions"] % config["migration_interval"] == 0:
            tops = [
                run["islands"][str(i)][0] if run["islands"][str(i)] else None
                for i in range(config["islands"])
            ]
            for i, top in enumerate(tops):
                if top is None:
                    continue
                destination = str((i + 1) % config["islands"])
                if top in run["islands"][destination]:
                    continue
                pool = [*run["islands"][destination], top]
                if top in _place(state, destination, pool, config["island_capacity"]):
                    emit(
                        state,
                        "migrated",
                        {"candidate": top, "from": i, "to": int(destination)},
                    )
    best = ranked(values(state["candidates"]))[0]["id"]
    candidate["improved_best"] = best != run.get("best")
    run["best"] = best
    for parent in candidate["parents"]:
        state["candidates"][parent]["repaired"] = True
