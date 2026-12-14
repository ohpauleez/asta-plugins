"""Development passthrough; switch to a pinned git source after the engine split."""

import os
import shutil
import subprocess
from pathlib import Path

import click

from asta.utils.config import get_passthrough_config
from asta.utils.passthrough import create_passthrough_command


def install_editable(tool_name: str, source: Path) -> None:
    """Install a local engine checkout editable, so later changes need no reinstall.

    The generic local install copies a snapshot whose version never changes, and
    so is never refreshed. Failures fall through to that generic install.
    """
    if shutil.which(tool_name) or not shutil.which("uv"):
        return
    click.echo(f"Installing {tool_name} (editable) from {source}...", err=True)
    subprocess.run(
        ["uv", "tool", "install", "--editable", str(source)],
        capture_output=True,
        text=True,
        check=False,
    )


@click.command(
    context_settings={
        "ignore_unknown_options": True,
        "allow_interspersed_args": False,
        "help_option_names": [],
    },
    help="Evolve programs, algorithms and prompts against an evaluator",
)
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.pass_context
def evolve(ctx, args):
    config = get_passthrough_config("evolve")
    if config["install_type"] == "local":
        source = os.environ.get("ASTA_EVOLVE_SOURCE") or config["install_source"]
        source = (
            Path(source).expanduser()
            if source
            else Path(__file__).resolve().parents[3] / "universal-evolve"
        )
        if not source.is_dir() and not shutil.which(config["tool_name"]):
            raise click.ClickException(
                "universal-evolve is unreleased. Install the local engine or set ASTA_EVOLVE_SOURCE to its checkout."
            )
        if source.is_dir():
            install_editable(config["tool_name"], source)
        config["install_source"] = str(source)
    command = create_passthrough_command(**config)
    return ctx.invoke(command, args=args)
