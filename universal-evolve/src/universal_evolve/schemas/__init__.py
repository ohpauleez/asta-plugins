"""Versioned JSON Schemas. Configuration is closed; records are extensible.

Schemas are constructed here to share identical constraints without a resolver or
network access. ``schema`` prints a self-contained Draft 2020-12 document.
"""

import json
from copy import deepcopy

import jsonschema

from .. import defaults
from ..errors import EvolveError
from ..formats import numbers

CONFIG_VALIDATOR = jsonschema.validators.extend(
    jsonschema.Draft202012Validator,
    type_checker=jsonschema.Draft202012Validator.TYPE_CHECKER.redefine(
        "integer", lambda _checker, value: type(value) is int
    ),
)

S = {"type": "string"}
N = {"type": "number"}
B = {"type": "boolean"}
INTEGER = {"type": "integer", "minimum": 0, "maximum": 2**53}
POS = {**INTEGER, "minimum": 1}
PATH = {
    **S,
    "maxLength": 1024,
    "pattern": r"^(?!.*(?:^|/)\.{1,2}(?:/|$))[A-Za-z0-9._+-]{1,255}(?:/[A-Za-z0-9._+-]{1,255})*$",
}
DURATION = {**S, "pattern": r"^[0-9]+(?:ms|s|m|h)$"}
METRIC = r"^(?!(?:evolve_|combined_score$|error$|timeout$|stage[0-9]+_passed$|correct$))[a-z][a-z0-9_]{0,63}$"


def enum(*values):
    return {"enum": list(values)}


def array(item, **kw):
    return {"type": "array", "items": item, **kw}


def obj(properties, required=(), *, closed=True):
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": not closed,
    }


def mapping(item, keys=None):
    result = {"type": "object", "additionalProperties": item}
    if keys:
        result["propertyNames"] = {"pattern": keys}
    return result


def nullable(item):
    return {"anyOf": [item, {"type": "null"}]}


