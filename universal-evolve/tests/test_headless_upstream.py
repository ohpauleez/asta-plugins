"""The real pinned CLI/SDK against stub agents: no provider or model calls.

UE_HEADLESS_BIN opts in; UE_REQUIRE_HEADLESS=1 turns missing dependencies into
failures in CI. Docker here is a command-printing stub, not containment evidence.
"""

import asyncio
import importlib.util
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from universal_evolve import headless_runtime
from universal_evolve.errors import EvolveError
from universal_evolve.proposers import headless

STUB = """#!{python}
import json, os, sys, time
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
if "--version" in args:
    if name == "opencode" and os.environ.get("STUB_VERSION_MODE") == "hang":
        time.sleep(30)
    if name == "opencode" and os.environ.get("STUB_VERSION_MODE") == "fail":
        sys.exit(9)
    print(os.environ.get("STUB_VERSION", "2.4.4") if name == "opencode" or (name == "docker" and args[:1] == ["run"]) else "2.1.351")
    sys.exit(0)
if name == "docker" and args[:2] == ["image", "inspect"]:
    print("[]")
    sys.exit(0)
if name != "opencode" or args[:1] != ["run"]:
    sys.exit(90)  # never invoke a real agent, daemon, or provider
log = os.environ.get("STUB_LOG")
if log:
    Path(log).write_text(json.dumps({{"argv": args, "env": sorted(os.environ)}}))
if os.environ.get("STUB_RUN_MODE") == "hang":
    time.sleep(60)
print(json.dumps({{"type": "text", "part": {{"text": "stub answer"}}}}))
print(json.dumps({{"type": "step_finish", "part": {{"cost": 0.01, "tokens": {{"input": 100, "output": 20, "reasoning": 5, "cache": {{"read": 0, "write": 0}}}}}}}}))
"""


@pytest.fixture
def upstream(tmp_path):
    binary = os.environ.get("UE_HEADLESS_BIN")
    required = os.environ.get("UE_REQUIRE_HEADLESS") == "1"
    if (
        not binary
        or not Path(binary).is_file()
        or not importlib.util.find_spec("headless_cli")
    ):
        if required:
            pytest.fail(
                "pinned CLI and SDK required: set UE_HEADLESS_BIN and install [headless]"
            )
        pytest.skip(
            "set UE_HEADLESS_BIN to the CLI built by scripts/install-headless.py"
        )
    pin = headless_runtime.sdk_pin()
    assert headless_runtime.sdk_provenance()["revision"] == pin["revision"]
    folder = tmp_path / "bin"
    folder.mkdir()
    for name in (
        "opencode",
        "claude",
        "codex",
        "pi",
        "agy",
        "agent",
        "gemini",
        "docker",
        "acp-stub",
    ):
        script = folder / name
        script.write_text(STUB.format(python=sys.executable))
        script.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "packet.md").write_text("Return an answer; no real model calls.")
    # No host authentication, provider configuration, or execution wrappers.
    env = {
        "HOME": str(home),
        "PATH": str(folder) + os.pathsep + os.environ["PATH"],
        "LANG": "C.UTF-8",
        "HEADLESS_ACP_COMMAND": str(folder / "acp-stub"),
    }
    return str(Path(binary).resolve()), workspace, env


@pytest.mark.parametrize("agent", sorted(headless.CAPABILITIES))
@pytest.mark.parametrize(
    "mode,profile",
    [
        ("message", "cooperative"),
        ("message", "contained"),
        ("files", "contained"),
        ("files", "cooperative"),
    ],
)
def test_main_prints_every_supported_combination(upstream, agent, mode, profile):
    binary, workspace, env = upstream
    plan = headless.plan(
        {
            "agent": agent,
            "mode": mode,
            "profile": profile,
            "acp_command": env["HEADLESS_ACP_COMMAND"],
        },
        trust_local=True,
    )
    record = headless.preflight(plan, workspace, binary=binary, env=env)
    assert record["headless_version"] == "0.8.0"
    assert record["features"] == []
    assert record["cli"]["build_sha256"]
    assert (
        record["supported_source"]["revision"] == headless_runtime.sdk_pin()["revision"]
    )


def test_patched_check_probes_only_selected_agent(upstream):
    binary, workspace, env = upstream
    folder = Path(env["PATH"].split(os.pathsep)[0])
    marker = workspace / "unrelated-agent-probed"
    for agent in ("claude", "codex"):
        (folder / agent).write_text(
            f"#!{sys.executable}\nfrom pathlib import Path\n"
            f"Path({str(marker)!r}).write_text('probed')\nprint('2.1.351')\n"
        )
    plan = headless.plan({"agent": "opencode"})
    record = headless.preflight(plan, workspace, binary=binary, env=env)
    assert not marker.exists()
    assert record["cli"]["patch"]["id"] == "initial-readiness-20261220-v1"


