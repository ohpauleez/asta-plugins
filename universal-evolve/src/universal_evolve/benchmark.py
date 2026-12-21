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
from collections import deque
from pathlib import Path
from urllib.request import pathname2url

from . import __version__, defaults, evaluation, headless_runtime, selection, slots
from .config import evaluation_budget, input_files, load, work_root
from .errors import EvolveError
from .formats import atomic_write, dumps, duration, loads, timestamp
from .projector import run_record
from .proposers import headless
from .store import empty_state

ARMS = {"native-message", "native-files", "openevolve", "shinkaevolve"}
ORDERS = {"manifest", "longest_first"}
# Model calls a cell's proposer makes at once (native `run --concurrency`, the
# OpenEvolve bridge's concurrency). Shinka serializes its Headless calls.
CELL_MODEL_CALLS = 2
ESTIMATES_SCHEMA = "universal-evolve/benchmark-estimates/1"
PLAN_SCHEMA = "universal-evolve/benchmark-plan/1"
BASES = {"native-reported", "api-list-price-estimate"}
# Plan §17.1 and §17.4: the pre-registered development tasks of each rule. Revision
# 7 replaced the revision-6 tasks, which saturated or started at the reference.
SINGLE_OBJECTIVE_TASKS = (
    "strip-packing-75",
    "function-minimization-10d",
    "symbolic-regression-extrapolation",
    "prompt-classification-12",
    "k-module-6x6",
)
# Run in every matrix as a smoke test and cross-engine comparison; never for adoption
# (it saturates: plan §17.1).
SMOKE_TASKS = ("circle-packing-rect-32",)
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
    "research-trigger": "search.research",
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


def _registration(key):
    """The registered technique whose switch is ``key`` or contains it."""
    return next(
        (
            name
            for name, switch in TECHNIQUE_SWITCHES.items()
            if key == switch or key.startswith(switch + ".")
        ),
        None,
    )


