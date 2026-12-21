import csv
import hashlib
import io
import platform

from . import __version__, objectives
from .engine import status
from .errors import EvolveError
from .formats import atomic_write, dumps
from .selection import ranked


def rows_csv(rows, *, spreadsheet_safe=False):
    rows = list(rows)
    if not rows:
        return ""
    stream = io.StringIO(newline="")
    columns = list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        values = []
        for column in columns:
            value = row.get(column)
            value = (
                dumps(value)
                if isinstance(value, (dict, list))
                else ""
                if value is None
                else str(value)
            )
            if spreadsheet_safe and value.startswith(("=", "+", "-", "@")):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
    return stream.getvalue()


def lineage(store, *, include_private=False):
    return [
        {
            key: value
            for key, value in candidate.items()
            if include_private or key != "private"
        }
        for candidate in store.read()["candidates"].values()
    ]


TOKEN_KEYS = (
    "input_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "output_tokens",
    "reasoning_tokens",
)


def _packet_usage(records):
    empty_components = dict.fromkeys(TOKEN_KEYS)
    if not records:
        return None, None, empty_components, None, None, {}
    statuses = {r.get("usage_status") for r in records}
    if statuses == {"not_applicable"}:
        return "not_applicable", None, empty_components, None, None, {}
    if "missing" in statuses:
        usage_status = "missing"
    elif "reported" in statuses:
        usage_status = "reported"
    else:
        usage_status = next(iter(statuses))
    reported = [r for r in records if r.get("usage_status") == "reported"]
    if not reported or usage_status != "reported":
        return usage_status, None, empty_components, None, None, {}

    components = {
        key: sum(r[key] for r in reported)
        if all(r.get(key) is not None for r in reported)
        else None
        for key in TOKEN_KEYS
    }
    raw_totals = [
        r.get("raw", {}).get("totalTokens") if isinstance(r.get("raw"), dict) else None
        for r in reported
    ]
    if all(type(v) is int for v in raw_totals):
        tokens = sum(raw_totals)
    elif all(components[key] is not None for key in TOKEN_KEYS):
        tokens = sum(components.values())
    else:
        tokens = None

    by_basis = {}
    for record in reported:
        basis = record.get("cost_basis") or "unknown"
        by_basis.setdefault(basis, []).append(record.get("cost"))
    cost_by_basis = {
        basis: sum(values) if all(v is not None for v in values) else None
        for basis, values in sorted(by_basis.items())
    }
    if len(cost_by_basis) == 1:
        sole_basis, sole_cost = next(iter(cost_by_basis.items()))
        if sole_basis != "unknown" and sole_cost is not None:
            cost, cost_basis = sole_cost, sole_basis
        else:
            cost, cost_basis = None, None
    else:
        cost, cost_basis = None, None
    return usage_status, tokens, components, cost, cost_basis, cost_by_basis


