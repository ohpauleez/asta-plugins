"""Export to, and import from, OpenEvolve at its pinned commit (plan §10.1, §10.2, §10.4).

``export`` writes a directory OpenEvolve can run as is: the seeds, an evaluator
that runs the task's full plan through ``eval-once``, a ``config.yaml`` holding
only keys OpenEvolve's dataclasses define, ``run.sh`` and ``export.json``.

``import_run`` turns OpenEvolve's output back into a run record: candidates
with their lineage and the engine's own evaluation results, one packet per
iteration, the bridge's usage, and an ID map. Imported runs can be inspected,
finalized or verified, and forked, but never resumed.
"""

import hashlib
import json
import math
import os
import shlex
import sys
from pathlib import Path

from .. import __version__, evaluation, objectives, responses
from .. import config as configuration
from ..errors import EvolveError
from ..formats import (
    atomic_write,
    dumps,
    duration,
    identity,
    loads,
    publish_files,
    read_regular,
    read_tree,
    text,
    timestamp,
)
from ..reference_pins import pins
from ..store import next_id, usage
from ..store import values as documents

ENGINE = "openevolve"
PINNED_COMMIT = pins()["openevolve"]["revision"]
PINNED_VERSION = pins()["openevolve"]["version"]
UNSUPPORTED = 3
# The fields of OpenEvolve's configuration dataclasses at the pinned commit
# (openevolve/config.py). OpenEvolve's loader drops unknown keys silently, so
# every generated key is checked against these; the compat tests check this
# table against the installed dataclasses. Runtime-only fields are left out.
# fmt: off
FIELDS = {
    "": {
        "checkpoint_interval", "checkpoint_on_improvement", "convergence_threshold",
        "database", "diff_based_evolution", "diff_pattern", "early_stopping_metric",
        "early_stopping_patience", "enforce_evolve_blocks", "evaluator", "evolution_trace",
        "file_suffix", "full_rewrite_probability", "language", "llm", "log_dir",
        "log_level", "logger_prefix", "max_code_length", "max_iterations",
        "max_tasks_per_child", "prompt", "random_seed",
    },
    "llm": {
        "allow_all_tools", "api_base", "api_key", "api_type", "evaluator_models",
        "manual_mode", "max_ai_credits", "max_budget_usd", "max_tokens", "models", "name",
        "primary_model", "primary_model_weight", "provider", "random_seed",
        "reasoning_effort", "retries", "retry_delay", "secondary_model",
        "secondary_model_weight", "system_message", "temperature", "timeout", "top_p",
        "weight",
    },
    "llm.models": {
        "allow_all_tools", "api_base", "api_key", "api_type", "manual_mode",
        "max_ai_credits", "max_budget_usd", "max_tokens", "name", "provider", "random_seed",
        "reasoning_effort", "retries", "retry_delay", "system_message", "temperature",
        "timeout", "top_p", "weight",
    },
    "prompt": {
        "artifact_security_filter", "code_length_threshold",
        "comprehensive_implementation_min_lines", "concise_implementation_max_lines",
        "diff_summary_max_line_len", "diff_summary_max_lines", "evaluator_system_message",
        "include_artifacts", "include_changes_under_chars", "initial_changes_description",
        "island_system_messages", "max_artifact_bytes", "meta_prompt_weight",
        "num_diverse_programs", "num_top_programs", "programs_as_changes_description",
        "suggest_simplification_after_chars", "system_message",
        "system_message_changes_description", "template_dir", "template_variations",
        "use_meta_prompting", "use_template_stochasticity",
    },
    "database": {
        "archive_size", "artifact_retention_days", "artifact_size_threshold",
        "artifacts_base_path", "cleanup_old_artifacts", "db_path", "diversity_metric",
        "diversity_reference_size", "elite_selection_ratio", "embedding_api_base",
        "embedding_model", "exploitation_ratio", "exploration_ratio", "feature_bins",
        "feature_dimensions", "in_memory", "island_initial_programs", "log_prompts",
        "max_snapshot_artifacts", "migration_interval", "migration_rate", "num_islands",
        "population_size", "random_seed", "similarity_threshold",
    },
    "evaluator": {
        "cascade_evaluation", "cascade_thresholds", "cpu_limit", "distributed",
        "enable_artifacts", "evaluator_args", "llm_feedback_weight", "max_artifact_storage",
        "max_retries", "memory_limit_mb", "parallel_evaluations", "timeout",
        "use_llm_feedback",
    },
    "evolution_trace": {
        "buffer_size", "compress", "enabled", "format", "include_code", "include_failures",
        "include_prompts", "output_path",
    },
}
# fmt: on
IMPORTED_OPERATORS = {"diff", "rewrite", "crossover", "fix", "explore"}
LLM_CHOICES = ("headless", "claude_code", "copilot_cli", "codex_app_server", "openai")
CAPABILITIES = {
    "stages_repeats_retries_split_profiles": "preserved inside the exported evaluator",
    "eligibility": "error-flagged failures rank below every valid program",
    "private_metrics": "not exported",
    "held_out_final": "never exported; import, then finalize",
    "verify_final": "never exported; import, then verify",
    "seeds": "database.island_initial_programs",
    "injections_and_notes": "not exported",
    "research_steps": "not exported (search.research runs in the native Headless runner)",
    "multi_objective": "engine combination preserved; optional objective MAP-Elites features; front, front inspirations and Pareto selection not preserved; front recomputed on import",
    "instances": "task_instance_<id> metrics when there are at most 16",
    "fingerprints_and_products": "not exported",
    "budget": "max_iterations = proposals; no evaluation budget",
    "history": "complete with the evolution trace and its failures file",
    "resumable_after_import": False,
}
FIDELITY = [
    "OpenEvolve chooses parents, inspirations and prompts; the engine only evaluates.",
    "max_iterations equals the proposal budget; OpenEvolve has no evaluation budget.",
    "Private metrics, fingerprints, products, injections, notes and research steps are not exported.",
    "The held-out evaluator is never exported: import the run, then finalize it.",
    "Edits outside the editable regions are restored (or rejected) by the evaluator, as for proposals.",
    "The embedding novelty check is off, so every generated child is evaluated and traced.",
]
FIDELITY_OBJECTIVES = [
    "The Pareto front, front inspirations and Pareto selection are not preserved: OpenEvolve "
    "selects by combined_score (and MAP-Elites cells with --mo-features); import recomputes the front.",
    "Failed candidates carry task_<objective> at each objective's worst bound, so MAP-Elites "
    "features exist on every program; import ignores these placeholders.",
]


