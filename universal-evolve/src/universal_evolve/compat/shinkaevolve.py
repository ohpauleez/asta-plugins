"""Export to, and import from, ShinkaEvolve's CLI at its pinned commit (plan §10.5, §10.6).

``export`` writes a task directory ``shinka_run`` takes as is: ``initial.<ext>``, a
self-contained ``evaluate.py`` that runs the task's full plan through
``eval-once``, ``shinka.yaml``, the Headless shim's policy and ``run.sh``.

``import_run`` turns Shinka's database and attempt folders back into a run record.
Shinka copies programs between islands (``_is_island_copy``, ``_spawned_island``);
copies are not proposals, so they are dropped and parents are mapped back to the
original. Evaluation is always the native full plan.
"""

import contextlib
import hashlib
import heapq
import json
import os
import secrets
import shlex
import shutil
import sqlite3
from pathlib import Path
from urllib.parse import quote

from .. import config as configuration
from .. import evaluation, responses, shim
from ..errors import EvolveError
from ..formats import (
    atomic_write,
    dumps,
    ensure_directory,
    fsync_dir,
    identity,
    loads,
    publish_files,
    read_regular,
    toml_dump,
)
from . import openevolve

ENGINE = "shinkaevolve"
PINNED_COMMIT = "9de6a24642f91367ed25af3b3b91619610bbe28d"
PINNED_VERSION = "0.0.8"
UNSUPPORTED = 3
EXTENSIONS = {
    ".py",
    ".jl",
    ".go",
    ".sv",
    ".rs",
    ".swift",
    ".cpp",
    ".cc",
    ".cxx",
    ".cu",
    ".json",
    ".f90",
    ".f95",
    ".f03",
    ".f08",
}
# Shinka's patch types (shinka/core/sampler.py) as native operators.
OPERATORS = {"diff": "diff", "full": "rewrite", "cross": "crossover", "fix": "fix"}
# Metadata marking a row Shinka copied to another island (shinka/database/islands.py),
# and the key naming the program it copies.
COPY_FLAGS = ("_is_island_copy", "_spawned_island")
COPY_SOURCES = ("_original_program_id", "_spawned_from_program_id")
# failure_class values of Shinka's failed proposals (_classify_failed_proposal) whose
# answer arrived but could not be applied; every other class is an error.
UNUSABLE_ANSWER = {"llm_output_invalid", "patch_apply_failed"}
FILE_LIMIT = 16 * 1024**2
JOURNAL_LIMIT = 256 * 1024**2
PENDING = "The import did not finish."

MAIN = """
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--program_path', required=True)
    parser.add_argument('--results_dir', required=True)
    args = parser.parse_args()
    metrics, artifacts = _evaluate(args.program_path)
    out = Path(args.results_dir)
    out.mkdir(parents=True, exist_ok=True)
    result = {'combined_score': metrics['combined_score'], 'public': {key: value for key, value in metrics.items() if key.startswith('task_')}, 'private': {}, 'text_feedback': artifacts.get('feedback', '')}
    (out / 'metrics.json').write_text(json.dumps(result, allow_nan=False), encoding='utf-8')
    (out / 'correct.json').write_text(json.dumps({'correct': 'error' not in metrics, 'error': metrics.get('error')}), encoding='utf-8')
"""


