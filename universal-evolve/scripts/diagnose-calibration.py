"""Offline development-only candidate/seed replays; never dispatches model calls.

Existing matrices and candidate files are read-only. Classifier/judge tasks are
summarized from records only. No final data or generating-law source is read.
"""

import argparse
import ast
import hashlib
import json
import os
import statistics
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from universal_evolve import validation
from universal_evolve.errors import EvolveError


def latest(path):
    return list(
        {r["id"]: r for r in map(json.loads, path.read_text().splitlines())}.values()
    )


def replay(item):
    task, candidate, output, seed, overrides = item
    r = validation.eval_once(
        task,
        candidate,
        output,
        overrides=overrides,
        rng_seed=seed,
        candidate_id="c-000001",
        protect=True,
    )
    if r["outcome"] in {"error", "cancelled", "timeout"}:
        raise EvolveError(
            f"offline_replay_infrastructure_failure: {output}: {r['outcome']}"
        )
    return {
        "rng_seed": seed,
        **{
            k: r.get(k)
            for k in (
                "valid",
                "outcome",
                "score",
                "fitness",
                "metrics",
                "instances",
                "feedback",
                "eval_seconds",
                "evaluation_identity",
                "candidate_identity",
            )
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    matrix = json.loads(args.matrix.read_text())
    report = {
        "model_calls": 0,
        "heldout_calls": 0,
        "matrix_sha256": hashlib.sha256(args.matrix.read_bytes()).hexdigest(),
        "seed_basis": {"candidate_id": "c-000001", "rng_seeds": args.seeds},
        "replay_task": "symbolic-regression-extrapolation",
        "cells": [],
    }
    overrides = (
        "evaluation.environment.PATH="
        + json.dumps(
            str(Path(sys.executable).parent)
            + os.pathsep
            + os.environ.get("PATH", os.defpath)
        ),
        "evaluation.environment.HOME="
        + json.dumps(os.environ.get("HOME", str(Path.home()))),
    )
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for row in matrix["results"]:
            run = Path(row["run"])
            candidates = latest(run / "candidates.jsonl")
            cell = {
                "task": row["task"],
                "arm": row["arm"],
                "historical": row["measures"],
                "candidates": [
                    {
                        k: c.get(k)
                        for k in (
                            "id",
                            "operator",
                            "parents",
                            "score",
                            "fitness",
                            "outcome",
                            "metrics",
                            "feedback",
                            "instances",
                            "normalized",
                            "objectives",
                            "island",
                        )
                    }
                    for c in candidates
                ],
            }
            if row["task"] == report["replay_task"]:
                frozen = tomllib.loads((run / "run.toml").read_text())
                task = Path(frozen["engine"]["task_dir"])
                packets = latest(run / "packets.jsonl")
                cell["packets"] = [
                    {
                        k: p.get(k)
                        for k in ("id", "operator", "parents", "inspirations", "island")
                    }
                    for p in packets
                ]
                for c in cell["candidates"]:
                    candidate = run / "candidates" / c["id"] / "files"
                    source = (candidate / "model.py").read_bytes()
                    c["source_sha256"] = hashlib.sha256(source).hexdigest()
                    c["source_bytes"] = len(source)
                    tree = ast.parse(source)
                    c["declared_params"] = next(
                        (
                            n.value.value
                            for n in tree.body
                            if isinstance(n, ast.Assign)
                            and any(
                                isinstance(t, ast.Name) and t.id == "N_PARAMS"
                                for t in n.targets
                            )
                            and isinstance(n.value, ast.Constant)
                        ),
                        None,
                    )
                    items = [
                        (
                            task,
                            candidate,
                            args.output / row["arm"] / c["id"] / str(seed),
                            seed,
                            overrides,
                        )
                        for seed in args.seeds
                    ]
                    c["replays"] = list(pool.map(replay, items))
                    scores = [r["score"] for r in c["replays"] if r["valid"]]
                    if scores:
                        c["replay_score_range"] = [min(scores), max(scores)]
                        c["replay_score_median"] = statistics.median(scores)
            report["cells"].append(cell)
            (args.output / "diagnosis.json").write_text(
                json.dumps(report, indent=2) + "\n"
            )
    print(
        json.dumps(
            {
                "output": str(args.output),
                "model_calls": 0,
                "replays": sum(
                    len(c.get("replays", []))
                    for cell in report["cells"]
                    for c in cell["candidates"]
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
