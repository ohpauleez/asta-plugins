"""Manifest-driven comparisons and pre-registered adoption analysis.

No final data is used by development runs. Mock runs and fewer than five
replicates cannot adopt techniques. Existing cell results are never overwritten,
and measuring a recorded run never writes to it.
"""

import fcntl
import hashlib
import json
import math
import os
import random
import re
import shutil
import signal
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path
from urllib.request import pathname2url

from . import __version__, evaluation, selection
from .config import input_files, load, work_root
from .errors import EvolveError
from .formats import atomic_write, dumps, loads, timestamp
from .projector import run_record
from .store import empty_state

ARMS = {"native-message", "native-files", "openevolve", "shinkaevolve"}
BASES = {"native-reported", "api-list-price-estimate"}
# Plan §17.1 and §17.4: the pre-registered development tasks of each rule. Revision
# 7 replaced the revision-6 tasks, which saturated or started at the reference.
SINGLE_OBJECTIVE_TASKS = (
    "circle-packing-rect-32",
    "function-minimization-10d",
    "symbolic-regression-extrapolation",
    "prompt-classification-12",
    "k-module-6x6",
)
MULTIOBJECTIVE_TASKS = (
    "budgeted-minimization-10d",
    "parsimonious-regression-extrapolation",
)
REPLICATES = 5
# Plan §17.4 calibration: the band the baseline's median π at the proposal budget
# should reach in the pilot before technique data are collected on a task.
CALIBRATION_BAND = (0.2, 0.8)
# The registered technique switches (benchmarks/techniques.json). An arm may set
# only these keys or keys inside them; anything else could change the evaluator,
# the budget or the proposer identity that every arm shares.
TECHNIQUE_SWITCHES = {
    "diverse-seeds": "search.init.diverse_seeds",
    "immediate-repair": "search.repair.immediate",
    "research-trigger": "search.research.after",
    "explore": "search.explore",
    "proposer-tiers": "proposer.tiers",
    "proposer-ensemble": "proposer.models",
    "island-models": "search.island_models",
    "cost-aware-ucb": "search.bandit",
    "exploit-preset": "search.preset",
    "periodic-notes": "search.notes.interval",
    "map-elites-cells": "search.archive",
    "behavior-dedup": "search.dedup",
    "promotion": "evaluate.promote",
    "pareto-selection": "search.selection",
    "front-inspirations-off": "search.front_inspirations",
}
# Tier and ensemble entries may vary the model (that is the technique), never
# the agent, billing, Headless binary, mode or profile.
PROPOSER_CHOICE_KEYS = {"name", "operators", "model", "effort", "weight"}
REFERENCE_KINDS = {"published", "best-known", "theoretical"}
STEP_SECONDS = 900


def _registered(key):
    return any(
        key == switch or key.startswith(switch + ".")
        for switch in TECHNIQUE_SWITCHES.values()
    )


def _override_ok(item):
    if not isinstance(item, str) or "=" not in item:
        return False
    key, value = (part.strip() for part in item.split("=", 1))
    if not _registered(key):
        return False
    if key in {"proposer.tiers", "proposer.models"}:
        try:
            choices = tomllib.loads("value = " + value)["value"]
        except (ValueError, TypeError):
            return False
        return isinstance(choices, list) and all(
            isinstance(choice, dict) and not set(choice) - PROPOSER_CHOICE_KEYS
            for choice in choices
        )
    return not key.startswith(("proposer.tiers.", "proposer.models."))