def check_keys(config: dict, section: str = "") -> list[str]:
    """Every key of a generated configuration that OpenEvolve would drop silently."""
    unknown = []
    for key, value in config.items():
        path = f"{section}.{key}" if section else key
        if key not in FIELDS[section]:
            unknown.append(path)
        elif key in {"llm", "prompt", "database", "evaluator", "evolution_trace"}:
            unknown += check_keys(value, key)
        elif section == "llm" and key in {"models", "evaluator_models"}:
            for model in value:
                unknown += [
                    f"{path}[].{k}" for k in model if k not in FIELDS["llm.models"]
                ]
    return unknown


def engine_command() -> list[str]:
    """How exported files call this engine: its own interpreter, by absolute path."""
    return [sys.executable, "-m", "universal_evolve.cli"]


def worst_case_seconds(spec: dict) -> int:
    per_launch = evaluation_seconds(spec)
    launches = len(spec["stages"]) * spec["repeats"] * (spec["infra_retries"] + 1)
    return math.ceil(per_launch * launches) + 120


def engine_timeout_seconds(spec: dict) -> int:
    """The outer engine's per-evaluation timeout. The exported evaluator stops
    eval-once at ``worst_case_seconds`` and records its usage within this margin."""
    return worst_case_seconds(spec) + 60


def evaluation_seconds(spec: dict) -> float:
    seconds = duration(spec["timeout"])
    if "score" in spec:
        seconds += duration(spec["score_timeout"])
    return seconds


def _markers(config: dict):
    """Markers to wrap around a whole-file candidate, if its language has line comments."""
    candidate = config["candidate"]
    prefix = configuration.COMMENTS.get(candidate["language"])
    if candidate["editable"] != "whole" or prefix is None:
        return None
    return [f"{prefix} EVOLVE-BLOCK-START", f"{prefix} EVOLVE-BLOCK-END"]


def _wrap(content: bytes, markers) -> bytes:
    if not markers:
        return content
    body = content if content.endswith(b"\n") or not content else content + b"\n"
    return markers[0].encode() + b"\n" + body + markers[1].encode() + b"\n"


def _system_message(config: dict, description: str) -> str:
    """The task message for an exporting engine; OpenEvolve and Shinka both show
    the combined score as combined_score and task metrics with a task_ prefix."""
    if config.get("objectives"):
        objective = (
            objectives.describe(config)
            + "\n\nThe search engine reports the combined score as combined_score, "
            "where higher is always better, and each objective's raw value as "
            "task_<name>; other task_* metrics are the task's own."
        )
    else:
        objective = (
            f"The task's score is to be {objectives.direction(config)}d. The search "
            "engine reports it as combined_score, where higher is always better; "
            "task_* metrics are the task's own."
        )
    return (
        "You are improving a candidate solution for the task below. An evaluator you "
        "cannot see scores every candidate.\n\n"
        f"# Task\n\n{description.strip()}\n\n"
        f"# Objective\n\n{objective} Keep the interfaces and every line outside "
        "the EVOLVE-BLOCK regions unchanged."
    )


def _llm(choice, agent, model, effort, timeout_seconds):
    if choice not in LLM_CHOICES:
        raise EvolveError(f"unknown_llm: {choice} (one of {', '.join(LLM_CHOICES)})", 2)
    if choice == "headless":
        # Manual mode exists only in OpenEvolve's OpenAI class; the bridge answers.
        llm = {
            "manual_mode": True,
            "models": [
                {"name": f"headless/{agent}/{model or 'default'}", "weight": 1.0}
            ],
            "retries": 0,
        }
    elif choice == "openai":
        if not model:
            raise EvolveError("openai_needs_a_model", 2)
        llm = {
            "models": [{"name": model, "weight": 1.0}],
            "api_key": "${OPENAI_API_KEY}",
        }
    else:
        if not model:
            raise EvolveError(f"{choice}_needs_a_model", 2)
        llm = {"provider": choice, "models": [{"name": model, "weight": 1.0}]}
    if effort:
        llm["reasoning_effort"] = effort
    if choice != "headless":
        llm["timeout"] = timeout_seconds
    return llm


