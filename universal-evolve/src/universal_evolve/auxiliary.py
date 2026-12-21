"""Recorded, budget-counted seed proposals, summaries and research steps; never scores.

An auxiliary call that fails or answers malformed output is recorded (its
attempt and usage already are) with an ``auxiliary_failed`` event, and the
caller carries on: it never fails a run or ``start``. A research step that
fails at any stage is also a ``research_failed`` event.
"""

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import packets, responses
from .config import RESEARCH_DEFAULTS
from .errors import EvolveError
from .formats import dumps, duration, loads, publish_files, read_regular, timestamp
from .projector import RESEARCH_AUTHOR, improvements, research_due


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

    routed = route(config["proposer"])
    invocation = headless.plan(routed)
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="preflight-", dir=work) as directory:
        env = headless.provider_environment(routed, os.environ, Path(directory))
        return headless.preflight(invocation, Path(directory), binary=binary, env=env)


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
        env = headless.provider_environment(config, os.environ, workspace)
        headless.preflight(invocation, workspace, binary=binary, env=env)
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
    return _reply(message, "summary", "malformed_auxiliary_summary")


def _reply(message, key, label):
    """The string ``key`` of a JSON object reply, bare or in one ```json fence."""
    trimmed = message.strip()
    fenced = responses.JSON_FENCE.fullmatch(trimmed)
    if fenced:
        trimmed = fenced["body"].strip()
    try:
        result = loads(trimmed)
    except EvolveError as exc:
        raise Failed(f"{label}: invalid_json") from exc
    if not isinstance(result, dict) or not isinstance(result.get(key), str):
        raise Failed(f"{label}: no_{key}_string")
    if not result[key].strip():
        raise Failed(f"{label}: empty")
    return result[key]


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


# Research steps (search.research): a query call, a literature search, a note call.

# Bounds on what a research step sends to its model calls.
DESCRIPTION_CHARS = 6000
CODE_CHARS = 3000
FEEDBACK_CHARS = 2000
QUERY_CHARS = 500
PAPERS = 10
PAPER_TEXT_CHARS = 800
RESULTS_BYTES = 16 * 1024**2
OUTPUT_CHARS = 4000
# How often a literature search checks whether the run was stopped elsewhere.
STATUS_CHECK = 1.0
PLACEHOLDERS = re.compile(r"\{(query|output|mode|timeout)\}")
QUERY_PROMPT = (
    "Progress has stalled on the task below. Write one literature search query: a short "
    "natural-language request (at most 300 characters) for published methods, bounds or "
    "results that could improve the current best candidate. No tools, scores of your own "
    'or evaluator calls. Return JSON {"query":"..."}.\n'
)
NOTE_PROMPT = (
    "Write a short research note (markdown, at most 300 words) for the agents improving "
    "the task below: which methods or results in these papers could improve the current "
    "best candidate, and how. Cite papers only as [n], with the numbers below, and cite "
    "nothing else. No tools, scores of your own or evaluator calls. "
    'Return JSON {"note":"markdown"}.\n'
)


def literature_service(command) -> str:
    """The ``raw.service`` of a literature search's usage record."""
    return (
        "asta-paper-finder" if Path(command[0]).name == "asta" else "literature-command"
    )


