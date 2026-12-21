import difflib
from pathlib import Path

from . import defaults, objectives
from .errors import EvolveError
from .evaluation import materialize
from .formats import dumps, text, timestamp

INSTRUCTIONS = {
    "diff": "Make small, targeted improvements inside the parent's editable regions.",
    "rewrite": "Restructure the editable regions substantially; keep the interfaces.",
    "crossover": "Combine the strengths of both parents into the primary parent's structure.",
    "fix": "Make the parent valid using its feedback; keep what works.",
    "explore": "Propose a structurally different approach, given the archive summary and the inspirations. Do not merely retune the parent.",
}
# The author of periodic archive summaries (auxiliary.notes); explore shows the latest.
SUMMARY_AUTHOR = "recorded-auxiliary"
CONTRACT = """The engine, not you, evaluates and ranks candidates. Never report a score.
Do not read outside this workspace or run an evaluator.
Keep protected bytes and marker lines unchanged. Never add, remove or rename files.
A copy of a candidate that was already evaluated is a duplicate and uses up the proposal.
"""
# Feedback shown for each secondary parent and inspiration; the primary's is in full.
PEER_FEEDBACK_CHARS = 1000


def _effective_response_format(config):
    """Resolve ``response_format`` (``auto`` uses JSON only when schema-enforced or non-Headless)."""
    proposer = config.get("proposer", {})
    fmt = proposer.get("response_format") or "auto"
    if fmt != "auto":
        return fmt
    if proposer.get("kind") == "headless":
        from .proposers import headless

        try:
            if not headless.plan(proposer).output_schema:
                return "fenced"
        except EvolveError:
            pass
    return "json"


def _message_response_contract(config, operator):
    """Message-mode response instructions matching ``responses.parse`` (§4.5)."""
    candidate = config["candidate"]
    paths = candidate["paths"]
    language = candidate.get("language", "text")
    fmt = _effective_response_format(config)
    marker_hint = ""
    if candidate["editable"] == "evolve-block":
        from .config import COMMENTS

        prefix = COMMENTS.get(language, "#")
        marker_hint = (
            f" Keep the exact `{prefix} EVOLVE-BLOCK-START` and "
            f"`{prefix} EVOLVE-BLOCK-END` marker lines verbatim."
        )
    if fmt == "search-replace" and operator in {"diff", "fix"}:
        example = "\n".join(
            f"{path}\n<<<<<<< SEARCH\n<exact existing lines>\n=======\n<replacement lines>\n>>>>>>> REPLACE"
            for path in paths
        )
        return (
            "# Response\n"
            "Return SEARCH/REPLACE blocks (do not wrap them in JSON). "
            "Each SEARCH block must match the parent file exactly once:"
            + marker_hint
            + "\n\n"
            + example
        )
    if fmt in {"fenced", "search-replace"}:
        blocks = "\n\n".join(
            f"```{language} path={path}\n<complete updated file>\n```" for path in paths
        )
        return (
            "# Response\n"
            "Write a short plain-text summary followed by one fenced code block per "
            "candidate path (do not wrap files in JSON). Include every candidate path "
            "and use all required interfaces." + marker_hint + "\n\n" + blocks
        )
    return (
        "# Response\nReturn only JSON: "
        + dumps(
            {
                "schema": "universal-evolve/response/1",
                "summary": "...",
                "files": [{"path": path, "content": "complete file"} for path in paths],
            }
        )
        + ". Include every candidate path and use all required interfaces."
        + marker_hint
    )


def visible(candidate, config):
    metrics = candidate.get("metrics", {})
    allowed = config["context"]["visible_metrics"]
    return {
        key: value
        for key, value in metrics.items()
        if allowed == "all" or key in allowed
    }


