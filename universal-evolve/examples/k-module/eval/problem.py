"""k-module: one case; the candidate's configuration is the answer. Shared by both phases."""

CANDIDATE = "pipeline.py"
CASE_SECONDS = 5
MODULES = {
    "loader": ["csv", "json", "parquet", "sqlite", "xml"],
    "parser": ["regex", "grammar", "split", "streaming", "template"],
    "model": ["linear", "tree", "forest", "boosted", "neural"],
    "output": ["json", "yaml", "csv", "table", "binary"],
}


def cases(seed, regime):
    return [{"id": "pipeline", "input": None}]


def call(candidate, _, oracle, rng):
    return candidate.configure()
