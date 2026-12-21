import math
import os
import shutil
import tomllib
from copy import deepcopy
from pathlib import Path

from . import defaults
from .errors import EvolveError
from .formats import candidate_paths, duration, loads, path_name, text
from .schemas import validate

COMMENTS = {
    **dict.fromkeys(["python", "julia", "r", "mojo", "bash"], "#"),
    **dict.fromkeys(
        ["rust", "java", "c", "cpp", "go", "javascript", "typescript", "swift"], "//"
    ),
    "text": None,
    "markdown": None,
}
# [final] keys that default to [evaluate]'s value. Commands, inputs, stages,
# thresholds and execute_inputs belong to the final evaluator's own directory.
INHERITED = (
    "timeout",
    "score_timeout",
    "repeats",
    "aggregate",
    "infra_retries",
    "env",
    "network",
    "container",
)
# Engine-written validation output is never an evaluator input.
VALIDATION_FILE = "validation.json"
# search.research: the literature search of a research step (asta literature find).
LITERATURE_COMMAND = [
    "asta",
    "literature",
    "find",
    "{query}",
    "-o",
    "{output}",
    "--mode",
    "{mode}",
    "--timeout",
    "{timeout}",
]
RESEARCH_DEFAULTS = {
    "max_steps": 2,
    "command": LITERATURE_COMMAND,
    "mode": "fast",
    "timeout": "300s",
}


def evaluator_defaults(raw: dict, base: dict | None = None):
    """Defaults for [evaluate], or for [final] when ``base`` is the raw [evaluate]."""
    result = deepcopy(defaults.EVALUATOR)
    if base is None:
        result["workers"] = min(4, os.cpu_count() or 1)
    else:
        result.update({k: deepcopy(base[k]) for k in INHERITED if k in base})
    explicit = {
        **{
            k: v
            for k, v in (base or {}).get("limits", {}).items()
            if k != "cpu_seconds"
        },
        **raw.get("limits", {}),
    }
    result.update(deepcopy({k: v for k, v in raw.items() if k != "limits"}))
    limits = {
        "cpu_seconds": max(1, math.ceil(2 * duration(result["timeout"]))),
        **defaults.LIMITS,
        **explicit,
    }
    limits.setdefault("file_bytes", limits["disk_mb"] * 1024**2)
    result["limits"] = limits
    for key in ("timeout", "score_timeout"):
        if duration(result[key]) <= 0:
            raise EvolveError(f"nonpositive_timeout: {key}")
    if set(result["thresholds"]) != set(result["stages"][:-1]):
        raise EvolveError("thresholds_must_match_nonranking_stages")
    return result


def plan_size(spec: dict) -> int:
    return len(spec["stages"]) * spec["repeats"]


def evaluation_budget(config: dict, proposals: int) -> int:
    """Upper bound for development launches, including seeds and infra retries.

    Screening/duplicates may reduce consumption; they must not make a complete
    campaign unaffordable. Final attempts have their own budget.
    """
    seeds = 1 + len(config["candidate"]["seeds"])
    init = config["search"].get("init", {})
    seeds += init.get("count", 3) if init.get("diverse_seeds") else 0
    spec = config["evaluate"]
    # Public self-checks are not ranking launches and do not consume the engine's
    # evaluation budget (CLI self-check); do not invent a counted allowance.
    return (seeds + proposals) * plan_size(spec) * (spec["infra_retries"] + 1)


def custom_provider_lacks_variants(
    model: str | None, providers_path: str | None
) -> bool:
    """True when ``model`` belongs to a custom providers file entry with no variants."""
    if not model or "/" not in model or not providers_path:
        return False
    provider_id, model_id = model.split("/", 1)
    model_id = model_id.split("#", 1)[0]
    try:
        data = loads(Path(providers_path).read_bytes())
    except (OSError, EvolveError):
        return False
    providers = data.get("providers") if isinstance(data, dict) else None
    entry = providers.get(provider_id) if isinstance(providers, dict) else None
    if not isinstance(entry, dict):
        return False
    models = entry.get("models")
    if isinstance(models, dict) and model_id in models:
        spec = models[model_id]
        if isinstance(spec, dict) and spec.get("variants"):
            return False
    return True


