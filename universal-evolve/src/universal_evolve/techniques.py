"""Experimental selection and proposer techniques (§14). All switches are off unless configured.

Every decision here is a pure function of committed state and of RNG streams
keyed by the run seed and packet sequence, so replaying the log up to a
packet's ``decision_state_seq`` recomputes it. The proposer stream is separate
from selection's, so v0 draws never move.
"""

import hashlib
import math
import random

from . import objectives
from .formats import dumps
from .store import values

# Settings a leased packet's attempts depend on; a runner may not change them.
BASE_KEYS = (
    "kind",
    "agent",
    "model",
    "effort",
    "profile",
    "billing",
    "command",
    "mode",
)
# What a candidate records about the proposer route that wrote it.
ROUTE_KEYS = ("kind", "agent", "model", "effort", "mode", "harness_version", "tier")
# Immediate repair sends back these fresh failures (§14: `error`/`invalid`).
REPAIRABLE = frozenset({"invalid", "error"})
TOKENS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
# Per-arm bandit sums; efforts are kept per unit so the run never mixes them.
STATS = (
    "pulls",
    "reward",
    "attempts",
    "usd",
    "usd_pulls",
    "usd_max",
    "tokens",
    "tokens_pulls",
    "tokens_max",
)
# An arm's effort counts as at least this share of the costliest arm's.
MIN_RELATIVE_EFFORT = 0.01


def repair_root(candidate):
    return candidate.get("repair_root") or candidate["id"]


def fresh_failure(state, candidate, limit):
    """A child that failed since the last issuance, whose repair chain has room."""
    return (
        candidate.get("outcome") in REPAIRABLE
        and bool(candidate.get("parents"))
        and bool(candidate.get("feedback"))
        and not candidate.get("repaired")
        and candidate.get("resolved_issued") == state["run"]["issued"]
        and state["candidates"][repair_root(candidate)].get("chain_repairs", 0) < limit
    )


def override_operator(state, decision, rng):
    search = state["run"]["config"]["search"]
    immediate = search.get("repair", {}).get("immediate", 0)
    fresh = (
        [c for c in values(state["candidates"]) if fresh_failure(state, c, immediate)]
        if immediate
        else []
    )
    explore = search.get("explore")
    if fresh:
        failure = max(fresh, key=lambda c: c["seq_created"])
        decision.update(operator="fix", parents=[failure["id"]])
    elif (
        explore
        and state["run"]["stagnation"] >= explore["after"]
        and rng.random() < explore.get("rate", 0.25)
    ):
        decision.update(operator="explore", parents=decision["parents"][:1])
    return decision


def cell(candidate, archive):
    """The candidate's MAP-Elites cell, or None without finite descriptor values."""
    coordinates = []
    for descriptor in archive["descriptors"]:
        value = candidate.get("metrics", {}).get(descriptor["metric"])
        if type(value) not in (int, float) or not math.isfinite(value):
            return None
        ratio = (value - descriptor["lower"]) / (
            descriptor["upper"] - descriptor["lower"]
        )
        coordinates.append(
            min(archive["bins"] - 1, max(0, int(ratio * archive["bins"])))
        )
    return tuple(coordinates)


def cell_order(candidates, archive):
    """Each cell's best, plus every candidate without a cell (placed as in v0), ranked."""
    from .selection import ranked

    cells, unplaced = {}, []
    for c in ranked(candidates):
        coordinate = cell(c, archive)
        if coordinate is None:
            unplaced.append(c)
        else:
            cells.setdefault(coordinate, c)
    return ranked([*cells.values(), *unplaced])


def promotion(state, candidate_id, stage, score, config):
    """Whether the previous stage's score places a candidate in its island's top k."""
    stages = config["evaluate"]["stages"]
    previous = stages[stages.index(stage) - 1]
    candidate = state["candidates"][candidate_id]
    comparisons = [
        s["score"]
        for cid in state["run"]["islands"][str(candidate["island"])]
        for s in state["candidates"][cid]["stages"]
        if s["stage"] == previous and s["valid"]
    ]
    top_k = config["evaluate"]["promote"]["top_k"]
    higher = objectives.direction(config) == "maximize"
    threshold = (
        sorted(comparisons, reverse=higher)[top_k - 1]
        if len(comparisons) >= top_k
        else None
    )
    return {
        "stage": stage,
        "screen_stage": previous,
        "score": score,
        "top_k": top_k,
        "compared": len(comparisons),
        "threshold": threshold,
        "promoted": threshold is None
        or (score >= threshold if higher else score <= threshold),
    }


def configuration(proposer):
    """A digest of the proposer settings that leased packets were issued under."""
    settings = {key: proposer.get(key) for key in (*BASE_KEYS, "models", "tiers")}
    # Keep old digests stable for configurations without the new image setting.
    if proposer.get("docker_image"):
        settings["docker_image"] = proposer["docker_image"]
    return hashlib.sha256(dumps(settings).encode()).hexdigest()[:16]


def resolve(base, choice):
    """The proposer a tier or model entry selects: the base, overridden by the entry."""
    selected = {
        **{k: v for k, v in base.items() if k not in {"models", "tiers"}},
        **{k: v for k, v in choice.items() if k not in {"name", "operators", "weight"}},
    }
    if "#" in choice.get("model", "") and "effort" not in choice:
        selected.pop("effort", None)
    elif "effort" not in choice and selected.get("agent", "opencode") == "opencode":
        import os

        from .config import custom_provider_lacks_variants

        providers_path = selected.get("opencode_providers") or os.environ.get(
            "UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"
        )
        if custom_provider_lacks_variants(selected.get("model"), providers_path):
            selected["effort"] = ""
    # The base limit comes from the base agent's transport; another agent's
    # route takes its own matrix limit unless the entry sets one.
    if (
        choice.get("agent", base.get("agent")) != base.get("agent")
        and "max_prompt_bytes" not in choice
    ):
        selected["max_prompt_bytes"] = 0
    return selected


