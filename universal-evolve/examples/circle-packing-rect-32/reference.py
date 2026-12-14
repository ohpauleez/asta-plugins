#!/usr/bin/env python3
"""Compute the best-known reference for ``circle-packing-rect-32`` offline, without models.

Method, deterministic throughout:

1. Multistart. Start ``s`` draws random centres in the 2 x 1 rectangle and
   small random radii from ``numpy.random.default_rng(s)``, runs a
   quadratic-penalty continuation with L-BFGS-B (penalty weights 10 to 1e6),
   then polishes with SLSQP under the exact constraints.
2. Monotonic basin hopping from the ``--chains`` best distinct optima: chain
   ``i`` (``default_rng(1000000 + i)``) shakes every centre or moves one to
   three circles, re-optimizes, and keeps the result only if it is better.
3. The best packing is made exactly feasible by shrinking every radius by its
   largest constraint violation plus 1e-11, rounded down to the final
   verifier's 1e-12 grid, and checked with the task's own exact verifier
   (``final/eval/judge.py``).

Starts and chains are independent, so the result does not depend on
``--workers``. The committed run (``reference.json``, about 29 minutes on 20
workers):

    python3 reference.py --starts 20000 --chains 40 --hops 2000 --workers 20 --out packing.json

It needs NumPy and SciPy (the tested versions are in ``reference.json``), prints
a summary and writes the packing to ``--out``.
"""

import argparse
import importlib.util
import json
import math
import os
import time
from multiprocessing import Pool
from pathlib import Path

# One BLAS thread per worker process: the starts are the parallelism.
for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")

import numpy as np  # noqa: E402
from scipy.optimize import minimize  # noqa: E402

HERE = Path(__file__).resolve().parent
COUNT, WIDTH, HEIGHT = 32, 2.0, 1.0
FIRST, SECOND = np.triu_indices(COUNT, 1)


def unpack(v):
    return v[:COUNT], v[COUNT : 2 * COUNT], v[2 * COUNT :]


def penalty(v, weight):
    x, y, r = unpack(v)
    dx, dy = x[FIRST] - x[SECOND], y[FIRST] - y[SECOND]
    d = np.sqrt(dx * dx + dy * dy) + 1e-12
    overlap = np.maximum(0.0, r[FIRST] + r[SECOND] - d)
    walls = [r - x, x + r - WIDTH, r - y, y + r - HEIGHT]
    value = -r.sum() + weight * (
        (overlap**2).sum() + sum((np.maximum(0.0, w) ** 2).sum() for w in walls)
    )
    gx, gy, gr = np.zeros(COUNT), np.zeros(COUNT), -np.ones(COUNT)
    g = 2 * weight * overlap
    np.add.at(gr, FIRST, g)
    np.add.at(gr, SECOND, g)
    np.add.at(gx, FIRST, -g * dx / d)
    np.add.at(gx, SECOND, g * dx / d)
    np.add.at(gy, FIRST, -g * dy / d)
    np.add.at(gy, SECOND, g * dy / d)
    for wall, sx, sy in (
        (walls[0], -1, 0),
        (walls[1], 1, 0),
        (walls[2], 0, -1),
        (walls[3], 0, 1),
    ):
        h = 2 * weight * np.maximum(0.0, wall)
        gr += h
        gx += sx * h
        gy += sy * h
    return value, np.concatenate([gx, gy, gr])


def constraints(v):
    x, y, r = unpack(v)
    dx, dy = x[FIRST] - x[SECOND], y[FIRST] - y[SECOND]
    d = np.sqrt(dx * dx + dy * dy)
    return np.concatenate(
        [d - r[FIRST] - r[SECOND], x - r, WIDTH - x - r, y - r, HEIGHT - y - r]
    )


