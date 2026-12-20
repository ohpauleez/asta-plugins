"""Independent NumPy/SciPy numerical checks of the registered OLS design.

Synthetic outcomes only. No model calls, task data, changes to decision rules or
claims of independent human review. Actual implied-feature columns are audited,
not assumed to retain the raw fraction's orthogonality.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import stats

from universal_evolve import design


def audit(spec):
    arm_list = design.arms(spec, design.deciding_campaign(spec))
    report = {
        "model_calls": 0,
        "synthetic_only": True,
        "design_sha256": design.design_digest(spec),
        "tasks": [],
    }
    for task in spec["tasks"]["adoption"] + spec["tasks"]["multiobjective"]:
        mo = task in spec["tasks"]["multiobjective"]
        selected = [
            a
            for a in arm_list
            if task in a["tasks"]
            and a["kind"] == "native-message"
            and (a["name"] == "v0" or a["name"].startswith("mo-")) == mo
        ]
        if not mo:
            selected = [
                a
                for a in arm_list
                if task in a["tasks"]
                and a["kind"] == "native-message"
                and not a["name"].startswith("mo-")
            ]
        features = (
            spec["multiobjective"]["factors"]
            if mo
            else [
                f
                for f, setting in spec["settings"].items()
                if f not in spec["multiobjective"]["factors"]
                and task in setting.get("applies_to", spec["tasks"]["adoption"])
            ]
        )
        rows = []
        for arm in selected:
            for replicate in range(arm["replicates"]):
                active = {
                    f: f in arm.get("techniques", [])
                    and bool(
                        spec["settings"][f].get("set")
                        or spec["settings"][f].get("set_by_task", {}).get(task)
                    )
                    for f in features
                }
                rows.append((active, replicate))
        blocks = [f"replicate:{r}" for r in sorted({r for _, r in rows}) if r]
        terms = features + blocks
        observations = [
            {**active, **{b: r == int(b[10:]) for b in blocks}} for active, r in rows
        ]
        varying = [t for t in terms if len({v[t] for v in observations}) == 2]
        x = np.array([[1.0, *[float(v[t]) for t in varying]] for v in observations])
        rank = int(np.linalg.matrix_rank(x))
        df = len(x) - rank
        if rank != x.shape[1] or df <= 0:
            raise ValueError(f"{task}: not estimable")
        rng = np.random.default_rng(20261220)
        beta = np.linspace(-0.1, 0.1, x.shape[1])
        y = x @ beta + rng.normal(0, 0.03, len(x))
        oracle, *_ = np.linalg.lstsq(x, y, rcond=None)
        variance = float(np.sum((y - x @ oracle) ** 2)) / df
        covariance = variance * np.linalg.inv(x.T @ x)
        result = design.ols(list(zip(observations, y)), terms)
        q = float(stats.t.ppf(0.95, df))
        max_error = 0.0
        for i, name in enumerate(varying, 1):
            se = float(np.sqrt(covariance[i, i]))
            interval = [oracle[i] - q * se, oracle[i] + q * se]
            max_error = max(
                max_error,
                abs(result[name]["effect"] - oracle[i]),
                abs(result[name]["se"] - se),
                max(abs(a - b) for a, b in zip(result[name]["interval"], interval)),
            )
        if max_error > 1e-9:
            raise ValueError(f"{task}: numerical oracle mismatch")
        report["tasks"].append(
            {
                "task": task,
                "cells": len(x),
                "rank": rank,
                "residual_df": df,
                "condition_number": float(np.linalg.cond(x)),
                "max_oracle_error": max_error,
                "not_estimable_terms": [t for t in terms if t not in varying],
            }
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.spec.read_text())), indent=2))