def _override_key(item):
    return item.split("=", 1)[0].strip()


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
        "concurrency",
        "cell_cost_usd",
        "max_model_calls",
        "cell_model_calls",
        "order",
        "estimates",
        "feature_study",
        "response_format",
        "validation_retries",
        "opencode_providers",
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
    for key in ("concurrency", "cell_model_calls"):
        if key in value and (type(value[key]) is not int or value[key] < 1):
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
    if (
        any(
            key in value and (not isinstance(value[key], str) or not value[key])
            for key in (
                "agent",
                "billing",
                "headless",
                "work_root",
                "decisions",
                "estimates",
                "opencode_providers",
            )
        )
        or (
            "effort" in value
            and (
                not isinstance(value["effort"], str)
                or value["effort"] not in ("", *defaults.EFFORTS)
            )
        )
        or (
            "response_format" in value
            and value["response_format"]
            not in {"auto", "json", "fenced", "search-replace"}
        )
        or (
            "validation_retries" in value
            and (
                type(value["validation_retries"]) is not int
                or value["validation_retries"] < 0
            )
        )
    ):
        raise EvolveError("invalid_benchmark_setting", 3)
    if "cell_cost_usd" in value and (
        type(value["cell_cost_usd"]) not in (int, float)
        or not math.isfinite(value["cell_cost_usd"])
        or not 0 < value["cell_cost_usd"] <= value["cost_usd"]
    ):
        raise EvolveError("invalid_benchmark_cell_cost_usd", 3)
    if value.get("concurrency", 1) > 1 and "cell_cost_usd" not in value:
        # Each running cell needs its own cap, reserved against the threshold.
        raise EvolveError("parallel_benchmark_requires_cell_cost_usd", 3)
    if "max_model_calls" in value:
        pools = value["max_model_calls"]
        if type(pools) is int:
            pools = {"default": pools}
        if (
            not isinstance(pools, dict)
            or not pools
            or any(
                not isinstance(name, str)
                or not name.strip()
                or "#" in name
                or type(size) is not int
                or size < 1
                for name, size in pools.items()
            )
        ):
            raise EvolveError("invalid_benchmark_max_model_calls", 3)
    if value.get("order", "manifest") not in ORDERS:
        raise EvolveError("invalid_benchmark_order", 3)
    if value.get("order") == "longest_first" and "estimates" not in value:
        raise EvolveError("longest_first_requires_estimates", 3)
    if any(
        not isinstance(value.get(key), list) or not value[key]
        for key in ("tasks", "arms")
    ):
        raise EvolveError("benchmark_matrix_is_empty", 3)
    if "authorize" in value and type(value["authorize"]) is not bool:
        raise EvolveError("invalid_benchmark_authorization", 3)
    if "feature_study" in value:
        binding = value["feature_study"]
        if (
            not isinstance(binding, dict)
            or set(binding) != {"schema", "campaign", "design_sha256"}
            or binding.get("schema") != "universal-evolve/feature-study/1"
            or not isinstance(binding.get("campaign"), str)
            or not binding["campaign"]
            or not isinstance(binding.get("design_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", binding["design_sha256"])
        ):
            raise EvolveError("invalid_feature_study_binding", 3)
        if (
            value.get("agent", "opencode") != "opencode"
            or value.get("billing", "subscription") != "subscription"
        ):
            raise EvolveError("feature_study_requires_opencode_subscription", 3)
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
    if "feature_study" in value and any(
        "reference_fitness" not in t for t in value["tasks"]
    ):
        raise EvolveError("feature_study_requires_fixed_references", 3)
    task_names = [t["name"] for t in value["tasks"]]
    for arm in value["arms"]:
        named = arm.get("techniques") if isinstance(arm, dict) else None
        if (
            not name(arm)
            or set(arm)
            - {
                "name",
                "kind",
                "set",
                "technique",
                "techniques",
                "set_by_task",
                "tasks",
                "replicates",
            }
            or not isinstance(arm.get("kind"), str)
            or arm["kind"] not in ARMS
            or "technique" in arm
            and (
                not isinstance(arm["technique"], str)
                or arm["technique"] not in TECHNIQUE_SWITCHES
            )
            or "techniques" in arm
            and (
                "technique" in arm
                or not isinstance(named, list)
                or not named
                or any(
                    not isinstance(t, str) or t not in TECHNIQUE_SWITCHES for t in named
                )
                or len(set(named)) != len(named)
            )
        ):
            raise EvolveError("invalid_benchmark_arm", 3)
        # An arm may run a subset of the tasks and the first n replicates, so that
        # several design blocks share one schedule and one cost threshold.
        if "tasks" in arm and (
            not isinstance(arm["tasks"], list)
            or not arm["tasks"]
            or any(t not in task_names for t in arm["tasks"])
            or len(set(arm["tasks"])) != len(arm["tasks"])
        ):
            raise EvolveError("invalid_benchmark_arm_tasks", 3)
        if "replicates" in arm and (
            type(arm["replicates"]) is not int
            or not 1 <= arm["replicates"] <= value["replicates"]
        ):
            raise EvolveError("invalid_benchmark_arm_replicates", 3)
        by_task = arm.get("set_by_task", {})
        if (
            not isinstance(arm.get("set", []), list)
            or not all(_override_ok(item) for item in arm.get("set", []))
            or not isinstance(by_task, dict)
            or any(
                task not in arm.get("tasks", task_names)
                or not isinstance(items, list)
                or not all(_override_ok(item) for item in items)
                for task, items in by_task.items()
            )
        ):
            raise EvolveError("invalid_benchmark_arm_overrides", 3)
        if named and any(
            _registration(_override_key(item)) not in named
            for item in [*arm.get("set", []), *(i for v in by_task.values() for i in v)]
        ):
            # A multi-feature arm records exactly the features it names.
            raise EvolveError("invalid_benchmark_arm_overrides", 3)
        arm["techniques"] = named or ([arm["technique"]] if "technique" in arm else [])
        if len(arm["techniques"]) == 1:
            arm["technique"] = arm["techniques"][0]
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


# Cells may wait for call slots: the limiter, not the number of cells, keeps calls
# within the pools. Validation warns only beyond this factor of oversubscription.
OVERSUBSCRIPTION = 2


def call_pools(spec):
    """The manifest's call pools, ``{pool: slots}``, or None without a limit."""
    pools = spec.get("max_model_calls")
    if pools is None:
        return None
    return {slots.DEFAULT: pools} if type(pools) is int else dict(pools)


def cell_calls(spec, arm):
    """Proposer calls a cell makes at once: Shinka serializes its Headless calls."""
    if arm["kind"] == "shinkaevolve":
        return 1
    return spec.get("cell_model_calls", CELL_MODEL_CALLS)


def native_proposer_overrides(spec, arm):
    """Start-time auxiliary calls must use the same explicit route as run()."""
    from .defaults import HEADLESS

    mode = "message" if arm["kind"] == "native-message" else "files"
    values = {
        "kind": "headless",
        "agent": spec.get("agent", HEADLESS["agent"]),
        "model": spec["model"],
        "effort": spec.get("effort", HEADLESS["effort"]),
        "billing": spec.get("billing", HEADLESS["billing"]),
        "mode": mode,
        "profile": "cooperative" if mode == "message" else "contained",
        "concurrency": cell_calls(spec, arm),
    }
    return [f"proposer.{key}={dumps(value)}" for key, value in values.items()]


def features(arm, task_name=None):
    """Every registration, on when the arm names it."""
    keys = (
        [_override_key(item) for item in cell_overrides(arm, task_name)]
        if task_name is not None
        else None
    )
    return {
        name: name in arm.get("techniques", [])
        and (
            keys is None
            or any(key == switch or key.startswith(switch + ".") for key in keys)
        )
        for name, switch in TECHNIQUE_SWITCHES.items()
    }


def effective_features(config):
    """Configured switches, including the inverse default-on capability."""
    result = {}
    enums = {
        "exploit-preset": "exploit",
        "cost-aware-ucb": "ucb",
        "behavior-dedup": "behavior",
        "pareto-selection": "pareto",
    }
    for name, switch in TECHNIQUE_SWITCHES.items():
        value = config
        for key in switch.split("."):
            value = value.get(key) if isinstance(value, dict) else None
        result[name] = (
            value is False
            if name == "front-inspirations-off"
            else value == enums[name]
            if name in enums
            else bool(value)
        )
    return result


def arm_tasks(spec, arm):
    return arm.get("tasks") or [task["name"] for task in spec["tasks"]]


def design(spec):
    """Which tasks and replicates each arm runs; other cells are absent by design."""
    return {
        arm["name"]: {
            "tasks": arm_tasks(spec, arm),
            "replicates": arm.get("replicates", spec["replicates"]),
        }
        for arm in spec["arms"]
    }


def design_cells(spec):
    """``(task, arm, replicate)`` for every cell in the design, in manifest order."""
    return [
        (task, arm, replicate)
        for task in spec["tasks"]
        for arm in spec["arms"]
        if task["name"] in arm_tasks(spec, arm)
        for replicate in range(arm.get("replicates", spec["replicates"]))
    ]


def cell_overrides(arm, task_name):
    return [*arm.get("set", []), *arm.get("set_by_task", {}).get(task_name, [])]


def manifest_warnings(spec):
    """Settings that are valid but probably not what the operator wants."""
    warnings = []
    pools = call_pools(spec)
    if pools is not None:
        name = slots.pool(pools, spec["model"])
        demand = spec.get("concurrency", 1) * max(
            cell_calls(spec, arm) for arm in spec["arms"]
        )
        if name is None:
            warnings.append(
                f"No call pool covers the proposer model {spec['model']}: its calls "
                "are not limited."
            )
        elif demand > OVERSUBSCRIPTION * pools[name]:
            warnings.append(
                f"concurrency × cell_model_calls = {demand} is more than "
                f"{OVERSUBSCRIPTION} times the '{name}' pool ({pools[name]} slots): "
                "most cells will wait for call slots."
            )
    for arm in spec["arms"]:
        stray = sorted(
            {
                registration
                for task in arm_tasks(spec, arm)
                for item in cell_overrides(arm, task)
                for registration in [_registration(_override_key(item))]
                if registration not in arm["techniques"]
            }
        )
        if stray:
            warnings.append(
                f"Arm {arm['name']} sets switches of registrations it does not name "
                f"({', '.join(stray)}); its rows record them as off. Name them in "
                "`techniques`."
            )
    return warnings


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


def _valid_proposal(candidate):
    """Whether a proposal produced a valid candidate.

    Ranked candidates completed the ranking stage validly. Candidates skipped
    solely by ``evaluate.promote`` (``not_promoted``) also passed every earlier
    stage validly and are not invalid proposals; they remain unranked (no
    fitness) and never enter ``best`` or the fitness curve.
    """
    if candidate.get("fitness") is not None:
        return True
    stages = candidate.get("stages") or []
    return (
        candidate.get("outcome") == "screened_out"
        and candidate.get("outcome_reason") == "not_promoted"
        and bool(stages)
        and all(s.get("valid") is True for s in stages)
    )


def start_timeout_seconds(config: dict, cell_timeout: float) -> float:
    """Timeout for ``universal-evolve start`` inside a benchmark cell.

    ``start`` evaluates every seed (and, with ``search.init.diverse_seeds``,
    generates and evaluates extra seeds via auxiliary Headless calls). Keeps
    the ``STEP_SECONDS`` floor for fast tasks while scaling up to
    ``cell_timeout`` when seed generation/evaluation needs more time.
    """
    init = config["search"].get("init", {})
    diverse = init.get("count", 3) if init.get("diverse_seeds") else 0
    seeds = 1 + len(config["candidate"]["seeds"]) + diverse
    eval_spec = config["evaluate"]
    per_launch = duration(eval_spec["timeout"])
    if "score" in eval_spec:
        per_launch += duration(eval_spec["score_timeout"])
    launches_per_seed = (
        len(eval_spec["stages"])
        * eval_spec["repeats"]
        * (eval_spec["infra_retries"] + 1)
    )
    seed_seconds = seeds * per_launch * launches_per_seed
    proposer_call = (
        duration(config["proposer"]["timeout"])
        + defaults.KILL_MARGIN_SECONDS
        + defaults.PREFLIGHT_CALL_SECONDS * defaults.PREFLIGHT_CALLS
    )
    derived = seed_seconds + diverse * proposer_call + 120
    return min(float(cell_timeout), max(float(STEP_SECONDS), float(derived)))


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
        if _valid_proposal(candidate):
            valid += 1
        fitness = candidate.get("fitness")
        if fitness is not None:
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
    # A not_applicable record (a literature search, a call refused before dispatch)
    # has no tokens to count: it is effort in its own measure, never unknown tokens.
    model = [r for r in records if r.get("usage_status") != "not_applicable"]
    proposer = effort([r for r in model if not _evaluator_usage(r)])
    evaluator = effort([r for r in model if _evaluator_usage(r)])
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
        # Research steps (search.research): searches made and notes written.
        "literature_calls": status["funnel"].get("literature_calls", 0),
        "research_notes": status["funnel"].get("research_notes", 0),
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


def _paired(grouped, task, baseline, technique, metric, design=None):
    """Every replicate of both arms, or the reason the task is ineligible.

    A failed, timed-out, incomplete, skipped or unrun replicate of either arm
    makes the task ineligible: survivors are never compared on their own. With
    the campaign's ``design``, a task or replicate that either arm does not run
    is absent by design, not missing.
    """
    arms = grouped.get(task, {})
    left, right = arms.get(baseline, {}), arms.get(technique, {})
    if design is not None:
        absent = [
            arm
            for arm in (baseline, technique)
            if arm not in design or task not in design[arm]["tasks"]
        ]
        if absent:
            return {"decision": "not_in_design", "arms": absent}, None
        shared = min(design[arm]["replicates"] for arm in (baseline, technique))
        left = {r: row for r, row in left.items() if r < shared}
        right = {r: row for r, row in right.items() if r < shared}
        replicates = list(range(shared))
    else:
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
    design=None,
):
    """The pre-registered §17.4 decision for one technique against the baseline.

    - single-objective (default): the five single-objective development tasks;
    - ``multiobjective``: Pareto selection on both multi-objective tasks;
    - ``capability_default``: the technique arm turns a default-on capability
      off (front inspirations); the default is turned off when the capability's
      hypervolume effect (baseline minus technique) is credibly negative on
      either multi-objective task: its 90% interval lies entirely below 0.

    ``design`` (``{arm: {"tasks", "replicates"}}``, as ``design(spec)`` and
    ``matrix.json`` record it) marks a task either arm does not run as
    ``not_in_design``, and pairs only the replicates both arms run.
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
        refusal, pairs = _paired(grouped, task, baseline, technique, metric, design)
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
        if (
            row.get("technique")
            or row.get("techniques")
            or any((row.get("features") or {}).values())
            or row.get("phase", "development") != "development"
        ):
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
    named = {}
    for row in results:
        techniques = row.get("techniques") or (
            [row["technique"]] if row.get("technique") else []
        )
        if techniques:
            named.setdefault(row["arm"], techniques)
    if named:
        lines += [
            "",
            "## Arm features",
            "",
            "Each technique arm turns on the registered techniques it names; every other registration is off.",
            "",
            "| Arm | Techniques |",
            "|---|---|",
        ]
        lines += [f"| {arm} | {', '.join(names)} |" for arm, names in named.items()]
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


class _InterruptionRecorded(KeyboardInterrupt):
    """The scheduler has recorded the interruption and the cells it stopped."""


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
        except KeyboardInterrupt as exc:
            state_path = directory / "matrix.json"
            if state_path.exists() and not isinstance(exc, _InterruptionRecorded):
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


class CellInterrupted(BaseException):
    """A scheduled campaign was signalled while this cell ran."""


# A scheduled cell's thread holds the campaign's stop event here.
_cell_context = threading.local()
POLL_SECONDS = 0.5


def _stopping():
    """Raise ``CellInterrupted`` before a step starts once the campaign stops."""
    stop = getattr(_cell_context, "stop", None)
    if stop is not None and stop.is_set():
        raise CellInterrupted()


def wait_cell(process, timeout, reason="benchmark_cell_timeout"):
    """A campaign signal must not orphan a cell's separate process group.

    In a scheduled campaign the cell's thread polls the campaign's stop event and
    ends the process group when it is set.
    """
    stop = getattr(_cell_context, "stop", None)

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
        if stop is None:
            return process.wait(timeout=timeout)
        deadline = time.monotonic() + timeout
        while True:
            if stop.is_set():
                terminate()
                raise CellInterrupted()
            try:
                return process.wait(
                    timeout=max(0, min(POLL_SECONDS, deadline - time.monotonic()))
                )
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    raise
    except subprocess.TimeoutExpired:
        terminate()
        raise EvolveError(reason, 3) from None
    except CellInterrupted:
        raise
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


def _join(threads):
    """Wait for every started cell thread, even through repeated signals."""
    for thread in threads:
        while thread.ident is not None and thread.is_alive():
            try:
                thread.join()
            except KeyboardInterrupt:
                continue


def campaign_runtime(binary, wrapper):
    """Recorded before new calls; historical campaigns are never relabelled."""
    sdk = headless_runtime.sdk_provenance() or {}
    from .provenance import engine_artifact

    return {
        "cli": headless_runtime.cli_provenance(binary, os.environ),
        "sdk": {key: sdk.get(key) for key in ("version", "revision")},
        "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        "supported_source": headless_runtime.sdk_pin(),
        "engine_artifact": engine_artifact(),
        "engine_sources": {
            name: hashlib.sha256(
                Path(__file__).with_name(name).read_bytes()
            ).hexdigest()
            for name in ("engine.py", "evaluation.py", "runner.py")
        },
    }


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
    from .defaults import work_directory

    root = work_root(Path(spec.get("work_root", str(work_directory()))))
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
    runtime = campaign_runtime(binary, wrapper_source)
    from .provenance import task_artifact

    task_sources = {}
    for task in spec["tasks"]:
        try:
            task_sources[task["name"]] = task_artifact(Path(task["path"]))
        except (EvolveError, OSError) as exc:
            if "feature_study" in spec:
                raise EvolveError(
                    "feature_task_preflight_failed: " + str(exc), 3
                ) from exc
            task_sources[task["name"]] = {"error": str(exc)}
    runtime_changed = (
        state_path.exists() and previous.get("headless_runtime") != runtime
    )
    runtime_changed |= (
        state_path.exists() and previous.get("task_artifacts") != task_sources
    )
    recorded_runtime = (
        previous.get("headless_runtime") if state_path.exists() else runtime
    )
    estimates_path = parent / spec["estimates"] if spec.get("estimates") else None
    table = load_estimates(estimates_path) if estimates_path else None
    ordered = cell_order(spec, table)
    # `cell_cost_usd` turns on the scheduler: cells start in order while their caps
    # fit under the threshold, up to `concurrency` at once.
    scheduled = "cell_cost_usd" in spec
    pools = call_pools(spec)
    slot_variable = slots.configure(directory / "call-slots", pools) if pools else None
    position = {
        (t["name"], a["name"], r): index
        for index, (t, a, r) in enumerate(design_cells(spec))
    }
    lock = threading.RLock()
    running = {}
    scheduler = None
    if scheduled or pools or spec.get("order", "manifest") != "manifest":
        scheduler = {
            "concurrency": spec.get("concurrency", 1),
            "cell_cost_usd": spec.get("cell_cost_usd"),
            "max_model_calls": pools,
            "call_slots": slot_variable,
            "cell_model_calls": spec.get("cell_model_calls", CELL_MODEL_CALLS),
            "order": spec.get("order", "manifest"),
            "estimates_sha256": hashlib.sha256(estimates_path.read_bytes()).hexdigest()
            if estimates_path
            else None,
        }

    def sort_results():
        results.sort(
            key=lambda r: position.get(
                (r["task"], r["arm"], r["replicate"]), len(position)
            )
        )

    def save(complete=False):
        with lock:
            state = {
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
                "design": design(spec),
                "headless_runtime": recorded_runtime,
                "task_artifacts": previous.get("task_artifacts", task_sources)
                if state_path.exists()
                else task_sources,
                **(
                    {"feature_study": spec["feature_study"]}
                    if "feature_study" in spec
                    else {}
                ),
            }
            if scheduler:
                state["scheduler"] = scheduler
            if scheduled:
                state["in_flight"] = [
                    {
                        "cell": name,
                        "started": entry["started"],
                        "cost_cap_usd": entry["cap"],
                    }
                    for name, entry in sorted(running.items())
                ]
                state["reserved_cost"] = sum(entry["cap"] for entry in running.values())
            atomic_write(state_path, dumps(state) + "\n")

    def new_row(task, arm, replicate):
        row = {
            "task": task["name"],
            "arm": arm["name"],
            "replicate": replicate,
            "mode": spec["mode"],
            "phase": spec["phase"],
            "status": "not_run",
            "model": spec["model"],
            "effort": spec.get("effort", "high"),
        }
        if arm.get("technique"):
            row["technique"] = arm["technique"]
        elif arm["techniques"]:
            row["techniques"] = list(arm["techniques"])
        row["features"] = features(arm, task["name"])
        if cell_overrides(arm, task["name"]):
            row["switches"] = cell_overrides(arm, task["name"])
        row["cell_model_calls"] = cell_calls(spec, arm)
        return row

    def leftover(row, cell, task):
        """An existing cell without a row: measured and counted, never replayed."""
        # An interrupted cell may have spent money or exposed final data. Never
        # rerun it automatically, even if its result was not committed; always
        # measure and count what it recorded.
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
            return cost
        return 0

    def register(task_name, row, identity, replicate_seed):
        """Check a cell's scoring identity and register it, before it dispatches.

        Running cells count as soon as they register, so two cells of a task that
        start together cannot both pass with different identities.
        """
        with lock:
            row["scoring_identity"] = identity
            for other in [*results, *(entry["row"] for entry in running.values())]:
                if (
                    other is not row
                    and other["task"] == task_name
                    and other.get("scoring_identity")
                    and (
                        "target_draw" not in row
                        or other.get("target_draw", {}).get("seed") == replicate_seed
                    )
                    and other["scoring_identity"] != identity
                ):
                    raise EvolveError("evaluation_identity_differs_across_arms", 3)

    # The serial runner lets an unexpected error end the campaign; the scheduler
    # records it on the cell's row and goes on with the other cells.
    handled = (
        Exception
        if scheduled
        else (EvolveError, subprocess.CalledProcessError, OSError)
    )

    def execute(task, arm, replicate, row, cap, cell):
        """Run one cell; return (observed cost, whether its usage is unknown)."""
        _stopping()
        if runtime_changed:
            row.update(
                status="not_run",
                reason="benchmark_headless_runtime_changed_or_unrecorded: start a fresh campaign",
            )
            return 0, False
        spent, missing_usage = 0, False
        cell.mkdir()
        run_path = cell / "run"
        spending, launched = False, False
        row["started"], began = timestamp(), time.monotonic()
        row["cost_cap_usd"] = cap
        try:
            task_path = Path(task["path"])
            if campaign_runtime(binary, wrapper_source) != runtime:
                raise EvolveError("benchmark_engine_changed_before_dispatch", 3)
            if (
                "error" not in task_sources[task["name"]]
                and task_artifact(task_path) != task_sources[task["name"]]
            ):
                raise EvolveError("benchmark_task_changed_before_dispatch", 3)
            replicate_seed = spec.get("seed", 0) + replicate
            drawn = (task_path / "draw-target.py").is_file()
            if drawn:
                # §17.1: k-module's target is drawn per replicate from the
                # run's RNG seed, the same for every arm of the replicate.
                task_path, row["target_draw"] = draw(task_path, cell, replicate_seed)
            elif task["name"].startswith("k-module"):
                raise EvolveError("k_module_requires_draw_target", 3)
            overrides = [
                f"budget.proposals={spec['proposals']}",
                f"budget.cost_usd={cap}",
                "budget.cost_bases=" + dumps(spec["cost_bases"]),
                *cell_overrides(arm, task["name"]),
                frozen_environment,
            ]
            if arm["kind"].startswith("native-"):
                overrides.extend(native_proposer_overrides(spec, arm))
            if drawn:
                # The secret target stays outside execute's view. Every
                # arm, so all evaluate under one identity.
                overrides += [
                    'evaluation.profile="contained"',
                    'evaluation.runtime="bwrap"',
                ]
            if slot_variable:
                # Evaluator model calls (judges, classifiers) take call slots too,
                # so the variable reaches every arm's evaluator.
                _, base = load(task_path, tuple(overrides))
                overrides.append(
                    "evaluation.pass_env="
                    + json.dumps(sorted({*base["evaluation"]["pass_env"], slots.ENV}))
                )
            path, config = load(task_path, tuple(overrides))
            if "feature_study" in spec and effective_features(config) != features(
                arm, task["name"]
            ):
                raise EvolveError("feature_switches_differ_from_registered_arm", 3)
            overrides.append(
                f"budget.evaluations={evaluation_budget(config, spec['proposals'])}"
            )
            path, config = load(task_path, tuple(overrides))
            # Every arm of a task (and replicate, for drawn targets) must
            # score candidates the same way; checked before any dispatch.
            register(
                task["name"],
                row,
                scoring_identity(
                    task_path, [o for o in overrides if not o.startswith("budget.")]
                ),
                replicate_seed,
            )
            flags = [item for override in overrides for item in ("--set", override)]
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
            environment.pop(slots.HELD, None)
            environment["PATH"] = (
                str(Path(sys.executable).parent)
                + os.pathsep
                + environment.get("PATH", os.defpath)
            )
            if slot_variable:
                environment[slots.ENV] = slot_variable
            if spec.get("opencode_providers"):
                providers_path = Path(spec["opencode_providers"])
                if not providers_path.is_absolute():
                    providers_path = (
                        Path(manifest_path).parent / providers_path
                    ).resolve()
                environment["UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"] = str(
                    providers_path
                )
            if (
                spec.get("agent", "opencode") == "opencode"
                and arm["kind"] != "native-files"
            ):
                wrapper = cell / "opencode-no-tools"
                wrapper.write_bytes(wrapper_source.read_bytes())
                wrapper.chmod(0o755)
                environment = headless.no_tools_environment(environment, wrapper)
                # run.json's proposer preflight records Headless's own
                # read-only invocation; the wrapper replaces that policy.
                row["proposer_tool_policy"] = {
                    "effective": "deny_all_via_opencode_no_tools_wrapper",
                    "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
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
            calls = cell_calls(spec, arm)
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
                        raise EvolveError("contained_proposer_runtime_unavailable", 3)
                _stopping()
                launched = spending = True
                try:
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
                            "--headless",
                            binary,
                            *flags,
                        ],
                        environment,
                        start_timeout_seconds(
                            config, spec.get("timeout_seconds", 1800)
                        ),
                        steps,
                    )
                except subprocess.CalledProcessError as exc:
                    # This exact guard is before run publication and every model
                    # call in engine.start. Do not generalize to missing run data:
                    # an arbitrary failure can have spent money.
                    reason = _last_error(steps)
                    if (
                        exc.returncode == 7
                        and not run_path.exists()
                        and reason
                        == "diverse_seeds_require_explicit_headless_and_cost_limit"
                    ):
                        launched = spending = False
                        row["predispatch_refusal"] = {
                            "reason": reason,
                            "usage_status": "not_applicable",
                        }
                        raise EvolveError(reason, 7) from exc
                    raise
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
                    "--concurrency",
                    str(calls),
                    *(
                        ["--response-format", spec["response_format"]]
                        if "response_format" in spec
                        else []
                    ),
                    *(
                        ["--validation-retries", str(spec["validation_retries"])]
                        if "validation_retries" in spec
                        else []
                    ),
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
                if arm["kind"] == "openevolve":
                    # The bridge answers this many of OpenEvolve's requests at once.
                    argv += ["--set", f"proposer.concurrency={calls}"]
                if config.get("objectives") and arm["kind"] == "openevolve":
                    argv += ["--mo-features"]
                _stopping()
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
            _stopping()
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
                    _stopping()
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
                spent += cost
                missing_usage |= missing
                _stopping()
                _step([*command, "report", str(run_path)], None, 300, steps)
            else:
                missing_usage = True
        except handled as exc:
            timed_out = isinstance(exc, EvolveError) and str(exc).startswith(
                ("benchmark_cell_timeout", "benchmark_step_timeout")
            )
            row.update(
                status="timeout" if timed_out else "failed" if launched else "skipped",
                reason=str(exc)
                if isinstance(
                    exc, (EvolveError, subprocess.CalledProcessError, OSError)
                )
                else f"unexpected_error: {type(exc).__name__}: {exc}",
            )
            if (run_path / "state.sqlite").exists() and "measures" not in row:
                cost, missing = _measure_into(row, run_path, spec, task)
                spent += cost
                missing_usage |= missing
            elif spending and not (run_path / "state.sqlite").exists():
                missing_usage = True
        except CellInterrupted:
            # Scheduled campaigns only: the cell's process group has been ended.
            if "exit_code" in row and "measures" in row:
                # The run had finished; only its report was cut short.
                row["report_interrupted"] = True
            else:
                row.update(
                    status="failed" if launched else "not_run",
                    reason="interrupted_cell_not_replayed"
                    if launched
                    else "campaign_interrupted_before_dispatch",
                )
            row["interrupted"] = True
            if (run_path / "state.sqlite").exists() and "measures" not in row:
                cost, missing = _measure_into(row, run_path, spec, task)
                spent += cost
                missing_usage |= missing
            elif spending and not (run_path / "state.sqlite").exists():
                missing_usage = True
        # Context only (§17.2): Shinka serializes its Headless calls.
        row["wall_seconds"] = round(time.monotonic() - began, 3)
        return spent, missing_usage

    def schedule():
        """Run cells in order, several at once, within the reserved cost."""
        nonlocal used, unknown
        stop = threading.Event()
        condition = threading.Condition(lock)
        pending = deque()
        for task, arm, replicate in ordered:
            key = (task["name"], arm["name"], replicate)
            if any((r["task"], r["arm"], r["replicate"]) == key for r in results):
                continue
            row = new_row(task, arm, replicate)
            if spec["mode"] == "mock":
                row["reason"] = "mock_matrix_no_live_dispatch"
                results.append(row)
                continue
            cell = directory / f"{task['name']}-{arm['name']}-{replicate}"
            if cell.exists():
                # Measured before any new cell starts, so its spend is reserved.
                used += leftover(row, cell, task)
                unknown = True
                results.append(row)
                continue
            pending.append((task, arm, replicate, row, cell))
        sort_results()
        save()
        threads = []

        def work(task, arm, replicate, row, cell, cap):
            nonlocal used, unknown
            _cell_context.stop = stop
            spent, missing, done = 0, False, False
            try:
                spent, missing = execute(task, arm, replicate, row, cap, cell)
                done = True
            except CellInterrupted:
                pass  # stopped before its directory existed: it runs on resume
            finally:
                with condition:
                    running.pop(cell.name, None)
                    used += spent
                    unknown |= missing
                    try:
                        if done:
                            results.append(row)
                            sort_results()
                            save()
                            report(results, directory, spec["phase"])
                    finally:
                        condition.notify_all()

        try:
            with condition:
                while pending or running:
                    while pending and len(running) < spec.get("concurrency", 1):
                        task, arm, replicate, row, cell = pending[0]
                        cap = spec["cell_cost_usd"]
                        reserved = sum(entry["cap"] for entry in running.values())
                        # Observed cost + running cells' caps + this cap ≤ threshold.
                        if unknown or used + reserved + cap > spec["cost_usd"] + 1e-9:
                            if running and not unknown:
                                break  # a finishing cell may free its reservation
                            pending.popleft()
                            row["reason"] = "total_cost_threshold_or_unknown_usage"
                            results.append(row)
                            continue
                        pending.popleft()
                        thread = threading.Thread(
                            target=work,
                            args=(task, arm, replicate, row, cell, cap),
                            name="benchmark-" + cell.name,
                        )
                        threads.append(thread)
                        running[cell.name] = {
                            "row": row,
                            "cap": cap,
                            "started": timestamp(),
                        }
                        thread.start()
                        save()
                    if pending or running:
                        condition.wait(timeout=1)
        except BaseException as exc:
            stop.set()
            stopped = sorted(running)
            _join(threads)
            if isinstance(exc, KeyboardInterrupt):
                with lock:
                    previous["interruptions"] = [
                        *previous.get("interruptions", []),
                        {
                            "at": timestamp(),
                            "reason": "campaign_signalled",
                            "cells": stopped,
                        },
                    ]
                    sort_results()
                    save()
                    report(results, directory, spec["phase"])
                raise _InterruptionRecorded() from None
            raise
        _join(threads)
        sort_results()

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

        def register_final(entries):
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

        _ledger(register_final)
        previous["final_ledger"] = sorted(keys)
    # The matrix exists from the start, so an interruption can always be recorded.
    save()
    if scheduled:
        schedule()
    else:
        for task, arm, replicate in ordered:
            key = (task["name"], arm["name"], replicate)
            if any((r["task"], r["arm"], r["replicate"]) == key for r in results):
                continue
            row = new_row(task, arm, replicate)
            if spec["mode"] == "mock":
                row["reason"] = "mock_matrix_no_live_dispatch"
                results.append(row)
                continue
            cell = directory / f"{task['name']}-{arm['name']}-{replicate}"
            if cell.exists():
                used += leftover(row, cell, task)
                unknown = True
                results.append(row)
                save()
                continue
            remaining = spec["cost_usd"] - used
            if remaining <= 0 or unknown:
                row["reason"] = "total_cost_threshold_or_unknown_usage"
                results.append(row)
                continue
            spent, missing = execute(task, arm, replicate, row, remaining, cell)
            used += spent
            unknown |= missing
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
        "warnings": manifest_warnings(spec),
    }


# --- Planning (no model calls) --------------------------------------------------


def _jsonl(path):
    rows = []
    if not Path(path).is_file():
        return rows
    for line in Path(path).read_text(errors="replace").splitlines():
        try:
            value = json.loads(line) if line.strip() else None
        except ValueError:
            continue  # a line cut short by a crash
        if isinstance(value, dict):
            rows.append(value)
    return rows


def _usage_model(usage):
    """``provider/model`` of a usage record, or None."""
    if not isinstance(usage, dict) or not usage.get("model"):
        return None
    model, provider = str(usage["model"]), usage.get("provider")
    return slots.model_name(
        model if "/" in model or not provider else f"{provider}/{model}"
    )


def call_seconds(run_path):
    """Seconds of model calls a recorded cell made: ``{role: {model: seconds}}``.

    Proposer calls are a native run's attempts, the OpenEvolve bridge's attempts or
    the Shinka shim's calls. Evaluator calls are the launches (or, for exports, the
    engine evaluations) whose result reports model usage, timed as a whole. Reading
    never writes to the run.
    """
    run_path = Path(run_path)
    seconds = {"proposer": {}, "evaluator": {}}

    def add(role, model, value):
        if model and type(value) in (int, float) and value >= 0:
            seconds[role][model] = seconds[role].get(model, 0) + value

    state, _ = read_state(run_path)
    for attempt in state["attempts"].values():
        add(
            "proposer",
            slots.model_name((attempt.get("proposer") or {}).get("model")),
            attempt.get("seconds"),
        )
    for launch in state["launches"].values():
        usage = (launch.get("result") or {}).get("usage") or []
        models = sorted({_usage_model(u) for u in usage} - {None})
        if models:
            add("evaluator", models[0], launch.get("seconds"))
    export = run_path.parent
    if (export / "export.json").is_file():
        pinned = slots.model_name(
            (loads((export / "export.json").read_bytes()).get("proposer") or {}).get(
                "model"
            )
        )
        for attempt in _jsonl(export / "openevolve_output/bridge-usage.jsonl"):
            if attempt.get("outcome") != "cost_limit":
                add(
                    "proposer",
                    slots.model_name(attempt.get("model")) or pinned,
                    attempt.get("seconds"),
                )
        for call in _jsonl(export / "usage-sidecar.jsonl"):
            add(
                "proposer",
                _usage_model(call.get("usage")) or pinned,
                call.get("seconds"),
            )
        for record in sorted((export / "evaluations").glob("*.json")):
            try:
                value = loads(record.read_bytes())
            except EvolveError:
                continue
            models = sorted(
                {_usage_model(u) for u in value.get("evaluator_usage") or []} - {None}
            )
            if models:
                add("evaluator", models[0], value.get("eval_seconds"))
    return seconds


def _model_key(model, effort=None):
    name = slots.model_name(model) or "unknown"
    return f"{name}#{effort}" if effort else name


def derive_estimates(matrices, manifests=()):
    """Per task × arm kind × model estimates of cost, wall time and call time.

    Read from recorded campaigns (``matrix.json`` and each cell's run), per logical
    proposal. A manifest given for a matrix (matched by its SHA-256) supplies arm
    kinds and the model; otherwise an arm named after its kind is used. Technique
    arms, cells without measures or wall time, and cells with unknown usage are
    left out. When several matrices cover a key, the most recently started wins.
    """
    specs = {}
    for path in manifests:
        specs[hashlib.sha256(Path(path).read_bytes()).hexdigest()] = (
            str(Path(path).resolve()),
            manifest(path),
        )
    samples, sources, skipped = {}, [], []
    for index, path in enumerate(matrices):
        matrix = loads(Path(path).read_bytes())
        found = specs.get(matrix.get("manifest_sha256"))
        spec = found[1] if found else None
        arms = {arm["name"]: arm for arm in spec["arms"]} if spec else {}
        bases = matrix.get("cost_bases") or sorted(BASES)
        sources.append(
            {
                "matrix": str(Path(path).resolve()),
                "manifest": found[0] if found else None,
            }
        )
        for row in matrix.get("results", []):
            arm = arms.get(row["arm"])
            kind = arm["kind"] if arm else row["arm"] if row["arm"] in ARMS else None
            m = row.get("measures") or {}
            usage = m.get("usage") or {}
            reason = (
                "unknown arm kind"
                if kind is None
                else "technique arm"
                if (arm or {}).get("techniques")
                or row.get("technique")
                or row.get("techniques")
                else "status " + str(row.get("status"))
                if row.get("status") not in {"completed", "incomplete"}
                else "no measures"
                if not m.get("logical_proposals")
                else "no wall time"
                if row.get("wall_seconds") is None
                else "unknown usage"
                if usage.get("by_status", {}).get("missing")
                or usage.get("unknown_cost_records")
                else None
            )
            if reason:
                skipped.append(
                    {
                        "matrix": str(path),
                        "cell": f"{row['task']}-{row['arm']}-{row['replicate']}",
                        "reason": reason,
                    }
                )
                continue
            model = (
                _model_key(row["model"], row.get("effort"))
                if row.get("model")
                else _model_key(spec["model"], spec.get("effort", "high"))
                if spec
                else "unknown"
            )
            calls = None
            if row.get("run") and (Path(row["run"]) / "state.sqlite").is_file():
                try:
                    calls = call_seconds(row["run"])
                except (EvolveError, OSError, sqlite3.Error):
                    calls = None
            samples.setdefault((row["task"], kind, model), {}).setdefault(
                index, []
            ).append(
                {
                    "proposals": m["logical_proposals"],
                    "budget": m.get("proposal_budget"),
                    "cost": sum(
                        usage.get("cost_by_basis", {}).get(b, 0) for b in bases
                    ),
                    "seconds": row["wall_seconds"],
                    "calls": calls,
                    "started": row.get("started") or "",
                    "cell_model_calls": row.get("cell_model_calls")
                    or (
                        1
                        if kind == "shinkaevolve"
                        else (spec or {}).get("cell_model_calls", CELL_MODEL_CALLS)
                    ),
                }
            )
    estimates = []
    for (task, kind, model), by_source in sorted(samples.items()):
        chosen = max(
            by_source, key=lambda i: (max(s["started"] for s in by_source[i]), i)
        )
        rows = by_source[chosen]
        cost = [s["cost"] / s["proposals"] for s in rows]
        minutes = [s["seconds"] / 60 / s["proposals"] for s in rows]
        timed = [s for s in rows if s["calls"] is not None]
        call_minutes = None
        if timed:
            call_minutes = {}
            for role in ("proposer", "evaluator"):
                names = sorted(set().union(*(s["calls"][role] for s in timed)))
                call_minutes[role] = {
                    name: statistics.mean(
                        s["calls"][role].get(name, 0) / 60 / s["proposals"]
                        for s in timed
                    )
                    for name in names
                }
        estimates.append(
            {
                "task": task,
                "kind": kind,
                "model": model,
                "cells": len(rows),
                "proposal_budget": max(s["budget"] or s["proposals"] for s in rows),
                "cell_model_calls": rows[0]["cell_model_calls"],
                "cost_usd_per_proposal": statistics.mean(cost),
                "cost_usd_per_proposal_max": max(cost),
                "minutes_per_proposal": statistics.mean(minutes),
                "minutes_per_proposal_max": max(minutes),
                "call_minutes_per_proposal": call_minutes,
                "source": sources[chosen]["matrix"],
                "superseded": [
                    sources[i]["matrix"] for i in sorted(by_source) if i != chosen
                ],
            }
        )
    return {
        "schema": ESTIMATES_SCHEMA,
        "created": timestamp(),
        "sources": sources,
        "estimates": estimates,
        "skipped": skipped,
        "measured_with": measured_with(),
    }


def load_estimates(path):
    try:
        value = loads(Path(path).read_bytes())
    except (OSError, EvolveError) as exc:
        raise EvolveError(f"invalid_benchmark_estimates: {path}: {exc}", 3) from None
    if (
        not isinstance(value, dict)
        or value.get("schema") != ESTIMATES_SCHEMA
        or not isinstance(value.get("estimates"), list)
    ):
        raise EvolveError(f"invalid_benchmark_estimates: {path}", 3)
    return value


def _estimate(table, spec, task_name, arm):
    """A cell's estimate from the closest entries, or None.

    Matches task × arm kind × model, then the task and kind with another model, then
    the kind and model on other tasks, then the kind alone (medians of the entries).
    Proposals scale linearly; a native or OpenEvolve cell's wall time scales with
    its rounds of calls, ceil(proposals / cell_model_calls). Without recorded call
    times, every proposer call slot is assumed busy for the whole cell.
    """
    if not table:
        return None
    model = _model_key(spec["model"], spec.get("effort", "high"))
    entries = [
        e
        for e in table["estimates"]
        if isinstance(e, dict)
        and all(
            type(e.get(key)) in (int, float)
            for key in ("cost_usd_per_proposal", "minutes_per_proposal")
        )
    ]
    kind = arm["kind"]
    for match, test in (
        (
            "task, kind and model",
            lambda e: (
                (e.get("task"), e.get("kind"), e.get("model"))
                == (task_name, kind, model)
            ),
        ),
        (
            "task and kind, another model",
            lambda e: (e.get("task"), e.get("kind")) == (task_name, kind),
        ),
        (
            "kind and model, other tasks",
            lambda e: (e.get("kind"), e.get("model")) == (kind, model),
        ),
        ("kind, other tasks and models", lambda e: e.get("kind") == kind),
    ):
        chosen = [e for e in entries if test(e)]
        if chosen:
            break
    else:
        return None
    proposals = spec["proposals"]
    calls = cell_calls(spec, arm)
    recorded = statistics.median(e.get("cell_model_calls") or calls for e in chosen)
    factor = (
        math.ceil(proposals / calls) / math.ceil(proposals / recorded)
        if kind != "shinkaevolve" and recorded != calls
        else 1
    )
    proposer = slots.model_name(spec["model"])
    same = all(e["model"] == model for e in chosen)
    timed = [e for e in chosen if isinstance(e.get("call_minutes_per_proposal"), dict)]
    result = {
        "match": match,
        "sources": sorted({e.get("source") for e in chosen if e.get("source")}),
        "call_minutes_source": "recorded" if timed else "assumed",
    }
    for scenario, suffix in (("expected", ""), ("high", "_max")):
        minutes = (
            (statistics.median if scenario == "expected" else max)(
                e.get("minutes_per_proposal" + suffix, e["minutes_per_proposal"])
                for e in chosen
            )
            * proposals
            * factor
        )
        cost = (statistics.median if scenario == "expected" else max)(
            e.get("cost_usd_per_proposal" + suffix, e["cost_usd_per_proposal"])
            for e in chosen
        ) * proposals
        call_minutes = {}
        if timed:
            for role in ("proposer", "evaluator"):
                names = set().union(
                    *(e["call_minutes_per_proposal"].get(role, {}) for e in timed)
                )
                for name in sorted(names):
                    value = (
                        statistics.median(
                            e["call_minutes_per_proposal"].get(role, {}).get(name, 0)
                            for e in timed
                        )
                        * proposals
                    )
                    # Proposer time is the plan's model; evaluator time is the task's.
                    target = name if role == "evaluator" or same else proposer
                    call_minutes[target] = call_minutes.get(target, 0) + value
            if scenario == "high" and result["expected"]["minutes"]:
                ratio = minutes / result["expected"]["minutes"]
                call_minutes = {k: v * ratio for k, v in call_minutes.items()}
        else:
            call_minutes = {proposer: minutes * calls}
        result[scenario] = {
            "cost_usd": cost,
            "minutes": minutes,
            "call_minutes": call_minutes,
        }
    return result


def cell_order(spec, table=None):
    """The order cells start in: the manifest's, or the longest estimated first.

    ``longest_first`` sorts by estimated minutes, keeping the manifest's order among
    equals; a cell without an estimate counts as the longest.
    """
    cells = design_cells(spec)
    if spec.get("order", "manifest") != "longest_first":
        return cells

    def minutes(cell):
        found = _estimate(table, spec, cell[0]["name"], cell[1])
        return found["expected"]["minutes"] if found else math.inf

    return sorted(cells, key=lambda cell: -minutes(cell))


def _simulate(spec, cells, scenario):
    """Start cells as the runner does and share each call pool in proportion.

    A cell needs its estimated minutes when nothing waits. While it runs it keeps,
    on average, (call-minutes ÷ minutes) calls of each model in flight. When a
    pool's running demand exceeds its slots, every cell using it slows by the
    pool's ratio; a cell runs at the pace of its most crowded pool.
    """
    concurrency = spec.get("concurrency", 1)
    cap = spec.get("cell_cost_usd")
    pools = call_pools(spec) or {}
    pending = deque(i for i, cell in enumerate(cells) if cell.get(scenario))
    work, demand = {}, {}
    used = now = full = blocked = 0.0
    last = None
    start, finish, after, cost = {}, {}, {}, {}
    capped, not_admitted = [], []
    pool_busy = dict.fromkeys(pools, 0.0)
    pool_full = dict.fromkeys(pools, 0.0)
    while pending or work:
        while pending and len(work) < concurrency:
            i = pending[0]
            estimate = cells[i][scenario]
            if cap is None:
                # The serial runner gives each cell what is left of the threshold.
                limit = spec["cost_usd"] - used
                admitted = limit > 0
            else:
                limit = cap
                admitted = used + cap * (len(work) + 1) <= spec["cost_usd"] + 1e-9
                if not admitted and work:
                    break
            pending.popleft()
            if not admitted:
                not_admitted.append(i)
                continue
            cost[i] = min(estimate["cost_usd"], limit)
            if estimate["cost_usd"] > limit:
                capped.append(i)
            duration = max(estimate["minutes"], 1e-6)
            work[i] = duration
            demand[i] = {}
            for model, minutes in estimate["call_minutes"].items():
                name = slots.pool(pools, model)
                if name:
                    demand[i][name] = demand[i].get(name, 0) + minutes / duration
            start[i], after[i] = now, last
        if not work:
            break
        totals = {p: sum(d.get(p, 0) for d in demand.values()) for p in pools}
        share = {p: min(1, pools[p] / totals[p]) if totals[p] else 1 for p in pools}
        rate = {i: min([1, *(share[p] for p in demand[i])]) for i in work}
        step = min(work[i] / rate[i] for i in work)
        if len(work) >= concurrency:
            full += step
        elif pending:
            blocked += step
        for p in pools:
            pool_busy[p] += sum(demand[i].get(p, 0) * rate[i] for i in work) * step
            if totals[p] >= pools[p] - 1e-9:
                pool_full[p] += step
        now += step
        for i in work:
            work[i] -= rate[i] * step
        for i in sorted(i for i in work if work[i] <= 1e-9 * max(1, now)):
            del work[i], demand[i]
            finish[i] = now
            used += cost[i]
            last = i
    return {
        "makespan": now,
        "start": start,
        "finish": finish,
        "after": after,
        "cost": sum(cost.values()),
        "capped": capped,
        "not_admitted": not_admitted,
        "full": full,
        "blocked": blocked,
        "pool_busy": pool_busy,
        "pool_full": pool_full,
    }


def _config_error(spec, task, arm, cache):
    """Whether the cell's configuration loads; no evaluation, no model call."""
    path = Path(task["path"])
    if not path.exists():
        return f"task_not_found: {path}"
    overrides = (
        f"budget.proposals={spec['proposals']}",
        *cell_overrides(arm, task["name"]),
    )
    key = (str(path), overrides)
    if key not in cache:
        try:
            load(path, overrides)
            cache[key] = None
        except EvolveError as exc:
            cache[key] = str(exc)
        except Exception as exc:  # a malformed switch value fails as it would at start
            cache[key] = f"{type(exc).__name__}: {exc}"
    return cache[key]


def plan(manifest_path, estimates_path=None):
    """The campaign's cells in start order and, with estimates, its cost and time.

    Makes no model call and writes nothing. The schedule follows the runner: cells
    start in order, up to ``concurrency`` at once, while observed cost plus the
    running cells' caps fits under ``cost_usd``; model calls share the pools of
    ``max_model_calls``.
    """
    spec = manifest(manifest_path)
    parent = Path(manifest_path).resolve().parent
    for task in spec["tasks"]:
        task["path"] = str((parent / task["path"]).resolve())
    if estimates_path is None and spec.get("estimates"):
        estimates_path = parent / spec["estimates"]
    table = load_estimates(estimates_path) if estimates_path else None
    cache, cells = {}, []
    for task, arm, replicate in cell_order(spec, table):
        found = _estimate(table, spec, task["name"], arm)
        cell = {
            "cell": f"{task['name']}-{arm['name']}-{replicate}",
            "task": task["name"],
            "arm": arm["name"],
            "replicate": replicate,
            "kind": arm["kind"],
            "techniques": arm["techniques"],
            "overrides": cell_overrides(arm, task["name"]),
            "cell_model_calls": cell_calls(spec, arm),
            "estimate": None
            if found is None
            else {
                "match": found["match"],
                "sources": found["sources"],
                "call_minutes": found["call_minutes_source"],
            },
            "expected": found and found["expected"],
            "high": found and found["high"],
        }
        error = _config_error(spec, task, arm, cache)
        if error:
            cell["config_error"] = error
        cells.append(cell)
    warnings = manifest_warnings(spec)
    errors = [c["cell"] for c in cells if c.get("config_error")]
    if errors:
        warnings.append(
            f"{len(errors)} cells have a configuration that does not load "
            f"(first: {errors[0]}: {cells[[c['cell'] for c in cells].index(errors[0])]['config_error']})."
        )
    pools = call_pools(spec)
    result = {
        "schema": PLAN_SCHEMA,
        "manifest": str(Path(manifest_path).resolve()),
        "manifest_sha256": hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest(),
        "estimates": str(Path(estimates_path).resolve()) if estimates_path else None,
        "settings": {
            "model": spec["model"],
            "effort": spec.get("effort", "high"),
            "proposals": spec["proposals"],
            "replicates": spec["replicates"],
            "cost_usd": spec["cost_usd"],
            "cell_cost_usd": spec.get("cell_cost_usd"),
            "concurrency": spec.get("concurrency", 1),
            "cell_model_calls": spec.get("cell_model_calls", CELL_MODEL_CALLS),
            "max_model_calls": pools,
            "order": spec.get("order", "manifest"),
        },
        "cells": cells,
        "warnings": warnings,
        "totals": None,
        "critical_path": None,
    }
    if table is None:
        return result
    missing = [c["cell"] for c in cells if c["expected"] is None]
    if missing:
        warnings.append(
            f"{len(missing)} cells have no estimate and are left out of the totals "
            f"(first: {missing[0]})."
        )
    totals = {"cells": len(cells), "estimated_cells": len(cells) - len(missing)}
    for scenario in ("expected", "high"):
        simulated = _simulate(spec, cells, scenario)
        ran = sorted(simulated["finish"])
        makespan = simulated["makespan"]
        call_minutes = {}
        for i in ran:
            for model, minutes in cells[i][scenario]["call_minutes"].items():
                call_minutes[model] = call_minutes.get(model, 0) + minutes
        bounds = {
            "cell_concurrency": sum(cells[i][scenario]["minutes"] for i in ran)
            / spec.get("concurrency", 1),
            "longest_cell": max(
                (cells[i][scenario]["minutes"] for i in ran), default=0
            ),
        }
        for name, size in (pools or {}).items():
            bounds["calls:" + name] = (
                sum(
                    minutes
                    for i in ran
                    for model, minutes in cells[i][scenario]["call_minutes"].items()
                    if slots.pool(pools, model) == name
                )
                / size
            )
        binding = max(bounds, key=bounds.get) if ran else None
        totals[scenario] = {
            "cost_usd": simulated["cost"],
            "wall_minutes": makespan,
            "wall_hours": makespan / 60,
            "binding_constraint": binding,
            "lower_bounds_minutes": bounds,
            "queueing_minutes": makespan - bounds[binding] if binding else 0,
            "cost_blocked_minutes": simulated["blocked"],
            "cells_run": len(ran),
            "cells_not_admitted": [cells[i]["cell"] for i in simulated["not_admitted"]],
            "cells_capped": [cells[i]["cell"] for i in simulated["capped"]],
            "call_minutes": dict(sorted(call_minutes.items())),
            "utilization": {
                "all_cell_slots_busy": simulated["full"] / makespan if makespan else 0,
                "pools": {
                    name: {
                        "average": simulated["pool_busy"][name] / (size * makespan)
                        if makespan
                        else 0,
                        "saturated": simulated["pool_full"][name] / makespan
                        if makespan
                        else 0,
                    }
                    for name, size in (pools or {}).items()
                },
            },
        }
        if scenario == "expected":
            for i in ran:
                cells[i]["start_minute"] = simulated["start"][i]
                cells[i]["finish_minute"] = simulated["finish"][i]
            path, i = [], max(ran, key=lambda i: simulated["finish"][i], default=None)
            while i is not None:
                path.append(
                    {
                        "cell": cells[i]["cell"],
                        "start_minute": simulated["start"][i],
                        "finish_minute": simulated["finish"][i],
                    }
                )
                i = simulated["after"][i]
            result["critical_path"] = path[::-1]
        if simulated["capped"] and scenario == "expected":
            warnings.append(
                f"{len(simulated['capped'])} cells are estimated to cost more than "
                "their cap and would stop before their proposal budget "
                f"(first: {cells[simulated['capped'][0]]['cell']})."
            )
        if simulated["not_admitted"] and scenario == "expected":
            warnings.append(
                f"{len(simulated['not_admitted'])} cells would not start under the "
                "cost threshold."
            )
    result["totals"] = totals
    result["assumptions"] = [
        "Estimates are per logical proposal and scale linearly with the proposal budget; "
        "fixed costs (seed evaluation, export, import) scale with them.",
        "Technique arms are estimated from their kind's baseline cells.",
        "A native or OpenEvolve cell's wall time scales with its rounds of calls, "
        "ceil(proposals / cell_model_calls), against the recorded setting.",
        "A pool shared by more running demand than slots slows every cell using it "
        "in proportion; a cell runs at the pace of its most crowded pool.",
        "'high' uses the largest per-proposal cost and time recorded for each key.",
    ]
    return result
