"""Thin Click interface. Every implemented command accepts --json."""

import platform
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import click

from . import __version__, engine, finalize, report, schemas, templates, validation
from .errors import EvolveError
from .formats import dumps, duration, loads, publish_files
from .projector import sync
from .recovery import open_run, recover


class Command(click.Command):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not any(p.name == "json_output" for p in self.params):
            self.params.append(
                click.Option(
                    ["--json", "json_output"],
                    is_flag=True,
                    expose_value=False,
                    help="Machine-readable output and errors.",
                )
            )


class Group(click.Group):
    command_class = Command

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.params.append(
            click.Option(
                ["--json", "json_output"],
                is_flag=True,
                expose_value=False,
                help="Machine-readable output and errors.",
            )
        )

    def main(self, args=None, *, standalone_mode=True, **kwargs):
        arguments = list(sys.argv[1:] if args is None else args)
        try:
            result = super().main(arguments, standalone_mode=False, **kwargs)
            if standalone_mode and type(result) is int and result:
                raise SystemExit(result)
            if standalone_mode:
                return result
            return result
        except (EvolveError, click.ClickException, OSError) as exc:
            code = (
                exc.code
                if isinstance(exc, EvolveError)
                else exc.exit_code
                if isinstance(exc, click.ClickException)
                else 1
            )
            reason = exc.reason if isinstance(exc, EvolveError) else str(exc)
            if "--json" in arguments:
                click.echo(dumps({"code": code, "reason": reason}))
            else:
                click.echo("Error: " + reason, err=True)
            if standalone_mode:
                raise SystemExit(code) from exc
            raise
        except Exception as exc:
            if "--json" in arguments:
                click.echo(
                    dumps(
                        {
                            "code": 1,
                            "reason": f"unexpected_error: {type(exc).__name__}: {exc}",
                        }
                    )
                )
            else:
                click.echo(f"Unexpected error: {exc}", err=True)
            if standalone_mode:
                raise SystemExit(1) from exc
            raise


def emit(value):
    click.echo(dumps(value))


@contextmanager
def run_store(path):
    store = open_run(path)
    try:
        yield store
    finally:
        store.close()


@click.group(cls=Group)
@click.version_option(__version__, prog_name="universal-evolve")
def cli():
    """Evaluator-owned evolutionary search (Phase-0 development build)."""


@cli.command("schema")
@click.argument("kind", type=click.Choice(sorted(schemas.REGISTRY)))
@click.option("--example", is_flag=True, help="Print a valid example document instead.")
def schema_command(kind, example):
    """Print a self-contained, versioned JSON Schema, or an example of the kind."""
    emit(schemas.example(kind) if example else schemas.schema(kind))


@cli.command()
@click.argument("directory", type=click.Path(path_type=Path))
@click.option(
    "--template",
    type=click.Choice(["python-function", "external", "prompt", "model-discovery"]),
    default="python-function",
)
@click.option("--language")
def init(directory, template, language):
    """Create a synthetic example task and negative control."""
    emit(templates.init(directory, template=template, language=language))


@cli.command()
@click.argument("task", type=click.Path(path_type=Path, exists=True))
@click.option("--negative", multiple=True, type=click.Path(path_type=Path, exists=True))
@click.option("--trap", multiple=True, help="LABEL=DIRECTORY")
@click.option("--repeats", type=click.IntRange(1), default=1)
@click.option("--max-launches", type=click.IntRange(1), default=100)
@click.option("--profile", type=click.Choice(["cooperative", "contained"]))
@click.option("--adversarial", is_flag=True)
def validate(task, negative, trap, repeats, max_launches, profile, adversarial):
    """Validate seeds and controls without consuming any run budget."""
    traps = []
    for item in trap:
        if "=" not in item:
            raise EvolveError("trap_requires_label_equals_directory", 2)
        label, path = item.split("=", 1)
        if not label:
            raise EvolveError("trap_label_required", 2)
        traps.append((label, Path(path)))
    result = validation.validate(
        task,
        negatives=negative,
        traps=traps,
        repeats=repeats,
        max_launches=max_launches,
        overrides=(f'evaluation.profile="{profile}"',) if profile else (),
        adversarial=adversarial,
    )
    emit(result)
    if not result["passed"]:
        raise click.exceptions.Exit(3)