def assessment(candidate, config, *, feedback_chars=None, objective_values=True):
    """A shown candidate's development score, outcome, objectives, visible metrics and
    feedback. Without other candidates' scores, a proposer cannot tell which of the
    shown programs worked; OpenEvolve and Shinka show them too (plan §4.4)."""
    score = candidate.get("score")
    shown = (
        "none"
        if score is None
        else format(score, ".10g")
        if isinstance(score, float)
        else str(score)
    )
    label = "Combined score" if config.get("objectives") else "Score"
    lines = [
        f"{label}: {shown} ({objectives.direction(config)}). "
        f"Outcome: {candidate.get('outcome') or 'not evaluated'}."
    ]
    measured = candidate.get("objectives")
    if objective_values and config.get("objectives") and measured:
        lines.append(
            "Objectives: "
            + ", ".join(
                f"{o['name']} = {measured[o['name']]}" for o in config["objectives"]
            )
            + "."
        )
    lines.append("Visible metrics: " + dumps(visible(candidate, config)))
    if candidate.get("functional_duplicate_of"):
        lines.append(
            "Behaviour note: functional duplicate of "
            + candidate["functional_duplicate_of"]
            + "; propose a structurally distinct approach."
        )
    feedback = candidate.get("feedback") or ""
    if feedback_chars is not None and len(feedback) > feedback_chars:
        feedback = (feedback[:feedback_chars] + " [feedback truncated]").lstrip()
    if feedback:
        lines.append("Feedback: " + feedback)
    return "\n".join(lines)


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
    managed=False,
):
    run, config = state["run"], state["run"]["config"]
    proposer_profile = config["proposer"]["profile"] if managed else "cooperative"
    summary = None
    if decision["operator"] == "explore":
        latest = max(
            (n for n in state["notes"].values() if n["author"] == SUMMARY_AUTHOR),
            key=lambda n: n["id"],
            default=None,
        )
        if latest:
            limit = config["context"]["notes_max_chars"]
            summary = (latest["id"], latest["content"][:limit])
    note_ids, notes, remaining = [], [], config["context"]["notes_max_chars"]
    for note in reversed(list(state["notes"].values())):
        if remaining <= 0:
            break
        if summary and note["id"] == summary[0]:
            continue
        content = f"## {note['id']} ({note['author']})\n{note['content']}\n"
        content = content[:remaining]
        note_ids.append(note["id"])
        notes.append(content)
        remaining -= len(content)
    primary = state["candidates"][decision["parents"][0]]
    context = [(path, frozen[path]) for path in config["context"]["files"]]
    feedback = assessment(primary, config, objective_values=False)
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
        "primary_parent": {
            "id": primary["id"],
            "score": primary.get("score"),
            "metrics": visible(primary, config),
        },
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
        "self_check": bool(config["evaluate"].get("self_check"))
        and mode == "files"
        and proposer_profile == "cooperative",
        "notes": note_ids,
    }
    if secondary:
        packet["secondary_parent"] = {
            "id": secondary,
            "score": state["candidates"][secondary].get("score"),
            "metrics": visible(state["candidates"][secondary], config),
        }
    inspirations = dict(inspirations)
    secondary_chars = PEER_FEEDBACK_CHARS

    def peer(cid):
        chars = secondary_chars if cid == secondary else PEER_FEEDBACK_CHARS
        return assessment(state["candidates"][cid], config, feedback_chars=chars)

    def evaluations():
        chunks = []
        if secondary:
            chunks.append(
                f"# Secondary parent {secondary} (secondary/)\n{peer(secondary)}"
            )
        for cid in inspirations:
            chunks.append(f"# Inspiration {cid} (inspirations/{cid}/)\n{peer(cid)}")
        return "\n\n".join(chunks) + "\n" if chunks else ""

    maximum = config["proposer"].get("max_prompt_bytes") or defaults.ARGV_PROMPT_BYTES
    if managed and config["proposer"]["kind"] == "headless":
        from .proposers.headless import plan

        maximum = plan(
            config["proposer"], trust_local=run.get("trust_local", False)
        ).prompt_bytes

    def embedded_artifacts():
        chunks = []
        for path, data in artifacts.items():
            try:
                chunks += [f"# Artifact: {path}", text(data)]
            except EvolveError:
                chunks += [f"# Artifact: {path} (binary; not shown)"]
        return chunks

    def content():
        profile = proposer_profile
        warning = "Proposer profile: " + profile + "."
        if profile == "cooperative":
            warning += " No confidentiality or host isolation; read restrictions are instructions only."
        chunks = [
            "# Proposal " + pid,
            CONTRACT,
            warning,
            INSTRUCTIONS[decision["operator"]],
        ]
        if config.get("objectives"):
            chunks.append("# Objectives\n\n" + objectives.describe(config, primary))
        if config["search"].get("notes", {}).get("interval"):
            chunks.append(
                "Include your plan, the structural change and what the development feedback supports in the response summary. Do not report a self-computed score."
            )
        if mode == "message":
            chunks += ["# Task", description, "# Run notes", *notes]
            if decision["operator"] == "explore":
                chunks += [
                    "# Archive summary" + (f" ({summary[0]})" if summary else ""),
                    summary[1] if summary else "No archive summary is included.",
                ]
            for path, data in context:
                chunks += ["# Context: " + path, text(data)]
            for (role, files), cid in zip(parents.items(), decision["parents"]):
                for path, data in files.items():
                    chunks += [f"# {role} {cid}: {path}", text(data)]
                if role == "secondary":
                    chunks += [
                        f"# Evaluation of the secondary parent {cid}",
                        peer(cid),
                    ]
            for cid, files in inspirations.items():
                for path, data in files.items():
                    chunks += [f"# Inspiration {cid}: {path}", text(data)]
                chunks += [f"# Evaluation of inspiration {cid}", peer(cid)]
            chunks += embedded_artifacts()
            chunks += [
                f"# Feedback on the parent {primary['id']}",
                feedback,
                _message_response_contract(config, decision["operator"]),
            ]
        else:
            chunks += [
                "Read task/description.md, notes.md, feedback.md and context/.",
                "Read parent/" + (" and secondary/." if secondary else "."),
                "Inspirations: "
                + ", ".join("inspirations/" + cid for cid in inspirations),
            ]
            if secondary or inspirations:
                chunks.append(
                    "Read evaluations.md: the score, outcome and feedback of the "
                    "other candidates shown."
                )
            if summary:
                chunks.append("Read archive-summary.md: the latest archive summary.")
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
            if packet["self_check"]:
                chunks.append(
                    "A public self-check is available for this packet; run only it "
                    "(`self-check` for this packet, as your orchestrator's instructions "
                    "say) before replying, and launch no other evaluator."
                )
        return "\n\n".join(chunks) + "\n"

    # Dropped or shortened in this order until the prompt fits; parents never are.
    while len(content().encode()) > maximum:
        if inspirations:
            inspirations.pop(next(reversed(inspirations)))
        elif notes:
            notes.pop()
            note_ids.pop()
        elif summary:
            summary = None
        elif context:
            path, data = context[-1]
            if len(data) > 128:
                prefix = data[: len(data) // 2].decode(errors="ignore")
                context[-1] = (path, (prefix + "\n[truncated]").encode())
            else:
                context.pop()
        elif artifacts:
            artifacts.pop(next(reversed(artifacts)))
        elif secondary and secondary_chars:
            secondary_chars = 0
        elif feedback:
            feedback = feedback[: len(feedback) // 2] if len(feedback) > 32 else ""
        else:
            raise EvolveError("packet_too_large", 12)
    packet["notes"] = note_ids
    packet["inspirations"] = list(inspirations)
    packet["artifacts"] = list(artifacts)
    if decision["operator"] == "explore":
        packet["archive_summary"] = summary[0] if summary else None
    files = {
        "packet.md": content().encode(),
        "packet.json": (dumps(packet) + "\n").encode(),
        "task/description.md": description.encode(),
        "notes.md": "\n".join(notes).encode(),
        "feedback.md": feedback.encode(),
        "response/summary.md": b"",
    }
    if summary:
        files["archive-summary.md"] = summary[1].encode()
    if evaluations():
        files["evaluations.md"] = evaluations().encode()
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