def export(
    task,
    out,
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
    headless="headless",
    shinka_max_api_costs=None,
    no_cost_limit=False,
):
    """Write a ``shinka_run`` task directory for ``task``. Exit 3 for unsupported tasks."""
    root, config = configuration.load(task, overrides)
    candidate = config["candidate"]
    suffix = Path(candidate["paths"][0]).suffix
    if llm != "headless":
        raise EvolveError(
            f"shinka_export_supports_only_llm_headless: {llm}", UNSUPPORTED
        )
    if candidate["kind"] != "file":
        raise EvolveError(
            f"shinka_rejects_kind_{candidate['kind']}: shinka_run takes one program file",
            UNSUPPORTED,
        )
    if suffix not in EXTENSIONS:
        raise EvolveError(
            f"shinka_rejects_extension: {suffix or '(none)'} is not a shinka_run language",
            UNSUPPORTED,
        )
    if candidate["seeds"]:
        raise EvolveError("shinka_takes_one_initial_program", UNSUPPORTED)
    if mo_features:
        raise EvolveError(
            "shinka_has_no_feature_dimensions: --mo-features is OpenEvolve-only",
            UNSUPPORTED,
        )
    if candidate["editable"] == "whole" and not openevolve._markers(config):
        raise EvolveError("shinka_whole_file_requires_line_comments", UNSUPPORTED)
    proposer = {
        **config["proposer"],
        "kind": "headless",
        "agent": agent or config["proposer"].get("agent", "opencode"),
        "model": model or config["proposer"].get("model", ""),
        "effort": effort or config["proposer"].get("effort", ""),
        "billing": billing or config["proposer"].get("billing", "subscription"),
        "profile": profile or config["proposer"].get("profile", "cooperative"),
    }
    if not proposer["model"]:
        # The shim admits only the pinned model; without one Shinka could ask for any.
        raise EvolveError(
            "shinka_export_requires_a_pinned_model: pass --model or set proposer.model",
            2,
        )
    if proposer["agent"] == "claude" and proposer["billing"] == "api":
        # Shinka removes ANTHROPIC_API_KEY before it calls Headless for Claude.
        raise EvolveError(
            "shinka_strips_anthropic_api_key: claude --billing api cannot authenticate",
            UNSUPPORTED,
        )
    if not config["budget"]["cost_usd"] > 0 and not no_cost_limit:
        raise EvolveError(
            "cost_limit_required: set budget.cost_usd (--set budget.cost_usd=N) "
            "or pass --no-cost-limit",
            7,
        )
    invocation = shim.plan(proposer)
    exported = openevolve.export(
        task,
        out,
        agent=proposer["agent"],
        model=proposer["model"],
        effort=proposer["effort"],
        billing=proposer["billing"],
        profile=proposer["profile"],
        overrides=overrides,
        rng_seed=rng_seed,
        no_cost_limit=no_cost_limit,
    )
    out = Path(exported["export"])
    manifest = loads((out / "export.json").read_bytes())
    initial = out / ("initial" + suffix)
    atomic_write(initial, (out / ("initial_program" + suffix)).read_bytes())
    atomic_write(out / "evaluate.py", (out / "evaluator.py").read_text() + MAIN)
    # Shinka reads only its own files; OpenEvolve's would mislead a reader.
    for name in ("config.yaml", "evaluator.py", "initial_program" + suffix):
        (out / name).unlink()
    manifest["seeds"][0]["file"] = initial.name
    route = "headless/" + manifest["proposer"]["agent"]
    route += "@" + manifest["proposer"]["model"]
    if manifest["proposer"].get("effort"):
        route += "?effort=" + manifest["proposer"]["effort"]
    # Shinka's per-evaluation kill must leave the wrapper time to record usage.
    seconds = openevolve.engine_timeout_seconds(config["evaluate"])
    islands = config["search"]["islands"]
    pass_env = list(config["evaluation"]["pass_env"])
    generated = {
        "evo": {
            "llm_models": [route],
            "embedding_model": None,
            "use_text_feedback": True,
            # Pinned Shinka counts generation 0 (the seed) in this limit.
            "num_generations": config["budget"]["proposals"] + 1,
            "task_sys_msg": openevolve._system_message(
                config,
                read_regular(
                    root, config["task"]["description"], 16 * 1024**2
                ).decode(),
            ),
        },
        "db": {"num_islands": islands},
        "job": {
            "time": f"{int(seconds) // 3600:02d}:{int(seconds) // 60 % 60:02d}:{int(seconds) % 60:02d}"
        },
    }
    if pass_env:
        # Shinka starts evaluations without credential variables unless named here.
        generated["job"]["eval_env_passthrough"] = pass_env
    if shinka_max_api_costs is not None:
        generated["evo"]["max_api_costs"] = shinka_max_api_costs
    atomic_write(out / "shinka.yaml", json.dumps(generated, indent=2) + "\n")
    binary = str(Path(headless).resolve()) if Path(headless).is_file() else headless
    outer = shim.shinka_timeout(invocation.timeout_seconds)
    policy = {
        "schema": shim.SCHEMA,
        "proposer": {
            "kind": "headless",
            "mode": "message",
            **{
                k: v
                for k, v in manifest["proposer"].items()
                if v is not None and v != ""
            },
        },
        "headless": binary,
        "sidecar": str(out / "usage-sidecar.jsonl"),
        "work_root": str(
            Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
            / "universal-evolve/work"
        ),
        "budget": manifest["budget"],
        "no_cost_limit": bool(no_cost_limit),
        "shinka_timeout": outer,
    }
    atomic_write(out / "shim.toml", toml_dump(policy))
    command = openevolve.engine_command()
    shim_command = shlex.join(
        [*command, "shim", "headless", "--policy", str(out / "shim.toml"), "--"]
    )
    script = f"""#!/bin/sh
set -u
export SHINKA_HEADLESS_COMMAND={shlex.quote(shim_command)}
# The shim's preflight, Headless's timeout, its kill margin and clean-up: the shim
# always ends Headless before Shinka kills the shim.
export SHINKA_HEADLESS_TIMEOUT={outer}
shinka_run --task-dir {shlex.quote(str(out))} --results_dir {shlex.quote(str(out / "shinka_output"))} --num_generations {generated["evo"]["num_generations"]} --config-fname {shlex.quote(str(out / "shinka.yaml"))}
code=$?
import_code=0
{shlex.join(command)} import --from shinkaevolve {shlex.quote(str(out))} --run {shlex.quote(str(out / "run"))} || import_code=$?
if [ "$code" -ne 0 ]; then exit "$code"; fi
exit "$import_code"
"""
    atomic_write(out / "run.sh", script)
    (out / "run.sh").chmod(0o755)
    fidelity = [
        "Native full evaluation plan and identity preserved.",
        "No native evaluation-launch budget; generations count logical proposals.",
        "Shinka resampling is additional physical effort; Headless calls are serialized.",
        "Pinned Shinka counts the seed as generation 0: num_generations = proposal budget + 1, unlike the literal revision-5 flag mapping.",
        f"search.islands = {islands} is db.num_islands; Shinka's island copies are not proposals and are dropped on import, their children re-parented to the original.",
        "Shinka's native cost cap is not mapped; the shim enforces budget.cost_usd and records provenance in a sidecar.",
        "A call the shim cancels or times out has missing usage, which stops later calls under unknown_cost = stop.",
        "The pinned Shinka CLI exposes no RNG seed; rng_seed is not preserved.",
        "Native notes, research steps, injections, fronts, Pareto selection, products and island decisions are not exported.",
    ]
    if pass_env:
        fidelity.append(
            "evaluation.pass_env is job.eval_env_passthrough, so evaluations keep those variables."
        )
    if proposer["agent"] in {"claude", "codex"}:
        fidelity.append(
            "Claude and Codex answer in plain text (--allow none, no output schema): Shinka applies the answer itself."
        )
    if proposer["agent"] == "claude":
        fidelity.append(
            "Shinka removes ANTHROPIC_API_KEY and CLAUDE_CODE_OAUTH_TOKEN before calling Claude: only a subscription login works, and auto billing has no paid fallback."
        )
    if no_cost_limit:
        fidelity.append(
            "Exported with --no-cost-limit: the shim has no observed-cost stop."
        )
    if manifest.get("wrapped_markers"):
        fidelity.append("Whole-file candidates are wrapped in markers.")
    manifest.update(
        engine=ENGINE,
        engine_version=PINNED_VERSION,
        engine_commit=PINNED_COMMIT,
        initial=initial.name,
        llm="headless",
        capabilities={
            "single_file": True,
            "multiobjective": True,
            "feature_dimensions": False,
            "heldout_exported": False,
            "financial_fidelity": False,
            "islands": islands,
        },
        fidelity=fidelity,
        shinka_configuration=generated,
        shinka_timeout_seconds=outer,
        no_cost_limit=bool(no_cost_limit),
    )
    manifest["files"] = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(out.iterdir())
        if path.is_file() and path.name != "export.json"
    }
    atomic_write(out / "export.json", dumps(manifest) + "\n")
    return {
        **exported,
        "config": str(out / "shinka.yaml"),
        "engine": ENGINE,
        "shinka_timeout_seconds": outer,
    }