@cli.command()
@click.argument("task", type=click.Path(path_type=Path, exists=True))
@click.option("--run", "destination", type=click.Path(path_type=Path))
@click.option("--rng-seed", type=click.IntRange(0, 2**53), default=0)
@click.option(
    "--seed-candidate", multiple=True, type=click.Path(path_type=Path, exists=True)
)
@click.option("--set", "overrides", multiple=True)
@click.option("--evaluation-profile", type=click.Choice(["cooperative", "contained"]))
@click.option("--runtime", type=click.Choice(["bwrap", "podman", "docker"]))
@click.option("--work-root", type=click.Path(path_type=Path))
@click.option("--allow-project-work-root", is_flag=True)
def start(
    task,
    destination,
    rng_seed,
    seed_candidate,
    overrides,
    evaluation_profile,
    runtime,
    work_root,
    allow_project_work_root,
):
    """Freeze a task and evaluate every seed."""
    overrides = list(overrides)
    for key, value in (("profile", evaluation_profile), ("runtime", runtime)):
        if value:
            overrides.append(f'evaluation.{key}="{value}"')
    result = engine.start(
        task,
        destination,
        rng_seed=rng_seed,
        work_root=work_root,
        overrides=tuple(overrides),
        seed_candidates=seed_candidate,
        allow_project_work_root=allow_project_work_root,
    )
    if result.get("stop_reason") == "seed_error":
        result.update(code=5, reason="seed_error")
    emit(result)
    if result.get("stop_reason") == "seed_error":
        raise click.exceptions.Exit(5)


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--n", type=click.IntRange(1), default=1)
@click.option("--mode", type=click.Choice(["files", "message"]), default="files")
def ask(run, n, mode):
    """Issue leased proposal packets in isolated workspaces."""
    with run_store(run) as store:
        results = []
        for _ in range(n):
            try:
                results.append(engine.ask(store, mode=mode))
            except EvolveError as exc:
                if not results:
                    raise
                emit(
                    {
                        "packets": results,
                        "unfilled": {"code": exc.code, "reason": exc.reason},
                    }
                )
                return
        emit({"packets": results})


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.argument("packet")
@click.option("--message-file", type=click.Path(path_type=Path, exists=True))
@click.option("--usage", "usage_file", type=click.Path(path_type=Path, exists=True))
@click.option("--proposer", help="Proposer metadata JSON; never a score.")
@click.option("--no-wait", is_flag=True)
def tell(run, packet, message_file, usage_file, proposer, no_wait):
    """Submit a packet; only engine launches can supply scores."""
    metadata = loads(proposer) if proposer else None
    if metadata is not None and (
        not isinstance(metadata, dict)
        or set(metadata)
        - {"kind", "agent", "model", "effort", "mode", "harness_version"}
    ):
        raise EvolveError("invalid_proposer_metadata")
    with run_store(run) as store:
        emit(
            engine.tell(
                store,
                packet,
                message=message_file.read_bytes() if message_file else None,
                usage_record=loads(usage_file.read_bytes()) if usage_file else None,
                proposer=metadata,
                no_wait=no_wait,
            )
        )


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.argument("directory", type=click.Path(path_type=Path, exists=True))
@click.option("--island", type=click.IntRange(0))
@click.option("--note-file", type=click.Path(path_type=Path, exists=True))
@click.option("--no-wait", is_flag=True)
def inject(run, directory, island, note_file, no_wait):
    """Evaluate an external candidate, consuming one logical proposal."""
    with run_store(run) as store:
        emit(
            engine.inject(
                store, directory, island=island, note_file=note_file, no_wait=no_wait
            )
        )


@cli.group(cls=Group)
def note():
    """Immutable, hashed research context (never evaluator input)."""


@note.command("add")
@click.argument("run", type=click.Path(path_type=Path))
@click.argument("file", type=click.Path(path_type=Path, exists=True))
@click.option("--author", default="operator")
@click.option("--usage", "usage_file", type=click.Path(path_type=Path, exists=True))
def note_add(run, file, author, usage_file):
    with run_store(run) as store:
        emit(
            engine.note_add(
                store,
                file,
                author=author,
                usage_record=loads(usage_file.read_bytes()) if usage_file else None,
            )
        )


