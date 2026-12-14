"""Declared objective combinations, deterministic fronts and exact box-union volume."""

import heapq
import math
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache

from .store import emit, values


def direction(config):
    return "maximize" if config.get("objectives") else config["task"]["objective"]


def primary(config):
    """The most important objective: priority 1 (lexicographic), else the first declared."""
    return min(
        enumerate(config["objectives"]), key=lambda p: (p[1].get("priority", 0), p[0])
    )[1]


def instance_direction(config):
    """Per-instance scores are in the task's units: the primary objective's direction."""
    return (
        primary(config)["direction"] if config.get("objectives") else direction(config)
    )


def combine(config, raw):
    definitions = config["objectives"]
    normalized, clipped, exact = {}, [], {}
    for objective in definitions:
        name = objective["name"]
        lower, upper, value = (
            Decimal(str(x)) for x in (objective["lower"], objective["upper"], raw[name])
        )
        bounded = min(upper, max(lower, value))
        if bounded != value:
            clipped.append(name)
        fraction = (bounded - lower) / (upper - lower)
        normalized[name] = float(
            fraction if objective["direction"] == "maximize" else 1 - fraction
        )
        ratio = Fraction(bounded - lower) / Fraction(upper - lower)
        exact[name] = ratio if objective["direction"] == "maximize" else 1 - ratio
    weights = [objective.get("weight", 1) for objective in definitions]
    maximum = max(weights)
    weights = [weight / maximum for weight in weights]
    numbers = [normalized[objective["name"]] for objective in definitions]
    method = config["task"]["combine"]
    if method == "weighted":
        score = math.fsum(w * n for w, n in zip(weights, numbers)) / math.fsum(weights)
    elif method == "chebyshev":
        score = 1 - max(w / max(weights) * (1 - n) for w, n in zip(weights, numbers))
    else:
        resolution = round(1 / config["task"]["combine_resolution"])
        numerator = 0
        for objective in sorted(definitions, key=lambda o: o["priority"]):
            # Exact: a float product rounds 1/3 * 3 below 1 and loses a level.
            level = math.floor(exact[objective["name"]] * resolution)
            numerator = numerator * (resolution + 1) + level
        score = numerator / (resolution + 1) ** len(definitions)
    return {
        "objectives": raw,
        "normalized": normalized,
        "clipped": clipped,
        "score": score,
    }


def describe(config, candidate=None):
    """The declared objectives for proposers, and a candidate's raw values if ranked."""
    method = config["task"]["combine"]
    rule = {
        "weighted": "the weighted mean of the normalized values",
        "chebyshev": "1 - max(weight / max weight * (1 - normalized)), so the weakest "
        "weighted objective decides",
        "lexicographic": "the normalized values in priority order (1 first), each "
        f"rounded down to steps of {config['task'].get('combine_resolution', 0.001)}",
    }[method]
    sections = [
        "The evaluator measures several objectives, each in its own units. The engine "
        "clips each to its bounds, normalizes it to [0, 1] (1 is best) and ranks "
        f"candidates by a combined score ({method}): {rule}.",
        "\n".join(
            f"- `{o['name']}`: {o['direction']}, bounds [{o['lower']}, {o['upper']}]"
            + (
                f", priority {o['priority']}"
                if method == "lexicographic"
                else f", weight {o.get('weight', 1)}"
            )
            for o in config["objectives"]
        ),
    ]
    if candidate is not None:
        measured = candidate.get("objectives")
        sections.append(
            f"The parent {candidate['id']} measured: "
            + ", ".join(
                f"{o['name']} = {measured[o['name']]}"
                + (" (clipped)" if o["name"] in candidate.get("clipped", []) else "")
                for o in config["objectives"]
            )
            + "."
            if measured
            else f"The parent {candidate['id']} has no objective values."
        )
    return "\n\n".join(sections)


def dominates(left, right):
    return all(a >= b for a, b in zip(left, right)) and any(
        a > b for a, b in zip(left, right)
    )


def vector(candidate):
    return tuple(
        candidate["normalized"][key] for key in sorted(candidate["normalized"])
    )


def crowding(candidates):
    distances = {c["id"]: 0.0 for c in candidates}
    if not candidates:
        return distances
    for name in sorted(candidates[0]["normalized"]):
        ordered = sorted(
            candidates, key=lambda c: (c["normalized"][name], c["seq_created"])
        )
        width = ordered[-1]["normalized"][name] - ordered[0]["normalized"][name]
        if not width:
            continue
        distances[ordered[0]["id"]] = distances[ordered[-1]["id"]] = math.inf
        for previous, current, following in zip(ordered, ordered[1:], ordered[2:]):
            distances[current["id"]] += (
                following["normalized"][name] - previous["normalized"][name]
            ) / width
    return distances


def nondominated(candidates):
    unique = {}
    for candidate in sorted(candidates, key=lambda c: c["seq_created"]):
        unique.setdefault(vector(candidate), candidate)
    # In descending order a point can only be dominated by an earlier one, and a
    # dominated earlier point is itself dominated by a kept one, so the kept
    # points are the only ones to compare with.
    kept, best = set(), -math.inf
    for point in sorted(unique, reverse=True):
        if len(point) == 2:
            if point[1] > best:
                kept.add(point)
                best = point[1]
        elif not any(dominates(other, point) for other in kept):
            kept.add(point)
    return [candidate for point, candidate in unique.items() if point in kept]


