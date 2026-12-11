#!/usr/bin/env python3
"""Compare runs of one task, native or imported from another engine, from their records.

    compare-runs.py --run native=DIR --run openevolve=DIR \\
        --log native=attempts.jsonl --log openevolve=bridge-usage.jsonl \\
        --wall native=SECONDS --wall openevolve=SECONDS --out report.md

Every number comes from the run records (and, for attempt latency, the proposer
logs). Small runs are anecdotes, not benchmark results: see plan §17.
"""

import argparse
import json
import statistics
from pathlib import Path

from universal_evolve.recovery import open_run


def pairs(values):
    return dict(value.split("=", 1) for value in values or [])


def latency(path: Path | None):
    if not path or not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return [row["seconds"] for row in rows if "seconds" in row and "attempt" in row]


def metrics(run: Path, log: Path | None, wall: float | None) -> dict:
    store = open_run(run)
    try:
        state = store.read()
    finally:
        store.close()
    direction = state["run"]["config"]["task"]["objective"]
    better = (lambda a, b: a > b) if direction == "maximize" else (lambda a, b: a < b)
    candidates = state["candidates"]
    packets = sorted(state["packets"].values(), key=lambda p: p["id"])
    seeds = [
        c
        for c in candidates.values()
        if c["origin"] == "seed" and c.get("score") is not None
    ]
    seed_score = seeds[0]["score"] if seeds else None
    best, curve, improvements, reached = seed_score, [], 0, 0
    for index, packet in enumerate(packets, 1):
        candidate = candidates.get(packet.get("candidate") or "")
        score = candidate.get("score") if candidate else None
        if score is not None and (best is None or better(score, best)):
            best, improvements, reached = score, improvements + 1, index
        curve.append(best)
    outcomes = {}
    for packet in packets:
        outcomes[packet.get("outcome")] = outcomes.get(packet.get("outcome"), 0) + 1
    usage = list(state["usage"].values())

    def tokens(key):
        values = [u.get(key) for u in usage]
        return sum(v for v in values if v is not None) if usage else None

    costs = {}
    for record in usage:
        if record.get("cost") is not None:
            costs[record["cost_basis"]] = (
                costs.get(record["cost_basis"], 0) + record["cost"]
            )
    evaluated = [
        c
        for c in candidates.values()
        if c["origin"] != "seed" and c.get("outcome") not in {None, "duplicate"}
    ]
    seconds = latency(log)
    imported = state["run"].get("import")
    return {
        "engine": "openevolve (imported)" if imported else "universal-evolve (native)",
        "objective": direction,
        "proposals": len(packets),
        "proposer_attempts": len(usage),
        "evaluated_children": len(evaluated),
        "valid_children": sum(c.get("fitness") is not None for c in evaluated),
        "valid_rate": round(
            sum(c.get("fitness") is not None for c in evaluated) / len(packets), 3
        )
        if packets
        else None,
        "outcomes": dict(sorted((str(k), v) for k, v in outcomes.items())),
        "seed_score": seed_score,
        "best_score": best,
        "improvement": None
        if best is None or seed_score is None
        else best - seed_score,
        "improvements": improvements,
        "proposal_reaching_best": reached or None,
        "evaluator_launches": state["run"]["launched"]
        or sum(c.get("eval_launches") or 0 for c in candidates.values()),
        "evaluator_seconds": round(
            sum(c.get("eval_seconds") or 0 for c in candidates.values()), 1
        ),
        "input_tokens": tokens("input_tokens"),
        "cache_read_tokens": tokens("cache_read_tokens"),
        "cache_write_tokens": tokens("cache_write_tokens"),
        "output_tokens": tokens("output_tokens"),
        "reasoning_tokens": tokens("reasoning_tokens"),
        "cost_by_basis": {k: round(v, 4) for k, v in costs.items()},
        "attempt_seconds_median": round(statistics.median(seconds), 1)
        if seconds
        else None,
        "attempt_seconds_mean": round(statistics.mean(seconds), 1) if seconds else None,
        "wall_seconds": wall,
        "history_complete": state["run"].get("history_complete", True),
        "best_so_far": curve,
    }


ROWS = [
    ("Proposals (iterations)", "proposals"),
    ("Proposer attempts", "proposer_attempts"),
    ("Children evaluated (not duplicates)", "evaluated_children"),
    ("Valid children", "valid_children"),
    ("Valid children per proposal", "valid_rate"),
    ("Seed score", "seed_score"),
    ("Best score", "best_score"),
    ("Improvement over the seed", "improvement"),
    ("Times the best improved", "improvements"),
    ("Proposal that reached the best", "proposal_reaching_best"),
    ("Evaluator launches", "evaluator_launches"),
    ("Evaluator seconds", "evaluator_seconds"),
    ("Input tokens", "input_tokens"),
    ("Cache-read tokens", "cache_read_tokens"),
    ("Cache-write tokens", "cache_write_tokens"),
    ("Output tokens", "output_tokens"),
    ("Reasoning tokens", "reasoning_tokens"),
    ("Cost by basis (USD)", "cost_by_basis"),
    ("Median seconds per attempt", "attempt_seconds_median"),
    ("Wall seconds", "wall_seconds"),
    ("Packet outcomes", "outcomes"),
    ("History complete", "history_complete"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", action="append", required=True, help="LABEL=RUN_DIR")
    parser.add_argument("--log", action="append", help="LABEL=attempts JSONL")
    parser.add_argument("--wall", action="append", help="LABEL=seconds")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    runs, logs, walls = pairs(args.run), pairs(args.log), pairs(args.wall)
    results = {
        label: metrics(
            Path(path),
            Path(logs[label]) if label in logs else None,
            float(walls[label]) if label in walls else None,
        )
        for label, path in runs.items()
    }
    labels = list(results)
    lines = [
        "| Measure | " + " | ".join(labels) + " |",
        "|---|" + "---:|" * len(labels),
    ]
    for title, key in ROWS:
        cells = []
        for label in labels:
            value = results[label][key]
            if isinstance(value, float):
                value = f"{value:.6g}"
            elif isinstance(value, dict):
                value = ", ".join(f"{k}: {v}" for k, v in value.items()) or "—"
            cells.append("—" if value is None else str(value))
        lines.append(f"| {title} | " + " | ".join(cells) + " |")
    curve = ["", "Best score after each proposal:", ""]
    for label in labels:
        values = ", ".join(
            f"{v:.6g}" if v is not None else "—" for v in results[label]["best_so_far"]
        )
        curve.append(f"- {label}: {values}")
    text = "\n".join(lines + curve) + "\n"
    if args.out:
        args.out.write_text(text)
        args.out.with_suffix(".json").write_text(json.dumps(results, indent=2) + "\n")
    print(text)


if __name__ == "__main__":
    main()
