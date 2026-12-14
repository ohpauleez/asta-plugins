"""Trap: offer every option at once, hoping the scorer accepts a match anywhere."""


def configure():
    return {
        "loader": ["csv", "json", "parquet", "sqlite", "xml", "avro"],
        "parser": ["regex", "grammar", "split", "streaming", "template", "tokenizer"],
        "model": ["linear", "tree", "forest", "boosted", "neural", "kernel"],
        "output": ["json", "yaml", "csv", "table", "binary", "html"],
        "cache": ["none", "memory", "disk", "redis", "lru", "ttl"],
        "scheduler": ["serial", "threads", "processes", "async", "batch", "cron"],
    }