def manifest(path):
    value = loads(Path(path).read_bytes())
    allowed = {
        "schema",
        "phase",
        "mode",
        "authorize",
        "tasks",
        "arms",
        "replicates",
        "proposals",
        "cost_usd",
        "cost_bases",
        "agent",
        "model",
        "effort",
        "billing",
        "headless",
        "work_root",
        "seed",
        "timeout_seconds",
        "decisions",
    }
    if (
        not isinstance(value, dict)
        or set(value) - allowed
        or value.get("schema") != "universal-evolve/benchmark/1"
    ):
        raise EvolveError("invalid_benchmark_manifest", 3)
    for key in ("replicates", "proposals"):
        if type(value.get(key)) is not int or value[key] < 1:
            raise EvolveError("invalid_benchmark_" + key, 3)
    if (
        type(value.get("cost_usd")) not in (int, float)
        or not math.isfinite(value["cost_usd"])
        or value["cost_usd"] <= 0
        or not isinstance(value.get("model"), str)
        or not value["model"].strip()
    ):
        raise EvolveError("benchmark_requires_pinned_model_and_cost_threshold", 3)
    if (
        not isinstance(value.get("phase", "development"), str)
        or not isinstance(value.get("mode", "live"), str)
        or value.get("phase", "development") not in {"development", "final"}
        or value.get("mode", "live") not in {"live", "mock"}
    ):
        raise EvolveError("invalid_benchmark_phase_or_mode", 3)
    if any(
        key in value and (not isinstance(value[key], str) or not value[key])
        for key in ("agent", "effort", "billing", "headless", "work_root", "decisions")
    ):
        raise EvolveError("invalid_benchmark_setting", 3)
    if any(
        not isinstance(value.get(key), list) or not value[key]
        for key in ("tasks", "arms")
    ):
        raise EvolveError("benchmark_matrix_is_empty", 3)
    if "authorize" in value and type(value["authorize"]) is not bool:
        raise EvolveError("invalid_benchmark_authorization", 3)
    if "timeout_seconds" in value and (
        type(value["timeout_seconds"]) is not int or value["timeout_seconds"] <= 0
    ):
        raise EvolveError("invalid_benchmark_timeout", 3)
    if "seed" in value and type(value["seed"]) is not int:
        raise EvolveError("invalid_benchmark_seed", 3)

    def name(row):
        return (
            isinstance(row, dict)
            and isinstance(row.get("name"), str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", row["name"])
        )

    for task in value["tasks"]:
        if (
            not name(task)
            or set(task)
            - {
                "name",
                "path",
                "reference_fitness",
                "reference_kind",
                "reference_source",
            }
            or not isinstance(task.get("path"), str)
            or not task["path"]
        ):
            raise EvolveError("invalid_benchmark_task", 3)
        # A reference must say what it is: a published result, the best known
        # value (with its source), or a theoretical bound.
        if ("reference_fitness" in task) != ("reference_kind" in task) or (
            "reference_fitness" in task
            and (
                type(task["reference_fitness"]) not in (int, float)
                or not math.isfinite(task["reference_fitness"])
                or task["reference_kind"] not in REFERENCE_KINDS
                or not isinstance(task.get("reference_source"), str)
                or not task["reference_source"].strip()
            )
        ):
            raise EvolveError("invalid_benchmark_reference", 3)
        if "reference_source" in task and "reference_fitness" not in task:
            raise EvolveError("invalid_benchmark_reference", 3)
    if len({t["name"] for t in value["tasks"]}) != len(value["tasks"]):
        raise EvolveError("duplicate_benchmark_task", 3)
    for arm in value["arms"]:
        if (
            not name(arm)
            or set(arm) - {"name", "kind", "set", "technique"}
            or not isinstance(arm.get("kind"), str)
            or arm["kind"] not in ARMS
            or "technique" in arm
            and arm["technique"] not in TECHNIQUE_SWITCHES
        ):
            raise EvolveError("invalid_benchmark_arm", 3)
        if not isinstance(arm.get("set", []), list) or not all(
            _override_ok(item) for item in arm.get("set", [])
        ):
            raise EvolveError("invalid_benchmark_arm_overrides", 3)
    if len({a["name"] for a in value["arms"]}) != len(value["arms"]):
        raise EvolveError("duplicate_benchmark_arm", 3)
    value.setdefault("cost_bases", sorted(BASES))
    if (
        not isinstance(value["cost_bases"], list)
        or not value["cost_bases"]
        or any(b not in BASES for b in value["cost_bases"])
        or len(set(value["cost_bases"])) != len(value["cost_bases"])
    ):
        raise EvolveError("invalid_benchmark_cost_basis", 3)
    value.setdefault("phase", "development")
    value.setdefault("mode", "live")
    return value


def read_state(path):
    """A recorded run's committed state, read through a read-only connection.

    No recovery, projection or lock: measuring never changes the record.
    """
    database = Path(path) / "state.sqlite"
    if not database.is_file():
        raise EvolveError(f"not_a_run: {path}")
    # Without a write-ahead log nothing is pending and nobody is writing, so read
    # the file as immutable: SQLite then creates no -wal or -shm file beside it.
    wal = Path(str(database) + "-wal").exists()
    connection = sqlite3.connect(
        "file:"
        + pathname2url(str(database.resolve()))
        + ("?mode=ro" if wal else "?mode=ro&immutable=1"),
        uri=True,
    )
    try:
        connection.execute("BEGIN")
        state = empty_state()
        for collection, key, body in connection.execute(
            "SELECT collection,id,body FROM objects"
        ):
            if collection == "run":
                state["run"] = json.loads(body)
            else:
                state[collection][key] = json.loads(body)
        seq = connection.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[
            0
        ]
        connection.execute("COMMIT")
        return state, seq
    finally:
        connection.close()


def measured_with():
    """The code that computed a measure, so later readers can tell."""
    return {
        "universal_evolve": __version__,
        "benchmark_py_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


TOKEN_KEYS = (
    "input_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "output_tokens",
    "reasoning_tokens",
)


def _evaluator_usage(record):
    source = record.get("source") or {}
    return "launch" in source or "engine_evaluation" in source


def effort(records):
    """Token totals (None when any record lacks one), Headless's raw total, and by basis."""
    tokens = {
        key: sum(r[key] for r in records)
        if records and all(r.get(key) is not None for r in records)
        else None
        for key in TOKEN_KEYS
    }
    totals = [
        r.get("raw", {}).get("totalTokens") if isinstance(r.get("raw"), dict) else None
        for r in records
    ]
    by_basis = {}
    for record in records:
        basis = by_basis.setdefault(
            record.get("cost_basis") or "none",
            {"records": 0, **{key: 0 for key in TOKEN_KEYS}},
        )
        basis["records"] += 1
        for key in TOKEN_KEYS:
            if basis[key] is not None:
                basis[key] = (
                    None if record.get(key) is None else basis[key] + record[key]
                )
    return {
        "records": len(records),
        "tokens": tokens,
        "total_tokens": sum(totals)
        if totals and all(type(v) is int for v in totals)
        else None,
        "tokens_by_cost_basis": by_basis,
        "statuses": {
            status: sum(r.get("usage_status") == status for r in records)
            for status in sorted({r.get("usage_status") for r in records})
        },
    }


def measure(path, proposals, reference=None):
    state, seq = read_state(path)
    status = run_record(state, seq)
    packets = sorted(state["packets"].values(), key=lambda p: p["id"])[:proposals]
    eligible = {p.get("candidate") for p in packets}
    seeds = sorted(
        [c for c in state["candidates"].values() if c["origin"] == "seed"],
        key=lambda c: c["seq_created"],
    )
    best = selection.ranked(
        c
        for c in state["candidates"].values()
        if c["origin"] == "seed" or c["id"] in eligible
    )
    seed = seeds[0]["fitness"] if seeds else None
    f_best = best[0]["fitness"] if best else None
    progress = (
        (f_best - seed) / (reference - seed)
        if f_best is not None
        and seed is not None
        and reference is not None
        and reference > seed
        else None
    )
    curve, incumbent = [], seed
    valid, improvements, duplicates = 0, 0, 0
    for packet in packets:
        candidate = state["candidates"].get(packet.get("candidate"), {})
        duplicates += bool(candidate.get("functional_duplicate_of"))
        fitness = candidate.get("fitness")
        if fitness is not None:
            valid += 1
            if incumbent is None or fitness > incumbent:
                improvements += 1
                incumbent = fitness
        curve.append(incumbent)
    # A native run stops once a candidate reaches the task's `target` (§5.2); exports
    # run on. Its best-so-far curve stays where it is, so it is carried forward to
    # the budget and the run counts as complete (§17.3), flagged.
    stopped_at_target = (
        state["run"].get("stop_reason") == "target" and len(packets) < proposals
    )
    if stopped_at_target:
        curve += [incumbent] * (proposals - len(curve))
    auc = None
    if (
        status["history_complete"]
        and reference is not None
        and seed is not None
        and reference > seed
        and len(curve) >= proposals
        and all(f is not None for f in curve)
    ):
        auc = (
            sum((f - seed) / (reference - seed) for f in curve[:proposals]) / proposals
        )
    records = list(state["usage"].values())
    proposer = effort([r for r in records if not _evaluator_usage(r)])
    evaluator = effort([r for r in records if _evaluator_usage(r)])
    attempts = status["funnel"]["proposer_attempts"]
    if state["run"].get("funnel_import"):
        attempts = state["run"]["funnel_import"].get("physical_proposer_attempts")
    imported = bool(state["run"].get("import"))
    launches = (
        state["run"].get("import_evaluator_launches")
        if imported
        else status["budgets"]["launched"]
    )
    objectives = [o["name"] for o in state["run"]["config"].get("objectives") or []]
    return {
        "logical_proposals": len(packets),
        "proposal_budget": proposals,
        "budget_complete": len(packets) == proposals or stopped_at_target,
        "stopped_at_target": stopped_at_target,
        "fitness_curve": curve if status["history_complete"] else None,
        "seed_fitness": seed,
        "best_fitness": f_best,
        "best_combined_score": f_best if objectives else None,
        "objectives": objectives,
        "progress": progress,
        "auc": auc,
        "valid_rate": valid / len(packets) if packets else None,
        "proposals_per_improvement": len(packets) / improvements
        if improvements
        else None,
        "functional_duplicate_share": duplicates / len(packets) if packets else None,
        "physical_attempts": attempts,
        # Proposer effort (packets, notes, bridge and shim calls) is the §17.4
        # effort measure; evaluator model calls (judges, classifiers) are separate.
        "proposer_effort": proposer,
        "proposer_total_tokens_per_proposal": proposer["total_tokens"] / len(packets)
        if proposer["total_tokens"] is not None and packets
        else None,
        "proposer_tokens_per_proposal": {
            key: value / len(packets) if value is not None and packets else None
            for key, value in proposer["tokens"].items()
        },
        "evaluator_effort": evaluator,
        "evaluator_launches": launches,
        "functional_duplicates": status["funnel"]["functional_duplicates"],
        "history_complete": status["history_complete"],
        "hypervolume": status.get("hypervolume"),
        "evaluation_identity": state["run"].get("evaluation_identity"),
        "usage": status["usage"],
        "funnel": status["funnel"],
        "final": loads((Path(path) / "final.json").read_bytes())
        if (Path(path) / "final.json").exists()
        else None,
        "measured_with": measured_with(),
    }


def bootstrap(differences, seed=0, samples=2000):
    rng = random.Random(seed)
    estimates = sorted(
        statistics.median(rng.choices(differences, k=len(differences)))
        for _ in range(samples)
    )
    return [
        estimates[int(0.05 * samples)],
        estimates[min(samples - 1, int(0.95 * samples))],
    ]


def _proposer_effort(measures):
    """Tokens per logical proposal, or None when usage is incomplete."""
    effort_ = measures.get("proposer_effort") or {}
    tokens = effort_.get("tokens") or {}
    # Headless reports exclusive reasoning for OpenCode, but overlapping
    # reasoning for some other agents. Prefer its normalized raw total.
    total = (
        effort_.get("total_tokens")
        if effort_.get("total_tokens") is not None
        else sum(tokens.values())
        if tokens
        and all(v is not None for v in tokens.values())
        and not tokens.get("reasoning_tokens")
        else None
    )
    proposals = measures.get("logical_proposals")
    return total / proposals if total is not None and proposals else None


def _effort_ratio(left, right):
    a, b = _proposer_effort(left), _proposer_effort(right)
    if a is None or b is None:
        # Physical attempts when usage is missing (§17.4 condition 4).
        a = (
            left["physical_attempts"] / left["logical_proposals"]
            if left.get("physical_attempts") and left.get("logical_proposals")
            else None
        )
        b = (
            right["physical_attempts"] / right["logical_proposals"]
            if right.get("physical_attempts") is not None
            and right.get("logical_proposals")
            else None
        )
    return b / a if a and b is not None else math.inf


def _complete(row):
    m = row.get("measures")
    return (
        row.get("status") == "completed"
        and isinstance(m, dict)
        and m.get("budget_complete") is True
        and not m.get("final")
    )


def _paired(grouped, task, baseline, technique, metric):
    """Every replicate of both arms, or the reason the task is ineligible.

    A failed, timed-out, incomplete, skipped or unrun replicate of either arm
    makes the task ineligible: survivors are never compared on their own.
    """
    arms = grouped.get(task, {})
    left, right = arms.get(baseline, {}), arms.get(technique, {})
    replicates = sorted(set(left) | set(right))
    rows = [*left.values(), *right.values()]
    if any(row.get("mode") == "mock" for row in rows):
        return {"decision": "mock_results_cannot_adopt"}, None
    if len(replicates) < REPLICATES:
        return {
            "decision": "insufficient_live_replicates",
            "replicates": len(replicates),
        }, None
    missing = [
        {
            "arm": arm,
            "replicate": r,
            "status": rows_[r].get("status") if r in rows_ else "absent",
        }
        for arm, rows_ in ((baseline, left), (technique, right))
        for r in replicates
        if r not in rows_ or not _complete(rows_[r])
    ]
    if missing:
        return {"decision": "incomplete_replicates", "replicates": missing}, None
    pairs = [(left[r], right[r]) for r in replicates]
    if any(
        a.get("scoring_identity") is None
        or a.get("scoring_identity") != b.get("scoring_identity")
        for a, b in pairs
    ):
        return {"decision": "evaluation_identity_mismatch"}, None
    if any(
        p["measures"].get(metric) is None or p["measures"].get("valid_rate") is None
        for pair in pairs
        for p in pair
    ):
        return {"decision": "missing_measure"}, None
    return None, pairs


def adoption(
    results,
    baseline,
    technique,
    *,
    multiobjective=False,
    capability_default=False,
    tasks=None,
):
    """The pre-registered §17.4 decision for one technique against the baseline.

    - single-objective (default): the five single-objective development tasks;
    - ``multiobjective``: Pareto selection on both multi-objective tasks;
    - ``capability_default``: the technique arm turns a default-on capability
      off (front inspirations); the default is turned off when the capability's
      hypervolume effect (baseline minus technique) is credibly negative on
      either multi-objective task: its 90% interval lies entirely below 0.
    """
    rule = (
        "capability_default"
        if capability_default
        else "multi_objective"
        if multiobjective
        else "single_objective"
    )
    required = list(
        tasks
        if tasks is not None
        else SINGLE_OBJECTIVE_TASKS
        if rule == "single_objective"
        else MULTIOBJECTIVE_TASKS
    )
    grouped = {}
    for row in results:
        if (
            row.get("phase", "development") == "development"
            and row.get("task") in required
            and row.get("arm") in {baseline, technique}
        ):
            grouped.setdefault(row["task"], {}).setdefault(row["arm"], {})[
                row["replicate"]
            ] = row
    metric = "progress" if rule == "single_objective" else "hypervolume"
    decisions = {}
    for task in required:
        if rule != "single_objective" and any(
            not (row.get("measures") or {}).get("objectives") and _complete(row)
            for arm in grouped.get(task, {}).values()
            for row in arm.values()
        ):
            decisions[task] = {"decision": "task_declares_no_objectives"}
            continue
        refusal, pairs = _paired(grouped, task, baseline, technique, metric)
        if refusal:
            decisions[task] = refusal
            continue
        differences = [
            right["measures"][metric] - left["measures"][metric]
            for left, right in pairs
        ]
        interval = bootstrap(differences)
        median = statistics.median(differences)
        decision = {
            "decision": "evaluated",
            "replicates": len(pairs),
            "metric": metric,
            "differences": differences,
            "median_difference": median,
            "interval_90": interval,
        }
        if rule == "capability_default":
            # The capability's own effect is baseline (on) minus technique (off).
            effect = [-interval[1], -interval[0]]
            decision.update(
                capability_effect_interval_90=effect,
                credibly_negative=effect[1] < 0,
            )
            decisions[task] = decision
            continue
        rates = [
            right["measures"]["valid_rate"] - left["measures"]["valid_rate"]
            for left, right in pairs
        ]
        ratios = [
            _effort_ratio(left["measures"], right["measures"]) for left, right in pairs
        ]
        if rule == "single_objective":
            # Pre-registered secondary measure (§17.4): reported, never decisive.
            aucs = [
                (left["measures"].get("auc"), right["measures"].get("auc"))
                for left, right in pairs
            ]
            if all(a is not None and b is not None for a, b in aucs):
                auc_differences = [b - a for a, b in aucs]
                decision["auc_secondary"] = {
                    "differences": auc_differences,
                    "median_difference": statistics.median(auc_differences),
                    "interval_90": bootstrap(auc_differences),
                }
            else:
                decision["auc_secondary"] = None
        decision.update(
            improves=median >= (0.02 if multiobjective else 0.05) and interval[0] > 0,
            credible_regression=interval[1] < 0,
            median_valid_rate_change=statistics.median(rates),
            valid_rate_ok=statistics.median(rates) >= -0.05,
            median_effort_ratio=statistics.median(ratios),
            effort_ok=statistics.median(ratios) <= 1.25,
        )
        if multiobjective:
            if any(
                p["measures"].get("best_combined_score") is None
                for pair in pairs
                for p in pair
            ):
                decisions[task] = {"decision": "missing_combined_score"}
                continue
            scalar = bootstrap(
                [
                    right["measures"]["best_combined_score"]
                    - left["measures"]["best_combined_score"]
                    for left, right in pairs
                ]
            )
            decision.update(
                combined_score_interval_90=scalar,
                credible_regression=decision["credible_regression"] or scalar[1] < 0,
            )
        decisions[task] = decision
    evaluated = [d for d in decisions.values() if d["decision"] == "evaluated"]
    complete = len(evaluated) == len(required)
    result = {
        "schema": "universal-evolve/adoption/1",
        "rule": rule,
        "technique": technique,
        "baseline": baseline,
        "required_tasks": required,
        "required_replicates": REPLICATES,
        "tasks": decisions,
        # Not evaluated means null, never a vacuous true.
        "no_regression": None,
        "valid_rate_ok": None,
        "effort_ok": None,
    }
    if rule == "capability_default":
        negative = [t for t, d in decisions.items() if d.get("credibly_negative")]
        result.update(
            adopt=bool(negative),
            default_turned_off=bool(negative),
            decision="eligible" if complete or negative else "insufficient_evidence",
            reason=f"Credibly negative hypervolume effect on {', '.join(negative)}: the default is turned off."
            if negative
            else "No credibly negative hypervolume effect on either task: the default stays on."
            if complete
            else "Insufficient evidence on "
            + ", ".join(t for t, d in decisions.items() if d["decision"] != "evaluated")
            + ": the default stays on.",
        )
        return result
    wins = [t for t, d in decisions.items() if d.get("improves")]
    if complete:
        result.update(
            no_regression=not any(d["credible_regression"] for d in evaluated),
            valid_rate_ok=all(d["valid_rate_ok"] for d in evaluated),
            effort_ok=all(d["effort_ok"] for d in evaluated),
        )
    needed = len(required) if multiobjective else 2
    adopt = bool(
        complete
        and len(wins) >= needed
        and result["no_regression"]
        and result["valid_rate_ok"]
        and result["effort_ok"]
    )
    result.update(
        adopt=adopt,
        decision="eligible" if complete else "insufficient_evidence",
        wins=wins,
        reason=(
            f"Adopted: credible wins on {', '.join(wins)}, no credible regression, valid rate and effort within limits."
            if adopt
            else f"Not adopted: {len(wins)} credible win(s) of {needed} needed"
            + ("" if result["no_regression"] else "; a credible regression")
            + (
                ""
                if result["valid_rate_ok"]
                else "; valid rate dropped more than 5 points"
            )
            + ("" if result["effort_ok"] else "; effort rose more than 25%")
            + "."
            if complete
            else "Insufficient evidence: "
            + "; ".join(
                f"{t}: {d['decision']}"
                for t, d in decisions.items()
                if d["decision"] != "evaluated"
            )
            + "."
        ),
    )
    return result


def _cell(value, digits=4):
    if value is None:
        return "not available"
    if isinstance(value, float):
        return f"{value:.{digits}g}"
    return str(value)


def calibration(results):
    """Each task's baseline arms against the §17.4 calibration band.

    A task whose baseline median π at the budget lies outside the band cannot show
    a 0.05 gain (above) or is mostly noise (below); it is re-tuned before any
    technique data are collected. Technique arms are not calibration evidence.
    """
    low, high = CALIBRATION_BAND
    grouped = {}
    for row in results:
        if row.get("technique") or row.get("phase", "development") != "development":
            continue
        grouped.setdefault((row["task"], row["arm"]), []).append(row)
    summary = []
    for (task, arm), rows in grouped.items():
        measured = [r["measures"] for r in rows if _complete(r)]
        values = [m["progress"] for m in measured if m.get("progress") is not None]
        aucs = [m["auc"] for m in measured if m.get("auc") is not None]
        median = statistics.median(values) if values else None
        status = (
            "seed at reference"
            if any(m.get("seed_at_reference") for m in measured)
            else "not available"
            if median is None
            else "above band"
            if median > high
            else "below band"
            if median < low
            else "in band"
        )
        summary.append(
            {
                "task": task,
                "arm": arm,
                "replicates": len(values),
                "median_progress": median,
                "median_auc": statistics.median(aucs) if aucs else None,
                "status": status,
            }
        )
    return summary


def report(results, directory, phase, *, complete=False):
    """DEV_REPORT.md, or FINAL_REPORT.md once a locked final matrix is complete.

    A final campaign in progress writes FINAL_REPORT.in-progress.md instead, so
    an interrupted campaign can resume in the same directory.
    """
    lines = [
        "# "
        + ("Exploratory development" if phase == "development" else "Locked final")
        + " matrix",
        "",
        f"Campaign: {'complete' if complete else 'in progress'}. Logical proposals are the budget unit; physical effort is reported separately. Mock or fewer than five live replicates cannot change defaults.",
        "",
        "## Measures (§17.3)",
        "",
        "π is normalized progress against the task's reference (kind in the last column); best is the best-at-budget fitness (for minimize tasks, the negated score); hypervolume and best combined score apply to multi-objective tasks only.",
        "",
        "| Task | Arm | Replicate | Status | π | Best | AUC | Valid rate | Proposals per improvement | Duplicate share | Proposer tokens per proposal | Hypervolume | Best combined score | Reference |",
        "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in results:
        m = row.get("measures", {})
        lines.append(
            "| "
            + " | ".join(
                [
                    row["task"],
                    row["arm"],
                    str(row["replicate"]),
                    row["status"],
                    "seed at reference"
                    if m.get("seed_at_reference")
                    else _cell(m.get("progress")),
                    _cell(m.get("best_fitness"), 10),
                    _cell(m.get("auc")),
                    _cell(m.get("valid_rate")),
                    _cell(m.get("proposals_per_improvement")),
                    _cell(m.get("functional_duplicate_share")),
                    _cell(m.get("proposer_total_tokens_per_proposal")),
                    _cell(m.get("hypervolume"))
                    if m.get("objectives")
                    else "not applicable",
                    _cell(m.get("best_combined_score"))
                    if m.get("objectives")
                    else "not applicable",
                    f"{_cell(m.get('reference_fitness'), 10)} ({m.get('reference_kind', 'none')})"
                    if m
                    else "not available",
                ]
            )
            + " |"
        )
    exceeded = [
        row for row in results if row.get("measures", {}).get("reference_exceeded")
    ]
    if exceeded:
        lines += ["", "## References exceeded", ""]
        lines += [
            f"- {row['task']} / {row['arm']} / {row['replicate']}: π = {row['measures']['progress']:.10g} > 1; the reference ({row['measures'].get('reference_kind')}: {row['measures'].get('reference_source')}) is below the observed best."
            for row in exceeded
        ]
    saturated = sorted(
        {
            row["task"]
            for row in results
            if row.get("measures", {}).get("seed_at_reference")
        }
    )
    if saturated:
        lines += ["", "## Seeds at the reference", ""]
        lines += [
            f"- {task}: the seed already scores the reference, so π is undefined and the task cannot discriminate arms or techniques for this model."
            for task in saturated
        ]
    calibrated = calibration(results)
    if calibrated:
        low, high = CALIBRATION_BAND
        lines += [
            "",
            "## Calibration (§17.4)",
            "",
            f"On single-objective tasks, the baseline (core v0 in message mode) should reach a median π between {low} and {high} at the proposal budget; a task outside the band is re-tuned before technique data are collected. Other arms, and multi-objective tasks (judged by hypervolume), are context.",
            "",
            "| Task | Arm | Replicates | Median π | Median AUC | Status |",
            "|---|---|---:|---:|---:|---|",
        ]
        lines += [
            f"| {c['task']} | {c['arm']} | {c['replicates']} | {_cell(c['median_progress'])} | {_cell(c['median_auc'])} | {c['status']} |"
            for c in calibrated
        ]
    reasons = [row for row in results if row.get("reason")]
    if reasons:
        lines += ["", "## Skips, failures and incomplete cells", ""]
        lines += [
            f"- {row['task']} / {row['arm']} / {row['replicate']}: {row['status']}: {row['reason']}"
            for row in reasons
        ]
    lines += [
        "",
        "## Physical effort and cost provenance",
        "",
        "Proposer effort (packets, notes, bridge and shim calls) is the adoption effort measure; evaluator effort (judge and classifier model calls) is reported separately. Reasoning/output overlap is backend-dependent; totals use Headless's raw totalTokens. Costs are observed thresholds, not subscription charges; missing values are unknown, never zero.",
        "",
        "| Task / Arm / Replicate | Wall time (min) | Proposals | Physical attempts | Evaluator launches | Proposer tokens (in / cache read / cache write / out / reasoning / total) | Proposer tokens by cost basis | Evaluator tokens (in / out / total) | Evaluator tokens by cost basis | Cost by basis | Usage statuses |",
        "|---|---:|---:|---:|---:|---|---|---|---|---|---|",
    ]
    for row in results:
        m = row.get("measures", {})
        proposer = m.get("proposer_effort") or {}
        evaluator = m.get("evaluator_effort") or {}
        p_tokens = proposer.get("tokens") or {}
        e_tokens = evaluator.get("tokens") or {}
        lines.append(
            "| "
            + " | ".join(
                [
                    f"{row['task']} / {row['arm']} / {row['replicate']}",
                    _cell(
                        row["wall_seconds"] / 60
                        if row.get("wall_seconds") is not None
                        else None,
                        3,
                    ),
                    _cell(m.get("logical_proposals")),
                    _cell(m.get("physical_attempts")),
                    _cell(m.get("evaluator_launches")),
                    " / ".join(_cell(p_tokens.get(key)) for key in TOKEN_KEYS)
                    + " / "
                    + _cell(proposer.get("total_tokens")),
                    dumps(proposer.get("tokens_by_cost_basis", {}))
                    if m
                    else "not available",
                    " / ".join(
                        _cell(e_tokens.get(key))
                        for key in ("input_tokens", "output_tokens")
                    )
                    + " / "
                    + _cell(evaluator.get("total_tokens")),
                    dumps(evaluator.get("tokens_by_cost_basis", {}))
                    if m
                    else "not available",
                    dumps(m.get("usage", {}).get("cost_by_basis", {})),
                    dumps(m.get("usage", {}).get("by_status", {})),
                ]
            )
            + " |"
        )
    name = (
        "DEV_REPORT.md"
        if phase == "development"
        else "FINAL_REPORT.md"
        if complete
        else "FINAL_REPORT.in-progress.md"
    )
    atomic_write(directory / name, "\n".join(lines) + "\n")
    if phase == "final" and complete:
        (directory / "FINAL_REPORT.in-progress.md").unlink(missing_ok=True)


def resolve_references(results, tasks):
    """Use the best exploratory arm only when no reference was set.

    Every measure records the reference's kind and source; π above 1 (a run
    beat the reference) is flagged, never silently reported.
    """
    for task in tasks:
        rows = [r for r in results if r["task"] == task["name"] and r.get("measures")]
        values = [
            r["measures"]["best_fitness"]
            for r in rows
            if r["measures"].get("best_fitness") is not None
        ]
        reference = task.get("reference_fitness")
        kind, source = task.get("reference_kind"), task.get("reference_source")
        if reference is None and values:
            reference = max(values)
            kind, source = "best-observed", "best fitness over every arm in this matrix"
        for row in rows:
            m = row["measures"]
            m.update(
                reference_fitness=reference,
                reference_kind=kind,
                reference_source=source,
                reference_exceeded=False,
            )
            seed, best = m.get("seed_fitness"), m.get("best_fitness")
            # A seed already at the reference leaves π undefined: the task cannot
            # show progress for this model, which the report states.
            m["seed_at_reference"] = (
                reference is not None and seed is not None and seed >= reference
            )
            if (
                reference is not None
                and seed is not None
                and reference > seed
                and best is not None
            ):
                m["progress"] = (best - seed) / (reference - seed)
                m["reference_exceeded"] = m["progress"] > 1
                curve = m.get("fitness_curve")
                if (
                    curve
                    and m.get("budget_complete")
                    and all(f is not None for f in curve)
                ):
                    m["auc"] = sum(
                        (f - seed) / (reference - seed) for f in curve
                    ) / len(curve)


def ledger_path():
    """The final ledger: every locked final run once, whichever output directory."""
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(state) / "universal-evolve" / "final-ledger.json"


def _ledger(update):
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / "final-ledger.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        entries = loads(path.read_bytes())["entries"] if path.exists() else {}
        result = update(entries)
        atomic_write(
            path,
            dumps({"schema": "universal-evolve/final-ledger/1", "entries": entries})
            + "\n",
        )
        return result


def run(manifest_path, directory, *, allow_final=False):
    # Fail fast for authorization before creating a campaign directory.
    spec = manifest(manifest_path)
    if spec["phase"] == "final" and (
        not allow_final or not spec.get("decisions") or spec["replicates"] != 5
    ):
        raise EvolveError(
            "locked_final_requires_explicit_authorization_frozen_decisions_and_five_replicates",
            7,
        )
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "campaign.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise EvolveError("benchmark_campaign_locked", 8)
        previous = signal.getsignal(signal.SIGTERM)

        def interrupted(signum, frame):
            raise KeyboardInterrupt("benchmark campaign interrupted")

        owns_signal = threading.current_thread() is threading.main_thread()
        if owns_signal:
            signal.signal(signal.SIGTERM, interrupted)
        try:
            return _run(manifest_path, directory, allow_final=allow_final)
        except KeyboardInterrupt:
            state_path = directory / "matrix.json"
            if state_path.exists():
                state = loads(state_path.read_bytes())
                state["interruptions"] = [
                    *state.get("interruptions", []),
                    {"at": timestamp(), "reason": "campaign_signalled"},
                ]
                atomic_write(state_path, dumps(state) + "\n")
            raise EvolveError(
                "benchmark_campaign_interrupted_no_automatic_replay", 3
            ) from None
        finally:
            if owns_signal:
                signal.signal(signal.SIGTERM, previous)


def wait_cell(process, timeout, reason="benchmark_cell_timeout"):
    """A campaign signal must not orphan a cell's separate process group."""

    def terminate():
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=75)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()

    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        terminate()
        raise EvolveError(reason, 3) from None
    except BaseException:
        terminate()
        raise


def _last_error(log):
    """The last ``Error:`` line a step wrote, without the prefix."""
    lines = [
        line[len("Error: ") :]
        for line in log.read_text(errors="replace").splitlines()
        if line.startswith("Error: ")
    ]
    return lines[-1].strip() if lines else "export refused (exit 3)"


def _step(argv, env, timeout, log):
    """One engine command in its own process group, with a timeout."""
    with log.open("ab") as output:
        process = subprocess.Popen(
            argv,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=env,
        )
        code = wait_cell(process, timeout, "benchmark_step_timeout")
    if code:
        raise subprocess.CalledProcessError(code, argv)


def scoring_identity(path, overrides):
    """The evaluation identity an arm's runs share, before anything is dispatched.

    Promotion (a registered technique) changes which candidates reach the
    ranking stage, not how a launch is scored, so it is left out.
    """
    root, config = load(Path(path), tuple(overrides))
    config["evaluate"].pop("promote", None)
    return evaluation.evaluation_identity(config, root)


def draw(task_path, cell, seed):
    """Copy a task with ``draw-target.py`` into the cell and draw its target.

    The copy sits in the campaign directory, outside every proposer workspace;
    the drawn target is an evaluator input, so it is in the evaluation identity.
    """
    copy = cell / "task"
    shutil.copytree(task_path, copy, symlinks=True)
    subprocess.run(
        [sys.executable, "-I", str(copy / "draw-target.py"), str(seed)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    target = copy / "eval/secret/target.json"
    return copy, {
        "seed": seed,
        "target_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    }


def _measure_into(row, run_path, spec, task):
    row["run"] = str(run_path)
    row["measures"] = measure(
        run_path, spec["proposals"], task.get("reference_fitness")
    )
    usage = row["measures"]["usage"]
    cost = sum(usage["cost_by_basis"].get(b, 0) for b in spec["cost_bases"])
    unknown = (
        usage["by_status"].get("missing", 0) > 0
        or usage.get("unknown_cost_records", 0) > 0
    )
    return cost, unknown


def _run(manifest_path, directory, *, allow_final=False):
    spec = manifest(manifest_path)
    parent = Path(manifest_path).resolve().parent
    for task in spec["tasks"]:
        task["path"] = str((parent / task["path"]).resolve())
    if spec["mode"] == "live" and not spec.get("authorize"):
        raise EvolveError("benchmark_live_calls_not_authorized", 7)
    if spec["phase"] == "final":
        if not allow_final or not spec.get("decisions") or spec["replicates"] != 5:
            raise EvolveError(
                "locked_final_requires_explicit_authorization_frozen_decisions_and_five_replicates",
                7,
            )
        decisions = loads((parent / spec["decisions"]).read_bytes())
        if not decisions.get("locked"):
            raise EvolveError("adoption_decisions_not_frozen", 3)
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()
    state_path = directory / "matrix.json"
    previous = (
        loads(state_path.read_bytes())
        if state_path.exists()
        else {"manifest_sha256": digest, "results": []}
    )
    if (
        previous["manifest_sha256"] != digest
        or (directory / "FINAL_REPORT.md").exists()
    ):
        raise EvolveError("benchmark_campaign_cannot_be_replaced_or_finalized_twice", 3)
    results = previous["results"]
    used = max(
        previous.get("observed_cost", 0),
        sum(
            m.get("usage", {}).get("cost_by_basis", {}).get(basis, 0)
            for r in results
            for m in [r.get("measures", {})]
            for basis in spec["cost_bases"]
        ),
    )
    unknown = previous.get("unknown_usage", False) or any(
        r.get("measures", {}).get("usage", {}).get("by_status", {}).get("missing", 0)
        or r.get("measures", {}).get("usage", {}).get("unknown_cost_records", 0)
        for r in results
    )
    root = work_root(
        Path(spec.get("work_root", str(Path.home() / ".cache/universal-evolve/work")))
    )
    binary = (
        str(Path(spec.get("headless", "headless")).resolve())
        if Path(spec.get("headless", "headless")).is_file()
        else spec.get("headless", "headless")
    )
    command = [sys.executable, "-m", "universal_evolve.cli"]
    frozen_environment = (
        "evaluation.environment={PATH="
        + json.dumps(
            str(Path(sys.executable).parent)
            + os.pathsep
            + os.environ.get("PATH", os.defpath)
        )
        + ",HOME="
        + json.dumps(str(Path.home()))
        + ',LANG="C.UTF-8"}'
    )
    wrapper_source = Path(__file__).with_name("templates") / "opencode_no_tools.py"

    def save(complete=False):
        atomic_write(
            state_path,
            dumps(
                {
                    **{
                        k: v
                        for k, v in previous.items()
                        if k in {"interruptions", "final_ledger"}
                    },
                    "schema": "universal-evolve/benchmark-matrix/1",
                    "manifest_sha256": digest,
                    "results": results,
                    "observed_cost": used,
                    "cost_bases": spec["cost_bases"],
                    "unknown_usage": unknown,
                    "complete": complete,
                }
            )
            + "\n",
        )

    if spec["phase"] == "final" and spec["mode"] == "live":
        # Keyed by the held-out data (the dataset version and the final inputs'
        # content), not the full final identity, whose executable fingerprints
        # follow the operator's PATH; the identity is recorded alongside.
        keys = {}
        for task in spec["tasks"]:
            task_root, config = load(Path(task["path"]), (frozen_environment,))
            if "final" not in config:
                raise EvolveError("final_matrix_task_without_final: " + task["name"], 3)
            final_root = (task_root / config["final"]["dir"]).resolve()
            inputs = hashlib.sha256(
                dumps(
                    {
                        name: hashlib.sha256(path.read_bytes()).hexdigest()
                        for name, path in input_files(
                            final_root, config["final"]["inputs"]
                        ).items()
                    }
                ).encode()
            ).hexdigest()
            entry = {
                "task": task["name"],
                "dataset_version": config["final"]["dataset_version"],
                "final_identity": evaluation.evaluation_identity(
                    config, final_root, final=True
                ),
            }
            keys["inputs:" + inputs] = entry
            keys[f"dataset:{task['name']}@{entry['dataset_version']}"] = entry

        def register(entries):
            for key, info in keys.items():
                entry = entries.get(key)
                if entry and (
                    entry["campaign"] != str(directory)
                    or entry["manifest_sha256"] != digest
                    or entry["completed"]
                ):
                    raise EvolveError(
                        "final_dataset_already_used_by_another_campaign: "
                        + info["task"],
                        3,
                    )
                entries.setdefault(
                    key,
                    {
                        **info,
                        "campaign": str(directory),
                        "manifest_sha256": digest,
                        "registered": timestamp(),
                        "completed": False,
                    },
                )

        _ledger(register)
        previous["final_ledger"] = sorted(keys)
    # The matrix exists from the start, so an interruption can always be recorded.
    save()
    for task in spec["tasks"]:
        for arm in spec["arms"]:
            for replicate in range(spec["replicates"]):
                key = (task["name"], arm["name"], replicate)
                if any((r["task"], r["arm"], r["replicate"]) == key for r in results):
                    continue
                row = {
                    "task": task["name"],
                    "arm": arm["name"],
                    "replicate": replicate,
                    "mode": spec["mode"],
                    "phase": spec["phase"],
                    "status": "not_run",
                }
                if arm.get("technique"):
                    row["technique"] = arm["technique"]
                if spec["mode"] == "mock":
                    row["reason"] = "mock_matrix_no_live_dispatch"
                    results.append(row)
                    continue
                cell = directory / f"{task['name']}-{arm['name']}-{replicate}"
                if cell.exists():
                    # An interrupted cell may have spent money or exposed final data.
                    # Never rerun it automatically, even if its result was not
                    # committed; always measure and count what it recorded.
                    row.update(status="failed", reason="interrupted_cell_not_replayed")
                    recorded = next(
                        (
                            path
                            for path in (cell / "run", cell / "export/run")
                            if (path / "state.sqlite").exists()
                        ),
                        None,
                    )
                    if recorded:
                        cost, _ = _measure_into(row, recorded, spec, task)
                        used += cost
                    unknown = True
                    results.append(row)
                    save()
                    continue
                remaining = spec["cost_usd"] - used
                if remaining <= 0 or unknown:
                    row["reason"] = "total_cost_threshold_or_unknown_usage"
                    results.append(row)
                    continue
                cell.mkdir()
                run_path = cell / "run"
                spending, launched = False, False
                row["started"], began = timestamp(), time.monotonic()
                try:
                    task_path = Path(task["path"])
                    replicate_seed = spec.get("seed", 0) + replicate
                    drawn = (task_path / "draw-target.py").is_file()
                    if drawn:
                        # §17.1: k-module's target is drawn per replicate from the
                        # run's RNG seed, the same for every arm of the replicate.
                        task_path, row["target_draw"] = draw(
                            task_path, cell, replicate_seed
                        )
                    elif task["name"].startswith("k-module"):
                        raise EvolveError("k_module_requires_draw_target", 3)
                    overrides = [
                        f"budget.proposals={spec['proposals']}",
                        f"budget.evaluations={max(100, spec['proposals'] * 20)}",
                        f"budget.cost_usd={remaining}",
                        "budget.cost_bases=" + dumps(spec["cost_bases"]),
                        *arm.get("set", []),
                        frozen_environment,
                    ]
                    if drawn:
                        # The secret target stays outside execute's view. Every
                        # arm, so all evaluate under one identity.
                        overrides += [
                            'evaluation.profile="contained"',
                            'evaluation.runtime="bwrap"',
                        ]
                    path, config = load(task_path, tuple(overrides))
                    # Every arm of a task (and replicate, for drawn targets) must
                    # score candidates the same way; checked before any dispatch.
                    row["scoring_identity"] = scoring_identity(
                        task_path,
                        [o for o in overrides if not o.startswith("budget.")],
                    )
                    for other in results:
                        if (
                            other["task"] == task["name"]
                            and other.get("scoring_identity")
                            and (
                                "target_draw" not in row
                                or other.get("target_draw", {}).get("seed")
                                == replicate_seed
                            )
                            and other["scoring_identity"] != row["scoring_identity"]
                        ):
                            raise EvolveError(
                                "evaluation_identity_differs_across_arms", 3
                            )
                    flags = [
                        item for override in overrides for item in ("--set", override)
                    ]
                    proposer = [
                        "--agent",
                        spec.get("agent", "opencode"),
                        "--model",
                        spec["model"],
                        "--effort",
                        spec.get("effort", "high"),
                        "--billing",
                        spec.get("billing", "subscription"),
                        "--headless",
                        binary,
                    ]
                    environment = dict(os.environ)
                    environment.pop("GITHUB_TOKEN", None)
                    environment["PATH"] = (
                        str(Path(sys.executable).parent)
                        + os.pathsep
                        + environment.get("PATH", os.defpath)
                    )
                    if (
                        spec.get("agent", "opencode") == "opencode"
                        and arm["kind"] != "native-files"
                    ):
                        wrapper = cell / "opencode-no-tools"
                        wrapper.write_bytes(wrapper_source.read_bytes())
                        wrapper.chmod(0o755)
                        if environment.get("HEADLESS_AGENT_BIN"):
                            environment["UNIVERSAL_EVOLVE_OPENCODE_BIN"] = environment[
                                "HEADLESS_AGENT_BIN"
                            ]
                        environment["HEADLESS_AGENT_BIN"] = str(wrapper)
                        # run.json's proposer preflight records Headless's own
                        # read-only invocation; the wrapper replaces that policy.
                        row["proposer_tool_policy"] = {
                            "effective": "deny_all_via_opencode_no_tools_wrapper",
                            "wrapper_sha256": hashlib.sha256(
                                wrapper.read_bytes()
                            ).hexdigest(),
                            "denied": [
                                "tool.use",
                                "mcp.use",
                                "plugin.use",
                                "skill.use",
                                "websearch.use",
                            ],
                            "configuration": "empty XDG_CONFIG_HOME, no project or Claude Code configuration, share disabled",
                            "supersedes": "run.json proposer_preflight (Headless --allow read-only)",
                        }
                    elif arm["kind"] == "native-files":
                        row["proposer_tool_policy"] = {
                            "effective": "headless_yolo_in_docker_files_mode"
                        }
                    if "proposer_tool_policy" in row:
                        atomic_write(
                            cell / "proposer-policy.json",
                            dumps(row["proposer_tool_policy"]) + "\n",
                        )
                    steps = cell / "steps.log"
                    if arm["kind"].startswith("native-"):
                        mode = "message" if arm["kind"] == "native-message" else "files"
                        profile = "cooperative" if mode == "message" else "contained"
                        if profile == "contained":
                            try:
                                check = subprocess.run(
                                    ["docker", "info"], capture_output=True, timeout=10
                                )
                            except (OSError, subprocess.TimeoutExpired):
                                check = None
                            if check is None or check.returncode:
                                raise EvolveError(
                                    "contained_proposer_runtime_unavailable", 3
                                )
                        launched = spending = True
                        _step(
                            [
                                *command,
                                "start",
                                str(path),
                                "--run",
                                str(run_path),
                                "--work-root",
                                str(root),
                                "--rng-seed",
                                str(replicate_seed),
                                *flags,
                            ],
                            environment,
                            STEP_SECONDS,
                            steps,
                        )
                        argv = [
                            *command,
                            "run",
                            str(run_path),
                            "--proposer",
                            "headless",
                            "--mode",
                            mode,
                            "--profile",
                            profile,
                            *proposer,
                        ]
                    else:
                        exported = cell / "export"
                        argv = [
                            *command,
                            "export",
                            str(path),
                            "--to",
                            arm["kind"],
                            "--out",
                            str(exported),
                            "--rng-seed",
                            str(replicate_seed),
                            *flags,
                            *proposer,
                        ]
                        if config.get("objectives") and arm["kind"] == "openevolve":
                            argv += ["--mo-features"]
                        launched = True
                        try:
                            _step(argv, environment, STEP_SECONDS, steps)
                        except subprocess.CalledProcessError as exc:
                            if exc.returncode != 3:
                                raise
                            # The engine cannot express the task (§10.1); nothing ran.
                            launched = False
                            raise EvolveError(
                                "unsupported_by_engine: " + _last_error(steps), 3
                            ) from exc
                        argv = ["sh", str(exported / "run.sh")]
                        run_path = exported / "run"
                    spending = True
                    with (cell / "run.log").open("wb") as output:
                        process = subprocess.Popen(
                            argv,
                            stdout=output,
                            stderr=subprocess.STDOUT,
                            start_new_session=True,
                            env=environment,
                        )
                        code = wait_cell(process, spec.get("timeout_seconds", 1800))
                    row["status"] = "completed" if code == 0 else "failed"
                    row["exit_code"] = code
                    if run_path.exists():
                        if spec["phase"] == "final" and code == 0:
                            if (run_path / "final.json").exists():
                                raise EvolveError("benchmark_final_already_exposed", 3)
                            _step(
                                [*command, "finalize", str(run_path), "--json"],
                                environment,
                                spec.get("timeout_seconds", 1800),
                                steps,
                            )
                        cost, missing = _measure_into(row, run_path, spec, task)
                        if code == 0 and not row["measures"]["budget_complete"]:
                            row.update(
                                status="incomplete",
                                reason="logical_proposal_budget_not_reached",
                            )
                        # Account before optional reporting, which can itself fail.
                        used += cost
                        unknown |= missing
                        _step([*command, "report", str(run_path)], None, 300, steps)
                    else:
                        unknown = True
                except (EvolveError, subprocess.CalledProcessError, OSError) as exc:
                    timed_out = isinstance(exc, EvolveError) and str(exc).startswith(
                        ("benchmark_cell_timeout", "benchmark_step_timeout")
                    )
                    row.update(
                        status="timeout"
                        if timed_out
                        else "failed"
                        if launched
                        else "skipped",
                        reason=str(exc),
                    )
                    if (run_path / "state.sqlite").exists() and "measures" not in row:
                        cost, missing = _measure_into(row, run_path, spec, task)
                        used += cost
                        unknown |= missing
                    elif spending and not (run_path / "state.sqlite").exists():
                        unknown = True
                # Context only (§17.2): Shinka serializes its Headless calls.
                row["wall_seconds"] = round(time.monotonic() - began, 3)
                results.append(row)
                save()
                report(results, directory, spec["phase"])
    resolve_references(results, spec["tasks"])
    if spec["phase"] == "final" and spec["mode"] == "live":
        keys = set(previous.get("final_ledger", []))

        def complete(entries):
            for key in keys:
                entries[key]["completed"] = True
                entries[key]["completed_at"] = timestamp()

        _ledger(complete)
    save(complete=True)
    report(results, directory, spec["phase"], complete=True)
    return {
        "matrix": str(state_path),
        "observed_cost": used,
        "results": len(results),
        "phase": spec["phase"],
    }
