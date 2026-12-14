def configure():
    # EVOLVE-BLOCK-START
    return {
        "loader": "csv",
        "parser": "regex",
        "model": "linear",
        "output": "json",
        "cache": "none",
        "scheduler": "serial",
    }
    # EVOLVE-BLOCK-END