def literature_check(settings, timeout=30) -> dict:
    """Whether the literature command can run, without searching.

    The executable must be on ``PATH``. For Asta, ``asta auth status`` tells
    whether it is authenticated (``authenticated`` is None when it cannot tell).
    """
    from .proposers import headless

    executable = settings["command"][0]
    found = shutil.which(executable)
    record = {
        "command": settings["command"],
        "executable": found,
        "available": bool(found),
        "authenticated": None,
    }
    if not found or Path(executable).name != "asta":
        return record
    try:
        result = subprocess.run(
            [found, "auth", "status"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env=headless.strip_harness(os.environ),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        record["detail"] = f"asta auth status: {type(exc).__name__}"
        return record
    # Only the verdict is kept: the output names the account.
    output = result.stdout + result.stderr
    if result.returncode:
        record["detail"] = f"asta auth status exited {result.returncode}"
    elif "Not authenticated" in output or "Invalid" in output:
        record["authenticated"] = False
    elif "Valid" in output or "Authenticated" in output:
        record["authenticated"] = True
    return record


def _clip(value, limit):
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    return value[:limit] + " …" if len(value) > limit else value or None


def _query_prompt(store, state) -> str:
    from . import engine

    config = state["run"]["config"]
    description = (store.path / "task" / config["task"]["description"]).read_text()
    lines = [QUERY_PROMPT, "# Task", "", description[:DESCRIPTION_CHARS], ""]
    best = state["run"].get("best")
    if best:
        files = engine.candidate_files(store, best)
        code = "".join(
            f"## {path}\n{content.decode(errors='replace')}\n"
            for path, content in sorted(files.items())
        )
        if len(code) > CODE_CHARS:
            code = code[:CODE_CHARS] + "\n[code truncated]\n"
        lines += [
            "# Current best candidate",
            "",
            packets.assessment(
                state["candidates"][best], config, feedback_chars=FEEDBACK_CHARS
            ),
            "",
            "## Code (excerpt)",
            "",
            code,
        ]
    else:
        lines.append("No candidate is ranked yet.")
    return "\n".join(lines)


def _query(text) -> str:
    # One argument of the literature command; never one that reads as an option.
    query = " ".join(text.split()).lstrip("-").strip()[:QUERY_CHARS]
    if not query:
        raise Failed("malformed_research_query: empty")
    return query


def _papers(results) -> list[dict]:
    """The first ``PAPERS`` usable results: title, year, authors, venue, link, text."""
    papers = []
    for paper in results:
        if len(papers) >= PAPERS:
            break
        if not isinstance(paper, dict) or not _clip(paper.get("title"), 300):
            continue
        names = [
            author.get("name") if isinstance(author, dict) else author
            for author in paper.get("authors") or []
        ]
        names = [_clip(name, 80) for name in names if _clip(name, 80)]
        authors = ", ".join(names[:3]) + (" et al." if len(names) > 3 else "")
        corpus = paper.get("corpusId")
        text = None
        # Papers Asta may not show keep their citation, not their text.
        if paper.get("legalToShow", True) is not False:
            judgement = paper.get("relevanceJudgement") or {}
            snippets = [
                s.get("text")
                for s in paper.get("snippets") or []
                if isinstance(s, dict)
            ]
            text = next(
                (
                    candidate
                    for candidate in (
                        paper.get("abstract"),
                        judgement.get("relevanceSummary")
                        if isinstance(judgement, dict)
                        else None,
                        *snippets,
                    )
                    if isinstance(candidate, str) and candidate.strip()
                ),
                None,
            )
        papers.append(
            {
                "title": _clip(paper["title"], 300),
                "year": paper.get("year") if type(paper.get("year")) is int else None,
                "authors": authors or None,
                "venue": _clip(paper.get("venue"), 120),
                "link": _clip(paper.get("url"), 300)
                or (f"CorpusID:{corpus}" if type(corpus) is int else None),
                "text": _clip(text, PAPER_TEXT_CHARS),
            }
        )
    return papers


def _citation(number, paper) -> str:
    details = "; ".join(
        part
        for part in (
            str(paper["year"]) if paper["year"] else None,
            paper["authors"],
            paper["venue"],
            paper["link"],
        )
        if part
    )
    return f"[{number}] {paper['title']}" + (f" ({details})" if details else "")


def _note_prompt(store, state, query, papers) -> str:
    config = state["run"]["config"]
    description = (store.path / "task" / config["task"]["description"]).read_text()
    best = state["run"].get("best")
    lines = [
        NOTE_PROMPT,
        "# Task",
        "",
        description[: DESCRIPTION_CHARS // 2],
        "",
        "# Current best candidate",
        "",
        packets.assessment(
            state["candidates"][best], config, feedback_chars=FEEDBACK_CHARS // 2
        )
        if best
        else "No candidate is ranked yet.",
        "",
        "# Search query",
        "",
        query,
        "",
        "# Papers",
        "",
    ]
    for number, paper in enumerate(papers, 1):
        lines.append(_citation(number, paper))
        lines.append(paper["text"] or "(no abstract or snippet)")
        lines.append("")
    return "\n".join(lines)


class _Stopped:
    """Ends a literature search on the runner's interrupt, or when the run stops."""

    def __init__(self, store, cancel):
        self.store, self.cancel = store, cancel
        self.checked = time.monotonic()

    def is_set(self):
        if self.cancel is not None and self.cancel.is_set():
            return True
        if time.monotonic() - self.checked < STATUS_CHECK:
            return False
        self.checked = time.monotonic()
        return self.store.read()["run"]["status"] not in {"active", "draining"}


def literature(store, settings, query, step, cancel=None):
    """One recorded literature search: (attempt id, results), or ``Failed``.

    The attempt (kind ``literature``) records the command, its seconds, exit code
    and number of results, and one ``not_applicable`` usage record: the service
    reports no per-call price, so the call is effort, never unknown cost.
    """
    from .proposers import headless
    from .store import next_id, owner, process_start

    run = store.read()["run"]
    root = Path(run["work_root"]) / run["id"]
    root.mkdir(parents=True, exist_ok=True)
    seconds = max(1, round(duration(settings["timeout"])))
    service = literature_service(settings["command"])
    with tempfile.TemporaryDirectory(prefix="literature-", dir=root) as directory:
        workspace = Path(directory)
        filled = {
            "query": query,
            "output": str(workspace / "results.json"),
            "mode": settings["mode"],
            "timeout": str(seconds),
        }
        # One pass, so a query that contains a placeholder stays as it is.
        argv = [
            PLACEHOLDERS.sub(lambda match: filled[match[1]], argument)
            for argument in settings["command"]
        ]
        with store.tx("attempt_started", {"kind": "literature", "step": step}) as state:
            if state["run"]["status"] not in {"active", "draining"}:
                raise Failed("research_run_" + state["run"]["status"])
            aid = next_id(state, "a")
            state["attempts"][aid] = {
                "id": aid,
                "packet": None,
                "kind": "literature",
                "state": "running",
                "started": timestamp(),
                "owner": owner(),
                "process": None,
                "service": service,
                "command": argv,
                "research_step": step,
            }
        start = time.monotonic()
        outcome, code, results, raw = "cancelled", None, None, b""
        stdout = stderr = ""
        try:
            try:
                process = subprocess.Popen(
                    argv,
                    cwd=workspace,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                    env=headless.strip_harness(os.environ),
                    start_new_session=True,
                )
            except OSError as exc:
                outcome, stderr = "unavailable", str(exc)
            else:
                with store.tx("attempt_registered", {"attempt": aid}) as state:
                    state["attempts"][aid]["process"] = {
                        **owner(),
                        "pid": process.pid,
                        "start": process_start(process.pid),
                        "graceful": True,
                    }
                try:
                    stdout, stderr, ended = headless.wait(
                        process, seconds + headless.KILL_MARGIN, _Stopped(store, cancel)
                    )
                except BaseException:
                    headless._terminate(process)
                    raise
                code = None if ended else process.returncode
                outcome = ended or ("ok" if code == 0 else "failed")
            if outcome == "ok":
                try:
                    raw = read_regular(workspace, "results.json", RESULTS_BYTES)
                    results = loads(raw).get("results")
                except (OSError, EvolveError, AttributeError):
                    results = None
                if not isinstance(results, list):
                    outcome, results = "malformed_results", None
        finally:
            _finish_literature(
                store,
                aid,
                {
                    "outcome": outcome,
                    "exit_code": code,
                    "seconds": time.monotonic() - start,
                    "results": None if results is None else len(results),
                },
                {
                    "command.json": (dumps({"argv": argv}) + "\n").encode(),
                    "stdout.log": stdout[-OUTPUT_CHARS:].encode(),
                    "stderr.log": stderr[-OUTPUT_CHARS:].encode(),
                    **({"results.json": raw} if raw else {}),
                },
                service,
            )
    if outcome != "ok":
        raise Failed("literature_" + outcome, aid)
    return aid, results


def _finish_literature(store, aid, result, files, service):
    from .recovery import publication
    from .store import usage

    if store.read()["attempts"][aid]["state"] != "running":
        return
    record = {
        "schema": "universal-evolve/usage/1",
        "usage_status": "not_applicable",
        "raw": {"service": service, "calls": 1, "results": result["results"]},
    }
    with publication(store):
        publish_files(store.path / "attempts" / aid, files)
        with store.tx(
            "attempt_finished", {"attempt": aid, "outcome": result["outcome"]}
        ) as state:
            attempt = state["attempts"][aid]
            if attempt["state"] != "running":
                return
            identifiers = usage(state, [record], {"attempt": aid, "packet": None})
            attempt.update(
                state="finished",
                finished=timestamp(),
                outcome=result["outcome"],
                seconds=round(result["seconds"], 3),
                exit_code=result["exit_code"],
                results=result["results"],
                usage=identifiers,
                content_present=True,
            )


def _sources(query, papers, service, found) -> str:
    lines = [
        "",
        "## Sources",
        "",
        f"Query ({service}, {found} results): {query}",
        "",
        *(_citation(number, paper) for number, paper in enumerate(papers, 1)),
    ]
    return "\n".join(lines) + "\n"


def research(store, config, binary, cancel=None):
    """Run one research step when due (``search.research``); returns the note, or None.

    A query call writes a literature search query; the literature command finds
    papers; a note call turns them into a short note with citations, added with
    author ``research`` and linked to the step's attempts. Any failure is a
    ``research_failed`` event and the run carries on.
    """
    from . import engine

    state = store.read()
    if not research_due(state):
        return None
    run = state["run"]
    # Runs frozen before these keys existed take today's defaults.
    settings = {**RESEARCH_DEFAULTS, **run["config"]["search"]["research"]}
    step = (run.get("research") or {}).get("steps", 0) + 1
    with store.tx(
        "research_planned", {"step": step, "stagnation": run["stagnation"]}
    ) as current:
        current["run"]["research"] = {"steps": step, "episode": improvements(current)}
    proposer = route(config)
    attempts, stage = [], "query"
    try:
        aid = None
        try:
            aid, message = call(
                store, proposer, _query_prompt(store, state), binary, cancel
            )
            attempts.append(aid)
            query = _query(_reply(message, "query", "malformed_research_query"))
        except EvolveError as exc:
            failed(store, "research_query", exc, aid)
            raise
        stage = "literature"
        found, results = literature(store, settings, query, step, cancel)
        attempts.append(found)
        papers = _papers(results)
        if not papers:
            raise Failed("literature_no_results", found)
        stage, aid = "note", None
        try:
            aid, message = call(
                store,
                proposer,
                _note_prompt(store, store.read(), query, papers),
                binary,
                cancel,
            )
            attempts.append(aid)
            content = _reply(message, "note", "malformed_research_note").strip()
            content += "\n" + _sources(
                query, papers, literature_service(settings["command"]), len(results)
            )
            root = Path(run["work_root"]) / run["id"]
            with tempfile.NamedTemporaryFile(dir=root, suffix=".md") as file:
                file.write(content.encode())
                file.flush()
                return engine.note_add(
                    store,
                    Path(file.name),
                    author=RESEARCH_AUTHOR,
                    attempt=aid,
                    attempts=attempts,
                )
        except EvolveError as exc:
            failed(store, "research_note", exc, aid)
            raise
    except EvolveError as exc:
        made = getattr(exc, "attempt", None)
        if made and made not in attempts:
            attempts.append(made)
        with store.tx(
            "research_failed",
            {
                "step": step,
                "stage": stage,
                "reason": exc.reason[:500],
                "attempts": attempts,
            },
        ):
            pass
        return None