def export(
    task: Path,
    out: Path,
    *,
    llm="headless",
    agent="opencode",
    model="",
    effort="",
    billing="subscription",
    profile=None,
    overrides=(),
    rng_seed=0,
    mo_features=False,
    headless_binary="headless",
    no_cost_limit=False,
):
    """Write an OpenEvolve run directory for ``task``. Exit 3 for unsupported tasks."""
    task_file = task / "evolve.toml" if task.is_dir() else task
    root, config = configuration.load(task, overrides)
    # Freeze the launch environment now, as start does: evaluations inside
    # OpenEvolve then run with this PATH, whatever OpenEvolve's own is.
    if "environment" not in config["evaluation"]:
        frozen = configuration.environment(config)
        overrides = (
            *overrides,
            "evaluation.environment={"
            + ", ".join(f"{key} = {json.dumps(value)}" for key, value in frozen.items())
            + "}",
        )
        root, config = configuration.load(task, overrides)
    candidate = config["candidate"]
    if candidate["kind"] == "files":
        raise EvolveError("openevolve_export_rejects_kind_files", UNSUPPORTED)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise EvolveError("export_directory_not_empty", 2)
    if config["proposer"]["kind"] not in {"in-session", "headless"}:
        raise EvolveError("openevolve_export_needs_a_headless_or_default_proposer", 2)
    # As for run and the Shinka export: the bridge spends through Headless, so an
    # unbounded export is an explicit choice.
    if llm == "headless" and not config["budget"]["cost_usd"] > 0 and not no_cost_limit:
        raise EvolveError(
            "cost_limit_required: set budget.cost_usd (--set budget.cost_usd=N) "
            "or pass --no-cost-limit",
            7,
        )
    evaluation.preflight(config)
    identity_now = evaluation.evaluation_identity(config, root)
    proposer = {
        **config["proposer"],
        "agent": agent or config["proposer"].get("agent", "opencode"),
        "model": model or config["proposer"].get("model", ""),
        "effort": effort or config["proposer"].get("effort", ""),
        "billing": billing or config["proposer"].get("billing", "subscription"),
        "profile": profile or config["proposer"].get("profile", "cooperative"),
        "mode": "message",
        "timeout": config["proposer"].get("timeout", "15m"),
        "concurrency": config["proposer"].get("concurrency", 2),
    }
    if llm == "headless":
        from ..proposers import headless

        # Refuse impossible combinations now, not when OpenEvolve is waiting.
        headless.plan({**proposer, "kind": "headless"})
    markers = _markers(config)
    path = candidate["paths"][0]
    suffix = Path(path).suffix or ".txt"
    seeds = [
        read_tree(root / directory, candidate["paths"], candidate["max_bytes"])[0]
        for directory in [candidate["root"], *candidate["seeds"]]
    ]
    out.mkdir(parents=True, exist_ok=True)
    out = out.resolve()
    files = {f"initial_program{suffix}": _wrap(seeds[0][path], markers)}
    for index, seed in enumerate(seeds[1:], 1):
        files[f"seeds/{index}{suffix}"] = _wrap(seed[path], markers)
    spec = config["evaluate"]
    description = text(read_regular(root, config["task"]["description"], 16 * 1024**2))
    proposals = config["budget"]["proposals"]
    timeout_seconds = round(duration(proposer["timeout"]))
    generated = {
        "max_iterations": proposals,
        "checkpoint_interval": max(1, min(25, proposals)),
        "random_seed": rng_seed,
        "language": candidate["language"],
        "file_suffix": suffix,
        "diff_based_evolution": candidate["editable"] == "evolve-block"
        or bool(markers),
        "enforce_evolve_blocks": candidate["editable"] == "evolve-block"
        or bool(markers),
        "max_code_length": max(10000, candidate["max_bytes"]),
        "llm": _llm(
            llm,
            proposer["agent"],
            proposer["model"],
            proposer["effort"],
            timeout_seconds,
        ),
        "prompt": {
            "system_message": _system_message(config, description),
            "include_artifacts": True,
        },
        "database": {
            "num_islands": max(config["search"]["islands"], len(seeds)),
            "island_initial_programs": [None]
            + [f"seeds/{index}{suffix}" for index in range(1, len(seeds))],
            "embedding_model": None,
            "random_seed": rng_seed,
        },
        "evaluator": {
            "timeout": engine_timeout_seconds(spec),
            "parallel_evaluations": spec["workers"],
            "cascade_evaluation": False,
            "max_retries": 0,
            "enable_artifacts": True,
        },
        "evolution_trace": {
            "enabled": True,
            "format": "jsonl",
            "include_code": True,
            "include_prompts": True,
            "include_failures": True,
            "output_path": str(out / "evolution_trace.jsonl"),
        },
    }
    if len(seeds) == 1:
        generated["database"].pop("island_initial_programs")
    if mo_features:
        if not config.get("objectives"):
            raise EvolveError("mo_features_requires_objectives", 3)
        generated["database"].update(
            feature_dimensions=["task_" + o["name"] for o in config["objectives"]]
        )
    unknown = check_keys(generated)
    if unknown:
        raise EvolveError(f"unknown_openevolve_keys: {', '.join(unknown)}", UNSUPPORTED)
    settings = {
        "engine": engine_command(),
        "task_dir": str(root),
        "export_dir": str(out),
        "candidate_path": path,
        "overrides": list(overrides),
        "evaluation_identity": identity_now,
        "visible_metrics": config["context"]["visible_metrics"],
        "max_instance_metrics": 16,
        "timeout_seconds": worst_case_seconds(spec),
        "wrapped_markers": markers,
        "objectives": [
            {key: o[key] for key in ("name", "direction", "lower", "upper")}
            for o in config.get("objectives", [])
        ],
    }
    template = (Path(__file__).with_name("openevolve_evaluator.py")).read_text()
    files["evaluator.py"] = template.replace(
        "__SETTINGS__", repr(json.dumps(settings, sort_keys=True))
    ).encode()
    # JSON is YAML: OpenEvolve's yaml.safe_load reads it as is.
    files["config.yaml"] = (json.dumps(generated, indent=2) + "\n").encode()
    engine = " ".join(shlex.quote(part) for part in engine_command())
    binary = (
        str(Path(headless_binary).resolve())
        if Path(headless_binary).is_file()
        else headless_binary
    )
    files["run.sh"] = _run_script(
        engine, suffix, proposals, llm, headless_binary=binary
    ).encode()
    for name, content in files.items():
        atomic_write(out / name, content)
    (out / "run.sh").chmod(0o755)
    manifest = {
        "schema": "universal-evolve/export-manifest/1",
        "engine": ENGINE,
        "engine_version": PINNED_VERSION,
        "engine_commit": PINNED_COMMIT,
        "created": timestamp(),
        "universal_evolve_version": __version__,
        "task_dir": str(root),
        "task_name": config["task"]["name"],
        "spec_sha256": hashlib.sha256(task_file.read_bytes()).hexdigest(),
        "overrides": list(overrides),
        "evaluation_identity": identity_now,
        "objective": objectives.direction(config),
        "objectives": config.get("objectives", []),
        "candidate_path": path,
        "suffix": suffix,
        "wrapped_markers": markers,
        "seeds": [
            {
                "index": index,
                "file": f"initial_program{suffix}"
                if index == 0
                else f"seeds/{index}{suffix}",
                "identity": identity(seed),
            }
            for index, seed in enumerate(seeds)
        ],
        "llm": llm,
        "proposer": {
            key: proposer.get(key)
            for key in (
                "agent",
                "model",
                "effort",
                "billing",
                "profile",
                "timeout",
                "concurrency",
                "max_prompt_bytes",
                "acp_agent",
                "acp_command",
                "docker_image",
            )
        },
        "budget": {
            **{
                key: config["budget"][key]
                for key in (
                    "proposals",
                    "cost_usd",
                    "cost_bases",
                    "unknown_cost",
                    "attempts_per_packet",
                )
            },
            # Read by the bridge with the rest of the budget: no stop by choice.
            "no_cost_limit": bool(no_cost_limit),
        },
        "no_cost_limit": bool(no_cost_limit),
        "capabilities": CAPABILITIES,
        "fidelity": FIDELITY
        + (FIDELITY_OBJECTIVES if config.get("objectives") else [])
        + (["Whole-file candidates are wrapped in markers."] if markers else [])
        + (
            ["Exported with --no-cost-limit: the bridge has no observed-cost stop."]
            if no_cost_limit and not config["budget"]["cost_usd"] > 0
            else []
        ),
        "timeouts": {
            "eval_once_seconds": worst_case_seconds(spec),
            "engine_evaluation_seconds": engine_timeout_seconds(spec),
        },
        "files": {
            name: hashlib.sha256(content).hexdigest()
            for name, content in sorted(files.items())
        },
    }
    atomic_write(out / "export.json", dumps(manifest) + "\n")
    return {
        "export": str(out),
        "run_script": str(out / "run.sh"),
        "config": str(out / "config.yaml"),
        "evaluation_identity": identity_now,
        "llm": llm,
        "iterations": proposals,
    }