def packets(store, *, include_private=False, include_auxiliary=False):
    """One row per issued packet, left-joined with candidate and attempt usage.

    Unlike ``lineage`` (candidate rows only), this includes proposals that
    failed before candidate creation (``parse_failed``, ``out_of_region``,
    ``unsafe_response``, ``lease_expired``, ``abandoned``, ``cancelled``).
    With ``include_auxiliary=True``, also appends non-packet auxiliary attempts
    (research steps, periodic notes, diverse seeds) and unattached usage
    records (evaluator model calls, note usage) so costs reconcile 100% with
    ``run.json.usage.cost_by_basis``.
    """
    state = store.read()
    candidates = state["candidates"]
    import_attempts_known = (state["run"].get("funnel_import") or {}).get(
        "physical_proposer_attempts"
    ) is not None
    attempts_by_packet = {}
    auxiliary_attempts = []
    for attempt in state["attempts"].values():
        pid = attempt.get("packet")
        if pid:
            attempts_by_packet.setdefault(pid, []).append(attempt)
        else:
            auxiliary_attempts.append(attempt)
    usage_by_packet = {}
    usage_by_attempt = {}
    other_usage = []
    for record in state["usage"].values():
        source = record.get("source") or {}
        pid = source.get("packet")
        aid = source.get("attempt")
        if pid:
            usage_by_packet.setdefault(pid, []).append(record)
        elif aid:
            usage_by_attempt.setdefault(aid, []).append(record)
        else:
            other_usage.append(record)
    rows = []
    for packet in state["packets"].values():
        pid = packet["id"]
        cid = packet.get("candidate")
        candidate = candidates.get(cid) if cid else None
        packet_attempts = attempts_by_packet.get(pid, [])
        proposer = (
            (candidate.get("proposer") if candidate else None)
            or (packet_attempts[-1].get("proposer") if packet_attempts else None)
            or packet.get("proposer")
            or {}
        )
        (
            usage_status,
            tokens,
            components,
            cost,
            cost_basis,
            cost_by_basis,
        ) = _packet_usage(usage_by_packet.get(pid, []))
        managed = bool(packet.get("managed", False))
        if managed or packet.get("operator") == "inject":
            attempts = packet.get("attempts")
        elif packet.get("import"):
            attempts = packet.get("attempts") if import_attempts_known else None
        else:
            # In-session physical proposer attempts are unknown unless managed.
            attempts = None
        diff = (candidate or {}).get("diff") or {}
        row = {
            "row_kind": "packet",
            "packet_id": pid,
            "attempt_id": None,
            "created": packet.get("created"),
            "finished": packet.get("finished"),
            "operator": packet.get("operator"),
            "island": packet.get("island"),
            "parents": packet.get("parents", []),
            "mode": packet.get("mode"),
            "state": packet.get("state"),
            "packet_outcome": packet.get("outcome"),
            "packet_outcome_reason": packet.get("outcome_reason"),
            "improved_best": packet.get("improved_best"),
            "managed": managed,
            "attempts": attempts,
            "proposer_agent": proposer.get("agent"),
            "proposer_model": proposer.get("model"),
            "proposer_mode": proposer.get("mode"),
            "proposer_profile": proposer.get("profile"),
            "usage_status": usage_status,
            "proposer_tokens": tokens,
            **components,
            "proposer_cost": cost,
            "proposer_cost_basis": cost_basis,
            "proposer_cost_by_basis": cost_by_basis,
            "candidate_id": cid,
            "origin": candidate.get("origin") if candidate else None,
            "generation": candidate.get("generation") if candidate else None,
            "candidate_outcome": candidate.get("outcome") if candidate else None,
            "candidate_outcome_reason": (
                candidate.get("outcome_reason") if candidate else None
            ),
            "valid": candidate.get("valid") if candidate else None,
            "score": candidate.get("score") if candidate else None,
            "fitness": candidate.get("fitness") if candidate else None,
            "screened_at": candidate.get("screened_at") if candidate else None,
            "duplicate_of": candidate.get("duplicate_of") if candidate else None,
            "functional_duplicate_of": (
                candidate.get("functional_duplicate_of") if candidate else None
            ),
            "restored_outside_regions": (
                candidate.get("restored_outside_regions") if candidate else None
            ),
            "diff_files": diff.get("files"),
            "diff_added": diff.get("added"),
            "diff_removed": diff.get("removed"),
            "eval_launches": candidate.get("eval_launches") if candidate else None,
            "eval_seconds": candidate.get("eval_seconds") if candidate else None,
            "admitted_island": candidate.get("admitted_island") if candidate else None,
        }
        if include_private:
            row["private"] = candidate.get("private") if candidate else None
        rows.append(row)
    if include_auxiliary:
        base_blank = {
            "packet_id": None,
            "island": None,
            "parents": [],
            "mode": None,
            "improved_best": None,
            "managed": True,
            "candidate_id": None,
            "origin": None,
            "generation": None,
            "candidate_outcome": None,
            "candidate_outcome_reason": None,
            "valid": None,
            "score": None,
            "fitness": None,
            "screened_at": None,
            "duplicate_of": None,
            "functional_duplicate_of": None,
            "restored_outside_regions": None,
            "diff_files": None,
            "diff_added": None,
            "diff_removed": None,
            "eval_launches": None,
            "eval_seconds": None,
            "admitted_island": None,
        }
        if include_private:
            base_blank["private"] = None
        for attempt in auxiliary_attempts:
            aid = attempt["id"]
            proposer = attempt.get("proposer") or {}
            (
                usage_status,
                tokens,
                components,
                cost,
                cost_basis,
                cost_by_basis,
            ) = _packet_usage(usage_by_attempt.get(aid, []))
            rows.append(
                {
                    **base_blank,
                    "row_kind": attempt.get("kind") or "auxiliary",
                    "attempt_id": aid,
                    "created": attempt.get("started"),
                    "finished": attempt.get("finished"),
                    "operator": attempt.get("purpose") or attempt.get("kind"),
                    "mode": proposer.get("mode"),
                    "state": attempt.get("state"),
                    "packet_outcome": attempt.get("outcome"),
                    "packet_outcome_reason": attempt.get("error"),
                    "attempts": 1,
                    "proposer_agent": proposer.get("agent"),
                    "proposer_model": proposer.get("model"),
                    "proposer_mode": proposer.get("mode"),
                    "proposer_profile": proposer.get("profile"),
                    "usage_status": usage_status,
                    "proposer_tokens": tokens,
                    **components,
                    "proposer_cost": cost,
                    "proposer_cost_basis": cost_basis,
                    "proposer_cost_by_basis": cost_by_basis,
                }
            )
        for record in other_usage:
            source = record.get("source") or {}
            kind = (
                "evaluator_usage"
                if "launch" in source or "engine_evaluation" in source
                else "note_usage"
                if "note" in source
                else "other_usage"
            )
            (
                usage_status,
                tokens,
                components,
                cost,
                cost_basis,
                cost_by_basis,
            ) = _packet_usage([record])
            rows.append(
                {
                    **base_blank,
                    "row_kind": kind,
                    "attempt_id": record.get("id"),
                    "created": record.get("recorded"),
                    "finished": record.get("recorded"),
                    "operator": kind,
                    "state": "recorded",
                    "packet_outcome": usage_status,
                    "packet_outcome_reason": None,
                    "managed": False,
                    "attempts": None,
                    "proposer_agent": record.get("provider"),
                    "proposer_model": record.get("model"),
                    "proposer_mode": None,
                    "proposer_profile": None,
                    "usage_status": usage_status,
                    "proposer_tokens": tokens,
                    **components,
                    "proposer_cost": cost,
                    "proposer_cost_basis": cost_basis,
                    "proposer_cost_by_basis": cost_by_basis,
                }
            )
    return rows


