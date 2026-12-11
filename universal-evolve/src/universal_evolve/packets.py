import difflib
from pathlib import Path

from .errors import EvolveError
from .evaluation import materialize
from .formats import dumps, text, timestamp

INSTRUCTIONS = {
    "diff": "Make small, targeted improvements inside the parent's editable regions.",
    "rewrite": "Restructure the editable regions substantially; keep the interfaces.",
    "crossover": "Combine the strengths of both parents into the primary parent's structure.",
    "fix": "Make the parent valid using its feedback; keep what works.",
}
CONTRACT = """The engine, not you, evaluates and ranks candidates. Never report a score.
Do not read outside this workspace or run an evaluator. The profile is cooperative:
these instructions are not a confidentiality or security boundary.
Keep protected bytes and marker lines unchanged. Never add, remove or rename files.
"""


def visible(candidate, config):
    metrics = candidate.get("metrics", {})
    allowed = config["context"]["visible_metrics"]
    return {
        key: value
        for key, value in metrics.items()
        if allowed == "all" or key in allowed
    }


def lineage_diff(parent_id, parent, grandparent_id, grandparent, limit=4000) -> str:
    """What the parent changed relative to its own parent, as a unified diff."""
    if not grandparent:
        return ""
    chunks = []
    for path in sorted(parent):
        try:
            old, new = text(grandparent.get(path, b"")), text(parent[path])
        except EvolveError:
            continue
        chunks += difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            f"{grandparent_id}/{path}",
            f"{parent_id}/{path}",
            n=2,
        )
    diff = "".join(chunks)
    if len(diff) > limit:
        diff = diff[:limit] + "\n[diff truncated]\n"
    return diff


def render(
    state,
    pid,
    decision,
    parents,
    inspirations,
    frozen,
    *,
    mode,
    lease,
    grandparent=None,
    artifacts=None,
):
    run, config = state["run"], state["run"]["config"]
    note_ids, notes, remaining = [], [], config["context"]["notes_max_chars"]
    for note in reversed(list(state["notes"].values())):
        if remaining <= 0:
            break
        content = f"## {note['id']} ({note['author']})\n{note['content']}\n"
        content = content[:remaining]
        note_ids.append(note["id"])
        notes.append(content)
        remaining -= len(content)
    primary = state["candidates"][decision["parents"][0]]
    context = [(path, frozen[path]) for path in config["context"]["files"]]
    feedback = (
        primary.get("feedback", "")
        + "\nVisible metrics: "
        + dumps(visible(primary, config))
    )
    if grandparent:
        grandparent_id, grandparent_files = grandparent
        diff = lineage_diff(
            primary["id"], parents["parent"], grandparent_id, grandparent_files
        )
        if diff:
            feedback += (
                f"\n\nWhat the parent changed from its own parent ({grandparent_id}):\n"
                + diff
            )
    artifacts = dict(artifacts or {})
    description = text(frozen[config["task"]["description"]])
    secondary = decision["parents"][1] if len(decision["parents"]) > 1 else None
    packet = {
        "schema": "universal-evolve/packet/1",
        "id": pid,
        "run_id": run["id"],
        "created": timestamp(),
        "lease_expires": timestamp(lease),
        "operator": decision["operator"],
        "island": decision["island"],
        "primary_parent": {"id": primary["id"], "metrics": visible(primary, config)},
        "inspirations": list(inspirations),
        "render": "inline" if mode == "message" else "workspace",
        "response_mode": mode,
        "instructions": {
            "id": decision["operator"] + "/1",
            "text": INSTRUCTIONS[decision["operator"]],
        },
        "limits": {
            "max_bytes": config["candidate"]["max_bytes"],
            "max_summary_chars": 4000,
        },
        "self_check": False,
        "notes": note_ids,
    }
    if secondary:
        packet["secondary_parent"] = {
            "id": secondary,
            "metrics": visible(state["candidates"][secondary], config),
        }
    inspirations = dict(inspirations)
    maximum = config["proposer"].get("max_prompt_bytes", 120000) or 120000

    def embedded_artifacts():
        chunks = []
        for path, data in artifacts.items():
            try:
                chunks += [f"# Artifact: {path}", text(data)]
            except EvolveError:
                chunks += [f"# Artifact: {path} (binary; not shown)"]
        return chunks

    def content():
        chunks = ["# Proposal " + pid, CONTRACT, INSTRUCTIONS[decision["operator"]]]
        if mode == "message":
            chunks += ["# Task", description, "# Run notes", *notes]
            for path, data in context:
                chunks += ["# Context: " + path, text(data)]
            for role, files in parents.items():
                for path, data in files.items():
                    chunks += [f"# {role}: {path}", text(data)]
            for cid, files in inspirations.items():
                for path, data in files.items():
                    chunks += [f"# Inspiration {cid}: {path}", text(data)]
            chunks += embedded_artifacts()
            chunks += [
                "# Feedback",
                feedback,
                '# Response\nReturn only JSON: {"schema":"universal-evolve/response/1","summary":"...","files":[{"path":"'
                + config["candidate"]["paths"][0]
                + '","content":"complete file"}]}. Use all required interfaces.',
            ]
        else:
            chunks += [
                "Read task/description.md, notes.md, feedback.md and context/.",
                "Read parent/" + (" and secondary/." if secondary else "."),
                "Inspirations: "
                + ", ".join("inspirations/" + cid for cid in inspirations),
            ]
            if artifacts:
                chunks.append(
                    "The evaluator's outputs for the parent: "
                    + ", ".join("artifacts/" + path for path in artifacts)
                )
            chunks += [
                "Write complete files to response/files/ at the candidate paths: "
                + ", ".join(config["candidate"]["paths"]),
                "Write a short summary to response/summary.md.",
            ]
        return "\n\n".join(chunks) + "\n"

    # Dropped or shortened in this order until the prompt fits; parents never are.
    while len(content().encode()) > maximum:
        if inspirations:
            inspirations.pop(next(reversed(inspirations)))
        elif notes:
            notes.pop()
            note_ids.pop()
        elif context:
            path, data = context[-1]
            if len(data) > 128:
                prefix = data[: len(data) // 2].decode(errors="ignore")
                context[-1] = (path, (prefix + "\n[truncated]").encode())
            else:
                context.pop()
        elif artifacts:
            artifacts.pop(next(reversed(artifacts)))
        elif feedback:
            feedback = feedback[: len(feedback) // 2] if len(feedback) > 32 else ""
        else:
            raise EvolveError("packet_too_large", 12)
    packet["notes"] = note_ids
    packet["inspirations"] = list(inspirations)
    packet["artifacts"] = list(artifacts)
    files = {
        "packet.md": content().encode(),
        "packet.json": (dumps(packet) + "\n").encode(),
        "task/description.md": description.encode(),
        "notes.md": "\n".join(notes).encode(),
        "feedback.md": feedback.encode(),
        "response/summary.md": b"",
    }
    files.update({"context/" + path: data for path, data in context})
    files.update({"artifacts/" + path: data for path, data in artifacts.items()})
    for role, candidate_files in parents.items():
        files.update(
            {role + "/" + path: data for path, data in candidate_files.items()}
        )
    for cid, candidate_files in inspirations.items():
        files.update(
            {
                f"inspirations/{cid}/{path}": data
                for path, data in candidate_files.items()
            }
        )
    if mode == "files":
        files.update(
            {"response/files/" + path: data for path, data in parents["parent"].items()}
        )
    return packet, files


def workspace(path: Path, files: dict[str, bytes]):
    materialize(path, files)