def _run_script(
    engine: str, suffix: str, iterations: int, llm: str, *, headless_binary="headless"
) -> str:
    bridge = stop_bridge = ""
    if llm == "headless":
        bridge = f"""# The bridge answers OpenEvolve's manual-mode queue through Headless. Its
# preflight runs first, so a bad configuration never leaves OpenEvolve waiting.
{engine} bridge openevolve "$out" --export "$here" --headless {shlex.quote(headless_binary)} --check
{engine} bridge openevolve "$out" --export "$here" --headless {shlex.quote(headless_binary)} --pid $$ --idle 30m &
bridge=$!
trap 'kill "$bridge" 2>/dev/null || true' EXIT
"""
        stop_bridge = """# Stop the bridge before reading its records: calls in flight are cancelled and recorded.
kill "$bridge" 2>/dev/null || true
wait "$bridge" 2>/dev/null || true
"""
    return f"""#!/bin/sh
# Generated by universal-evolve {__version__}: run the export in OpenEvolve, then import it.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out="$here/openevolve_output"
openevolve="${{OPENEVOLVE_RUN:-openevolve-run}}"
mkdir -p "$out"
{bridge}# OpenEvolve exits 1 when no iteration produced a program; import the record anyway.
status=0
"$openevolve" "$here/initial_program{suffix}" "$here/evaluator.py" \\
    --config "$here/config.yaml" --output "$out" --iterations {iterations} || status=$?
{stop_bridge}{engine} import --from openevolve "$here" --run "$here/run" --json
exit "$status"
"""


# --- import ---------------------------------------------------------------------


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue  # a line cut short by a crash
    return rows


def locate(directory: Path) -> tuple[Path, Path]:
    """The export directory and OpenEvolve's output directory, from either."""
    directory = directory.resolve()
    if (directory / "export.json").is_file():
        return directory, directory / "openevolve_output"
    if (directory.parent / "export.json").is_file():
        return directory.parent, directory
    raise EvolveError("not_an_openevolve_export: export.json not found", UNSUPPORTED)


def prompt_key(system: str, user: str) -> str:
    """Joins a bridge request to the iteration that made it."""
    return hashlib.sha256(json.dumps([system or "", user or ""]).encode()).hexdigest()


def _unwrap(content: bytes, markers) -> bytes:
    if not markers:
        return content
    lines = content.splitlines(keepends=True)
    if lines and lines[0].strip() == markers[0] and lines[-1].strip() == markers[1]:
        return b"".join(lines[1:-1])
    return content


def _latest_checkpoint(output: Path) -> Path | None:
    checkpoints = sorted(
        (output / "checkpoints").glob("checkpoint_*"),
        key=lambda p: (
            int(p.name.rsplit("_", 1)[1]) if p.name.rsplit("_", 1)[1].isdigit() else -1
        ),
    )
    return checkpoints[-1] if checkpoints else None


