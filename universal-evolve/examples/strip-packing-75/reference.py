#!/usr/bin/env python3
"""Compute the best-known reference for ``strip-packing-75`` offline, without models.

Method, deterministic throughout (counts, never clocks):

1. Multistart over placement orders. Start ``s`` (``numpy.random.default_rng(s)``)
   anneals over orders for ``--builds`` decodings, the temperature falling with
   the count. An order is decoded by the bottom-left rule (each circle at the
   leftmost, then lowest, position touching two of the left end, the floor, the
   ceiling and the circles already placed); a move swaps or moves one to three
   entries, mostly within 8 places, and every 50th decoding restarts from the
   radii in decreasing order with noisy keys. The best order's packing is
   compacted with SLSQP (minimize L under the constraints of every near pair),
   then runs ``--start-steps`` steps of the annealing below.
2. Fixed-length annealing from the ``--chains`` best distinct starts: chain
   ``i`` (``default_rng(1000000 + i)``) runs ``--steps`` steps at a length
   ``--gap`` below its best. A step perturbs the current overlapping state (swap
   two nearby circles of similar radii, shake a region, or re-place two to six
   neighbouring circles of the best packing by the bottom-left rule), minimizes
   the overlap energy at that fixed length (L-BFGS-B) and accepts by the
   Metropolis rule on the energy. A state without overlap, a large drop of the
   lowest energy, and every ninth step trigger an SLSQP compaction; a shorter
   feasible packing becomes the best and sets a new length.
3. Every optimizer works with radii enlarged by 1e-10, so the best packing has
   gaps of about 2e-10; it is checked with the task's exact verifier
   (``final/eval/judge.py``) on the 1e-12 grid.

Starts and chains are independent, so the result does not depend on
``--workers``. The committed run (``reference.json``, about 70 minutes on 16
workers):

    python3 reference.py --starts 96 --builds 1500 --start-steps 3000 --chains 16 --steps 50000 --workers 16 --out packing.json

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
N = len(RADII)
N2 = 2 * N
R = np.asarray(RADII, dtype=float)
EFFECTIVE = R + 1e-10
SIZES = [r + 2e-10 for r in RADII]  # the bottom-left rule's radii
REACH = 2 * max(SIZES)
FIRST, SECOND = np.triu_indices(N, 1)
SUMS = EFFECTIVE[FIRST] + EFFECTIVE[SECOND]
LONG = 4 * float(np.sum(2 * R))
BOUNDS = (
    [(float(e), LONG) for e in EFFECTIVE]
    + [(float(e), float(1 - e)) for e in EFFECTIVE]
    + [(0.0, LONG)]
)
LOWER = np.array([b[0] for b in BOUNDS])
UPPER = np.array([b[1] for b in BOUNDS])


def place(order, keep=0, base=None, limit=math.inf):
    """Decode an order by the bottom-left rule; the first ``keep`` keep their places in ``base``.

    Returns an (N, 2) array, or None when a circle would end past ``limit``.
    """
    points = np.zeros((N, 2))
    placed = []  # (x, y, size)
    pairs = []  # (xa, ya, ta, tb, dx, dy, dd, d) for placed pairs closer than REACH
    for position, i in enumerate(order):
        s = SIZES[i]
        if position < keep:
            x, y = float(base[i, 0]), float(base[i, 1])
            if x + RADII[i] > limit:
                return None
        else:
            top = 1.0 - s
            cap = limit - RADII[i]
            options = [(s, s), (s, top)]
            for px, py, t in placed:
                reach = s + t
                for wall in (s, top):
                    q = reach * reach - (wall - py) ** 2
                    if q >= 0:
                        q = math.sqrt(q)
                        options += [(px + q, wall), (px - q, wall)]
                q = reach * reach - (s - px) ** 2
                if q >= 0:
                    q = math.sqrt(q)
                    options += [(s, py + q), (s, py - q)]
            for xa, ya, ta, tb, dx, dy, dd, d in pairs:
                ra, rb = s + ta, s + tb
                if d > ra + rb:
                    continue
                along = (ra * ra - rb * rb + dd) / (2 * d)
                q = ra * ra - along * along
                if q < 0:
                    continue
                q = math.sqrt(q)
                mx, my = xa + along * dx / d, ya + along * dy / d
                options += [
                    (mx - q * dy / d, my + q * dx / d),
                    (mx + q * dy / d, my - q * dx / d),
                ]
            options.sort()
            for x, y in options:
                if x >= cap:
                    return None
                if x < s - 1e-12 or y < s - 1e-12 or y > top + 1e-12:
                    continue
                for px, py, t in reversed(placed):
                    w = x - px
                    need = s + t
                    if (
                        w * w < need * need
                        and w * w + (y - py) ** 2 < need * need - 1e-12
                    ):
                        break
                else:
                    x, y = max(x, s), min(max(y, s), top)
                    break
            else:
                return None
        points[i] = x, y
        for px, py, t in placed:
            dx, dy = x - px, y - py
            dd = dx * dx + dy * dy
            d = math.sqrt(dd)
            if 0 < d < s + t + REACH:
                pairs.append((px, py, t, s, dx, dy, dd, d))
        placed.append((x, y, s))
    return points


def extent(points):
    return float(np.max(points[:, 0] + R))


def to_z(points, strip=0.0):
    return np.concatenate([points[:, 0], points[:, 1], [strip]])


def to_points(z):
    return np.stack([z[:N], z[N:N2]], axis=1)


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


def settle(points, strip, iterations=150):
    """Minimize the overlap energy in a strip of fixed length; returns (points, energy)."""
    low = np.concatenate([EFFECTIVE, EFFECTIVE])
    high = np.concatenate([strip - EFFECTIVE, 1 - EFFECTIVE])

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

    start = np.clip(np.concatenate([points[:, 0], points[:, 1]]), low, high)
    result = minimize(
        overlaps,
        start,
        jac=True,
        method="L-BFGS-B",
        bounds=list(zip(low, high)),
        options={"maxiter": iterations, "ftol": 1e-15, "gtol": 1e-11},
    )
    return to_points(np.concatenate([result.x, [0.0]])), float(result.fun)


def anneal_orders(rng, builds):
    """Simulated annealing over bottom-left orders; returns (value, points) of the best."""
    keys = R * np.exp(rng.normal(0, 0.1, N))
    order = sorted(range(N), key=lambda i: (-keys[i], i))
    points = place(order)
    best = current = (extent(points), order, points)
    archive = [best]
    for count in range(builds):
        heat = 0.0015 + 0.018 * (1 - count / builds) ** 1.5
        pick = rng.random()
        if count % 50 == 49:
            keys = R * np.exp(rng.normal(0, rng.choice([0.03, 0.08, 0.15, 0.3]), N))
            order = sorted(range(N), key=lambda i: (-keys[i], i))
            base, limit = None, best[0] + 0.075
        else:
            if pick < 0.6:
                base = best
            elif pick < 0.9:
                base = current
            else:
                base = archive[int(rng.integers(len(archive)))]
            order = list(base[1])
            for _ in range(1 + (rng.random() < 0.25) + (rng.random() < 0.08)):
                a = int(rng.integers(N))
                if rng.random() < 0.8:
                    b = min(N - 1, max(0, a + int(rng.integers(-8, 9))))
                else:
                    b = int(rng.integers(N))
                if rng.random() < 0.5:
                    order[a], order[b] = order[b], order[a]
                else:
                    order.insert(b, order.pop(a))
            limit = min(best[0] + 0.075, base[0] + 4 * heat + 0.004)
        keep = 0
        if base is not None:
            while keep < N and order[keep] == base[1][keep]:
                keep += 1
        points = place(order, keep, None if base is None else base[2], limit)
        if points is None:
            continue
        value = extent(points)
        if value < best[0] - 1e-12:
            best = (value, order, points)
        if all(abs(value - a[0]) > 1e-9 for a in archive):
            archive.append((value, order, points))
            archive = sorted(archive, key=lambda a: a[0])[:16]
        if value <= current[0] or rng.random() < math.exp((current[0] - value) / heat):
            current = (value, order, points)
        if current[0] > best[0] + 0.075:
            current = best
    return best[0], best[2]


def perturb(state, best, rng):
    """One move: swap similar nearby circles, shake a region, or re-place a neighbourhood."""
    state = state.copy()
    kind = rng.random()
    if kind < 0.6:
        for _ in range(1 + (rng.random() < 0.12)):
            a = int(rng.integers(N))
            far = rng.random() < 0.14
            near = np.sum((state - state[a]) ** 2, axis=1) < 0.81
            similar = (np.abs(R - R[a]) > 0.002) & (np.abs(R - R[a]) < 0.065)
            options = np.flatnonzero(similar & (near | far))
            if len(options):
                b = int(rng.choice(options))
                state[[a, b]] = state[[b, a]]
            else:
                state[a, 1] += rng.normal(0, 0.04)
        return state
    if kind < 0.85:
        anchor = state[int(rng.integers(N))].copy()
        size = rng.choice([0.025, 0.045, 0.075, 0.11])
        region = np.sum((state - anchor) ** 2, axis=1) < 0.64
        count = int(region.sum())
        state[region, 0] += rng.normal(0, 0.65 * size, count)
        state[region, 1] += rng.normal(0, size, count)
        return state
    anchor = best[int(rng.integers(N))]
    nearest = list(np.argsort(np.sum((best - anchor) ** 2, axis=1), kind="stable"))
    removed = nearest[: int(rng.integers(2, 7))]
    kept = sorted(
        (i for i in range(N) if i not in removed), key=lambda i: (best[i, 0], i)
    )
    noise = rng.uniform(0.9, 1.1, len(removed))
    removed = [i for _, i in sorted(zip(-R[removed] * noise, removed))]
    points = place(kept + removed, len(kept), best, extent(best) + 0.12)
    return None if points is None else points


def anneal_length(z, value, rng, steps, gap):
    """Annealing on the overlap energy at a fixed length ``gap`` below the best."""
    best = to_points(z)
    target = value - gap
    state, energy = settle(best, target)
    low, low_energy = state, energy
    for step in range(steps):
        base = low if rng.random() < 0.23 else state
        moved = perturb(base, best, rng)
        if moved is None:
            continue
        candidate, found = settle(moved, target)
        heat = max(2e-9, 0.22 * low_energy) * (0.4 + 0.6 * (1 - step / steps))
        if found <= energy or rng.random() < math.exp(
            min(0.0, (energy - found) / heat)
        ):
            state, energy = candidate, found
        drop = found < 0.45 * low_energy
        if found < low_energy:
            low, low_energy = candidate, found
        if found < 1e-12 or drop or step % 9 == 8:
            source = candidate if found < 1e-12 else low
            packed = compact(to_z(source, target))
            shorter = length(packed)
            if shorter is not None and shorter < value - 1e-12:
                z, value, best = packed, shorter, to_points(packed)
                target = value - gap
                state, energy = settle(best, target)
                low, low_energy = state, energy
    return z, value


def start(job):
    seed, builds, steps, gap = job
    rng = np.random.default_rng(seed)
    _, points = anneal_orders(rng, builds)
    z = compact(to_z(points, extent(points)))
    value = length(z)
    if value is None:
        z, value = to_z(points, extent(points)), extent(points)
    if steps:
        z, value = anneal_length(z, value, rng, steps, gap)
    return value, seed, z


def chain(job):
    index, z, steps, gap = job
    rng = np.random.default_rng(1_000_000 + index)
    z, value = anneal_length(z, length(z), rng, steps, gap)
    return value, index, z


def verify(z):
    centres = [[float(z[i]), float(z[N + i])] for i in range(N)]
    verifier = load(HERE / "final/eval/judge.py", "verifier")
    return centres, verifier.score([{"id": "packing"}], [{"result": centres}])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--starts", type=int, default=96)
    parser.add_argument("--builds", type=int, default=1500)
    parser.add_argument("--start-steps", type=int, default=3000)
    parser.add_argument("--chains", type=int, default=16)
    parser.add_argument("--steps", type=int, default=50000)
    parser.add_argument("--gap", type=float, default=0.006)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    began = time.monotonic()
    with Pool(args.workers) as pool:
        starts = pool.map(
            start,
            [(s, args.builds, args.start_steps, args.gap) for s in range(args.starts)],
            chunksize=1,
        )
        values = sorted(s[0] for s in starts)
        distinct = {}
        for value, seed, z in sorted(starts, key=lambda s: (s[0], s[1])):
            distinct.setdefault(round(value, 7), (value, seed, z))
        top = list(distinct.values())[: args.chains]
        middle = time.monotonic()
        chains = pool.map(
            chain,
            [(i, z, args.steps, args.gap) for i, (_, _, z) in enumerate(top)],
            chunksize=1,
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
            "builds": args.builds,
            "steps": args.start_steps,
            "best": values[0],
            "best_seed": top[0][1],
            "median": values[len(values) // 2],
            "values": [round(v, 9) for v in values[:10]],
            "seconds": round(middle - began, 1),
        },
        "chains": {
            "chains": len(top),
            "steps": args.steps,
            "gap": args.gap,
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
