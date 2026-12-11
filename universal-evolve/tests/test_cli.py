import json
from pathlib import Path

from click.testing import CliRunner

from universal_evolve.cli import cli
from universal_evolve.schemas import REGISTRY


def test_version_and_every_schema():
    runner = CliRunner()
    assert "0.1.0" in runner.invoke(cli, ["--version"]).output
    for kind in REGISTRY:
        result = runner.invoke(cli, ["schema", kind, "--json"])
        assert result.exit_code == 0, result.output
        assert json.loads(result.output)["$schema"].endswith("2020-12/schema")


def test_cli_end_to_end_and_json_errors(tmp_path):
    runner = CliRunner()
    task, run, work = (tmp_path / name for name in ("task", "run", "work"))
    for arguments in (
        ["init", str(task), "--json"],
        ["validate", str(task), "--negative", str(task / "negative"), "--json"],
        ["start", str(task), "--run", str(run), "--work-root", str(work), "--json"],
    ):
        result = runner.invoke(cli, arguments)
        assert result.exit_code == 0, result.output
    asked = runner.invoke(cli, ["ask", str(run), "--json"])
    packet = json.loads(asked.output)["packets"][0]
    response = Path(packet["workspace"]) / "response/files/solution.py"
    response.write_text(
        response.read_text().replace("list(values)", "[x*x for x in values]")
    )
    result = runner.invoke(cli, ["tell", str(run), packet["id"], "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["outcome"] == "admitted"
    result = runner.invoke(cli, ["verify", str(run), "--json"])
    assert result.exit_code == 3
    assert json.loads(result.output)["code"] == 3
    assert runner.invoke(cli, ["stop", str(run), "--wait", "--json"]).exit_code == 0
    assert runner.invoke(cli, ["finalize", str(run), "--json"]).exit_code == 0
    result = runner.invoke(cli, ["ask", str(run), "--json"])
    assert result.exit_code == 10
    assert json.loads(result.output)["code"] == 10
    assert runner.invoke(cli, ["report", str(run), "--json"]).exit_code == 0


def test_validation_failure_exit_and_usage_errors(task):
    runner = CliRunner()
    result = runner.invoke(
        cli, ["validate", str(task), "--negative", str(task / "seed"), "--json"]
    )
    assert result.exit_code == 3
    assert json.loads(result.output)["passed"] is False
    result = runner.invoke(cli, ["schema", "unknown", "--json"])
    assert result.exit_code == 2
    assert json.loads(result.output)["code"] == 2