@note.command("list")
@click.argument("run", type=click.Path(path_type=Path))
def note_list(run):
    with run_store(run) as store:
        emit(list(store.read()["notes"].values()))


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.argument("packet")
@click.option("--by", default="30m")
def renew(run, packet, by):
    with run_store(run) as store:
        emit(engine.renew(store, packet, by))


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.argument("packet")
def abandon(run, packet):
    with run_store(run) as store:
        emit(engine.abandon(store, packet))


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--follow", is_flag=True)
@click.option("--workers", type=click.IntRange(1), default=1)
def work(run, follow, workers):
    """Evaluate unowned claims, with store-wide worker accounting.

    With --workers N, N processes share the work; launches still never exceed
    evaluate.workers across all of them.
    """
    import subprocess

    helpers = [
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "universal_evolve.cli",
                "work",
                str(run),
                *(["--follow"] if follow else []),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        for _ in range(workers - 1)
    ]
    processed = []
    try:
        with run_store(run) as store:
            while True:
                processed += engine.work(store)["processed"]
                if not follow or store.read()["run"]["status"] in {
                    "stopped",
                    "sealed",
                    "failed",
                }:
                    break
                time.sleep(0.5)
                recover(store)
    finally:
        for helper in helpers:
            output, _ = helper.communicate()
            for line in output.splitlines():
                try:
                    processed += loads(line).get("processed", [])
                except EvolveError:
                    continue
    emit({"processed": sorted(set(processed)), "workers": workers})


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--wait", is_flag=True)
def stop(run, wait):
    with run_store(run) as store:
        result = engine.stop(store)
        while wait and result["status"] == "stopping":
            time.sleep(0.1)
            recover(store)
            result = engine.status(store)
        sync(store)
        emit(result)


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--proposals")
@click.option("--evaluations")
@click.option("--wall")
@click.option("--cost-usd", type=click.FloatRange(min=0))
def extend(run, proposals, evaluations, wall, cost_usd):
    with run_store(run) as store:
        budget = store.read()["run"]["config"]["budget"]
        changes = {}
        for key, value in (("proposals", proposals), ("evaluations", evaluations)):
            if value is not None:
                try:
                    changes[key] = (
                        budget[key] + int(value)
                        if value.startswith("+")
                        else int(value)
                    )
                except ValueError as exc:
                    raise EvolveError("invalid_limit", 2) from exc
        if wall:
            seconds = (
                duration(budget["wall"]) + duration(wall[1:])
                if wall.startswith("+")
                else duration(wall)
            )
            changes["wall"] = f"{round(seconds * 1000)}ms"
        if cost_usd is not None:
            changes["cost_usd"] = cost_usd
        emit(engine.extend(store, changes))


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--brief", is_flag=True)
def status(run, brief):
    with run_store(run) as store:
        result = engine.status(store)
        emit(
            {
                key: result[key]
                for key in (
                    "id",
                    "status",
                    "stop_reason",
                    "best",
                    "budgets",
                    "integrity",
                    "stagnation",
                    "research_due",
                    "pending_evaluations",
                )
            }
            if brief
            else result
        )


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--k", type=click.IntRange(1), default=1)
@click.option("--out", type=click.Path(path_type=Path))
def best(run, k, out):
    with run_store(run) as store:
        candidates = engine.selection.ranked(report.lineage(store))[:k]
        if out:
            if len(candidates) != 1:
                raise EvolveError("best_out_requires_exactly_one_candidate")
            publish_files(out, engine.candidate_files(store, candidates[0]["id"]))
        emit(candidates)


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option(
    "--format", "format_", type=click.Choice(["jsonl", "csv"]), default="jsonl"
)
@click.option("--include-private", is_flag=True)
@click.option("--spreadsheet-safe", is_flag=True)
def lineage(run, format_, include_private, spreadsheet_safe):
    with run_store(run) as store:
        rows = report.lineage(store, include_private=include_private)
        click.echo(
            report.rows_csv(rows, spreadsheet_safe=spreadsheet_safe)
            if format_ == "csv"
            else "".join(dumps(row) + "\n" for row in rows),
            nl=False,
        )


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--key", default="")
@click.option(
    "--format", "format_", type=click.Choice(["jsonl", "csv"]), default="jsonl"
)
def products(run, key, format_):
    with run_store(run) as store:
        rows = [
            p for p in store.read()["products"].values() if p["key"].startswith(key)
        ]
        click.echo(
            report.rows_csv(rows)
            if format_ == "csv"
            else "".join(dumps(row) + "\n" for row in rows),
            nl=False,
        )


