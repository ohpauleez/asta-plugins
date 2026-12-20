"""Bundled immutable adapter references; no dependency on a checkout layout."""

import json
from importlib.resources import files


def pins():
    return json.loads(
        files("universal_evolve").joinpath("reference-pins.json").read_text()
    )


def requirements():
    return [
        f"{p['distribution']} @ git+{p['repository']}@{p['revision']}"
        for p in pins().values()
    ]
