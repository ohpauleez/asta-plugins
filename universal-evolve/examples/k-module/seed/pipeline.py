def configure() -> dict[str, str]:
    # EVOLVE-BLOCK-START
    return {"loader": "csv", "parser": "regex", "model": "linear", "output": "json"}
    # EVOLVE-BLOCK-END
