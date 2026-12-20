"""Authoritative operational defaults, distinct from registered benchmark settings.

Callers copy mutable values before merging overrides. Protocol/safety constants
are named here, not operator-tunable implicit configuration.
"""

import os
from pathlib import Path

HEADLESS_MINIMUM = (0, 8, 0)
HEADLESS_PROTOCOL = 1
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
ARGV_PROMPT_BYTES = 120_000
STDIN_PROMPT_BYTES = 400_000
PREFLIGHT_CALL_SECONDS = 60
PREFLIGHT_CALLS = 4
IMAGE_PROBE_SECONDS = 60
KILL_MARGIN_SECONDS = 30
TERM_GRACE_SECONDS = 3
SCORER_MARGIN_SECONDS = 30

JUDGE_MODEL = "github-copilot/gemini-4-neon"
CLASSIFIER_MODEL = "github-copilot/gpt-6-luna"
MODEL_CALL_TIMEOUT = "5m"
JUDGE_CALL_TIMEOUT = "3m"
MODEL_AGENT = "opencode"
MODEL_EFFORT = ""

EVALUATOR = {
    "score_timeout": "60s",
    "stages": ["main"],
    "thresholds": {},
    "repeats": 1,
    "aggregate": "mean",
    "infra_retries": 1,
    "env": {},
    "network": False,
    "execute_inputs": [],
    "timeout": "60s",
}
LIMITS = {
    "memory_mb": 4096,
    "open_files": 1024,
    "output_bytes": 1048576,
    "result_bytes": 1048576,
    "artifacts_bytes": 16777216,
    "disk_mb": 1024,
}
CONTEXT = {"files": [], "notes_max_chars": 8000, "visible_metrics": "all"}
EVALUATION = {
    "profile": "cooperative",
    "cleanup": "process-group",
    "claim_ttl": "60s",
    "pass_env": [],
}
PROPOSER = {
    "kind": "in-session",
    "profile": "cooperative",
    "max_prompt_bytes": 0,
    "timeout": "15m",
    "concurrency": 2,
}
HEADLESS = {"agent": MODEL_AGENT, "effort": "high", "billing": "subscription"}
SEARCH = {
    "islands": 3,
    "island_capacity": 20,
    "migration_interval": 25,
    "alpha": 1.0,
    "epsilon": 0.1,
    "inspirations": 3,
    "repair_pool_size": 10,
    "repair_attempts": 2,
    "operators": {"diff": 0.55, "rewrite": 0.25, "crossover": 0.1, "fix": 0.1},
    "outside_edits": "restore",
    "feedback_max_chars": 4000,
    "front_capacity": 64,
    "front_inspirations": True,
    "selection": "scalar",
}
BUDGET = {
    "final_evaluations": 20,
    "wall": "24h",
    "cost_usd": 0,
    "cost_bases": ["native-reported"],
    "unknown_cost": "stop",
    "stagnation": 0,
    "attempts_per_packet": 2,
    "max_active_packets": 8,
    "lease": "30m",
    "stop_grace": "60s",
}


def cache_root() -> Path:
    """Respect XDG_CACHE_HOME; expand explicit user paths at the boundary."""
    return (
        Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser()
        / "universal-evolve"
    )


def work_directory() -> Path:
    return cache_root() / "work"