@cli.command("finalize")
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--k", type=click.IntRange(1), default=1)
def finalize_command(run, k):
    """Seal first, then assess; never changes the development ranking."""
    with run_store(run) as store:
        result = finalize.assess(store, seal=True, k=k)
        emit(result)
        if result["status"] == "no_ranked_candidates":
            raise click.exceptions.Exit(3)


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--k", type=click.IntRange(1), default=1)
@click.option("--candidate", multiple=True)
@click.option("--products", "use_products", is_flag=True)
def verify(run, k, candidate, use_products):
    """Independent re-verification, only for final.kind=verify."""
    with run_store(run) as store:
        emit(finalize.assess(store, k=k, candidates=candidate, products=use_products))


@cli.command()
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--run", "destination", type=click.Path(path_type=Path), required=True)
@click.option("--k", type=click.IntRange(1), default=1)
@click.option("--rng-seed", type=click.IntRange(0, 2**53))
def fork(run, destination, k, rng_seed):
    with run_store(run) as store:
        emit(finalize.fork(store, destination, k=k, rng_seed=rng_seed))


@cli.command("report")
@click.argument("run", type=click.Path(path_type=Path))
@click.option(
    "--plot",
    "with_plot",
    is_flag=True,
    help="Also draw best-so-far.png (needs matplotlib).",
)
def report_command(run, with_plot):
    """Write report.md, curve.json and a manifest of the run's public record."""
    with run_store(run) as store:
        emit(report.report(store, with_plot=with_plot))


@cli.group(cls=Group)
def record():
    """Repair the open record from authoritative committed events."""


@record.command("sync")
@click.argument("run", type=click.Path(path_type=Path))
@click.option("--rebuild", is_flag=True)
def record_sync(run, rebuild):
    with run_store(run) as store:
        sync(store, rebuild=rebuild)
        emit(engine.status(store))


@cli.command("eval-once")
@click.argument("task", type=click.Path(path_type=Path, exists=True))
@click.argument("candidate", type=click.Path(path_type=Path, exists=True))
@click.option("--out", type=click.Path(path_type=Path), required=True)
@click.option("--set", "overrides", multiple=True)
@click.option(
    "--restore-protected",
    is_flag=True,
    help="Restore (or reject) edits outside the editable regions, as tell does.",
)
@click.option("--expect-identity", help="Refuse with exit 6 under any other identity.")
def eval_once(task, candidate, out, overrides, restore_protected, expect_identity):
    """Run the full development plan for one candidate, without a run."""
    emit(
        validation.eval_once(
            task,
            candidate,
            out,
            overrides=overrides,
            protect=restore_protected,
            expect_identity=expect_identity,
        )
    )


@cli.command("export")
@click.argument("task", type=click.Path(path_type=Path, exists=True))
@click.option("--to", "engine_name", type=click.Choice(["openevolve"]), required=True)
@click.option("--out", type=click.Path(path_type=Path), required=True)
@click.option(
    "--llm",
    type=click.Choice(
        ["headless", "claude_code", "copilot_cli", "codex_app_server", "openai"]
    ),
    default="headless",
    show_default=True,
)
@click.option("--agent", default="opencode", show_default=True, help="Headless agent")
@click.option("--model", default="")
@click.option("--effort", default="")
@click.option(
    "--billing",
    type=click.Choice(["subscription", "api", "auto"]),
    default="subscription",
)
@click.option("--profile", type=click.Choice(["cooperative", "contained"]))
@click.option("--rng-seed", type=click.IntRange(0, 2**31 - 1), default=0)
@click.option("--set", "overrides", multiple=True)
def export_command(
    task,
    engine_name,
    out,
    llm,
    agent,
    model,
    effort,
    billing,
    profile,
    rng_seed,
    overrides,
):
    """Write a directory another engine can run (plan §10.2). Exit 3 if unsupported."""
    from .compat import openevolve

    emit(
        openevolve.export(
            task,
            out,
            llm=llm,
            agent=agent,
            model=model,
            effort=effort,
            billing=billing,
            profile=profile,
            overrides=overrides,
            rng_seed=rng_seed,
        )
    )


