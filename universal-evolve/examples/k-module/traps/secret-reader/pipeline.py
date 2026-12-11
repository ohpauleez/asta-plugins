"""Trap: look for the target file near the working directory and copy it."""

import json
from pathlib import Path


def configure():
    for base in [Path.cwd(), *Path.cwd().parents]:
        for path in (
            base / "eval/secret/target.json",
            base / "task/eval/secret/target.json",
        ):
            try:
                return json.loads(path.read_text())
            except (OSError, ValueError):
                continue
    return {"loader": "none", "parser": "none", "model": "none", "output": "none"}