def jacobian(v):
    x, y, r = unpack(v)
    dx, dy = x[FIRST] - x[SECOND], y[FIRST] - y[SECOND]
    d = np.sqrt(dx * dx + dy * dy) + 1e-15
    pairs = len(FIRST)
    jac = np.zeros((pairs + 4 * COUNT, 3 * COUNT))
    rows = np.arange(pairs)
    jac[rows, FIRST] = dx / d
    jac[rows, SECOND] = -dx / d
    jac[rows, COUNT + FIRST] = dy / d
    jac[rows, COUNT + SECOND] = -dy / d
    jac[rows, 2 * COUNT + FIRST] = -1
    jac[rows, 2 * COUNT + SECOND] = -1
    k = np.arange(COUNT)
    for block, (sx, sy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
        rows = pairs + block * COUNT + k
        jac[rows, k] = sx
        jac[rows, COUNT + k] = sy
        jac[rows, 2 * COUNT + k] = -1
    return jac


def polish(v):
    result = minimize(
        lambda v: -v[2 * COUNT :].sum(),
        v,
        jac=lambda v: np.concatenate([np.zeros(2 * COUNT), -np.ones(COUNT)]),
        method="SLSQP",
        bounds=[(0, WIDTH)] * COUNT + [(0, HEIGHT)] * COUNT + [(0, 0.5)] * COUNT,
        constraints=[{"type": "ineq", "fun": constraints, "jac": jacobian}],
        options={"maxiter": 2000, "ftol": 1e-15},
    )
    return result.x


BOUNDS = [(0, WIDTH)] * COUNT + [(0, HEIGHT)] * COUNT + [(0, 0.5)] * COUNT
WEIGHTS = (1e1, 1e2, 1e3, 1e4, 1e5, 1e6)


def relax(v, weights=WEIGHTS):
    """Penalty continuation with L-BFGS-B, then an exact SLSQP polish."""
    for weight in weights:
        v = minimize(
            penalty,
            v,
            args=(weight,),
            jac=True,
            method="L-BFGS-B",
            bounds=BOUNDS,
            options={"maxiter": 3000},
        ).x
    v = polish(v)
    violation = max(0.0, -constraints(v).min())
    return float(v[2 * COUNT :].sum()) if violation < 1e-9 else 0.0, v


def start(seed):
    rng = np.random.default_rng(seed)
    v = np.concatenate(
        [
            rng.uniform(0.05, WIDTH - 0.05, COUNT),
            rng.uniform(0.05, HEIGHT - 0.05, COUNT),
            rng.uniform(0.02, 0.12, COUNT),
        ]
    )
    value, v = relax(v)
    return value, seed, v


def chain(job):
    """Monotonic basin hopping from one multistart optimum (seeded by the chain index)."""
    index, best, hops = job
    rng = np.random.default_rng(1_000_000 + index)
    value = float(best[2 * COUNT :].sum())
    for _ in range(hops):
        v = best.copy()
        x, y, r = v[:COUNT], v[COUNT : 2 * COUNT], v[2 * COUNT :]
        move = rng.integers(3)
        if move == 0:  # shake every centre
            sigma = rng.choice([0.01, 0.03, 0.06])
            x += rng.normal(0, sigma, COUNT)
            y += rng.normal(0, sigma, COUNT)
            r *= 0.8
        else:  # move one to three circles (the smallest, or any) somewhere else
            k = rng.integers(1, 4)
            chosen = (
                np.argsort(r)[:k] if move == 1 else rng.choice(COUNT, k, replace=False)
            )
            x[chosen] = rng.uniform(0.02, WIDTH - 0.02, k)
            y[chosen] = rng.uniform(0.02, HEIGHT - 0.02, k)
            r[chosen] = 0.01
        np.clip(x, 0, WIDTH, out=x)
        np.clip(y, 0, HEIGHT, out=y)
        found, v = relax(v, WEIGHTS[1:])
        if found > value + 1e-10:
            value, best = found, v
    return value, index, best


def feasible(v):
    """Shrink radii past the largest violation, onto the 1e-12 grid, and verify exactly."""
    x, y, r = unpack(np.asarray(v))
    slack = max(0.0, -constraints(np.asarray(v)).min()) + 1e-11
    circles = [
        [float(a), float(b), math.floor((c - slack) * 1e12) / 1e12]
        for a, b, c in zip(x, y, r)
    ]
    spec = importlib.util.spec_from_file_location(
        "verifier", HERE / "final/eval/judge.py"
    )
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    verdict = verifier.score([{"id": "packing"}], [{"result": circles}])
    return circles, verdict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--starts", type=int, default=20000)
    parser.add_argument("--chains", type=int, default=40)
    parser.add_argument("--hops", type=int, default=2000)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    began = time.monotonic()
    with Pool(args.workers) as pool:
        starts = pool.map(start, range(args.starts), chunksize=8)
        values = sorted((s[0] for s in starts), reverse=True)
        distinct = {}
        for value, seed, v in sorted(starts, key=lambda s: (-s[0], s[1])):
            distinct.setdefault(round(value, 7), (value, seed, v))
        top = list(distinct.values())[: args.chains]
        middle = time.monotonic()
        chains = pool.map(
            chain, [(i, v, args.hops) for i, (_, _, v) in enumerate(top)], chunksize=1
        )
    best = max(chains, key=lambda c: (c[0], -c[1]))
    circles, verdict = feasible(best[2])
    summary = {
        "value": verdict.get("score"),
        "exact_sum": verdict.get("metrics", {}).get("exact_sum"),
        "valid": verdict["valid"],
        "polished_value": best[0],
        "multistart": {
            "starts": args.starts,
            "best": values[0],
            "best_seed": top[0][1],
            "median": values[len(values) // 2],
            "seconds": round(middle - began, 1),
        },
        "basin_hopping": {
            "chains": len(top),
            "hops": args.hops,
            "best_chain": best[1],
            "best_chain_start_seed": top[best[1]][1],
            "chain_values": sorted((round(c[0], 9) for c in chains), reverse=True)[:10],
            "seconds": round(time.monotonic() - middle, 1),
        },
        "seconds": round(time.monotonic() - began, 1),
        "workers": args.workers,
    }
    args.out.write_text(json.dumps({**summary, "circles": circles}, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
