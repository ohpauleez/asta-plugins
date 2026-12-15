#!/usr/bin/env python3
"""Compute the best-known reference for ``strip-packing-50`` offline, without models.

Method, deterministic throughout (counts, never clocks):

1. Multistart. Start ``s`` builds a bottom-left greedy packing from the radii in
   decreasing order, each key multiplied by ``exp(N(0, sigma))`` drawn from
   ``numpy.random.default_rng(s)`` (start 0 uses the exact order), compacts it
   with SLSQP (minimize L under the pair constraints of every pair closer than a
   cutoff, repeated until no other pair overlaps), then runs ``--start-steps``
   steps of the local search below.
2. Local search from the ``--chains`` best distinct starts: chain ``i``
   (``default_rng(1000000 + i)``) runs ``--steps`` steps and keeps a result only
   if it is shorter. Two steps in three squeeze: scale the packing to a strip
   shorter by an adaptive fraction, perturb it (swap two circles of different
   radii, move one anywhere, or jiggle every centre; or not at all), minimize
   the overlap energy at that fixed length with L-BFGS-B, and compact a
   zero-energy result. Every third step is an iterated-local-search hop: swap
   circles, re-insert one to three circles (the rightmost or random ones) into
   holes by the bottom-left rule, or shake and squeeze by 3%, then a penalty
   relaxation (L-BFGS-B, stiffness 30 to 3,000) and the compaction.
3. Every optimizer works with radii enlarged by 1e-10, so the best packing has
   gaps of about 2e-10; it is checked with the task's exact verifier
   (``final/eval/judge.py``) on the 1e-12 grid.

Starts and chains are independent, so the result does not depend on
``--workers``. The committed run (``reference.json``, about 57 minutes on 20
workers):

    python3 reference.py --starts 600 --start-steps 300 --chains 40 --steps 10000 --workers 20 --out packing.json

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


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RADII = load(HERE / "eval/problem.py", "problem").RADII
COUNT = len(RADII)
R = np.asarray(RADII, dtype=float)
EFFECTIVE = R + 1e-10
FIRST, SECOND = np.triu_indices(COUNT, 1)
SUMS = EFFECTIVE[FIRST] + EFFECTIVE[SECOND]
LONG = 4 * float(np.sum(2 * R))
BOUNDS = (
    [(float(e), LONG) for e in EFFECTIVE]
    + [(float(e), float(1 - e)) for e in EFFECTIVE]
    + [(0.0, LONG)]
)
LOWER = np.array([b[0] for b in BOUNDS])
UPPER = np.array([b[1] for b in BOUNDS])
N, N2 = COUNT, 2 * COUNT


def bottom_left(order, fixed=None, margin=2e-10):
    """Place circles one by one at the leftmost, then lowest, feasible tangent position."""
    pos = dict(fixed or {})
    items = [(pos[k][0], pos[k][1], RADII[k] + margin) for k in pos]
    for i in order:
        if i in pos:
            continue
        s = RADII[i] + margin
        cands = [(s, s), (s, 1 - s)]
        for x, y, t in items:
            d = s + t
            for yy in (s, 1 - s):
                dy = yy - y
                if d * d >= dy * dy:
                    dx = math.sqrt(d * d - dy * dy)
                    cands += [(x + dx, yy), (x - dx, yy)]
            dx = s - x
            if d * d >= dx * dx:
                dy = math.sqrt(d * d - dx * dx)
                cands += [(s, y + dy), (s, y - dy)]
        for a in range(len(items)):
            xa, ya, ta = items[a]
            for b in range(a + 1, len(items)):
                xb, yb, tb = items[b]
                ra, rb = s + ta, s + tb
                dx, dy = xb - xa, yb - ya
                dd = dx * dx + dy * dy
                d = math.sqrt(dd)
                if d == 0 or d > ra + rb or d < abs(ra - rb):
                    continue
                along = (ra * ra - rb * rb + dd) / (2 * d)
                h = math.sqrt(max(0.0, ra * ra - along * along))
                mx, my = xa + along * dx / d, ya + along * dy / d
                cands += [
                    (mx - h * dy / d, my + h * dx / d),
                    (mx + h * dy / d, my - h * dx / d),
                ]
        cands.sort()
        for cx, cy in cands:
            if cx < s - 1e-12 or cy < s - 1e-12 or cy > 1 - s + 1e-12:
                continue
            if all(
                (cx - x) ** 2 + (cy - y) ** 2 >= (s + t) ** 2 - 1e-12
                for x, y, t in items
            ):
                pos[i] = (max(cx, s), min(max(cy, s), 1 - s))
                items.append((pos[i][0], pos[i][1], s))
                break
    return np.array(
        [pos[i][0] for i in range(N)] + [pos[i][1] for i in range(N)] + [0.0]
    )


def length(z):
    """L of an exactly feasible packing (true radii, positive gaps), else None."""
    if not np.all(np.isfinite(z)):
        return None
    x, y = z[:N], z[N:N2]
    if np.any(x - R < 0) or np.any(y - R < 0) or np.any(y + R > 1):
        return None
    gaps = np.hypot(x[FIRST] - x[SECOND], y[FIRST] - y[SECOND]) - R[FIRST] - R[SECOND]
    if np.any(gaps < 1e-11):
        return None
    return float(np.max(x + R))


def compact(z, iterations=300, cutoff=0.12):
    """SLSQP: minimize L under the constraints of every pair closer than the cutoff."""
    z = np.clip(z, LOWER, UPPER)
    z[N2] = max(z[N2], float(np.max(z[:N] + EFFECTIVE)))
    gaps = np.hypot(z[FIRST] - z[SECOND], z[N + FIRST] - z[N + SECOND]) - SUMS
    active = gaps < cutoff
    gradient = np.zeros(N2 + 1)
    gradient[N2] = 1.0
    for _ in range(6):
        u, v, su = FIRST[active], SECOND[active], SUMS[active]
        m = len(u)
        rows = np.arange(m)
        matrix = np.zeros((m + N, N2 + 1))
        matrix[m + np.arange(N), np.arange(N)] = -1.0
        matrix[m:, N2] = 1.0

        def constraints(q):
            out = np.empty(m + N)
            out[:m] = np.hypot(q[u] - q[v], q[N + u] - q[N + v]) - su
            out[m:] = q[N2] - q[:N] - EFFECTIVE
            return out

        def jacobian(q):
            dx, dy = q[u] - q[v], q[N + u] - q[N + v]
            d = np.maximum(np.hypot(dx, dy), 1e-15)
            matrix[rows, u] = dx / d
            matrix[rows, v] = -dx / d
            matrix[rows, N + u] = dy / d
            matrix[rows, N + v] = -dy / d
            return matrix

        z = minimize(
            lambda q: q[N2],
            z,
            jac=lambda q: gradient,
            method="SLSQP",
            bounds=BOUNDS,
            constraints={"type": "ineq", "fun": constraints, "jac": jacobian},
            options={"maxiter": iterations, "ftol": 1e-13},
        ).x
        gaps = np.hypot(z[FIRST] - z[SECOND], z[N + FIRST] - z[N + SECOND]) - SUMS
        missing = (~active) & (gaps < -1e-12)
        if not missing.any():
            break
        active |= gaps < cutoff / 2
    return z


def energy(q, stiffness):
    x, y, strip = q[:N], q[N:N2], q[N2]
    dx, dy = x[FIRST] - x[SECOND], y[FIRST] - y[SECOND]
    d = np.maximum(np.hypot(dx, dy), 1e-15)
    overlap = np.maximum(SUMS - d, 0)
    right = np.maximum(x + EFFECTIVE - strip, 0)
    value = strip + stiffness * float(overlap @ overlap + right @ right)
    force = 2 * stiffness * overlap
    fx, fy = force * dx / d, force * dy / d
    gx = -np.bincount(FIRST, fx, N) + np.bincount(SECOND, fx, N) + 2 * stiffness * right
    gy = -np.bincount(FIRST, fy, N) + np.bincount(SECOND, fy, N)
    return value, np.concatenate((gx, gy, [1.0 - 2 * stiffness * float(right.sum())]))


def relax(z):
    for stiffness in (30.0, 300.0, 3000.0):
        z = minimize(
            energy,
            np.clip(z, LOWER, UPPER),
            args=(stiffness,),
            jac=True,
            method="L-BFGS-B",
            bounds=BOUNDS,
            options={"maxiter": 150, "ftol": 1e-12, "gtol": 1e-8},
        ).x
    return compact(z)


def hop(z, rng):
    """One move of the local search, re-optimized."""
    z = z.copy()
    move = int(rng.integers(3))
    if move == 0:  # swap two circles of different radii
        for _ in range(int(rng.integers(1, 3))):
            a, b = rng.choice(N, 2, replace=False)
            if abs(R[a] - R[b]) >= 0.01:
                z[[a, b]] = z[[b, a]]
                z[[N + a, N + b]] = z[[N + b, N + a]]
        return relax(z)
    if move == 1:  # re-insert one to three circles into holes
        k = int(rng.integers(1, 4))
        if rng.random() < 0.5:
            chosen = list(np.argsort(-(z[:N] + R))[:k])
        else:
            chosen = list(rng.choice(N, k, replace=False))
        fixed = {i: (float(z[i]), float(z[N + i])) for i in range(N) if i not in chosen}
        chosen.sort(key=lambda i: (-RADII[i], i))
        return compact(bottom_left(chosen, fixed))
    sigma = rng.choice([0.01, 0.03, 0.06])  # shake and squeeze
    z[:N2] += rng.normal(0, sigma, N2)
    z[:N] *= 0.97
    z[N2] *= 0.97
    return relax(z)


def settle(z, strip):
    """Minimize the overlap energy in a strip of fixed length; returns (z, energy)."""
    bounds = [(float(e), strip) for e in EFFECTIVE] + BOUNDS[N:N2]
    low, high = np.array([b[0] for b in bounds]), np.array([b[1] for b in bounds])

    def overlaps(q):
        x, y = q[:N], q[N:]
        dx, dy = x[FIRST] - x[SECOND], y[FIRST] - y[SECOND]
        d = np.maximum(np.hypot(dx, dy), 1e-15)
        overlap = np.maximum(SUMS - d, 0)
        force = 2 * overlap
        fx, fy = force * dx / d, force * dy / d
        gx = -np.bincount(FIRST, fx, N) + np.bincount(SECOND, fx, N)
        gy = -np.bincount(FIRST, fy, N) + np.bincount(SECOND, fy, N)
        return float(overlap @ overlap), np.concatenate([gx, gy])

    result = minimize(
        overlaps,
        np.clip(z[:N2], low, high),
        jac=True,
        method="L-BFGS-B",
        bounds=bounds,
        options={"maxiter": 600, "ftol": 1e-16, "gtol": 1e-12},
    )
    return result.x, result.fun


def squeeze(z, value, step, rng):
    """Try a strip shorter by ``step``: scale, perturb, settle, compact."""
    target = value * (1 - step)
    q = z[:N2].copy()
    q[:N] = EFFECTIVE + (q[:N] - EFFECTIVE) * (target - 1e-9) / value
    kind = int(rng.integers(4))
    if kind == 1:  # swap circles of different radii
        for _ in range(int(rng.integers(1, 3))):
            a, b = rng.choice(N, 2, replace=False)
            if abs(R[a] - R[b]) >= 0.01:
                q[[a, b]] = q[[b, a]]
                q[[N + a, N + b]] = q[[N + b, N + a]]
    elif kind == 2:  # move one circle anywhere
        a = int(rng.integers(N))
        q[a] = rng.uniform(R[a], target - R[a])
        q[N + a] = rng.uniform(R[a], 1 - R[a])
    elif kind == 3:  # jiggle every centre
        q += rng.normal(0, 0.02, N2)
    q, energy = settle(q, target)
    if energy >= 1e-12:
        return None
    return compact(np.concatenate([q, [target]]))


def search(z, value, rng, steps):
    step = 0.01
    for k in range(steps):
        if k % 3 == 2:
            candidate = hop(z, rng)
        else:
            candidate = squeeze(z, value, step, rng)
        found = None if candidate is None else length(candidate)
        if found is not None and found < value - 1e-12:
            z, value = candidate, found
            step = min(0.02, step * 1.5)
        elif k % 3 != 2:
            step = max(1e-4, step * 0.96)
    return z, value


def start(job):
    seed, steps = job
    rng = np.random.default_rng(seed)
    keys = R if seed == 0 else R * np.exp(rng.normal(0, (0.05, 0.15, 0.3)[seed % 3], N))
    order = sorted(range(N), key=lambda i: (-keys[i], i))
    z = compact(bottom_left(order))
    value = length(z)
    if value is None:
        return math.inf, seed, z
    z, value = search(z, value, rng, steps)
    return value, seed, z


def chain(job):
    index, z, steps = job
    rng = np.random.default_rng(1_000_000 + index)
    z, value = search(z, length(z), rng, steps)
    return value, index, z


def verify(z):
    centres = [[float(z[i]), float(z[N + i])] for i in range(N)]
    verifier = load(HERE / "final/eval/judge.py", "verifier")
    return centres, verifier.score([{"id": "packing"}], [{"result": centres}])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--starts", type=int, default=600)
    parser.add_argument("--start-steps", type=int, default=300)
    parser.add_argument("--chains", type=int, default=40)
    parser.add_argument("--steps", type=int, default=10000)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    began = time.monotonic()
    with Pool(args.workers) as pool:
        starts = pool.map(
            start, [(s, args.start_steps) for s in range(args.starts)], chunksize=1
        )
        values = sorted(s[0] for s in starts)
        distinct = {}
        for value, seed, z in sorted(starts, key=lambda s: (s[0], s[1])):
            distinct.setdefault(round(value, 7), (value, seed, z))
        top = list(distinct.values())[: args.chains]
        middle = time.monotonic()
        chains = pool.map(
            chain, [(i, z, args.steps) for i, (_, _, z) in enumerate(top)], chunksize=1
        )
    best = min(chains, key=lambda c: (c[0], c[1]))
    centres, verdict = verify(best[2])
    summary = {
        "value": verdict.get("score"),
        "exact_length": verdict.get("metrics", {}).get("exact_length"),
        "valid": verdict["valid"],
        "float_value": best[0],
        "multistart": {
            "starts": args.starts,
            "start_steps": args.start_steps,
            "best": values[0],
            "best_seed": top[0][1],
            "median": values[len(values) // 2],
            "seconds": round(middle - began, 1),
        },
        "chains": {
            "chains": len(top),
            "steps": args.steps,
            "best_chain": best[1],
            "best_chain_start_seed": top[best[1]][1],
            "chain_values": sorted(round(c[0], 9) for c in chains)[:10],
            "seconds": round(time.monotonic() - middle, 1),
        },
        "seconds": round(time.monotonic() - began, 1),
        "workers": args.workers,
    }
    args.out.write_text(json.dumps({**summary, "centres": centres}, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