@pytest.mark.parametrize(
    "model", ["github-copilot/gpt-6.1-sol", "openrouter/anthropic/claude-test#high"]
)
@pytest.mark.parametrize("effort", headless.EFFORTS)
def test_main_preserves_provider_model_and_expanded_effort(upstream, model, effort):
    binary, workspace, env = upstream
    plan = headless.plan({"agent": "opencode", "model": model, "effort": effort})
    record = headless.preflight(plan, workspace, binary=binary, env=env)
    effective = record["effective"]
    provider, name = model.split("/", 1)
    assert effective["provider"] == provider
    assert effective["model"] == name.split("#", 1)[0]
    argv = shlex.split(effective["command"])
    expected = model if "#" in model else model + "#" + effort
    assert argv[argv.index("--model") + 1] == expected
    assert "--archived" in argv and "--variant" not in argv


@pytest.mark.parametrize(
    "version,archived",
    [("2.2.5", False), ("2.2.6", True), ("2.4.4", True), ("1.14.25", False)],
)
def test_main_archives_only_supported_native_versions(upstream, version, archived):
    binary, workspace, env = upstream
    record = headless.preflight(
        headless.plan({"agent": "opencode"}),
        workspace,
        binary=binary,
        env={**env, "STUB_VERSION": version},
    )
    assert ("--archived" in shlex.split(record["effective"]["command"])) == archived


@pytest.mark.parametrize("mode", ["fail", "hang", "malformed"])
def test_main_version_probe_fails_closed(upstream, mode):
    binary, workspace, env = upstream
    env = {
        **env,
        "STUB_VERSION_MODE": mode,
        "STUB_VERSION": "not a version" if mode == "malformed" else "2.4.4",
    }
    with pytest.raises(EvolveError, match="HEADLESS_OPENCODE_VERSION") as error:
        headless.preflight(
            headless.plan({"agent": "opencode"}), workspace, binary=binary, env=env
        )
    assert error.value.code == 7


def test_main_cli_and_sdk_agree_on_response_usage_and_replacement(
    upstream, monkeypatch
):
    binary, workspace, env = upstream
    replacement = Path(env["PATH"].split(os.pathsep)[0]) / "opencode"
    env.update(OPENCODE_CLI_BIN=str(replacement), STUB_LOG=str(workspace / "stub.json"))
    plan = headless.plan(
        {"agent": "opencode", "model": "github-copilot/test-model", "effort": "high"}
    )
    cli = headless.run_cli(plan, workspace, binary=binary, env=env)
    # The SDK merges os.environ; reproduce the disposable worker's exact environment.
    monkeypatch.setattr(os, "environ", dict(env))
    sdk = asyncio.run(headless.run_sdk(plan, workspace, binary=binary, env=env))
    assert cli.outcome == sdk.outcome == "ok", (cli.stderr, sdk.stderr)
    assert cli.final_message == sdk.final_message == "stub answer"
    assert cli.usage == sdk.usage
    assert cli.usage["provider"] == "github-copilot"
    assert cli.usage["model"] == "test-model"
    assert cli.usage["cost"] == 0.01 and cli.usage["cost_basis"] == "native-reported"
    assert "--archived" in json.loads((workspace / "stub.json").read_text())["argv"]


def test_main_exec_wrapper_is_used_and_rejected_with_docker(upstream):
    binary, workspace, env = upstream
    plan = headless.plan({"agent": "opencode"})
    record = headless.preflight(
        plan, workspace, binary=binary, env={**env, "HEADLESS_EXEC_WRAPPER": "env"}
    )
    assert "env opencode run" in record["effective"]["command"]
    with pytest.raises(EvolveError, match="cannot_be_used_with_docker"):
        headless.preflight(
            headless.plan({"agent": "opencode", "profile": "contained"}),
            workspace,
            binary=binary,
            env={**env, "HEADLESS_EXEC_WRAPPER": "env"},
        )


def test_container_version_comes_from_explicit_image_not_host(upstream):
    binary, workspace, env = upstream
    image = "headless-test@sha256:" + "a" * 64
    plan = headless.plan(
        {"agent": "opencode", "profile": "contained", "docker_image": image}
    )
    record = headless.preflight(plan, workspace, binary=binary, env=env)
    assert record["contract"]["image_verified"] is True
    assert record["contract"]["native_major"] == 2
    assert image in shlex.split(record["effective"]["command"])


def test_main_timeout_ends_stub_and_retains_unknown_cost(upstream, monkeypatch):
    binary, workspace, env = upstream
    monkeypatch.setattr(headless, "KILL_MARGIN", 1)
    attempt = headless.run_cli(
        headless.plan({"agent": "opencode", "timeout": "1s"}),
        workspace,
        binary=binary,
        env={**env, "STUB_RUN_MODE": "hang"},
    )
    assert attempt.outcome in {"failed", "timeout"}
    assert attempt.usage["usage_status"] == "missing"
    assert attempt.usage["cost"] is None


