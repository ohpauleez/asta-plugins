"""Scoring phase of the shared Python harness (trusted). It never runs candidate code.

It rebuilds the cases from the same seed, reads ``outputs.json`` from the
execute phase, and passes both to ``judge.score(cases, records)``. That returns
the ``result.json`` fields: at least ``valid``, and ``score`` when valid.

When execute failed, the candidate is invalid, and the end of that phase's
stderr (``EVOLVE_EXEC_LOG``) becomes the feedback, so proposers see why the
candidate crashed. Do that only when execute can read nothing that proposers
must not see.
"""

import importlib.util
import json
import math
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def relative(text):
    """Host paths replaced by workspace names: proposers never see the run's paths."""
    for variable, label in (
        ("EVOLVE_CANDIDATE", "candidate"),
        ("EVOLVE_TASK", "task"),
        ("EVOLVE_SCRATCH", "scratch"),
        ("EVOLVE_EXEC_OUT", "output"),
    ):
        text = text.replace(os.environ[variable], label)
    return text


def relative_log():
    """The end of execute's stderr."""
    log = Path(os.environ["EVOLVE_EXEC_LOG"]).read_text(errors="replace").strip()
    return relative(log)[-3000:]


def finite(value):
    """True for JSON data whose every number is finite."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(finite(v) for v in value)
    if isinstance(value, dict):
        return all(finite(v) for v in value.values())
    return False


def main():
    problem, judge = load("problem"), load("judge")
    regime = os.environ.get("UE_REGIME", "development")
    cases = problem.cases(int(os.environ["EVOLVE_SEED"]), regime)
    status = os.environ["EVOLVE_EXECUTE_STATUS"]
    if status == "exit:3":
        # The environment failed, not the candidate: an evaluator error, retried.
        raise SystemExit("environment failure:\n" + relative_log())
    result = None
    if status != "ok":
        result = {
            "valid": False,
            "feedback": f"The candidate failed ({status}).\n{relative_log()}".strip(),
        }
    else:
        try:
            records = json.loads(
                (Path(os.environ["EVOLVE_EXEC_OUT"]) / "outputs.json").read_text()
            )
            by_id = {record["id"]: record for record in records}
            records = [by_id[case["id"]] for case in cases]
        except (OSError, ValueError, TypeError, KeyError):
            result = {
                "valid": False,
                "feedback": "The harness output was missing or incomplete.\n"
                + relative_log(),
            }
        if result is None:
            failed = [r for r in records if r.get("error")]
            if failed:
                first = failed[0]
                result = {
                    "valid": False,
                    "feedback": f"{len(failed)} of {len(records)} cases failed. "
                    f"Case {first['id']}:\n{relative(str(first['error']))[-3000:]}",
                }
            else:
                result = judge.score(cases, records)
    result = {"schema": "universal-evolve/result/1", **result}
    if result.get("valid") and not (
        isinstance(result.get("score"), (int, float))
        and math.isfinite(result["score"])
        or isinstance(result.get("objectives"), dict)
        and bool(result["objectives"])
        and all(
            type(v) in (int, float) and math.isfinite(v)
            for v in result["objectives"].values()
        )
    ):
        result.update(valid=False, feedback="The judge returned no finite score.")
        result.pop("score", None)
    if not finite(result):
        raise SystemExit("judge.score returned non-finite numbers")
    (Path(os.environ["EVOLVE_OUT"]) / "result.json").write_text(
        json.dumps(result, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