def self_check_files(root: Path, config: dict) -> dict[str, Path]:
    """Regular task-relative files referenced as ``{task}/...`` in ``evaluate.self_check``."""
    check = config.get("evaluate", {}).get("self_check")
    if not check:
        return {}
    root = root.resolve()
    files: dict[str, Path] = {}
    for arg in check.get("command", []):
        if not isinstance(arg, str) or not arg.startswith("{task}/"):
            continue
        rel = path_name(arg[len("{task}/") :])
        candidate = root / rel
        if candidate.is_symlink() or not candidate.is_file():
            raise EvolveError(f"missing_self_check_file: {rel}", 3)
        if not candidate.resolve().is_relative_to(root):
            raise EvolveError(f"unsafe_self_check_file: {rel}", 3)
        files[rel] = candidate
    return files


def normalize(raw: dict) -> dict:
    validate("task", raw)
    config = deepcopy(raw)
    task, candidate = config["task"], config["candidate"]
    objectives = config.get("objectives")
    if objectives:
        if "objective" in task or "combine" not in task:
            raise EvolveError("multiobjective_requires_combine_and_no_task_objective")
        names = [o["name"] for o in objectives]
        if len(set(names)) != len(names) or any(
            o["lower"] >= o["upper"] for o in objectives
        ):
            raise EvolveError("invalid_objectives")
        if task["combine"] == "lexicographic":
            priorities = [o.get("priority") for o in objectives]
            resolution = task.setdefault("combine_resolution", 0.001)
            if (
                None in priorities
                or len(set(priorities)) != len(priorities)
                or not math.isclose(1 / resolution, round(1 / resolution))
                or 1 / resolution > 1000
            ):
                raise EvolveError("invalid_lexicographic_configuration")
        elif "combine_resolution" in task or any("priority" in o for o in objectives):
            raise EvolveError("lexicographic_only_option")
    elif "objective" not in task or "combine" in task or "combine_resolution" in task:
        raise EvolveError("single_objective_required")
    candidate_paths(candidate["paths"])
    if candidate["kind"] != "files" and len(candidate["paths"]) != 1:
        raise EvolveError("single_file_kind_requires_one_path")
    candidate.setdefault(
        "editable", "whole" if candidate["kind"] == "prompt" else "evolve-block"
    )
    if candidate["kind"] == "prompt":
        candidate.setdefault("language", "text")
        if candidate["editable"] != "whole":
            raise EvolveError("prompt_must_be_whole")
    if candidate.get("language") not in COMMENTS:
        raise EvolveError("unsupported_or_missing_language")
    if (
        candidate["editable"] == "evolve-block"
        and COMMENTS[candidate["language"]] is None
    ):
        raise EvolveError("language_has_no_line_comments")
    candidate.setdefault("max_bytes", 262144)
    candidate.setdefault("seeds", [])
    candidate.setdefault("protected", "shared")
    config["context"] = {
        **deepcopy(defaults.CONTEXT),
        **config.get("context", {}),
    }
    raw_evaluate = config["evaluate"]
    config["evaluate"] = evaluator_defaults(raw_evaluate)
    if "final" in config:
        config["final"] = evaluator_defaults(config["final"], raw_evaluate)
        config["final"].setdefault("kind", "heldout")
        if not Path(config["final"]["dir"]).is_absolute():
            path_name(config["final"]["dir"])
        elif ".." in Path(config["final"]["dir"]).parts:
            raise EvolveError("final_directory_traversal")
    config["evaluation"] = {
        **deepcopy(defaults.EVALUATION),
        **config.get("evaluation", {}),
    }
    if duration(config["evaluation"]["claim_ttl"]) <= 0:
        raise EvolveError("claim_ttl_must_be_positive")
    config["proposer"] = {
        **deepcopy(defaults.PROPOSER),
        "mode": "files"
        if config.get("proposer", {}).get("kind", "in-session") != "headless"
        else "message",
        **config.get("proposer", {}),
    }
    if duration(config["proposer"]["timeout"]) <= 0:
        raise EvolveError("nonpositive_timeout: proposer.timeout")
    if config["proposer"]["kind"] == "headless":
        if (
            "effort" not in config["proposer"]
            and config["proposer"].get("agent", defaults.HEADLESS["agent"])
            == "opencode"
            and custom_provider_lacks_variants(
                config["proposer"].get("model"),
                config["proposer"].get("opencode_providers")
                or os.environ.get("UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"),
            )
        ):
            config["proposer"]["effort"] = ""
        for key, value in defaults.HEADLESS.items():
            config["proposer"].setdefault(key, value)
    if config["proposer"]["kind"] == "command":
        if not config["proposer"].get("command"):
            raise EvolveError("command_proposer_requires_command")
        if config["proposer"]["profile"] != "cooperative":
            raise EvolveError("command_proposer_is_cooperative")
    config["search"] = {
        **deepcopy(defaults.SEARCH),
        **config.get("search", {}),
    }
    if (
        not config["search"]["operators"]
        or sum(config["search"]["operators"].values()) <= 0
    ):
        raise EvolveError("empty_operator_distribution")
    search, proposer = config["search"], config["proposer"]
    tiers = proposer.get("tiers", [])
    names = [tier["name"] for tier in tiers]
    # A task may carry tiers or models before `run` makes its proposer Headless
    # (benchmark arms set them at `start`); an explicit other kind refuses them.
    explicit = raw.get("proposer", {}).get("kind")
    if (proposer.get("models") or tiers) and explicit not in {None, "headless"}:
        raise EvolveError("models_and_tiers_require_a_headless_proposer")
    # A tier may not run with less isolation than profiles.proposer reports.
    if proposer["profile"] == "contained" and any(
        tier.get("profile", "contained") != "contained" for tier in tiers
    ):
        raise EvolveError("tier_profile_weaker_than_proposer")
    if (
        len(set(names)) != len(names)
        or search.get("repair", {}).get("tier")
        and search["repair"]["tier"] not in names
    ):
        raise EvolveError("invalid_proposer_tier_reference")
    if search.get("bandit") == "ucb" and not (proposer.get("models") or names):
        raise EvolveError("bandit_requires_models_or_tiers")
    if search.get("island_models") and not proposer.get("models"):
        raise EvolveError("island_models_requires_models")
    if search.get("island_models") and search.get("bandit") == "ucb":
        raise EvolveError("island_models_and_bandit_are_exclusive")
    if search.get("preset") == "exploit":
        for key, value in {"islands": 1, "island_capacity": 5, "epsilon": 0}.items():
            if key in raw.get("search", {}) and raw["search"][key] != value:
                raise EvolveError("conflicting_exploit_preset")
            search[key] = value
    if search.get("island_models") and search["islands"] < 2:
        raise EvolveError("island_models_requires_several_islands")
    if search.get("explore") and not search.get("notes", {}).get("interval"):
        raise EvolveError("explore_requires_notes_interval")
    if "research" in search:
        research = search["research"] = {
            **deepcopy(RESEARCH_DEFAULTS),
            **search["research"],
        }
        if duration(research["timeout"]) <= 0:
            raise EvolveError("nonpositive_timeout: search.research.timeout")
        # The engine passes the query in, and reads the results back from {output}.
        for placeholder in ("{query}", "{output}"):
            if not any(placeholder in argument for argument in research["command"]):
                raise EvolveError(f"research_command_needs_placeholder: {placeholder}")
    if search.get("archive") and any(
        not (math.isfinite(d["lower"]) and math.isfinite(d["upper"]))
        or d["lower"] >= d["upper"]
        for d in search["archive"]["descriptors"]
    ):
        raise EvolveError("invalid_archive_descriptor_bounds")
    if "promote" in config["evaluate"] and (
        config["evaluate"]["promote"]["stage"] != config["evaluate"]["stages"][-1]
        or len(config["evaluate"]["stages"]) < 2
    ):
        raise EvolveError("promotion_requires_last_stage_after_a_screen")
    if search.get("archive") and search["selection"] == "pareto":
        raise EvolveError("archive_and_pareto_selection_are_separate_techniques")
    if objectives and config["search"]["front_capacity"] < 2 * len(objectives):
        raise EvolveError("front_capacity_must_preserve_objective_extremes")
    config["budget"] = {
        **deepcopy(defaults.BUDGET),
        **config["budget"],
    }
    for key in ("wall", "lease"):
        if duration(config["budget"][key]) <= 0:
            raise EvolveError(f"nonpositive_duration: budget.{key}")
    stagnation = config["budget"]["stagnation"]
    if (
        "research" in search
        and stagnation
        and search["research"]["after"] >= stagnation
    ):
        # budget.stagnation drains the run first; research is due only while active.
        raise EvolveError("research_after_must_be_below_budget_stagnation")
    return config