def test_main_runs_no_tools_replacement_against_private_stub_server(upstream):
    from test_benchmark import FAKE_OPENCODE, WRAPPER

    binary, workspace, env = upstream
    native = workspace / "native-opencode"
    source = FAKE_OPENCODE.format(python=sys.executable).replace(
        "args = sys.argv[1:]",
        'args = sys.argv[1:]\nif args == ["--version"]:\n    print("2.4.4"); sys.exit(0)',
    )
    native.write_text(source)
    native.chmod(0o755)
    wrapper = workspace / "no-tools"
    wrapper.write_bytes(WRAPPER.read_bytes())
    wrapper.chmod(0o755)
    log = workspace / "opencode.jsonl"
    env.update(OPENCODE_CLI_BIN=str(native), FAKE_OPENCODE_LOG=str(log))
    env = headless.no_tools_environment(env, wrapper)
    plan = headless.plan({"agent": "opencode", "model": "fake/model#high"})
    headless.preflight(plan, workspace, binary=binary, env=env)
    attempt = headless.run_cli(plan, workspace, binary=binary, env=env)
    assert attempt.outcome == "ok", attempt.stderr
    serve, run = [json.loads(line) for line in log.read_text().splitlines()]
    assert serve["config"]["permissions"] == [
        {"action": "*", "resource": "*", "effect": "deny"}
    ]
    assert serve["config"]["policies"][-5:] == [
        {"action": action, "resource": "*", "effect": "deny"}
        for action in (
            "tool.use",
            "mcp.use",
            "plugin.use",
            "skill.use",
            "websearch.use",
        )
    ]
    assert "--standalone" not in run["argv"] and "--server" in run["argv"]
    assert run["argv"][run["argv"].index("--title") + 1] == "headless"
    with pytest.raises(ProcessLookupError):
        os.kill(serve["pid"], 0)


def test_sdk_pin_matches_setup_helper():
    script = Path(__file__).resolve().parents[1] / "scripts/install-headless.py"
    pin = json.loads(
        subprocess.check_output([sys.executable, str(script), "--print-pin"], text=True)
    )
    assert {
        key: pin[key] for key in ("repository", "revision")
    } == headless_runtime.sdk_pin()


def test_sdk_absence_is_unknown_not_zero(monkeypatch):
    def missing(name):
        raise headless_runtime.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(headless_runtime.metadata, "distribution", missing)
    assert headless_runtime.sdk_provenance() is None


def test_build_fingerprint_covers_imported_modules_not_only_entrypoint(tmp_path):
    root = tmp_path / "headless"
    (root / "dist").mkdir(parents=True)
    binary = root / "dist/cli.js"
    binary.write_text("#!/usr/bin/env node\nimport './agents.js';\n")
    binary.chmod(0o755)
    module = root / "dist/agents.js"
    module.write_text("export const policy = 'old';\n")
    (root / "package.json").write_text(json.dumps({"name": "@roberttlange/headless"}))
    (root / "package-lock.json").write_text("{}")
    before = headless_runtime.cli_provenance(str(binary), {})
    module.write_text("export const policy = 'new';\n")
    after = headless_runtime.cli_provenance(str(binary), {})
    assert before["sha256"] == after["sha256"]
    assert before["build_sha256"] != after["build_sha256"]


def test_judge_refuses_changed_build_before_dispatch(tmp_path):
    from universal_evolve import judge

    with pytest.raises(EvolveError, match="headless_build_fingerprint_changed"):
        judge.call(
            {
                "model": "fake/model",
                "authorize": True,
                "headless": str(tmp_path / "missing"),
                "headless_build_sha256": "0" * 64,
            },
            "Never dispatched",
        )


@pytest.mark.parametrize(
    "found,dirty", [("0" * 40, ""), (None, " M README.md"), (None, "")]
)
def test_setup_helper_never_resets_an_existing_destination(
    tmp_path, monkeypatch, found, dirty
):
    script = Path(__file__).resolve().parents[1] / "scripts/install-headless.py"
    spec = importlib.util.spec_from_file_location("install_headless", script)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    destination = tmp_path / "checkout"
    destination.mkdir()
    work = destination / "README.md"
    work.write_text("operator work")
    monkeypatch.setattr(sys, "argv", [str(script), "--destination", str(destination)])
    monkeypatch.setattr(helper.shutil, "which", lambda name: name)

    def output(argv, **kwargs):
        if argv[:1] == ["node"]:
            return "v22.20.0"
        return dirty if "status" in argv else found or helper.dependency_pin()[1]

    monkeypatch.setattr(helper.subprocess, "check_output", output)
    monkeypatch.setattr(
        helper.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail(
            "a modified checkout must not be written or reset"
        ),
    )
    with pytest.raises(
        SystemExit, match="Destination exists; choose a new --destination"
    ):
        helper.main()
    assert work.read_text() == "operator work"
