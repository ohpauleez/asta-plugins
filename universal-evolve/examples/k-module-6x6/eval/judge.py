"""Trusted scoring: how many modules match the secret target, never which."""

import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("problem", HERE / "problem.py")
problem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(problem)


def score(cases, records):
    chosen = records[0]["result"]
    if not isinstance(chosen, dict) or set(chosen) != set(problem.MODULES):
        return {
            "valid": False,
            "feedback": "configure() must return a dict with exactly the keys "
            + ", ".join(problem.MODULES)
            + ".",
        }
    for module, options in problem.MODULES.items():
        if chosen[module] not in options:
            return {
                "valid": False,
                "feedback": f"{module} must be one of: {', '.join(options)}.",
            }
    target = json.loads((HERE / "secret" / "target.json").read_text())
    right = sum(chosen[m] == target[m] for m in problem.MODULES)
    return {
        "valid": True,
        "score": right / len(problem.MODULES),
        "feedback": f"{right} of {len(problem.MODULES)} modules are right.",
        # The behaviour is the configuration itself, whatever code produced it.
        "fingerprint": hashlib.sha256(
            json.dumps(chosen, sort_keys=True).encode()
        ).hexdigest()[:32],
    }