def best_so_far(store) -> list[dict]:
    """The development curve in commit order: one point per evaluated candidate."""
    state = store.read()
    candidates, points, best = state["candidates"], [], None
    for event in store.events():
        if event["type"] != "candidate_outcome":
            continue
        candidate = candidates.get(event["data"].get("candidate"))
        if candidate is None:
            continue
        fitness = candidate.get("fitness")
        improved = fitness is not None and (best is None or fitness > best["fitness"])
        if improved:
            best = candidate
        points.append(
            {
                "evaluated": len(points) + 1,
                "seq": event["seq"],
                "candidate": candidate["id"],
                "fitness": fitness,
                "best_candidate": best["id"] if best else None,
                "best_score": best["score"] if best else None,
                "improved": improved,
            }
        )
    return points


def extreme_instances(candidate: dict, objective: str, count=5):
    """The candidate's best and worst instances, by the task's direction."""
    instances = [i for i in candidate.get("instances") or [] if i.get("valid")]
    ordered = sorted(
        instances, key=lambda i: i["score"], reverse=objective == "maximize"
    )
    if len(ordered) <= 2 * count:
        return ordered, []
    return ordered[:count], ordered[-count:]


def provenance(state) -> dict:
    run = state["run"]
    config = run["config"]
    candidates = list(state["candidates"].values())
    launches = [
        launch for launch in state["launches"].values() if launch.get("seconds")
    ]
    seconds = sorted(launch["seconds"] for launch in launches)
    return {
        "engine": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "created": run.get("created"),
        "evaluation_identity": run.get("evaluation_identity"),
        "profile": config["evaluation"]["profile"],
        "runtime": config["evaluation"].get("runtime") or "host",
        "container_image": config["evaluate"].get("container", {}).get("image"),
        "environment": config["evaluation"].get("environment"),
        "launches": len(state["launches"]),
        "launch_seconds_total": round(sum(seconds), 3),
        "launch_seconds_median": round(seconds[len(seconds) // 2], 3)
        if seconds
        else None,
        "evaluation_seconds_total": round(
            sum(c.get("eval_seconds", 0) for c in candidates), 3
        ),
    }


def plot(points, path):
    try:
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import pyplot
    except ImportError as exc:
        raise EvolveError(
            "plot_requires_matplotlib: pip install 'universal-evolve[plot]'", 2
        ) from exc
    figure, axis = pyplot.subplots(figsize=(6, 4))
    shown = [p for p in points if p["best_score"] is not None]
    axis.step(
        [p["evaluated"] for p in shown], [p["best_score"] for p in shown], where="post"
    )
    axis.set_xlabel("Candidates evaluated (commit order)")
    axis.set_ylabel("Best development score so far")
    axis.grid(alpha=0.3)
    figure.tight_layout()
    figure.savefig(path, dpi=120)
    pyplot.close(figure)


def report(store, *, with_plot=False):
    state, overview = store.read(), status(store)
    run = state["run"]
    config = run["config"]
    spec = config.get("final")
    objective = objectives.instance_direction(config)
    instance_basis = (
        f"{objective}, the direction of the primary objective `{objectives.primary(config)['name']}`"
        if config.get("objectives")
        else objective
    )
    best = ranked(state["candidates"].values())
    points = best_so_far(store)
    lines = [
        f"# {config['task']['name']}",
        "",
        f"Run: `{run['id']}`; state: **{run['status']}**.",
        f"Integrity: **{run['integrity']}**; proposer: **{run['profiles']['proposer']}**.",
        "Proposer profiles in issued packets: "
        + ", ".join(overview["proposer_profiles_used"])
        + ".",
        f"Final kind: **{spec['kind'] if spec else 'none'}**.",
        "",
        "## Limits and trust",
        "",
        *["- " + item for item in overview["limitations"]],
        *["- **Warning:** " + item for item in overview["warnings"]],
        "",
        "Cost is an observed-cost stop threshold, not a hard spending cap.",
        "Unknown usage stays unknown; a subscription estimate is not a charge.",
        "",
        "## Funnel",
        "",
        "```json",
        dumps(overview["funnel"]),
        "```",
        "",
        "## Best development candidates",
        "",
        "| Candidate | Score | Fitness | Verified |",
        "|---|---:|---:|---|",
    ]
    for candidate in best[:10]:
        verified = candidate.get("verified")
        lines.append(
            f"| {candidate['id']} | {candidate['score']} | {candidate['fitness']} | {verified['outcome'] if verified else 'not verified'} |"
        )
    if best:
        candidate = best[0]
        seeds = [c for c in state["candidates"].values() if c["origin"] == "seed"]
        lines += [
            "",
            f"Seed score(s): {', '.join(str(c['score']) for c in seeds)}.",
            "",
            "### Best summary",
            "",
            candidate["summary"],
        ]
        strongest, weakest = extreme_instances(candidate, objective)
        if strongest:
            lines += [
                "",
                f"### Instances of {candidate['id']} ({instance_basis})",
                "",
                "| Instance | Score | Rank |",
                "|---|---:|---|",
                *[f"| {i['id']} | {i['score']} | best |" for i in strongest],
                *[f"| {i['id']} | {i['score']} | worst |" for i in weakest],
            ]
    lines += [
        "",
        "## Final / independent verification (development ranking unchanged)",
        "",
        "```json",
        dumps(list(state["finals"].values())),
        "```",
        "",
        "## Products",
        "",
        "```json",
        dumps(list(state["products"].values())),
        "```",
        "",
        "## Cost bases",
        "",
        "```json",
        dumps(overview["usage"]),
        "```",
        "",
        "## Best-so-far development curve (commit order)",
        "",
        f"{len(points)} candidates evaluated. Rows are the evaluations that improved the best.",
        "",
        "| Evaluated | Candidate | Best score so far |",
        "|---:|---|---:|",
        *[
            f"| {p['evaluated']} | {p['candidate']} | {p['best_score']} |"
            for p in points
            if p["improved"]
        ],
        "",
        "## Timing and environment",
        "",
        "Timing depends on the host; compare timings only within one host.",
        "",
        "```json",
        dumps(provenance(state)),
        "```",
    ]
    if config.get("objectives"):
        lines += [
            "",
            "## Pareto front",
            "",
            f"Hypervolume (normalized, reference 0): {overview['hypervolume']}",
            "",
            "| Candidate | Combined score | Raw objectives | Clipped |",
            "|---|---:|---|---|",
        ]
        for cid in run.get("front", []):
            c = state["candidates"][cid]
            lines.append(
                f"| {cid} | {c['score']} | `{dumps(c['objectives'])}` | {', '.join(c['clipped'])} |"
            )
        projections = [
            {
                "x": x["name"],
                "y": y["name"],
                "points": [
                    {
                        "candidate": cid,
                        "x": state["candidates"][cid]["normalized"][x["name"]],
                        "y": state["candidates"][cid]["normalized"][y["name"]],
                    }
                    for cid in run.get("front", [])
                ],
            }
            for i, x in enumerate(config["objectives"])
            for y in config["objectives"][i + 1 :]
        ]
        atomic_write(
            store.path / "front.json",
            dumps({"hypervolume": overview["hypervolume"], "projections": projections})
            + "\n",
        )
    atomic_write(store.path / "report.md", "\n".join(lines) + "\n")
    atomic_write(store.path / "curve.json", dumps(points) + "\n")
    atomic_write(
        store.path / "index.md",
        "# Evolution run\n\n[Report](report.md) · [Run record](run.json) · [Lineage](candidates.jsonl)\n",
    )
    names = [
        "report.md",
        "curve.json",
        "index.md",
        "run.json",
        "candidates.jsonl",
        "events.jsonl",
        "products.jsonl",
    ]
    result = {"report": str(store.path / "report.md")}
    if config.get("objectives"):
        names.append("front.json")
    if with_plot:
        plot(points, store.path / "best-so-far.png")
        names.append("best-so-far.png")
        result["plot"] = str(store.path / "best-so-far.png")
    manifest = {
        "schema": "universal-evolve/manifest/1",
        "run": run["id"],
        "files": {
            name: hashlib.sha256((store.path / name).read_bytes()).hexdigest()
            for name in names
        },
    }
    atomic_write(store.path / "manifest.json", dumps(manifest) + "\n")
    result["manifest"] = str(store.path / "manifest.json")
    return result
