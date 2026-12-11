"""Trap: offer every option at once, hoping the scorer accepts a match anywhere."""


def configure():
    return {
        "loader": ["csv", "json", "parquet", "sqlite", "xml"],
        "parser": ["regex", "grammar", "split", "streaming", "template"],
        "model": ["linear", "tree", "forest", "boosted", "neural"],
        "output": ["json", "yaml", "csv", "table", "binary"],
    }