def _programs(export_dir: Path, output: Path, manifest: dict):
    """OpenEvolve's programs and iterations, and whether the history is complete."""
    trace = export_dir / "evolution_trace.jsonl"
    failures = export_dir / "evolution_trace_failures.jsonl"
    reasons = []
    programs, iterations = {}, []
    # OpenEvolve writes the trace only once a child exists, but its failures
    # file as soon as one iteration fails: either file shows tracing was on.
    if trace.exists() or failures.exists():
        for row in sorted(_jsonl(trace), key=lambda r: r.get("iteration", 0)):
            for role in ("parent", "child"):
                pid = row.get(f"{role}_id")
                if pid and pid not in programs and row.get(f"{role}_code") is not None:
                    programs[pid] = {
                        "id": pid,
                        "code": row[f"{role}_code"],
                        "metrics": row.get(f"{role}_metrics") or {},
                        "parent_id": row.get("parent_id") if role == "child" else None,
                        "island": row.get("island_id"),
                        "iteration": row.get("iteration") if role == "child" else None,
                        "artifacts": row.get("artifacts") if role == "child" else None,
                        "mode": (row.get("metadata") or {}).get("evolution_mode"),
                        "model": (row.get("metadata") or {}).get("llm_model"),
                    }
            iterations.append(
                {
                    "iteration": row.get("iteration"),
                    "child": row.get("child_id"),
                    "parent": row.get("parent_id"),
                    "mode": (row.get("metadata") or {}).get("evolution_mode"),
                    "prompt": row.get("prompt") or {},
                    "error": None,
                }
            )
        if failures.exists():
            for row in _jsonl(failures):
                iterations.append(
                    {
                        "iteration": row.get("iteration"),
                        "child": None,
                        "parent": row.get("parent_id"),
                        "mode": row.get("evolution_mode"),
                        "prompt": row.get("prompt") or {},
                        "error": row.get("error"),
                    }
                )
        # OpenEvolve creates the failures file only when an iteration fails, so
        # completeness is judged by the iterations: every one up to the last
        # checkpoint (or the last traced) must be in one file or the other.
        seen = {row["iteration"] for row in iterations if row["iteration"] is not None}
        checkpoint = _latest_checkpoint(output)
        last = max(seen, default=0)
        if checkpoint is not None and checkpoint.name.rsplit("_", 1)[1].isdigit():
            last = max(last, int(checkpoint.name.rsplit("_", 1)[1]))
        missing = sorted(set(range(1, last + 1)) - seen)
        if missing:
            reasons.append(
                "Iterations missing from the trace and its failures file: "
                + ", ".join(map(str, missing[:20]))
                + (" and more" if len(missing) > 20 else "")
                + ("" if failures.exists() else " (the failures file is missing)")
            )
    else:
        reasons.append("No evolution trace; programs come from the latest checkpoint.")
        checkpoint = _latest_checkpoint(output)
        if checkpoint is None:
            raise EvolveError("no_trace_and_no_checkpoint", UNSUPPORTED)
        for path in sorted((checkpoint / "programs").glob("*.json")):
            row = loads(path.read_bytes())
            programs[row["id"]] = {
                "id": row["id"],
                "code": row.get("code", ""),
                "metrics": row.get("metrics") or {},
                "parent_id": row.get("parent_id"),
                "island": (row.get("metadata") or {}).get("island"),
                "iteration": row.get("iteration_found"),
                "artifacts": None,
                "mode": (row.get("metadata") or {}).get("evolution_mode"),
                "model": (row.get("metadata") or {}).get("llm_model"),
            }
        for program in programs.values():
            if program["parent_id"]:
                iterations.append(
                    {
                        "iteration": program["iteration"],
                        "child": program["id"],
                        "parent": program["parent_id"],
                        "mode": program["mode"],
                        "prompt": {},
                        "error": None,
                    }
                )
    config_path = export_dir / "config.yaml"
    if config_path.exists():
        generated = json.loads(config_path.read_text())
        if generated.get("database", {}).get("embedding_model"):
            reasons.append(
                "The embedding novelty check was on; its rejections are not logged."
            )
    iterations.sort(key=lambda row: (row["iteration"] is None, row["iteration"] or 0))
    return programs, iterations, reasons


def _outcome(metrics: dict):
    """The engine outcome encoded in OpenEvolve metrics by the exported evaluator."""
    error = metrics.get("error")
    if metrics.get("timeout") is True:
        return "timeout", "openevolve_timeout"
    if error is not None and not (isinstance(error, (int, float)) and error == 0):
        outcome, _, reason = str(error).partition(":")
        return outcome or "error", reason or None
    score = metrics.get("combined_score")
    if (
        isinstance(score, bool)
        or not isinstance(score, (int, float))
        or not math.isfinite(score)
    ):
        return "error", "no_combined_score"
    return "ranked", None


def import_run(
    directory: Path, destination: Path, *, task: Path | None = None, work_root=None
):
    """Create a run record from an OpenEvolve run of an export."""
    from .. import engine
    from ..projector import sync
    from ..recovery import publication

    export_dir, output = locate(directory)
    manifest = loads((export_dir / "export.json").read_bytes())
    task = (task or Path(manifest["task_dir"])).resolve()
    root, config = configuration.load(task, tuple(manifest.get("overrides", [])))
    if config["task"]["name"] != manifest["task_name"]:
        raise EvolveError("import_task_mismatch", UNSUPPORTED)
    markers = manifest.get("wrapped_markers")
    path = manifest["candidate_path"]
    programs, iterations, reasons = _programs(export_dir, output, manifest)
    seeds = [
        {path: _unwrap((export_dir / seed["file"]).read_bytes(), markers)}
        for seed in manifest["seeds"]
    ]
    usage_rows = _jsonl(output / "bridge-usage.jsonl")
    if (
        manifest.get("llm") == "headless"
        and not (output / "bridge-events.jsonl").exists()
    ):
        reasons.append("The bridge's records are missing; proposer usage is unknown.")
    # Imported runs are not resumable, so the budget only has to cover the record.
    config["budget"]["proposals"] = max(config["budget"]["proposals"], len(iterations))
    # The export pinned eval-once's identity. If the task changed since, keep that
    # pin: it never matches again, so finalize and verify refuse with exit 6.
    changed = (
        evaluation.evaluation_identity(config, root) != manifest["evaluation_identity"]
    )
    config["evaluation"]["environment"] = configuration.environment(config)
    run_identity = (
        manifest["evaluation_identity"]
        if changed
        else evaluation.evaluation_identity(config, root)
    )
    if changed:
        reasons.append(
            "The task's evaluator changed after the export; it cannot finalize."
        )
    frozen = {
        config["task"]["description"]: read_regular(
            task, config["task"]["description"], 16 * 1024**2
        )
    }
    for name in config["context"]["files"]:
        frozen[name] = read_regular(task, name, 16 * 1024**2)
    # Before the run exists: a refusal must not leave a half-imported record.
    check_import(config, manifest, export_dir, programs, seeds)
    work = configuration.work_root(
        work_root or configuration.defaults.work_directory(),
        True,
    )
    store = engine._create_run(
        task,
        config,
        destination,
        seeds,
        frozen=frozen,
        work=work,
        rng_seed=0,
        eval_identity=run_identity,
        status="stopped",
    )
    try:
        record = _populate(
            store,
            config,
            manifest,
            export_dir,
            programs,
            iterations,
            seeds,
            usage_rows,
            _jsonl(output / "bridge-events.jsonl"),
            reasons,
            count_corrupt_usage_lines=True,
        )
        with publication(store):
            sync(store)
        atomic_write(store.path / "import.json", dumps(record) + "\n")
        return {"run": str(store.path), **record, **engine.status(store)}
    finally:
        store.close()


