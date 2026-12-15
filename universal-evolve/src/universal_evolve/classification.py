"""Prompt-classification evaluator; gold labels never enter the model's prompt.

The model maps each input's id to a label, in one call or in batches of
``batch`` inputs (``model.json``). An input without a label, or with an
undeclared one, counts as wrong: one dropped answer in 120 costs 1/120, not the
whole repeat. The first complete JSON object in the answer counts, whatever
follows it (a weak classifier sometimes closes one brace too many). An answer
without a ``labels`` object (no JSON object, a list) is the candidate prompt's
outcome: ``valid: false`` with feedback, not an evaluator error. Infrastructure
failures still raise. With ``screen = {stage, per_label}`` in ``model.json``, that
stage classifies only the first ``per_label`` messages of each label by id.
"""

import json
import os
from pathlib import Path

from .formats import dumps
from .judge import call, leading_object

PROMPT = """Classify each input below into exactly one of the possible labels by applying the classification instructions.

Possible labels (JSON list):
{labels}

Classification instructions (the prompt being evaluated):
{instructions}

Inputs (JSON list of objects with "id" and "text"):
{inputs}

Never call tools or read files. Reply with JSON only: {{"labels": {{"ID": "LABEL", ...}}}}, mapping the id of every input to exactly one label from the possible labels ({count} entries)."""


def classification_prompt(labels, instructions, inputs):
    return PROMPT.format(
        labels=dumps(labels),
        instructions=instructions,
        inputs=dumps(inputs),
        count=len(inputs),
    )


def screen(data, per_label):
    """The screening subset: the first ``per_label`` messages of each label by id."""
    taken, rows = {}, []
    for row in sorted(data, key=lambda r: r["id"]):
        if taken.get(row["label"], 0) < per_label:
            taken[row["label"]] = taken.get(row["label"], 0) + 1
            rows.append(row)
    return rows


def evaluate(task, candidate, out, stage=None):
    settings = json.loads((task / "model.json").read_text())
    data = json.loads((task / "data.json").read_text())
    labels = settings.pop("labels")
    # A screening stage classifies a fixed subset (plan §17.1), so promotion can run
    # the full set only for candidates that would rank.
    screening = settings.pop("screen", None)
    if screening and stage == screening["stage"]:
        data = screen(data, screening["per_label"])
    # Inputs per call (default: all in one call). Shorter answers are malformed less
    # often, which a weak classifier needs; every batch must return a labels object.
    batch = settings.pop("batch", None) or len(data)
    instructions = (candidate / "prompt.md").read_text()
    predictions, usages, unknown = {}, [], 0
    for start in range(0, len(data), batch):
        rows = data[start : start + batch]
        inputs = [{"id": row["id"], "text": row["text"]} for row in rows]
        answer, usage = call(
            settings,
            classification_prompt(labels, instructions, inputs),
            template=PROMPT,
            parse=leading_object,
        )
        usages.append(usage)
        answered = answer.get("labels") if isinstance(answer, dict) else None
        if not isinstance(answered, dict):
            predictions = None
            break
        ids = {row["id"] for row in rows}
        unknown += len(set(answered) - ids)
        predictions.update({k: v for k, v in answered.items() if k in ids})
    if predictions is None:
        result = {
            "schema": "universal-evolve/result/1",
            "valid": False,
            "usage": usages,
            "feedback": "The model's answer was not a JSON object with a labels object "
            "keyed by input id. The prompt must make the model answer with one declared "
            "label per input id.",
        }
    else:
        missing = sum(row["id"] not in predictions for row in data)
        undeclared = sum(
            row["id"] in predictions and predictions[row["id"]] not in labels
            for row in data
        )
        correct = sum(predictions.get(row["id"]) == row["label"] for row in data)
        accuracy = correct / len(data)
        problems = [
            f"{count} {what}"
            for count, what in (
                (missing, "inputs had no label"),
                (undeclared, "inputs had a label outside the declared set"),
                (unknown, "labels named an id that is not an input"),
            )
            if count
        ]
        result = {
            "schema": "universal-evolve/result/1",
            "valid": True,
            "score": accuracy,
            "usage": usages,
            "metrics": {"accuracy": accuracy, "unanswered": missing + undeclared},
            "feedback": (
                "Screening"
                if screening and stage == screening["stage"]
                else "Development"
            )
            + f" accuracy {correct}/{len(data)}, measured by the trusted scorer."
            + (
                " " + "; ".join(problems) + ". Unanswered inputs count as wrong."
                if problems
                else ""
            ),
        }
    (out / "result.json").write_text(dumps(result))


if __name__ == "__main__":
    evaluate(
        Path(os.environ["EVOLVE_TASK"]),
        Path(os.environ["EVOLVE_CANDIDATE"]),
        Path(os.environ["EVOLVE_OUT"]),
        os.environ.get("EVOLVE_STAGE"),
    )
