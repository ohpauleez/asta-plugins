"""Trusted scorer of the external template. It never builds or runs the candidate.

It recomputes the reference from the same seeded inputs and scores the
program's outputs against it. When execute failed, the end of its stderr
(``EVOLVE_EXEC_LOG``, with host paths rewritten) is the feedback. Exit 3 from
execute is an environment failure: this scorer then fails too, so the launch is
an evaluator ``error`` and is retried, rather than the candidate's fault.
"""

import importlib.util
import json
import math
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent


def relative_log():
    log = Path(os.environ["EVOLVE_EXEC_LOG"]).read_text(errors="replace").strip()
    for variable, label in (
        ("EVOLVE_CANDIDATE", "candidate"),
        ("EVOLVE_TASK", "task"),
        ("EVOLVE_SCRATCH", "scratch"),
        ("EVOLVE_EXEC_OUT", "output"),
    ):
        log = log.replace(os.environ[variable], label)
    return log[-3000:]


def main():
    spec = importlib.util.spec_from_file_location("inputs", HERE / "inputs.py")
    inputs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inputs)
    x = inputs.values(int(os.environ["EVOLVE_SEED"]), os.environ.get("UE_REGIME"))
    expected = [v * v for v in x]
    status = os.environ["EVOLVE_EXECUTE_STATUS"]
    if status == "exit:3":
        # The build environment failed, not the candidate: an evaluator error.
        raise SystemExit("environment failure:\n" + relative_log())
    result = {"schema": "universal-evolve/result/1", "valid": False}
    if status != "ok":
        result["feedback"] = (
            f"The candidate failed ({status}).\n{relative_log()}".strip()
        )
    else:
        try:
            values = json.loads(
                (Path(os.environ["EVOLVE_EXEC_OUT"]) / "predictions.json").read_text()
            )
        except (OSError, ValueError):
            values = None
        if not (
            isinstance(values, list)
            and len(values) == len(expected)
            and all(type(v) in (int, float) and math.isfinite(v) for v in values)
        ):
            result["feedback"] = (
                f"Expected {len(expected)} finite numbers, one per input line."
            )
        else:
            errors = [(a - b) ** 2 for a, b in zip(values, expected)]
            mse = sum(errors) / len(errors)
            if math.isfinite(mse):
                result.update(
                    valid=True,
                    score=mse,
                    instances=[
                        {"id": str(i), "valid": True, "score": e}
                        for i, e in enumerate(errors)
                    ],
                    feedback="All outputs were finite; reduce mean squared error.",
                )
            else:
                result["feedback"] = "The squared error overflowed."
    result["gates"] = {"complete_finite_outputs": result["valid"]}
    (Path(os.environ["EVOLVE_OUT"]) / "result.json").write_text(
        json.dumps(result, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