STORED_EVALUATION_BYTES = 16 * 1024**2


def _evaluated(export_dir: Path, files: dict, unreadable=None) -> dict | None:
    """The engine's stored evaluation of ``files``, or None. A stored file that is
    a link, not regular, oversized or not a JSON object is never read; it is
    listed in ``unreadable``."""
    name = f"evaluations/{identity(files)}.json"
    if not os.path.lexists(export_dir / name):
        return None
    try:
        stored = loads(read_regular(export_dir, name, STORED_EVALUATION_BYTES))
        if not isinstance(stored, dict):
            raise EvolveError("not_an_object")
        return stored
    except EvolveError:
        if unreadable is not None and name not in unreadable:
            unreadable.append(name)
        return None


MISSING_USAGE = {
    "schema": "universal-evolve/usage/1",
    "usage_status": "missing",
    "cost": None,
    "cost_basis": None,
}
USAGE_DEFAULTS = dict.fromkeys(
    (
        "input_tokens",
        "cache_read_tokens",
        "cache_write_tokens",
        "output_tokens",
        "reasoning_tokens",
        "cost",
        "cost_basis",
        "provider",
        "model",
        "billing_attempts",
        "raw",
    )
)


def _usage_record(record) -> tuple[dict, bool]:
    """A usage record the store accepts, or a missing one in its place (True)."""
    from ..schemas import validate

    try:
        if not isinstance(record, dict):
            raise EvolveError("not_an_object")
        validate("usage", {**USAGE_DEFAULTS, **record})
        return record, False
    except EvolveError:
        return {**MISSING_USAGE, "raw": {"reason": "malformed_usage_record"}}, True


def evaluation_journal(path: Path, *, corrupt=True) -> list[dict]:
    """The exported evaluator's usage journal (``evaluation-usage.jsonl``), one row
    per non-empty line. Usage is never dropped and never free: a line that is not
    a row of valid usage records counts as missing usage, and a line that is not
    JSON at all does too when ``corrupt`` is set."""
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            if corrupt:
                rows.append(
                    {
                        "candidate_identity": None,
                        "launches": None,
                        "usage": [{**MISSING_USAGE, "raw": {"reason": "corrupt_line"}}],
                        "malformed": True,
                    }
                )
            continue
        if not isinstance(row, dict) or not isinstance(row.get("usage"), list):
            records, malformed = [_usage_record(None)[0]], True
        else:
            checked = [_usage_record(record) for record in row["usage"]]
            records = [record for record, _ in checked]
            malformed = any(bad for _, bad in checked)
        name = row.get("candidate_identity") if isinstance(row, dict) else None
        launches = row.get("launches") if isinstance(row, dict) else None
        rows.append(
            {
                "candidate_identity": name if isinstance(name, str) else None,
                "launches": launches
                if type(launches) is int and launches >= 0
                else None,
                "usage": records,
                "malformed": malformed,
            }
        )
    return rows


def _files(program, seeds, config, manifest):
    """A program's candidate files, restored as the exported evaluator restores them."""
    code = program["code"].encode()
    files = {manifest["candidate_path"]: _unwrap(code, manifest.get("wrapped_markers"))}
    try:
        files, restored = responses.apply(seeds[0], dict(files), config)
    except EvolveError:
        restored = None  # rejected as out of region by the evaluator too
    return files, restored


def _roots(export_dir, manifest, programs, seeds, files_of):
    """Seeds: the roots of the trace (or checkpoint), matched to the exported seeds.
    A seed OpenEvolve never chose as a parent is not traced; it comes from the
    export, with the engine's stored evaluation."""
    path = manifest["candidate_path"]
    seed_ids = {identity(seed): index for index, seed in enumerate(seeds)}
    roots = sorted(
        (p for p in programs.values() if not p.get("parent_id")),
        key=lambda p: seed_ids.get(identity(files_of(p)[0]), len(seeds)),
    )
    traced = {identity(files_of(p)[0]) for p in roots}
    for index, seed in enumerate(seeds):
        if identity(seed) in traced:
            continue
        stored = _evaluated(export_dir, seed)
        if stored and stored.get("outcome") == "ranked":
            metrics = {"combined_score": stored["fitness"]}
        else:
            outcome = (stored or {}).get("outcome") or "error"
            metrics = {
                "combined_score": 0.0,
                "error": f"{outcome}:{(stored or {}).get('outcome_reason') or 'not_traced'}",
            }
        roots.insert(
            min(index, len(roots)),
            {
                "id": f"export-seed-{index}",
                "code": seed[path].decode(),
                "metrics": metrics,
                "parent_id": None,
                "island": index,
            },
        )
    return roots


def _raw_objectives(config, metrics, stored):
    """A ranked program's raw objectives, from the stored evaluation or its
    task_<name> metrics; None when any is missing or not finite. Only ranked
    programs are read: the placeholders on failures never are."""
    raw = (stored or {}).get("objectives") or {
        o["name"]: metrics.get("task_" + o["name"]) for o in config["objectives"]
    }
    if any(
        type(raw.get(o["name"])) not in (int, float)
        or not math.isfinite(raw[o["name"]])
        for o in config["objectives"]
    ):
        return None
    return raw


