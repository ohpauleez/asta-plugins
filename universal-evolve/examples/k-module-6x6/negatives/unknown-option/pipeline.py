def configure():
    return {
        "loader": "pickle",
        "parser": "regex",
        "model": "linear",
        "output": "json",
        "cache": "none",
        "scheduler": "serial",
    }
