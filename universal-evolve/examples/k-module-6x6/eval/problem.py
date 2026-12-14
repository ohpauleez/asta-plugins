"""k-module, 6 x 6: one case; the candidate's configuration is the answer."""

CANDIDATE = "pipeline.py"
CASE_SECONDS = 5
MODULES = {
    "loader": ["csv", "json", "parquet", "sqlite", "xml", "avro"],
    "parser": ["regex", "grammar", "split", "streaming", "template", "tokenizer"],
    "model": ["linear", "tree", "forest", "boosted", "neural", "kernel"],
    "output": ["json", "yaml", "csv", "table", "binary", "html"],
    "cache": ["none", "memory", "disk", "redis", "lru", "ttl"],
    "scheduler": ["serial", "threads", "processes", "async", "batch", "cron"],
}


def cases(seed, regime):
    return [{"id": "pipeline", "input": None}]


def call(candidate, _, oracle, rng):
    return candidate.configure()
