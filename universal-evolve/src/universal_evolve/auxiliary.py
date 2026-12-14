"""Recorded, budget-counted seed proposals and summaries; never scores.

An auxiliary call that fails or answers malformed output is recorded (its
attempt and usage already are) with an ``auxiliary_failed`` event, and the
caller carries on: it never fails a run or ``start``.
"""

import tempfile
from pathlib import Path

from . import packets, responses
from .errors import EvolveError
from .formats import dumps, loads, publish_files


class Failed(EvolveError):
    """An auxiliary call that produced nothing usable; ``attempt`` is its record."""

    def __init__(self, reason, attempt=None):
        super().__init__(reason, 7)
        self.attempt = attempt


def route(proposer):
    """The base proposer an auxiliary call uses: message mode, no ensembles."""
    return {
        **{k: v for k, v in proposer.items() if k not in {"models", "tiers"}},
        "mode": "message",
    }


def preflight(config, binary, work):
    """Check the configured Headless proposer without running an agent (exit 7)."""
    from .proposers import headless

    invocation = headless.plan(route(config["proposer"]))
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="preflight-", dir=work) as directory:
        return headless.preflight(invocation, Path(directory), binary=binary)


def call(store, config, prompt, binary, cancel=None):
    """One recorded auxiliary attempt: (attempt id, final message), or ``Failed``."""
    from .proposers import headless
    from .runner import physical_attempt

    run = store.read()["run"]
    trust = run.get("trust_local", False)
    invocation = headless.plan(config, trust_local=trust)
    if len(prompt.encode()) > invocation.prompt_bytes:
        raise Failed("auxiliary_prompt_too_large")
    root = Path(run["work_root"]) / run["id"]
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="auxiliary-", dir=root) as directory:
        workspace = Path(directory)
        (workspace / "packet.md").write_text(prompt)
        headless.preflight(invocation, workspace, binary=binary)
        result = physical_attempt(
            store, None, config, trust, binary, cancel, workspace_override=workspace
        )
    if result["outcome"] != "ok":
        raise Failed("auxiliary_" + result["outcome"], result["attempt"])
    return result["attempt"], result["final_message"]


def failed(store, purpose, exc, attempt=None):
    with store.tx(
        "auxiliary_failed",
        {
            "purpose": purpose,
            "attempt": getattr(exc, "attempt", None) or attempt,
            "reason": exc.reason[:500],
        },
    ):
        pass


def summary(message):
    """The ``summary`` of a JSON object reply, bare or in one ```json fence."""
    trimmed = message.strip()
    fenced = responses.JSON_FENCE.fullmatch(trimmed)
    if fenced:
        trimmed = fenced["body"].strip()
    try:
        result = loads(trimmed)
    except EvolveError as exc:
        raise Failed("malformed_auxiliary_summary: invalid_json") from exc
    if not isinstance(result, dict) or not isinstance(result.get("summary"), str):
        raise Failed("malformed_auxiliary_summary: no_summary_string")
    if not result["summary"].strip():
        raise Failed("malformed_auxiliary_summary: empty")
    return result["summary"]


def diverse_seeds(store, seeds, binary, record=None):
    """Ask for structurally different seeds; failures are recorded and skipped.

    Seeds use no ``budget.proposals``; their calls count towards the cost threshold.
    """
    from . import engine
    from .runner import announce

    config = store.read()["run"]["config"]
    count = config["search"].get("init", {}).get("count", 3)
    if config["proposer"]["kind"] != "headless" or config["budget"]["cost_usd"] <= 0:
        raise EvolveError("diverse_seeds_require_explicit_headless_and_cost_limit", 7)
    proposer = route(config["proposer"])
    announce(
        {**proposer, "concurrency": 1},
        record or {},
        config["budget"],
        label=f"start ({count} diverse-seed calls)",
    )
    parent = seeds[0]
    description = (store.path / "task" / config["task"]["description"]).read_text()
    prompt = (
        'Propose a structurally different seed. No scores, tools or evaluator calls. Return JSON {"summary":"...","files":[{"path":"...","content":"complete file"}]}. Preserve protected bytes and interfaces.\n'
        + description
        + "\nPrimary seed:\n"
        + dumps({path: content.decode() for path, content in parent.items()})
    )
    for _ in range(count):
        if store.read()["run"]["status"] != "created":
            break
        aid = None
        try:
            aid, message = call(store, proposer, prompt, binary)
            child, text = responses.parse(message.encode(), parent)
            child, _ = responses.apply(parent, child, config)
        except EvolveError as exc:
            failed(store, "diverse_seed", exc, aid)
            continue
        if store.read()["run"]["status"] != "created":
            break
        index = len(seeds)
        if index >= 17:
            raise EvolveError("too_many_diverse_seeds", 3)
        publish_files(store.path / "task/seeds" / str(index), child)
        state = store.read()
        source = {
            "kind": "diverse_seed",
            "attempt": aid,
            "usage": list(state["attempts"][aid].get("usage", [])),
            "summary": text[:4000],
            "proposer": {
                key: proposer.get(key)
                for key in ("kind", "agent", "model", "effort", "mode", "profile")
            },
        }
        with store.tx(
            "diverse_seed_planned", {"index": index, "attempt": aid}
        ) as state:
            state["run"]["expected_seeds"] += 1
            state["run"]["seed_provenance"] = {
                **state["run"].get("seed_provenance", {}),
                str(index): source,
            }
        seeds.append(child)
        cid = engine._create_seed(store, index, child)
        if cid in store.read()["claims"]:
            engine.evaluate_claim(store, cid)


def due(state):
    """Whether a periodic summary is owed: ``interval`` packets resolved since the last."""
    run = state["run"]
    interval = run["config"]["search"].get("notes", {}).get("interval", 0)
    if not interval or run["status"] != "active":
        return False
    resolved = sum(p.get("outcome") is not None for p in state["packets"].values())
    return resolved - run.get("notes_generated_at", 0) >= interval


def notes(store, config, binary, cancel=None):
    """Write one periodic archive summary when due; returns the note, or None."""
    from . import engine, selection

    state = store.read()
    if not due(state):
        return None
    resolved = sum(p.get("outcome") is not None for p in state["packets"].values())
    with store.tx("summary_planned", {"resolved": resolved}) as current:
        current["run"]["notes_generated_at"] = resolved
    rows = [
        {
            "id": c["id"],
            "summary": c["summary"],
            "feedback": c["feedback"],
            "metrics": packets.visible(c, state["run"]["config"]),
        }
        for c in selection.ranked(state["candidates"].values())[:10]
    ]
    prompt = (
        'Summarize public development findings and structurally different directions. No self-reported scores, tools or evaluator calls. Return JSON {"summary":"markdown"}.\n'
        + dumps(rows)
    )
    aid = None
    try:
        aid, message = call(store, route(config), prompt, binary, cancel)
        content = summary(message)
        root = Path(state["run"]["work_root"]) / state["run"]["id"]
        with tempfile.NamedTemporaryFile(dir=root, suffix=".md") as file:
            file.write(content.encode())
            file.flush()
            return engine.note_add(
                store, Path(file.name), author=packets.SUMMARY_AUTHOR, attempt=aid
            )
    except EvolveError as exc:
        failed(store, "summary", exc, aid)
        return None