ARGV = array(S, minItems=1)
ENV_NAME = r"^(?!EVOLVE_)[A-Za-z_][A-Za-z0-9_]*$"
LIMITS = obj(
    {
        **{
            k: POS
            for k in (
                "cpu_seconds",
                "open_files",
                "output_bytes",
                "result_bytes",
                "artifacts_bytes",
                "disk_mb",
                "file_bytes",
            )
        },
        # 0 disables the memory limit (address-space limits break some runtimes).
        "memory_mb": INTEGER,
    }
)
EVALUATOR_PROPERTIES = {
    "command": ARGV,
    "execute": ARGV,
    "score": ARGV,
    "execute_inputs": array(S),
    "inputs": array(S),
    "timeout": DURATION,
    "score_timeout": DURATION,
    "stages": array(
        {**S, "pattern": "^[a-z][a-z0-9_-]*$"}, minItems=1, uniqueItems=True
    ),
    "thresholds": mapping(N),
    "repeats": POS,
    "aggregate": enum("mean", "median", "worst"),
    "infra_retries": INTEGER,
    "env": mapping(S, ENV_NAME),
    "network": B,
    "limits": LIMITS,
    "container": obj({"image": S}, ["image"]),
}
EVALUATE = obj(
    {
        **EVALUATOR_PROPERTIES,
        "workers": POS,
        "self_check": obj({"command": ARGV, "timeout": DURATION}, ["command"]),
    },
    ["inputs", "timeout"],
)
EVALUATE["oneOf"] = [
    {
        "required": ["command"],
        "not": {"anyOf": [{"required": ["execute"]}, {"required": ["score"]}]},
    },
    {"required": ["execute", "score"], "not": {"required": ["command"]}},
]
FINAL = obj(
    {
        **EVALUATOR_PROPERTIES,
        "dir": S,
        "kind": enum("heldout", "verify"),
        "dataset_version": {**S, "minLength": 1},
    },
    ["dir", "inputs", "dataset_version"],
)
FINAL["oneOf"] = deepcopy(EVALUATE["oneOf"])
OBJECTIVE = obj(
    {
        "name": {**S, "pattern": METRIC},
        "direction": enum("maximize", "minimize"),
        "lower": N,
        "upper": N,
        "weight": {**N, "exclusiveMinimum": 0},
        "priority": POS,
    },
    ["name", "direction", "lower", "upper"],
)
PROPOSER = obj(
    {
        "schema": {"const": "universal-evolve/proposer-config/1"},
        "kind": enum("in-session", "headless", "command"),
        "agent": enum(
            "claude",
            "codex",
            "opencode",
            "pi",
            "gemini",
            "cursor",
            "antigravity",
            "acp",
        ),
        "model": S,
        "acp_agent": S,
        "acp_command": S,
        "effort": enum("", *defaults.EFFORTS),
        "mode": enum("files", "message"),
        "profile": enum("cooperative", "contained"),
        "billing": enum("subscription", "api", "auto"),
        "timeout": DURATION,
        "concurrency": POS,
        "max_prompt_bytes": INTEGER,
        "response_format": enum("auto", "json", "fenced", "search-replace"),
        "validation_retries": INTEGER,
        "opencode_providers": S,
        "docker_image": S,
        "command": ARGV,
        "usage_file": S,
    }
)
MODEL = obj(
    {
        "agent": PROPOSER["properties"]["agent"],
        "model": S,
        "effort": PROPOSER["properties"]["effort"],
        "weight": {**N, "exclusiveMinimum": 0},
    },
    # The agent defaults to the base proposer's, as for tiers.
    ["model"],
)
TIER = obj(
    {
        **{
            key: value
            for key, value in PROPOSER["properties"].items()
            if key not in {"schema", "kind", "command", "usage_file"}
        },
        "name": S,
        "operators": array(
            enum("diff", "rewrite", "crossover", "fix", "explore"), minItems=1
        ),
        "weight": {**N, "exclusiveMinimum": 0},
    },
    ["name", "operators"],
)
PROPOSER["properties"].update(
    models=array(MODEL, minItems=1, maxItems=16),
    tiers=array(TIER, minItems=1, maxItems=16),
)
EVALUATE["properties"]["promote"] = obj({"stage": S, "top_k": POS}, ["stage", "top_k"])
SEARCH = obj(
    {
        **{
            k: POS
            for k in (
                "islands",
                "island_capacity",
                "repair_pool_size",
                "repair_attempts",
                "migration_interval",
                "front_capacity",
            )
        },
        "inspirations": INTEGER,
        "feedback_max_chars": INTEGER,
        "alpha": {**N, "minimum": 0},
        "epsilon": {**N, "minimum": 0, "maximum": 1},
        "operators": mapping(
            {**N, "minimum": 0}, "^(diff|rewrite|crossover|fix|explore)$"
        ),
        "outside_edits": enum("restore", "reject"),
        "front_inspirations": B,
        "front_capacity": {**POS, "maximum": 64},
        "selection": enum("scalar", "pareto"),
        "research": obj(
            {
                "after": POS,
                "max_steps": POS,
                "command": ARGV,
                "mode": enum("infer", "fast", "diligent"),
                "timeout": DURATION,
            },
            ["after"],
        ),
        "init": obj({"diverse_seeds": B, "count": {**POS, "maximum": 16}}),
        "repair": obj({"immediate": INTEGER, "tier": S}),
        "explore": obj(
            {"after": POS, "rate": {**N, "minimum": 0, "maximum": 1}}, ["after"]
        ),
        "bandit": enum("off", "ucb"),
        "island_models": B,
        "preset": enum("v0", "exploit"),
        "notes": obj({"interval": INTEGER}),
        "dedup": enum("identity", "behavior"),
        "archive": obj(
            {
                "descriptors": array(
                    obj(
                        {"metric": S, "lower": N, "upper": N},
                        ["metric", "lower", "upper"],
                    ),
                    minItems=1,
                    maxItems=4,
                ),
                "bins": {**POS, "maximum": 100},
            },
            ["descriptors", "bins"],
        ),
    }
)
TASK_PROPERTIES = {
    "schema": {"const": "universal-evolve/task/1"},
    "task": obj(
        {
            "name": {**S, "maxLength": 64, "pattern": "^[a-z0-9]+(?:-[a-z0-9]+)*$"},
            "description": PATH,
            "objective": enum("maximize", "minimize"),
            "target": N,
            "tags": array(S),
            "combine": enum("weighted", "chebyshev", "lexicographic"),
            "combine_resolution": {**N, "exclusiveMinimum": 0, "maximum": 1},
        },
        ["name", "description"],
    ),
    "objectives": array(OBJECTIVE, minItems=2, maxItems=4),
    "candidate": obj(
        {
            "kind": enum("file", "files", "prompt"),
            "root": PATH,
            "seeds": array(PATH, maxItems=16),
            "paths": array(PATH, minItems=1, maxItems=64, uniqueItems=True),
            "editable": enum("evolve-block", "whole"),
            "protected": enum("shared", "per-seed"),
            "language": S,
            "max_bytes": POS,
        },
        ["kind", "root", "paths"],
    ),
    "context": obj(
        {
            "files": array(PATH),
            "notes_max_chars": INTEGER,
            "visible_metrics": {
                "anyOf": [{"const": "all"}, array({**S, "pattern": METRIC})]
            },
        }
    ),
    "evaluate": EVALUATE,
    "final": FINAL,
    "evaluation": obj(
        {
            "profile": enum("cooperative", "contained"),
            "runtime": enum("bwrap", "podman", "docker"),
            "cleanup": enum("process-group", "systemd-scope"),
            "claim_ttl": DURATION,
            "environment": obj({k: S for k in ("PATH", "HOME", "LANG")}),
            "pass_env": array({**S, "pattern": ENV_NAME}, uniqueItems=True),
        }
    ),
    "proposer": PROPOSER,
    "search": SEARCH,
    "budget": obj(
        {
            **{
                k: INTEGER
                for k in ("proposals", "evaluations", "final_evaluations", "stagnation")
            },
            **{k: POS for k in ("attempts_per_packet", "max_active_packets")},
            "wall": DURATION,
            "lease": DURATION,
            "stop_grace": DURATION,
            "cost_usd": {**N, "minimum": 0},
            "cost_bases": array(
                enum("native-reported", "api-list-price-estimate"), uniqueItems=True
            ),
            "unknown_cost": enum("stop", "continue"),
        },
        ["proposals", "evaluations"],
    ),
}
TASK = obj(TASK_PROPERTIES, ["schema", "task", "candidate", "evaluate", "budget"])
RUN_CONFIG = deepcopy(TASK)
RUN_CONFIG["properties"]["schema"] = {"const": "universal-evolve/run-config/1"}
RUN_CONFIG["properties"]["engine"] = obj(
    {"task_dir": S, "work_root": S, "rng_seed": INTEGER, "allow_project_work_root": B},
    ["task_dir", "work_root", "rng_seed"],
)
RUN_CONFIG["required"].append("engine")
USAGE = obj(
    {
        "usage_status": enum("reported", "missing", "not_applicable"),
        **{
            k: nullable(INTEGER)
            for k in (
                "input_tokens",
                "cache_read_tokens",
                "cache_write_tokens",
                "output_tokens",
                "reasoning_tokens",
                "billing_attempts",
            )
        },
        "cost": nullable({**N, "minimum": 0}),
        "cost_basis": nullable(enum("native-reported", "api-list-price-estimate")),
        "provider": nullable(S),
        "model": nullable(S),
        "raw": {},
    },
    ["usage_status"],
    closed=False,
)
METRICS = mapping({"type": ["number", "string", "boolean"]}, METRIC)
RESULT = obj(
    {
        "valid": B,
        "score": N,
        "objectives": mapping(N, METRIC),
        "metrics": METRICS,
        "private": mapping({}, METRIC),
        "gates": mapping(B, r"^[a-z][a-z0-9_]{0,63}$"),
        "feedback": {**S, "maxLength": 16384},
        "error": nullable(S),
        "artifacts": array(
            obj({"path": PATH, "description": S, "visible": B}, ["path"], closed=False)
        ),
        "instances": array(
            obj(
                {
                    "id": {**S, "pattern": "^[A-Za-z0-9._:-]{1,128}$"},
                    "valid": B,
                    "score": N,
                    "metrics": METRICS,
                },
                ["id", "valid", "score"],
                closed=False,
            ),
            maxItems=4096,
        ),
        "fingerprint": {**S, "pattern": "^[0-9a-f]{16,64}$"},
        "products": array(
            obj(
                {
                    "key": {**S, "pattern": "^[A-Za-z0-9._:/-]{1,256}$"},
                    "score": N,
                    "data": {"type": "object"},
                    "artifact": PATH,
                },
                ["key"],
                closed=False,
            ),
            maxItems=256,
        ),
        "usage": array(USAGE),
    },
    ["valid"],
    closed=False,
)
RESPONSE = obj(
    {
        "summary": S,
        "files": array(
            obj({"path": PATH, "content": S}, ["path", "content"], closed=False),
            minItems=1,
        ),
        "edits": array(
            obj(
                {"path": PATH, "search": {**S, "minLength": 1}, "replace": S},
                ["path", "search", "replace"],
                closed=False,
            ),
            minItems=1,
        ),
    },
    ["summary"],
    closed=False,
)
RESPONSE["oneOf"] = [
    {"required": ["files"], "not": {"required": ["edits"]}},
    {"required": ["edits"], "not": {"required": ["files"]}},
]