# --- import ---------------------------------------------------------------------


def _object(raw) -> dict:
    """A JSON object column of Shinka's database; non-finite numbers become null."""
    try:
        value = json.loads(raw or "{}", parse_constant=lambda _: None)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _read_database(database: Path):
    """Programs and the attempt_log (``None`` when absent), read-only."""
    uri = "file:" + quote(str(database)) + "?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        tables = {
            r[0]
            for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        rows = [
            dict(row)
            for row in db.execute(
                "SELECT * FROM programs ORDER BY generation, timestamp, id"
            )
        ]
        events = (
            [dict(row) for row in db.execute("SELECT * FROM attempt_log ORDER BY id")]
            if "attempt_log" in tables
            else None
        )
    return rows, events


def _resolve(aliases: dict, pid):
    seen = set()
    while pid in aliases and pid not in seen:
        seen.add(pid)
        pid = aliases[pid]
    return pid


def _ordered(iterations: list) -> list:
    """Parents before children, else by generation.

    Shinka numbers a generation when its proposal starts, but a resample can pick
    a parent from a later generation, so generation order is not lineage order.
    """
    by_child = {it["child"]: it for it in iterations if it["child"]}
    waiting, ready = {}, []
    for index, it in enumerate(iterations):
        parent = it["parent"]
        key = (it["iteration"], index)
        if parent in by_child:
            waiting.setdefault(parent, []).append((key, it))
        else:
            heapq.heappush(ready, (key, id(it), it))
    ordered = []
    while ready:
        _, _, it = heapq.heappop(ready)
        ordered.append(it)
        for key, child in waiting.pop(it["child"], []) if it["child"] else []:
            heapq.heappush(ready, (key, id(child), child))
    # A cycle (never written by Shinka) keeps its rows, in generation order.
    ordered += sorted(
        (it for group in waiting.values() for _, it in group),
        key=lambda it: it["iteration"],
    )
    return ordered