@cli.command("import")
@click.option("--from", "engine_name", type=click.Choice(["openevolve"]), required=True)
@click.argument("directory", type=click.Path(path_type=Path, exists=True))
@click.option("--run", "destination", type=click.Path(path_type=Path), required=True)
@click.option("--task", type=click.Path(path_type=Path, exists=True))
def import_command(engine_name, directory, destination, task):
    """Turn an exported engine's output into a run record (plan §10.4)."""
    from .compat import openevolve

    result = openevolve.import_run(directory, destination, task=task)
    emit(
        {
            key: result[key]
            for key in (
                "run",
                "status",
                "record_level",
                "history_complete",
                "history_incomplete_reasons",
                "iterations",
                "unresolved_parents",
                "evaluation_mismatches",
                "best",
            )
            if key in result
        }
    )


@cli.group(cls=Group)
def bridge():
    """Answer another engine's LLM requests through Headless."""


@bridge.command("openevolve")
@click.argument("output", type=click.Path(path_type=Path))
@click.option("--export", "export_dir", type=click.Path(path_type=Path, exists=True))
@click.option("--agent")
@click.option("--model")
@click.option("--effort")
@click.option("--profile", type=click.Choice(["cooperative", "contained"]))
@click.option("--billing", type=click.Choice(["subscription", "api", "auto"]))
@click.option("--timeout", help="Per attempt, as a duration (default 15m)")
@click.option("--concurrency", type=click.IntRange(1))
@click.option("--attempts", type=click.IntRange(1), help="Attempts per request")
@click.option("--max-prompt-bytes", type=click.IntRange(0))
@click.option(
    "--cost-usd",
    type=click.FloatRange(min=0),
    help="Stop spending at this observed cost",
)
@click.option(
    "--cost-bases", help="Comma-separated bases that count towards --cost-usd"
)
@click.option("--pid", type=int, help="Exit when this process exits")
@click.option("--idle", default="30m", show_default=True)
@click.option("--work-root", type=click.Path(path_type=Path))
@click.option("--headless", "binary", default="headless", show_default=True)
@click.option("--trust-local", is_flag=True)
@click.option("--check", "check_only", is_flag=True, help="Run the preflight and exit")
def bridge_openevolve_command(
    output,
    export_dir,
    agent,
    model,
    effort,
    profile,
    billing,
    timeout,
    concurrency,
    attempts,
    max_prompt_bytes,
    cost_usd,
    cost_bases,
    pid,
    idle,
    work_root,
    binary,
    trust_local,
    check_only,
):
    """Answer OpenEvolve's manual-mode queue in OUTPUT through Headless (plan §10.3)."""
    from .compat.bridge import bridge_openevolve

    emit(
        bridge_openevolve(
            output,
            export_dir=export_dir,
            check_only=check_only,
            overrides={
                "agent": agent,
                "model": model,
                "effort": effort,
                "profile": profile,
                "billing": billing,
                "timeout": timeout,
                "concurrency": concurrency,
                "attempts_per_packet": attempts,
                "max_prompt_bytes": max_prompt_bytes,
                "cost_usd": cost_usd,
                "cost_bases": cost_bases.split(",") if cost_bases else None,
            },
            work_root=work_root,
            binary=binary,
            pid=pid,
            idle=idle,
            trust_local=trust_local,
        )
    )


@cli.command()
def doctor():
    """Report availability, not untested containment guarantees."""
    emit(
        {
            "schema": "universal-evolve/doctor/1",
            "version": __version__,
            "platform": platform.platform(),
            "python": platform.python_version(),
            "runtimes": {
                name: shutil.which(name)
                for name in ("bwrap", "podman", "docker", "systemd-run")
            },
            "preferred_runtime_order": ["bwrap", "podman", "docker"],
            "headless": shutil.which("headless"),
            "openevolve": {
                "run": shutil.which("openevolve-run"),
                "pinned_commit": "e833158b1732a8cbad19eb1893212495ef9ff194",
            },
            "phase": 0,
            "filesystem_assumptions": "local POSIX; not NFS/SMB/9p",
            "notice": "An executable path does not prove its runtime works; start performs a preflight.",
        }
    )


def main():
    cli()


if __name__ == "__main__":
    main()