def record(properties, required):
    return obj(properties, required, closed=False)


REGISTRY = {
    "task": TASK,
    "run-config": RUN_CONFIG,
    "proposer-config": PROPOSER,
    "export-options": obj(
        {
            "to": enum("openevolve", "shinkaevolve"),
            "out": S,
            "llm": enum(
                "headless", "claude_code", "copilot_cli", "codex_app_server", "openai"
            ),
            "agent": S,
            "model": S,
            "effort": S,
            "billing": enum("subscription", "api", "auto"),
            "mo_features": B,
            "shinka_max_api_costs": {**N, "minimum": 0},
        },
        ["to", "out"],
    ),
    "result": RESULT,
    "response": RESPONSE,
    "usage": USAGE,
    "packet": record(
        {
            "id": S,
            "run_id": S,
            "created": S,
            "lease_expires": S,
            "operator": S,
            "island": INTEGER,
            "primary_parent": {"type": "object"},
            "inspirations": array(S),
            "response_mode": enum("files", "message"),
            "render": enum("workspace", "inline"),
            "notes": array(S),
            "instructions": {"type": "object"},
            "limits": {"type": "object"},
            "self_check": B,
        },
        [
            "id",
            "run_id",
            "created",
            "lease_expires",
            "operator",
            "island",
            "primary_parent",
            "response_mode",
            "render",
            "notes",
        ],
    ),
    "candidate": record(
        {
            "id": S,
            "identity": S,
            "origin": enum("seed", "packet", "inject"),
            "parents": array(S),
            "outcome": nullable(S),
            "score": nullable(N),
            "fitness": nullable(N),
            "valid": nullable(B),
            "private": {"type": "object"},
            "metrics": METRICS,
            "generation": INTEGER,
            "seq_created": INTEGER,
        },
        ["id", "identity", "origin", "parents", "outcome", "score", "fitness"],
    ),
    "packet-row": record(
        {"id": S, "state": S, "outcome": nullable(S), "created": S},
        ["id", "state", "outcome"],
    ),
    "event": record(
        {
            "seq": POS,
            "at": S,
            "type": {**S, "pattern": "^[a-z][a-z0-9_]{0,63}$"},
            "data": {"type": "object"},
        },
        ["seq", "at", "type", "data"],
    ),
    "product": record(
        {
            "key": S,
            "best": {"type": "object"},
            "producers": POS,
            "first_seen": S,
            "verified": nullable(S),
        },
        ["key", "best", "producers", "first_seen"],
    ),
    "note": record(
        {"id": S, "sha256": S, "size": INTEGER, "author": S, "created": S},
        ["id", "sha256", "size", "author", "created"],
    ),
    "run": record(
        {
            "id": S,
            "status": enum(
                "created",
                "active",
                "draining",
                "stopping",
                "stopped",
                "sealed",
                "failed",
            ),
            "projection_seq": INTEGER,
            "record_level": enum("resumable", "finalizable", "inspectable"),
            "history_complete": B,
            "budgets": {"type": "object"},
            "best": nullable(S),
        },
        [
            "id",
            "status",
            "projection_seq",
            "record_level",
            "history_complete",
            "budgets",
            "best",
        ],
    ),
    "best": record(
        {"candidate": nullable(S), "score": nullable(N), "fitness": nullable(N)},
        ["candidate", "score", "fitness"],
    ),
    "final": record(
        {
            "sealed_at": nullable(S),
            "attempts": array(
                record(
                    {
                        "id": {**S, "pattern": "^f-[0-9]{6,}$"},
                        "kind": enum("heldout", "verify"),
                        "dataset_version": nullable(S),
                        "final_identity": nullable(S),
                        "started": S,
                        "finished": nullable(S),
                        "launches_used": INTEGER,
                        "status": enum(
                            "running",
                            "completed",
                            "no_ranked_candidates",
                            "no_final_evaluator",
                        ),
                        "candidates": array(
                            record(
                                {
                                    "id": S,
                                    "dev_fitness": nullable(N),
                                    "final": nullable({"type": "object"}),
                                },
                                ["id", "dev_fitness", "final"],
                            )
                        ),
                    },
                    [
                        "id",
                        "kind",
                        "dataset_version",
                        "final_identity",
                        "started",
                        "finished",
                        "launches_used",
                        "status",
                        "candidates",
                    ],
                )
            ),
        },
        ["sealed_at", "attempts"],
    ),
    "validation": record(
        {
            "passed": B,
            "checks": array(record({"kind": S, "passed": B}, ["kind", "passed"])),
            "launches": INTEGER,
            "profile": enum("cooperative", "contained"),
        },
        ["passed", "checks", "launches", "profile"],
    ),
    "export-manifest": record(
        {"engine": S, "capabilities": {"type": "object"}, "fidelity": array(S)},
        ["engine", "capabilities", "fidelity"],
    ),
    "import-manifest": record(
        {"engine": S, "id_map": {"type": "object"}, "unresolved_parents": array(S)},
        ["engine", "id_map", "unresolved_parents"],
    ),
    "doctor": record(
        {"version": S, "runtimes": {"type": "object"}, "platform": S},
        ["version", "runtimes", "platform"],
    ),
}