def _attempt_files(output: Path, skipped: list):
    """Shinka's physical attempts that answered (``headless_prompt.md``), safely read."""
    found = []
    for metadata_file in sorted(
        output.glob("gen_*/attempts/novelty_*/resample_*/patch_*/metadata.json")
    ):
        folder = metadata_file.parent.relative_to(output).as_posix()
        try:
            metadata = loads(read_regular(output, folder + "/metadata.json", 1024**2))
            if (
                not isinstance(metadata, dict)
                or type(metadata.get("generation")) is not int
            ):
                raise EvolveError("invalid_attempt_metadata")
            files = {}
            for name in ("headless_prompt.md", "llm_response.txt", "patch.txt"):
                if os.path.lexists(output / folder / name):
                    files[name] = read_regular(output, f"{folder}/{name}", FILE_LIMIT)
        except EvolveError as exc:
            skipped.append(f"{folder}: {exc.reason}")
            continue
        if "headless_prompt.md" in files:
            found.append((metadata, folder, files))
    found.sort(key=lambda entry: (str(entry[0].get("timestamp", "")), entry[1]))
    return found


def _journal_lines(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(bool(line.strip()) for line in path.read_text().splitlines())


def _failure(details: dict) -> str:
    """The packet outcome reason for a failed proposal, in ``_populate``'s encoding.

    An answer Shinka could not apply is ``parse_failed``; no answer (a failed or
    empty call, which Shinka words as "LLM response content was None."), an
    endpoint error or any other class is ``error``.
    """
    failure = str(details.get("failure_class") or "unknown")
    reason = str(details.get("failure_reason") or "")
    text = failure + ": " + reason
    if failure in UNUSABLE_ANSWER and "llm response content was none" not in (
        reason.lower()
    ):
        return text
    return "LLM generation failed: " + text


def locate(directory: Path):
    directory = Path(directory).resolve()
    if (directory / "export.json").is_file():
        return directory, directory / "shinka_output"
    if (directory.parent / "export.json").is_file():
        return directory.parent, directory
    raise EvolveError("not_a_shinka_export: export.json not found", UNSUPPORTED)


def import_run(directory, destination, *, task=None, work_root=None):
    """Create a run record from a Shinka run of an export; nothing is left on failure."""
    export_dir, output = locate(directory)
    manifest = loads(read_regular(export_dir, "export.json", FILE_LIMIT))
    if manifest.get("engine") != ENGINE:
        raise EvolveError("not_a_shinka_export", UNSUPPORTED)
    database = output / "programs.sqlite"
    if database.is_symlink() or not database.is_file():
        raise EvolveError("shinka_database_missing", UNSUPPORTED)
    task = Path(task or manifest["task_dir"]).resolve()
    root, config = configuration.load(task, tuple(manifest["overrides"]))
    if config["task"]["name"] != manifest["task_name"]:
        raise EvolveError("import_task_mismatch", UNSUPPORTED)
    reasons, skipped = [], []
    if evaluation.evaluation_identity(config, root) != manifest["evaluation_identity"]:
        # The run keeps the export's pin, so finalize and verify refuse with exit 6.
        reasons.append(
            "The task's evaluator changed after the export; it cannot finalize."
        )
    rows, events = _read_database(database)
    markers = manifest.get("wrapped_markers")
    path = manifest["candidate_path"]
    seeds = [
        {
            path: openevolve._unwrap(
                read_regular(export_dir, manifest["initial"], FILE_LIMIT), markers
            )
        }
    ]

    def stored_outcome(code: str):
        files = {path: openevolve._unwrap(code.encode(), markers)}
        with contextlib.suppress(EvolveError):
            files, _ = responses.apply(seeds[0], dict(files), config)
        name = f"evaluations/{identity(files)}.json"
        with contextlib.suppress(EvolveError):
            return loads(read_regular(export_dir, name, FILE_LIMIT))
        return None

    # Island copies are Shinka bookkeeping, not proposals.
    aliases, originals, copies = {}, [], {}
    for row in rows:
        metadata = _object(row.get("metadata"))
        if any(metadata.get(flag) for flag in COPY_FLAGS):
            source = next((metadata[k] for k in COPY_SOURCES if metadata.get(k)), None)
            copies[row["id"]] = source
            if source:
                aliases[row["id"]] = source
            continue
        originals.append((row, metadata))
    programs, iterations, per_generation, models = {}, [], {}, {}
    for row, metadata in originals:
        correct = row.get("correct") == 1
        metrics = {
            **{
                k: v
                for k, v in _object(row.get("public_metrics")).items()
                if k.startswith("task_")
            },
            "combined_score": row.get("combined_score") if correct else 0,
        }
        if not correct:
            # The engine's own verdict when it evaluated the candidate (timeout,
            # screened_out, error or invalid); otherwise Shinka's evaluation failed.
            stored = stored_outcome(row["code"])
            if stored and stored.get("outcome") not in {None, "ranked"}:
                metrics["error"] = (
                    f"{stored['outcome']}:{stored.get('outcome_reason') or ''}"
                )
            else:
                feedback = (row.get("text_feedback") or "").strip().splitlines()
                metrics["error"] = "error:" + (
                    feedback[0][:200] if feedback else "shinka_correct_false"
                )
        generation = row["generation"]
        parent = (
            _resolve(aliases, row.get("parent_id")) if row.get("parent_id") else None
        )
        mode = metadata.get("patch_type") or "diff"
        programs[row["id"]] = {
            "id": row["id"],
            "code": row["code"],
            "metrics": metrics,
            "parent_id": parent,
            "island": row.get("island_idx") or 0,
            # _populate maps "full_rewrite" to the rewrite operator.
            "mode": "full_rewrite" if mode == "full" else mode,
            "model": metadata.get("model_name"),
            "artifacts": {"feedback": row.get("text_feedback") or ""},
            "iteration": generation,
        }
        if parent:
            per_generation.setdefault(generation, []).append(row["id"])
            iterations.append(
                {
                    "iteration": generation,
                    "parent": parent,
                    "child": row["id"],
                    "mode": mode,
                    "error": None,
                    "prompt": {},
                }
            )
            models[generation] = metadata.get("model_name")
        elif generation:
            reasons.append(
                f"Generation {generation} has a program without a parent; it is imported as a root."
            )
    crowded = {g: len(ids) for g, ids in per_generation.items() if len(ids) > 1}
    if crowded:
        reasons.append(
            "Generations with more than one program: "
            + ", ".join(f"{g} ({n})" for g, n in sorted(crowded.items()))
        )
    if events is None:
        reasons.append(
            "Shinka attempt_log table is absent; proposal failures are unknown."
        )
    else:
        failed = {}
        for event in events:
            details = _object(event.get("details"))
            generation = event.get("generation")
            # Only terminal proposal failures without an inserted program.
            if (
                event.get("status") == "failed"
                and details.get("node_kind") == "failed_proposal"
                and generation not in per_generation
                and generation not in failed
            ):
                parent = details.get("parent_id")
                failed[generation] = {
                    "iteration": generation,
                    "parent": _resolve(aliases, parent) if parent else None,
                    "child": None,
                    "mode": details.get("patch_type") or "failure",
                    "error": _failure(details),
                    "prompt": {},
                }
                models[generation] = details.get("model_name")
        iterations.extend(failed.values())
    proposals = manifest["budget"]["proposals"]
    seen = {it["iteration"] for it in iterations}
    missing = sorted(set(range(1, proposals + 1)) - seen)
    if missing:
        reasons.append(
            "Generations without a program or a failed-proposal record: "
            + ", ".join(map(str, missing[:20]))
            + (" and more" if len(missing) > 20 else "")
        )
    pinned = manifest["shinka_configuration"]["evo"]["llm_models"][0]
    unpinned = {g: m for g, m in sorted(models.items()) if m and m != pinned}
    if unpinned:
        reasons.append(
            "Generations whose model is not the pinned Headless route, so their calls "
            "bypassed the shim: "
            + ", ".join(f"{g} ({m})" for g, m in list(unpinned.items())[:20])
        )
    iterations = _ordered(iterations)
    attempt_files = _attempt_files(output, skipped)
    if skipped:
        reasons.append(
            "Unsafe or unreadable Shinka attempt files were skipped: "
            + "; ".join(skipped[:10])
        )
    if (export_dir / "usage-sidecar.jsonl").exists():
        sidecar = shim.parse_sidecar(
            read_regular(export_dir, "usage-sidecar.jsonl", JOURNAL_LIMIT)
        )
    else:
        sidecar = None
        reasons.append(
            "The shim's usage sidecar is missing; proposer usage is unknown."
        )
    rows_by_call = [r for r in sidecar or [] if r.get("outcome") not in shim.REFUSALS]
    refusals = {}
    for row in sidecar or []:
        if row.get("outcome") in shim.REFUSALS:
            refusals[row["outcome"]] = refusals.get(row["outcome"], 0) + 1
    # Join each answered attempt to its call, by prompt; equal prompts in order.
    queues = {}
    for row in rows_by_call:
        queues.setdefault(row.get("prompt_key"), []).append(row)
    joined = []
    for metadata, folder, files in attempt_files:
        queue = queues.get(shim.prompt_key(files["headless_prompt.md"]), [])
        joined.append((metadata, folder, files, queue.pop(0) if queue else None))
    used = {id(row) for *_, row in joined if row is not None}
    unjoined = [row for row in rows_by_call if id(row) not in used]
    if sidecar is not None and any(row is None for *_, row in joined):
        reasons.append(
            "Answered Headless calls without a shim sidecar row (usage unknown): "
            "generations "
            + ", ".join(
                sorted({str(m["generation"]) for m, *_, row in joined if row is None})
            )
        )
    counts = {}
    for metadata, *_ in attempt_files:
        counts[metadata["generation"]] = counts.get(metadata["generation"], 0) + 1
    config["budget"]["attempts_per_packet"] = max(
        [config["budget"]["attempts_per_packet"], *counts.values()]
    )
    config["budget"]["proposals"] = max(config["budget"]["proposals"], len(iterations))
    journal = export_dir / "evaluation-usage.jsonl"
    # Corrupt evaluator-usage lines are unknown usage, not free.
    dropped = _journal_lines(journal) - len(openevolve._jsonl(journal))
    frozen = {
        name: read_regular(root, name, 16 * 1024**2)
        for name in [config["task"]["description"], *config["context"]["files"]]
    }
    work = configuration.work_root(
        work_root
        or Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
        / "universal-evolve"
        / "work",
        True,
    )
    # Build beside the destination, then rename: a failed import leaves nothing.
    openevolve.check_import(config, manifest, export_dir, programs, seeds)
    final = Path(destination).resolve()
    ensure_directory(final.parent)
    try:
        os.mkdir(final)
    except FileExistsError as exc:
        raise EvolveError("run_path_exists") from exc
    building = final.parent / f".{final.name}.import-{secrets.token_hex(4)}"
    try:
        result = _build(
            building,
            root,
            config,
            manifest,
            export_dir,
            programs,
            iterations,
            seeds,
            reasons,
            frozen=frozen,
            work=work,
            events=events or [],
            sidecar=sidecar,
            joined=joined,
            unjoined=unjoined,
            refusals=refusals,
            copies=copies,
            dropped=dropped,
            skipped=skipped,
            unpinned=unpinned,
        )
        os.rename(building, final)
    except BaseException:
        shutil.rmtree(building, ignore_errors=True)
        with contextlib.suppress(OSError):
            final.rmdir()
        raise
    fsync_dir(final.parent)
    return {**result, "run": str(final)}


def _build(
    destination,
    root,
    config,
    manifest,
    export_dir,
    programs,
    iterations,
    seeds,
    reasons,
    *,
    frozen,
    work,
    events,
    sidecar,
    joined,
    unjoined,
    refusals,
    copies,
    dropped,
    skipped,
    unpinned,
):
    from .. import engine
    from ..projector import sync
    from ..recovery import publication
    from ..store import usage

    missing_usage = {"schema": "universal-evolve/usage/1", "usage_status": "missing"}
    store = engine._create_run(
        root,
        config,
        destination,
        seeds,
        frozen=frozen,
        work=work,
        rng_seed=0,
        eval_identity=manifest["evaluation_identity"],
        status="stopped",
    )
    try:
        # history_complete is set last: until then the record says unfinished.
        record = openevolve._populate(
            store,
            config,
            manifest,
            export_dir,
            programs,
            iterations,
            seeds,
            [],
            [],
            [*reasons, PENDING],
            engine_name=ENGINE,
        )
        state = store.read()
        # _populate knows diff and rewrite; Shinka's crossover and fix patches too.
        operators = {
            cid: OPERATORS[programs[sid]["mode"]]
            for sid, cid in record["id_map"].items()
            if programs.get(sid, {}).get("mode") in {"cross", "fix"}
        }
        if operators:
            with store.tx("operators_imported", {"candidates": len(operators)}) as tx:
                for cid, operator in operators.items():
                    tx["candidates"][cid]["operator"] = operator
        publish_files(
            store.path / "import-evidence",
            {
                "attempt_log.jsonl": "".join(
                    json.dumps(row, sort_keys=True, default=str) + "\n"
                    for row in events
                ).encode(),
                "usage-sidecar.jsonl": "".join(
                    dumps(row) + "\n" for row in sidecar or []
                ).encode(),
            },
        )
        packets = {
            p["import"]["iteration"]: p["id"]
            for p in state["packets"].values()
            if p.get("import")
        }
        for metadata, folder, files, row in joined:
            aid = store.allocate("a")
            usage_record = row["usage"] if row else dict(missing_usage)
            publish_files(
                store.path / "attempts" / aid,
                {
                    "prompt.md": files["headless_prompt.md"],
                    "response.txt": files.get("llm_response.txt", b""),
                    "usage.json": dumps(usage_record).encode(),
                    "metadata.json": dumps(metadata).encode(),
                    **(
                        {"patch.txt": files["patch.txt"]}
                        if "patch.txt" in files
                        else {}
                    ),
                },
            )
            pid = packets.get(metadata["generation"])
            with store.tx(
                "attempt_imported",
                {"attempt": aid, "generation": metadata["generation"]},
            ) as tx:
                identifiers = usage(tx, [usage_record], {"attempt": aid, "packet": pid})
                tx["attempts"][aid] = {
                    "id": aid,
                    "packet": pid,
                    **({} if pid else {"kind": "auxiliary"}),
                    "state": "finished",
                    # Shinka copies a prompt only for a call that answered.
                    "outcome": shim._outcome(row) if row else "ok",
                    "patch_applied": bool(metadata.get("success")),
                    "content_present": True,
                    "shinka_attempt": folder,
                    "usage": identifiers,
                }
                if pid:
                    tx["packets"][pid]["attempts"] += 1
                    tx["packets"][pid].setdefault("attempt_ids", []).append(aid)
                    cid = tx["packets"][pid].get("candidate")
                    if cid:
                        tx["candidates"][cid].setdefault("attempts", []).append(aid)
        for row in unjoined:
            # Calls Shinka kept no prompt for: failed or empty calls, and auxiliary
            # calls (meta recommendations, novelty judging).
            aid = store.allocate("a")
            publish_files(
                store.path / "attempts" / aid,
                {
                    "usage.json": dumps(row["usage"]).encode(),
                    "metadata.json": dumps(row).encode(),
                },
            )
            with store.tx("auxiliary_attempt_imported", {"attempt": aid}) as tx:
                identifiers = usage(
                    tx,
                    [row["usage"]],
                    {
                        "shim_prompt": row.get("prompt"),
                        "attempt": aid,
                        "kind": "auxiliary",
                    },
                )
                tx["attempts"][aid] = {
                    "id": aid,
                    "packet": None,
                    "kind": "auxiliary",
                    "state": "finished",
                    "outcome": shim._outcome(row),
                    # Only the sidecar row: Shinka kept neither prompt nor answer.
                    "content_present": False,
                    "usage": identifiers,
                }
        physical = len(joined) + len(unjoined)
        with store.tx("shim_usage_imported") as tx:
            # A generation with no recorded call still made one (or bypassed the
            # shim): its usage is unknown, never free.
            unaccounted = sorted(
                g for g, pid in packets.items() if not tx["packets"][pid]["attempts"]
            )
            for generation in unaccounted:
                usage(
                    tx,
                    [dict(missing_usage)],
                    {"packet": packets[generation], "generation": generation},
                )
            for _ in range(max(0, dropped)):
                usage(tx, [dict(missing_usage)], {"engine_evaluation": None})
            tx["run"]["funnel_import"] = {
                "physical_proposer_attempts": physical if sidecar is not None else None
            }
        without_call = [
            g
            for g in unaccounted
            if store.read()["packets"][packets[g]].get("candidate")
        ]
        final_reasons = list(reasons)
        if without_call:
            final_reasons.append(
                "Generations with a program but no recorded call: "
                + ", ".join(map(str, without_call[:20]))
            )
        with store.tx("import_finished") as tx:
            tx["run"].update(
                history_complete=not final_reasons,
                history_incomplete_reasons=final_reasons,
            )
        record.update(
            history_complete=not final_reasons,
            history_incomplete_reasons=final_reasons,
            usage_provenance="sidecar" if sidecar else "missing",
            physical_attempts=physical if sidecar is not None else None,
            unjoined_sidecar_attempts=len(unjoined),
            generations_without_usage=unaccounted,
            unpinned_model_generations={str(g): m for g, m in unpinned.items()},
            shim_refusals=refusals,
            island_copies=copies,
            skipped_files=skipped,
            corrupt_evaluation_usage_lines=max(0, dropped),
        )
        with publication(store):
            sync(store)
        atomic_write(store.path / "import.json", dumps(record) + "\n")
        return {**record, **engine.status(store)}
    finally:
        store.close()