def _truncate(selected, capacity):
    """Drop the least crowded member until ``capacity`` remain, as if crowding were
    recomputed after every removal: only the removed member's neighbours change."""
    names = sorted(selected[0]["normalized"])
    by_id = {c["id"]: c for c in selected}
    links, width = {}, {}
    for name in names:
        ordered = sorted(
            selected, key=lambda c: (c["normalized"][name], c["seq_created"])
        )
        ids = [c["id"] for c in ordered]
        links[name] = {
            cid: [before, after]
            for cid, before, after in zip(ids, [None, *ids[:-1]], [*ids[1:], None])
        }
        width[name] = ordered[-1]["normalized"][name] - ordered[0]["normalized"][name]

    def distance(cid):
        total = 0.0
        for name in names:
            if not width[name]:
                continue
            before, after = links[name][cid]
            if before is None or after is None:
                return math.inf
            total += (
                by_id[after]["normalized"][name] - by_id[before]["normalized"][name]
            ) / width[name]
        return total

    version = dict.fromkeys(by_id, 0)
    heap = [(distance(cid), -by_id[cid]["seq_created"], cid, 0) for cid in by_id]
    heapq.heapify(heap)
    while len(by_id) > capacity:
        spread, _, cid, stamp = heapq.heappop(heap)
        if cid not in by_id or stamp != version[cid]:
            continue
        if spread == math.inf:
            # An extreme leaves only below 2 members per objective: widths change.
            del by_id[cid]
            return _truncate(list(by_id.values()), capacity)
        del by_id[cid]
        touched = set()
        for name in names:
            before, after = links[name].pop(cid)
            if before is not None:
                links[name][before][1] = after
            if after is not None:
                links[name][after][0] = before
            touched.update((before, after))
        for neighbour in sorted(touched - {None}):
            version[neighbour] += 1
            heapq.heappush(
                heap,
                (
                    distance(neighbour),
                    -by_id[neighbour]["seq_created"],
                    neighbour,
                    version[neighbour],
                ),
            )
    return list(by_id.values())


def front(candidates, capacity=64):
    selected = nondominated(
        [c for c in candidates if c.get("fitness") is not None and c.get("normalized")]
    )
    if len(selected) > capacity:
        selected = _truncate(selected, capacity)
    return sorted(selected, key=lambda c: c["seq_created"])


def ordering(candidates):
    """NSGA-II ranks/crowding, with older candidates breaking all ties."""
    remaining, ordered = list(candidates), []
    while remaining:
        layer = [
            c
            for c in remaining
            if not any(dominates(vector(other), vector(c)) for other in remaining)
        ]
        distances = crowding(layer)
        ordered += sorted(layer, key=lambda c: (-distances[c["id"]], c["seq_created"]))
        identifiers = {c["id"] for c in layer}
        remaining = [c for c in remaining if c["id"] not in identifiers]
    return ordered


def ranks(candidates):
    remaining, result, rank = list(candidates), {}, 1
    while remaining:
        layer = [
            c
            for c in remaining
            if not any(dominates(vector(other), vector(c)) for other in remaining)
        ]
        for c in layer:
            result[c["id"]] = rank
        remaining = [c for c in remaining if c["id"] not in result]
        rank += 1
    return result


def update_front(state):
    """Recompute the front. Every newly ranked candidate gets ``on_front``: its
    membership when committed, never rewritten. Every membership change, the
    committed candidate's own entry included, is a front_entered or front_left event."""
    config = state["run"]["config"]
    if not config.get("objectives"):
        return
    before = set(state["run"].get("front", []))
    ranked = [
        c
        for c in values(state["candidates"])
        if c.get("fitness") is not None and c.get("normalized")
    ]
    after = {c["id"] for c in front(ranked, config["search"]["front_capacity"])}
    state["run"]["front"] = sorted(
        after, key=lambda cid: state["candidates"][cid]["seq_created"]
    )
    for candidate in ranked:
        if "on_front" not in candidate:
            state["candidates"][candidate["id"]]["on_front"] = candidate["id"] in after
    for cid in sorted(before | after):
        if (cid in before) != (cid in after):
            emit(
                state,
                "front_entered" if cid in after else "front_left",
                {"candidate": cid},
            )


def hypervolume(points):
    """Union of [0,p] boxes. Coordinate sweep, no sampling or reference library."""
    return _cached(
        tuple(sorted(set(tuple(p) for p in points if all(x > 0 for x in p))))
    )


@lru_cache(maxsize=64)
def _cached(points):
    # Projections recompute this on every sync, while the front rarely changes.
    return _volume(points)


def _volume(points):
    if not points:
        return 0.0
    if len(points[0]) == 1:
        return max(p[0] for p in points)
    levels = sorted({p[0] for p in points})
    if len(points[0]) == 2:
        # The same terms as the general sweep, with the 1-D maxima as suffix maxima.
        highest, tallest = {}, -math.inf
        for x, y in sorted(points, reverse=True):
            tallest = max(tallest, y)
            highest[x] = tallest
        heights = [highest[level] for level in levels]
    else:
        heights = [
            _volume(tuple(sorted({p[1:] for p in points if p[0] >= level})))
            for level in levels
        ]
    previous, terms = 0.0, []
    for level, height in zip(levels, heights):
        terms.append((level - previous) * height)
        previous = level
    return math.fsum(terms)