def in_flight(state):
    """Unresolved packets per bandit arm: virtual pulls, so concurrent asks spread."""
    counts = {}
    for packet in values(state["packets"]):
        key = packet.get("proposer", {}).get("choice")
        if key and packet.get("outcome") is None:
            counts[key] = counts.get(key, 0) + 1
    return counts


def effort_basis(stats):
    """USD when every pulled arm has priced pulls, else tokens, else attempts."""
    rows = [row for row in stats.values() if row["pulls"]]
    for basis in ("usd", "tokens"):
        if rows and all(row[basis + "_pulls"] for row in rows):
            return basis
    return "attempts"


def ucb(state, keys):
    """Cost-aware UCB1 indices: (mean reward + exploration) / relative effort.

    Rewards are binary improvements, so they lie in [0, 1] whatever the task's
    scale. Pulls without a value in the effort unit, and arms with no resolved
    pull, take the largest observed effort, so unknown cost is never cheap.
    """
    stats = state["run"].get("model_stats", {})
    basis = effort_basis(stats)
    pulled = {key: row for key, row in stats.items() if row["pulls"]}
    largest = max((row.get(basis + "_max", 0) for row in pulled.values()), default=0)
    means = {
        key: row["attempts"] / row["pulls"]
        if basis == "attempts"
        else (row[basis] + (row["pulls"] - row[basis + "_pulls"]) * largest)
        / row["pulls"]
        for key, row in pulled.items()
    }
    prior = max(means.values(), default=1.0)
    efforts = {key: means.get(key, prior) for key in keys}
    top = max(efforts.values())
    flight = in_flight(state)
    pulls = {
        key: stats.get(key, {}).get("pulls", 0) + flight.get(key, 0) for key in keys
    }
    total = sum(pulls.values()) + 1
    scores = {}
    for key in keys:
        if not pulls[key]:
            scores[key] = math.inf
            continue
        mean = stats.get(key, {}).get("reward", 0) / pulls[key]
        bonus = math.sqrt(2 * math.log(total) / pulls[key])
        relative = efforts[key] / top if top > 0 else 1.0
        scores[key] = (mean + bonus) / max(relative, MIN_RELATIVE_EFFORT)
    return scores, basis


def proposer(state, sequence, decision):
    config = state["run"]["config"]
    base = config["proposer"]
    rng = random.Random(
        hashlib.sha256(
            f"proposer:{state['run']['rng_seed']}:{sequence}".encode()
        ).digest()
    )
    tiers = [t for t in base.get("tiers", []) if decision["operator"] in t["operators"]]
    repair_tier = config["search"].get("repair", {}).get("tier")
    if decision["operator"] == "fix" and repair_tier:
        tiers = [t for t in base.get("tiers", []) if t["name"] == repair_tier]
    choices = tiers or base.get("models", [])
    if not choices:
        if not (base.get("models") or base.get("tiers")):
            return dict(base)
        return {**resolve(base, {}), "configuration": configuration(base)}

    def key(i):
        return "tier:" + choices[i]["name"] if tiers else str(i)

    basis = None
    if config["search"].get("island_models") and not tiers:
        index = decision["island"] % len(choices)
    elif config["search"].get("bandit") == "ucb":
        scores, basis = ucb(state, [key(i) for i in range(len(choices))])
        index = max(range(len(choices)), key=lambda i: (scores[key(i)], -i))
    else:
        index = rng.choices(
            range(len(choices)), weights=[c.get("weight", 1) for c in choices]
        )[0]
    choice = choices[index]
    return {
        **resolve(base, choice),
        "choice": key(index),
        "tier": choice.get("name"),
        "configuration": configuration(base),
        **({"effort_basis": basis} if basis else {}),
    }


def reward(state, packet):
    """Record a resolved packet as one pull of its bandit arm (once)."""
    if packet.get("bandit_recorded"):
        return
    if state["run"]["config"]["search"].get(
        "bandit"
    ) != "ucb" or "choice" not in packet.get("proposer", {}):
        return
    packet["bandit_recorded"] = True
    # A packet that made no call says nothing about its arm.
    if not packet.get("attempts"):
        return
    stats = state["run"].setdefault("model_stats", {})
    row = stats.setdefault(packet["proposer"]["choice"], dict.fromkeys(STATS, 0))
    candidate = (
        state["candidates"][packet["candidate"]] if packet.get("candidate") else {}
    )
    parent = state["candidates"][packet["parents"][0]] if packet.get("parents") else {}
    improved = candidate.get("fitness") is not None and (
        parent.get("fitness") is None or candidate["fitness"] > parent["fitness"]
    )
    records = [
        state["usage"][uid]
        for aid in packet.get("attempt_ids", [])
        for uid in state["attempts"][aid].get("usage", [])
    ]
    row["pulls"] += 1
    row["reward"] += 1 if improved else 0
    row["attempts"] += packet["attempts"]
    if records and all(r.get("cost") is not None for r in records):
        cost = sum(r["cost"] for r in records)
        row.update(
            usd=row["usd"] + cost,
            usd_pulls=row["usd_pulls"] + 1,
            usd_max=max(row["usd_max"], cost),
        )
    if records and all(any(r.get(k) is not None for k in TOKENS) for r in records):
        tokens = sum(r.get(k) or 0 for r in records for k in TOKENS)
        row.update(
            tokens=row["tokens"] + tokens,
            tokens_pulls=row["tokens_pulls"] + 1,
            tokens_max=max(row["tokens_max"], tokens),
        )