def apply_overrides(config: dict, overrides: tuple[str, ...] = ()) -> dict:
    updated = deepcopy(config)
    try:
        for override in overrides:
            key, value = override.split("=", 1)
            parsed = tomllib.loads("value = " + value)["value"]
            target = updated
            parts = key.split(".")
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            target[parts[-1]] = parsed
    except (ValueError, TypeError, AttributeError) as exc:
        raise EvolveError(f"configuration: {exc}") from exc
    return updated


def load(task: Path, overrides: tuple[str, ...] = ()) -> tuple[Path, dict]:
    source = task / "evolve.toml" if task.is_dir() else task
    try:
        config = tomllib.loads(text(source.read_bytes()))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise EvolveError(f"configuration: {exc}") from exc
    return source.parent.resolve(), normalize(apply_overrides(config, overrides))


def environment(config: dict) -> dict:
    """The base environment of every evaluator launch.

    Nothing else is inherited from the calling process, except names listed in
    ``evaluation.pass_env``. ``start`` freezes these values into the run, so
    launches behave the same whichever shell runs ``tell`` or ``work``.
    """
    frozen = config["evaluation"].get("environment", {})
    return {
        "PATH": frozen.get("PATH", os.environ.get("PATH", os.defpath)),
        "HOME": frozen.get("HOME", os.environ.get("HOME", str(Path.home()))),
        "LANG": frozen.get("LANG", "C.UTF-8"),
    }