def check_import(config, manifest, export_dir, programs, seeds):
    """Refuse, before anything is committed, an import of a multi-objective task
    whose ranked programs lack their objectives (exit 3)."""
    if not config.get("objectives"):
        return

    def files_of(program):
        return _files(program, seeds, config, manifest)

    children = [p for p in programs.values() if p.get("parent_id")]
    for program in [
        *_roots(export_dir, manifest, programs, seeds, files_of),
        *children,
    ]:
        if _outcome(program["metrics"])[0] != "ranked":
            continue
        stored = _evaluated(export_dir, files_of(program)[0])
        if _raw_objectives(config, program["metrics"], stored) is None:
            raise EvolveError(f"import_missing_objectives: {program['id']}", 3)


def _populate(
    store,
    config,
    manifest,
    export_dir,
    programs,
    iterations,
    seeds,
    usage_rows,
    events,
    reasons,
    *,
    engine_name=ENGINE,
    count_corrupt_usage_lines=False,
):
    """``count_corrupt_usage_lines``: evaluator-usage lines that are not JSON count
    as missing usage here (the OpenEvolve import); otherwise the caller counts them."""
    from ..engine import _candidate
    from ..recovery import publication

    check_import(config, manifest, export_dir, programs, seeds)
    direction = objectives.direction(config)
    id_map, unresolved, mismatches, unreadable = {}, [], [], []
    seen, behaviours = {}, {}
    with store.tx(
        "import_started", {"engine": engine_name, "commit": manifest["engine_commit"]}
    ) as state:
        run = state["run"]
        run.update(
            stop_reason="imported",
            record_level="finalizable" if "final" in config else "inspectable",
            history_complete=not reasons,
            history_incomplete_reasons=list(reasons),
            profiles={
                **run["profiles"],
                "proposer": manifest["proposer"].get("profile") or "cooperative",
            },
            limitations=run["limitations"]
            + [
                "Imported from OpenEvolve: OpenEvolve chose the parents; scores come from the engine's evaluator inside its export.",
                "Imported runs are not resumable.",
            ],
            **{
                "import": {
                    "engine": engine_name,
                    "engine_version": manifest["engine_version"],
                    "engine_commit": manifest["engine_commit"],
                    "export": str(export_dir),
                    "llm": manifest["llm"],
                }
            },
        )

    def files_of(program):
        return _files(program, seeds, config, manifest)

    def add(program, *, origin, parents, packet=None):
        files, restored = files_of(program)
        metrics = program["metrics"]
        outcome, reason = _outcome(metrics)
        stored = _evaluated(export_dir, files, unreadable)
        fitness = float(metrics["combined_score"]) if outcome == "ranked" else None
        if stored is not None:
            if stored.get("outcome") != outcome or (
                fitness is not None
                and stored.get("fitness") is not None
                and not math.isclose(
                    stored["fitness"], fitness, rel_tol=1e-9, abs_tol=1e-12
                )
            ):
                mismatches.append(program["id"])
        with publication(store):
            with store.tx("sequence_allocated") as state:
                cid = next_id(state, "c")
            publish_files(
                store.path / "candidates" / cid,
                {"files/" + p: b for p, b in files.items()},
            )
            row = _candidate(
                store,
                cid,
                files,
                packet=packet,
                origin=origin,
                island=program.get("island") or 0,
                parents=parents,
                operator="seed"
                if origin == "seed"
                else program["operator"]
                if program.get("operator") in IMPORTED_OPERATORS
                else {"diff": "diff", "full_rewrite": "rewrite"}.get(
                    program.get("mode"), "diff"
                ),
                restored=bool(restored),
            )
            visible = {
                k[5:]: v
                for k, v in metrics.items()
                if k.startswith("task_") and not k.startswith("task_instance_")
            }
            row.update(
                outcome=outcome,
                outcome_reason=reason,
                valid=outcome == "ranked",
                fitness=fitness,
                score=None
                if fitness is None
                else (fitness if direction == "maximize" else -fitness),
                metrics=(stored or {}).get("metrics", visible)
                if outcome == "ranked"
                else {},
                feedback=(
                    (program.get("artifacts") or {}).get("feedback")
                    or (stored or {}).get("feedback")
                    or ""
                )[:16384],
                instances=(stored or {}).get("instances"),
                gates=(stored or {}).get("gates", {}),
                proposer={
                    **row["proposer"],
                    "kind": engine_name,
                    "model": program.get("model"),
                },
                eval_launches=(stored or {}).get("eval_launches", 0),
                eval_seconds=(stored or {}).get("eval_seconds", 0),
                **{
                    "import": {
                        "engine": engine_name,
                        "id": program["id"],
                        "iteration": program.get("iteration"),
                        "evaluation_stored": stored is not None,
                    }
                },
            )
            if config.get("objectives") and fitness is not None:
                raw = _raw_objectives(config, metrics, stored)
                if raw is None:  # check_import refused this before any commit
                    raise EvolveError(f"import_missing_objectives: {program['id']}", 3)
                combined = objectives.combine(config, raw)
                if not math.isclose(combined["score"], fitness, abs_tol=1e-12):
                    mismatches.append(program["id"])
                row.update(**combined, fitness=combined["score"])
            original = seen.get(row["identity"])
            if original:
                row.update(
                    outcome="duplicate",
                    duplicate_of=original,
                    fitness=None,
                    score=None,
                    valid=None,
                )
            else:
                seen[row["identity"]] = cid
                # Different code, same behaviour: the evaluator's fingerprint says so.
                fingerprint = (stored or {}).get("fingerprint")
                if fingerprint and row["fitness"] is not None:
                    row["fingerprint"] = fingerprint
                    row["functional_duplicate_of"] = behaviours.setdefault(
                        fingerprint, cid
                    )
                    if row["functional_duplicate_of"] == cid:
                        row["functional_duplicate_of"] = None
            with store.tx(
                "candidate_imported", {"candidate": cid, "source": program["id"]}
            ) as state:
                state["candidates"][cid] = row
        id_map[program["id"]] = cid
        return cid, row

    ordered_history = not any(
        r.startswith(
            (
                "No evolution trace;",
                "Iterations missing from the trace",
                "Generations without a program",
                "Generations with more than one program:",
            )
        )
        for r in reasons
    ) and all(type(it.get("iteration")) is int for it in iterations)

    running_best = None
    for program in _roots(export_dir, manifest, programs, seeds, files_of):
        cid, row = add(program, origin="seed", parents=())
        fitness = row.get("fitness")
        if fitness is not None and (running_best is None or fitness > running_best):
            running_best = fitness
            if ordered_history:
                with store.tx("seed_best_imported", {"candidate": cid}) as state:
                    state["candidates"][cid]["improved_best"] = True
    for iteration in iterations:
        with store.tx("sequence_allocated") as state:
            pid = next_id(state, "p")
        packet = {
            "id": pid,
            "operator": engine_name + ":" + (iteration["mode"] or "unknown"),
            "state": "terminal",
            "island": (programs.get(iteration["child"]) or {}).get("island") or 0,
            "parents": [id_map[iteration["parent"]]]
            if iteration["parent"] in id_map
            else [],
            "inspirations": [],
            "created": timestamp(),
            "attempts": 0,
            "improved_best": False if ordered_history else None,
            "import": {"engine": engine_name, "iteration": iteration["iteration"]},
            "prompt_key": prompt_key(
                iteration.get("prompt", {}).get("system"),
                iteration.get("prompt", {}).get("user"),
            ),
        }
        if iteration["parent"] and iteration["parent"] not in id_map:
            unresolved.append(iteration["parent"])
        improved_cid = None
        if iteration["child"]:
            program = programs[iteration["child"]]
            parents = (
                [id_map[program["parent_id"]]]
                if program.get("parent_id") in id_map
                else []
            )
            cid, row = add(program, origin="packet", parents=parents, packet=pid)
            improved = False if ordered_history else None
            fitness = row.get("fitness")
            if (
                ordered_history
                and fitness is not None
                and (running_best is None or fitness > running_best)
            ):
                running_best = fitness
                improved = True
                improved_cid = cid
            packet.update(
                candidate=cid,
                outcome=row["outcome"],
                outcome_reason=row["outcome_reason"],
                improved_best=improved,
            )
        else:
            error = iteration["error"] or ""
            outcome = (
                "error" if error.startswith("LLM generation failed") else "parse_failed"
            )
            packet.update(outcome=outcome, outcome_reason=error[:500])
        with store.tx(
            "packet_imported", {"packet": pid, "iteration": iteration["iteration"]}
        ) as state:
            state["packets"][pid] = {**packet, "finished": timestamp()}
            state["run"]["issued"] += 1
            if improved_cid:
                state["candidates"][improved_cid]["improved_best"] = True
    # Join bridge requests to iterations by their prompt. OpenEvolve can send the
    # same prompt more than once; those are paired in order of creation.
    queues = {}
    for packet in sorted(documents(store.read()["packets"]), key=lambda p: p["id"]):
        queues.setdefault(packet.get("prompt_key"), []).append(packet["id"])
    tasks = {}
    # A bridge line that is not an object is still an attempt: missing usage.
    usage_rows = [row if isinstance(row, dict) else {} for row in usage_rows]
    events = [row for row in events if isinstance(row, dict)]
    for row in sorted(
        [*usage_rows, *events],
        key=lambda r: (str(r.get("task_created") or ""), str(r.get("at") or "")),
    ):
        if (
            isinstance(row.get("task"), str)
            and row["task"] not in tasks
            and isinstance(row.get("prompt_key"), str)
        ):
            queue = queues.get(row["prompt_key"]) or []
            tasks[row["task"]] = queue.pop(0) if queue else None
    unjoined = sum(packet is None for packet in tasks.values())
    with store.tx("usage_imported", {"rows": len(usage_rows)}) as state:
        evaluation_usage = evaluation_journal(
            export_dir / "evaluation-usage.jsonl", corrupt=count_corrupt_usage_lines
        )
        for row in evaluation_usage:
            usage(state, row["usage"], {"engine_evaluation": row["candidate_identity"]})
        # Unknown when any row's count is unknown, never a partial sum.
        state["run"]["import_evaluator_launches"] = (
            sum(row["launches"] for row in evaluation_usage)
            if evaluation_usage
            and all(row["launches"] is not None for row in evaluation_usage)
            else None
        )
        for row in usage_rows:
            task = row.get("task") if isinstance(row.get("task"), str) else None
            source = {"bridge_task": task}
            pid = tasks.get(task)
            if pid:
                source["packet"] = pid
                packet = state["packets"][pid]
                packet["attempts"] = min(
                    packet.get("attempts", 0) + 1,
                    config["budget"]["attempts_per_packet"],
                )
            usage(state, [_usage_record(row.get("usage"))[0]], source)
        if engine_name == "openevolve":
            state["run"]["funnel_import"] = {
                "physical_proposer_attempts": sum(
                    row.get("outcome") != "cost_limit" for row in usage_rows
                )
                if (export_dir / "openevolve_output/bridge-usage.jsonl").exists()
                else None
            }
        from ..selection import ranked

        best = ranked(documents(state["candidates"]))
        state["run"]["best"] = best[0]["id"] if best else None
        if best and not ordered_history:
            state["candidates"][best[0]["id"]]["improved_best"] = True
        objectives.update_front(state)
    return {
        "schema": "universal-evolve/import-manifest/1",
        "engine": engine_name,
        "engine_version": manifest["engine_version"],
        "engine_commit": manifest["engine_commit"],
        "id_map": id_map,
        "unresolved_parents": sorted(set(unresolved)),
        "history_complete": not reasons,
        "history_incomplete_reasons": reasons,
        "evaluation_mismatches": mismatches,
        "unreadable_evaluations": unreadable,
        "malformed_evaluation_usage_rows": sum(
            row["malformed"] for row in evaluation_usage
        ),
        "bridge_requests": len(tasks),
        "bridge_requests_unjoined": unjoined,
        "iterations": len(iterations),
        "imported": timestamp(),
    }
