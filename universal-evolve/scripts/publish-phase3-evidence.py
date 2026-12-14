#!/usr/bin/env python3
"""Publish a development evidence snapshot; no model calls or final evaluations.

Everything comes from the campaign's own records: the manifest, ``matrix.json``
and an optional probe ledger (spend outside the matrix, such as model probes and
judge validation, and the operator's total threshold). Recorded measures are
published as recorded; only cells without measures (interrupted before the
matrix committed them) are measured, read-only, and stamped with the code
version that measured them.

Probe ledger format::

    {"schema": "universal-evolve/probe-ledger/1", "operator_cost_usd": 20,
     "probes": [{"name": "...", "cost_usd": 0.01, "cost_basis": "native-reported",
                 "usage_status": "reported"}]}

A probe whose cost is null or whose usage_status is "missing" is unknown spend.
"""

import argparse
import hashlib
from datetime import UTC, datetime
from pathlib import Path

from universal_evolve import benchmark
from universal_evolve.formats import atomic_write, dumps, loads


def probes(path, bases):
    if not path:
        return {"cost": 0.0, "unknown": False, "operator_cost_usd": None, "names": []}
    ledger = loads(path.read_bytes())
    if ledger.get("schema") != "universal-evolve/probe-ledger/1":
        raise SystemExit("not a universal-evolve/probe-ledger/1 file: " + str(path))
    rows = ledger.get("probes", [])
    return {
        "cost": sum(
            row["cost_usd"]
            for row in rows
            if row.get("cost_usd") is not None and row.get("cost_basis") in bases
        ),
        "unknown": any(
            row.get("cost_usd") is None or row.get("usage_status") == "missing"
            for row in rows
        ),
        "operator_cost_usd": ledger.get("operator_cost_usd"),
        "names": [row.get("name") for row in rows],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--probe-ledger", type=Path)
    parser.add_argument(
        "--interrupted",
        metavar="REASON",
        help="The campaign was interrupted (for example by a harness timeout); "
        "record existing cells and mark the remaining cells unrun",
    )
    parser.add_argument(
        "--techniques",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "benchmarks/techniques.json",
    )
    parser.add_argument(
        "--baseline",
        default="native-message",
        help="The arm techniques are compared to",
    )
    parser.add_argument(
        "--out", type=Path, default=Path(__file__).resolve().parents[1] / "benchmarks"
    )
    args = parser.parse_args()
    spec = benchmark.manifest(args.manifest)
    if spec["phase"] != "development":
        parser.error("only development evidence may be published here")
    matrix = loads(args.matrix.read_bytes())
    if (
        matrix.get("manifest_sha256")
        != hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    ):
        parser.error("the matrix was not produced from this manifest")
    rows = matrix["results"]
    interruptions = [
        *matrix.get("interruptions", []),
        *(
            [{"reason": args.interrupted, "source": "operator"}]
            if args.interrupted
            else []
        ),
    ]
    if interruptions:
        keys = {(row["task"], row["arm"], row["replicate"]) for row in rows}
        for task in spec["tasks"]:
            for arm in spec["arms"]:
                for replicate in range(spec["replicates"]):
                    key = (task["name"], arm["name"], replicate)
                    if key in keys:
                        continue
                    cell = (
                        args.matrix.parent / f"{task['name']}-{arm['name']}-{replicate}"
                    )
                    run = next(
                        (
                            path
                            for path in (cell / "run", cell / "export/run")
                            if (path / "state.sqlite").exists()
                        ),
                        None,
                    )
                    row = {
                        "task": task["name"],
                        "arm": arm["name"],
                        "replicate": replicate,
                        "mode": spec["mode"],
                        "phase": "development",
                        "status": "failed" if run else "not_run",
                        "reason": "campaign_interrupted"
                        if run
                        else "campaign_interrupted_not_run",
                    }
                    if run:
                        row["run"] = str(run)
                    rows.append(row)
    for row in rows:
        # Runners before the unsupported-export fix recorded an engine's export
        # refusal (exit 3, nothing ran) as a failed command; publish it as the
        # current runner records it, and say so.
        cell = args.matrix.parent / f"{row['task']}-{row['arm']}-{row['replicate']}"
        if (
            row.get("status") == "failed"
            and "'export'" in str(row.get("reason"))
            and str(row.get("reason")).endswith("returned non-zero exit status 3.")
            and (cell / "steps.log").exists()
            and not row.get("run")
        ):
            row.update(
                status="skipped",
                reason="unsupported_by_engine: "
                + benchmark._last_error(cell / "steps.log"),
                reclassified_at_publication="export exit 3 recorded as a failed command",
            )
    for row in rows:
        # Runners before the target fix recorded a native run that stopped at its
        # task's target as incomplete; publish it as the current runner measures it
        # (read-only), and say so.
        if (
            row.get("status") == "incomplete"
            and row.get("reason") == "logical_proposal_budget_not_reached"
            and row.get("run")
            and (Path(row["run"]) / "state.sqlite").exists()
        ):
            task = next(task for task in spec["tasks"] if task["name"] == row["task"])
            measures = benchmark.measure(
                row["run"], spec["proposals"], task.get("reference_fitness")
            )
            if measures["stopped_at_target"]:
                row.pop("reason")
                row.update(
                    status="completed",
                    measures=measures,
                    measured_at_publication=True,
                    reclassified_at_publication="a run stopped at its target recorded as incomplete",
                )
    for row in rows:
        # Recorded measures are published as recorded, never recomputed.
        if "measures" in row or not row.get("run"):
            continue
        if not (Path(row["run"]) / "state.sqlite").exists():
            continue
        task = next(task for task in spec["tasks"] if task["name"] == row["task"])
        row["measures"] = benchmark.measure(
            row["run"], spec["proposals"], task.get("reference_fitness")
        )
        row["measured_at_publication"] = True
        if row["arm"] == "openevolve":
            # Older imported snapshots did not project the bridge attempt count.
            sidecar = Path(row["run"]).parent / "openevolve_output/bridge-usage.jsonl"
            if sidecar.exists():
                attempts = [
                    loads(line)
                    for line in sidecar.read_text().splitlines()
                    if line.strip()
                ]
                physical = sum(a.get("outcome") != "cost_limit" for a in attempts)
                row["measures"]["physical_attempts"] = physical
                row["measures"]["funnel"]["proposer_attempts"] = physical
                row["physical_count_source"] = str(sidecar)
        if row["status"] == "completed" and not row["measures"]["budget_complete"]:
            row.update(
                status="incomplete", reason="logical_proposal_budget_not_reached"
            )
    benchmark.resolve_references(rows, spec["tasks"])
    expected = len(spec["tasks"]) * len(spec["arms"]) * spec["replicates"]
    args.out.mkdir(parents=True, exist_ok=True)
    complete = not interruptions and len(rows) == expected
    benchmark.report(rows, args.out, "development", complete=complete)
    report = args.out / "DEV_REPORT.md"
    snapshot = datetime.now(UTC).isoformat()
    costs = sum(
        row.get("measures", {}).get("usage", {}).get("cost_by_basis", {}).get(basis, 0)
        for row in rows
        for basis in spec["cost_bases"]
    )
    probe = probes(args.probe_ledger, spec["cost_bases"])
    recorded = sum(row["status"] != "not_run" for row in rows)
    unknown = (
        bool(matrix.get("unknown_usage"))
        or probe["unknown"]
        or any(
            row.get("measures", {}).get("usage", {}).get("unknown_cost_records", 0)
            or row.get("measures", {})
            .get("usage", {})
            .get("by_status", {})
            .get("missing", 0)
            for row in rows
        )
    )
    prefix = f"# Phase 3 development evidence snapshot\n\nSnapshot: {snapshot}. Recorded cells: {recorded}/{expected}.\n\n"
    prefix += (
        "**Campaign interrupted ("
        + "; ".join(str(i.get("reason")) for i in interruptions)
        + "). No automatic rerun. This is partial evidence, not acceptance.**\n\n"
        if interruptions
        else "**Campaign still in progress; this is a partial snapshot, not acceptance.**\n\n"
        if len(rows) < expected
        else f"**Exploratory {spec['replicates']}-replicate campaign; adoption decisions are in adoption.json.**\n\n"
    )
    threshold = (
        f"operator total threshold: ${probe['operator_cost_usd']}"
        if probe["operator_cost_usd"] is not None
        else "operator total threshold: not recorded"
    )
    prefix += (
        f"Recorded-cell reported cost: ${costs:.6f}; outside-matrix probes ({len(probe['names'])} recorded"
        + (f" in {args.probe_ledger.name}" if args.probe_ledger else "")
        + f"): ${probe['cost']:.6f}; known reported total: ${costs + probe['cost']:.6f}. "
        f"Unknown usage: {str(unknown).lower()}. Missing/unpriced calls are unknown, never free. "
        f"Matrix threshold: ${spec['cost_usd']}; {threshold}.\n\n"
    )
    prefix += "No held-out/final evaluations were run. No new-record or superiority claim is made from development fitness.\n\n"
    prefix += (
        "References:\n\n"
        + "".join(
            f"- {task['name']}: "
            + (
                f"{task['reference_fitness']} ({task['reference_kind']}; {task['reference_source']})"
                if "reference_fitness" in task
                else "best fitness observed over every arm (best-observed)"
            )
            + "\n"
            for task in spec["tasks"]
        )
        + "\n"
    )
    atomic_write(report, prefix + report.read_text())
    registrations = loads(args.techniques.read_bytes())["registrations"]
    arms = {arm.get("technique"): arm["name"] for arm in spec["arms"]}
    decisions = []
    for registration in registrations:
        decision = benchmark.adoption(
            rows,
            args.baseline,
            arms.get(registration["name"], registration["name"]),
            multiobjective=registration.get("multiobjective", False)
            and not registration.get("capability_default", False),
            capability_default=registration.get("capability_default", False),
        )
        decision["registration"] = registration["name"]
        decisions.append(decision)
    atomic_write(
        args.out / "adoption.json",
        dumps(
            {
                "schema": "universal-evolve/adoption-decisions/1",
                "phase": "development",
                "locked": False,
                # Publishing never changes defaults; "adopted" lists eligible decisions.
                "defaults_changed": False,
                "adopted": [d["registration"] for d in decisions if d["adopt"]],
                "decisions": decisions,
                "measured_with": benchmark.measured_with(),
            }
        )
        + "\n",
    )
    atomic_write(
        args.out / "DEV_RESULTS.json",
        dumps(
            {
                **matrix,
                "results": rows,
                "snapshot": snapshot,
                "recorded_cells": recorded,
                "expected_cells": expected,
                "campaign_complete": complete,
                "campaign_status": "interrupted"
                if interruptions
                else "in_progress"
                if len(rows) < expected
                else "finished",
                "interruptions": interruptions,
                "observed_cost": costs,
                "probe_cost": probe["cost"],
                "operator_cost_usd": probe["operator_cost_usd"],
                "unknown_usage": unknown,
                "source_matrix": str(args.matrix.resolve()),
                "published_with": benchmark.measured_with(),
            }
        )
        + "\n",
    )
    print(
        dumps(
            {
                "report": str(report),
                "recorded_cells": recorded,
                "expected_cells": expected,
                "model_calls": 0,
                "defaults_changed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
