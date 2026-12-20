"""Instrument development-only fitting of recorded symbolic candidates (no models).

The diagnostic evaluator logs convergence only; it never changes fitting or
scoring rules. Original tasks, finals and generating-law source are not copied.
"""

import argparse
import json
import shutil
import tomllib
from pathlib import Path

from universal_evolve import validation
from universal_evolve.formats import toml_dump


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"model_calls": 0, "heldout_calls": 0, "candidates": []}
    for row in json.loads(args.matrix.read_text())["results"]:
        if row["task"] != "symbolic-regression-extrapolation":
            continue
        run = Path(row["run"])
        raw = tomllib.loads((run / "run.toml").read_text())
        original = Path(raw.pop("engine")["task_dir"])
        raw.pop("final", None)
        raw["schema"] = "universal-evolve/task/1"
        task = args.output / row["arm"] / "task"
        task.mkdir(parents=True)
        for name in ("task.md",):
            shutil.copyfile(original / name, task / name)
        for name in ("eval", "seed"):
            shutil.copytree(
                original / name,
                task / name,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        source = task / "eval/problem.py"
        text = source.read_text()
        marker = "        if np.isfinite(fit.cost) and (best is None or fit.cost < best.cost):"
        assert text.count(marker) == 1
        source.write_text(
            text.replace(
                marker,
                "        import json, sys\n"
                '        print("FIT_DIAGNOSTIC " + json.dumps({"cost": float(fit.cost), "success": bool(fit.success), '
                '"status": int(fit.status), "nfev": int(fit.nfev), "optimality": float(fit.optimality), '
                '"bound_hits": int(np.count_nonzero(fit.active_mask)), "n_params": n}), file=sys.stderr)\n'
                + marker,
            )
        )
        (task / "evolve.toml").write_text(toml_dump(raw))
        candidates = {
            c["id"]: c
            for c in map(
                json.loads, (run / "candidates.jsonl").read_text().splitlines()
            )
        }
        best = min(
            (c for c in candidates.values() if c["score"] is not None),
            key=lambda c: c["score"],
        )
        record = {
            "arm": row["arm"],
            "candidate": best["id"],
            "historical_score": best["score"],
            "replays": [],
        }
        for seed in range(3):
            out = args.output / row["arm"] / f"seed-{seed}"
            r = validation.eval_once(
                task, run / "candidates" / best["id"] / "files", out, rng_seed=seed
            )
            if not r["valid"]:
                raise SystemExit(f"fitting diagnostic failed: {out}: {r}")
            lines = (out.resolve() / "l-000001/stderr.log").read_text().splitlines()
            record["replays"].append(
                {
                    "rng_seed": seed,
                    "score": r["score"],
                    "instances": r["instances"],
                    "starts": [
                        json.loads(line.split("FIT_DIAGNOSTIC ", 1)[1])
                        for line in lines
                        if line.startswith("FIT_DIAGNOSTIC ")
                    ],
                }
            )
        report["candidates"].append(record)
        (args.output / "fitting.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {"output": str(args.output), "model_calls": 0, "development_evaluations": 9}
        )
    )


if __name__ == "__main__":
    main()