def input_files(root: Path, patterns: list[str]) -> dict[str, Path]:
    result = {}
    for pattern in patterns:
        if Path(pattern).is_absolute() or ".." in pattern.split("/") or "\\" in pattern:
            raise EvolveError(f"unsafe_input_glob: {pattern}")
        matched = sorted(root.glob(pattern))
        count = 0
        for path in matched:
            if path.is_symlink():
                raise EvolveError(f"symlink_input: {path}")
            if path.is_dir():
                continue
            relative = path.relative_to(root).as_posix()
            if relative == VALIDATION_FILE:
                continue
            path_name(relative)
            if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
                raise EvolveError(f"unsafe_input: {path}")
            for ancestor in path.relative_to(root).parents:
                if (root / ancestor).is_symlink():
                    raise EvolveError(f"symlink_input_parent: {path}")
            result[relative] = path
            count += 1
        if not count:
            raise EvolveError(f"input_glob_empty: {pattern}")
    return dict(sorted(result.items()))


def work_root(path: Path, allow_project=False) -> Path:
    path = path.expanduser().resolve()
    home = Path.home().resolve()
    if not allow_project:
        for ancestor in (path, *path.parents):
            if ancestor == home or ancestor == Path("/"):
                break
            if any(
                (ancestor / item).exists()
                for item in (
                    ".git",
                    "opencode.json",
                    "opencode.jsonc",
                    ".opencode",
                    ".claude",
                    "AGENTS.md",
                )
            ):
                raise EvolveError(f"project_work_root: {ancestor}")
    return path


def runtime(config: dict) -> str | None:
    if config["evaluation"]["profile"] != "contained":
        return None
    requested = config["evaluation"].get("runtime")
    choices = [requested] if requested else ["bwrap", "podman", "docker"]
    for choice in choices:
        if shutil.which(choice):
            if choice != "bwrap":
                for section in ("evaluate", "final"):
                    if section in config and "@sha256:" not in config[section].get(
                        "container", {}
                    ).get("image", ""):
                        raise EvolveError(f"pinned_container_image_required: {section}")
            return choice
    raise EvolveError("contained_runtime_unavailable", 5)
