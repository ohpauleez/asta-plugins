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