def schema(kind: str) -> dict:
    if kind not in REGISTRY:
        raise EvolveError(f"unknown_schema: {kind}", 2)
    result = deepcopy(REGISTRY[kind])

    # JSON Schema defaults are annotations, never mutation during validation.
    # Expose operational defaults from the same source used by normalize().
    def annotate(node, values):
        for key, value in values.items():
            if key in node.get("properties", {}):
                node["properties"][key] = {
                    **deepcopy(node["properties"][key]),
                    "default": deepcopy(value),
                }

    if kind in {"task", "run-config"}:
        for section, values in (
            ("evaluate", defaults.EVALUATOR),
            ("context", defaults.CONTEXT),
            ("evaluation", defaults.EVALUATION),
            ("proposer", defaults.PROPOSER),
            ("search", defaults.SEARCH),
            ("budget", defaults.BUDGET),
        ):
            annotate(result["properties"][section], values)
    elif kind == "proposer-config":
        annotate(result, defaults.PROPOSER)
    result["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    result["$id"] = f"https://universal-evolve.invalid/schemas/{kind}/1"
    result["properties"]["schema"] = {"const": f"universal-evolve/{kind}/1"}
    if "schema" not in result["required"]:
        result["required"].append("schema")

    def strict_patterns(value):
        if isinstance(value, dict):
            for key, child in value.items():
                # JSON Schema patterns are searches, and '$' alone permits a
                # trailing newline in common regex engines. Use an ECMAScript-
                # compatible true-end assertion (not Python-only '\\Z').
                if key == "pattern" and child.endswith("$"):
                    value[key] = child[:-1] + r"(?![\s\S])"
                else:
                    strict_patterns(child)
        elif isinstance(value, list):
            for child in value:
                strict_patterns(child)

    strict_patterns(result)
    return result


def example(kind: str) -> dict:
    """The golden example of a kind (``scripts/golden-examples.py`` writes them)."""
    if kind not in REGISTRY:
        raise EvolveError(f"unknown_schema: {kind}", 2)
    from importlib.resources import files

    return json.loads(
        files(__package__).joinpath("examples", f"{kind}.json").read_text()
    )


def validate(kind: str, data: dict):
    numbers(data)
    try:
        # TOML distinguishes 1 from 1.0. JSON Schema's usual mathematical
        # integer check accepts both, but floats cannot drive range/rlimits and
        # must not silently become configuration counts.
        validator = (
            CONFIG_VALIDATOR
            if kind in {"task", "run-config", "proposer-config", "export-options"}
            else jsonschema.Draft202012Validator
        )
        validator(schema(kind)).validate(data)
    except jsonschema.ValidationError as exc:
        location = ".".join(str(p) for p in exc.absolute_path)
        raise EvolveError(f"schema: {kind}:{location}: {exc.message}") from exc
    return data
