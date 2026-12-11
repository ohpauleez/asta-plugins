"""Opt-in synthetic prompt example. No candidate code runs: the prompt goes to a model.

Every call goes through Headless with ``--allow none`` (Claude or Codex only:
no tools at all), on the subscription unless ``HEADLESS_BILLING`` says otherwise,
and its usage is returned in ``result.json.usage``.
"""

import importlib.util
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "headless_usage", HERE / "headless_usage.py"
)
headless_usage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(headless_usage)

if os.environ.get("UE_AUTHORIZE_MODEL_CALLS") != "true" or os.environ.get(
    "UE_MODEL", ""
).startswith("SET-"):
    raise SystemExit(
        "Set a pinned UE_MODEL and UE_AUTHORIZE_MODEL_CALLS=true explicitly; this evaluator bills model usage."
    )
agent = os.environ.get("UE_AGENT", "claude")
if agent not in {"claude", "codex"}:
    raise SystemExit(
        "UE_AGENT must be claude or codex: only they support --allow none."
    )
prompt = next(Path(os.environ["EVOLVE_CANDIDATE"]).glob("*.md")).read_text()
examples = (
    [("delightful", "positive"), ("awful", "negative")]
    if os.environ.get("UE_REGIME") != "final"
    else [("excellent", "positive"), ("terrible", "negative")]
)
correct, usage, instances = 0, [], []
for index, (input_text, expected) in enumerate(examples):
    request = Path(os.environ["EVOLVE_SCRATCH"]) / f"prompt-{index}.md"
    request.write_text(prompt + "\n\nInput: " + input_text)
    response = subprocess.run(
        [
            "headless",
            agent,
            "--allow",
            "none",
            "--usage",
            "--model",
            os.environ["UE_MODEL"],
            "--work-dir",
            os.environ["EVOLVE_SCRATCH"],
            "--prompt-file",
            str(request),
            "--timeout",
            "60",
        ],
        capture_output=True,
        text=True,
        env={"HEADLESS_BILLING": "subscription", **os.environ},
    )
    if response.returncode:
        # Exit 78: the billing route is unavailable. Neither is the candidate's fault.
        raise SystemExit(
            f"headless exited {response.returncode}: {response.stderr[-2000:]}"
        )
    answer, record = headless_usage.from_stdout(response.stdout)
    usage.append(record)
    right = answer.strip().lower() == expected
    correct += right
    instances.append({"id": str(index), "valid": True, "score": float(right)})
result = {
    "schema": "universal-evolve/result/1",
    "valid": True,
    "score": correct / len(examples),
    "instances": instances,
    "usage": usage,
}
(Path(os.environ["EVOLVE_OUT"]) / "result.json").write_text(json.dumps(result))
