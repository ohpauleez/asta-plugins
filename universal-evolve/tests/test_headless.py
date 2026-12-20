"""The shared Headless library (plan §7.3) against a fake ``headless`` and the real SDK."""

import asyncio
import json
import os
import stat
from pathlib import Path

import pytest

from universal_evolve import headless_usage
from universal_evolve.errors import EvolveError
from universal_evolve.proposers import headless

FAKE = Path(__file__).parent / "fakes" / "headless"
ALLOWED = [
    # (agent, mode, profile, trust_local) -> (allow, docker, output_schema)
    (("claude", "message", "cooperative", False), ("none", False, True)),
    (("codex", "message", "cooperative", False), ("none", False, True)),
    (("opencode", "message", "cooperative", False), ("read-only", False, False)),
    (("gemini", "message", "cooperative", False), ("read-only", False, False)),
    (("claude", "message", "contained", False), ("read-only", True, False)),
    (("opencode", "message", "contained", False), ("read-only", True, False)),
    (("pi", "files", "contained", False), ("yolo", True, False)),
    (("codex", "files", "cooperative", True), ("yolo", False, False)),
]


@pytest.fixture
def fake(tmp_path, monkeypatch):
    FAKE.chmod(FAKE.stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "headless.log"
    monkeypatch.setenv("FAKE_HEADLESS_LOG", str(log))
    for name in list(os.environ):
        if name.startswith("FAKE_HEADLESS_") and name != "FAKE_HEADLESS_LOG":
            monkeypatch.delenv(name)
    monkeypatch.delenv("HEADLESS_BILLING", raising=False)

    def calls():
        return (
            [json.loads(line) for line in log.read_text().splitlines()]
            if log.exists()
            else []
        )

    return calls


def workspace(tmp_path, prompt="Improve the parent.\n"):
    path = tmp_path / "workspace"
    (path / "parent").mkdir(parents=True)
    (path / "parent/solution.py").write_text("def f():\n    return 1\n")
    (path / "packet.md").write_text(prompt)
    return path


def invocation(agent="claude", mode="message", profile="cooperative", **extra):
    return headless.plan(
        {"agent": agent, "mode": mode, "profile": profile, "timeout": "60s", **extra}
    )


@pytest.mark.parametrize("combination,expected", ALLOWED)
def test_allowed_combinations_and_their_flags(combination, expected, tmp_path, fake):
    agent, mode, profile, trust = combination
    plan = headless.plan(
        {"agent": agent, "mode": mode, "profile": profile}, trust_local=trust
    )
    assert (plan.allow, plan.docker, plan.output_schema) == expected
    # The fake enforces Headless's own rules, so --print-command proves the
    # combination is one Headless accepts.
    record = headless.preflight(plan, workspace(tmp_path), binary=str(FAKE))
    assert record["effective"]["agent"] == agent
    assert record["headless_version"] == "0.8.0"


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
def test_every_matrix_combination_preflights(agent, mode, profile, tmp_path, fake):
    plan = headless.plan(
        {"agent": agent, "mode": mode, "profile": profile, "acp_agent": "test-backend"},
        trust_local=mode == "files" and profile == "cooperative",
    )
    record = headless.preflight(plan, workspace(tmp_path), binary=str(FAKE))
    assert record["effective"]["agent"] == agent
    assert plan.docker == (profile == "contained")


@pytest.mark.parametrize(
    "proposer,reason",
    [
        ({"agent": "codex", "mode": "files", "profile": "cooperative"}, "trust_local"),
        ({"agent": "acp", "mode": "message"}, "acp_requires"),
        ({"agent": "opencode", "billing": "api"}, "billing_is_claude_and_codex_only"),
        ({"agent": "opencode", "max_prompt_bytes": 200000}, "argv_limit"),
        ({"agent": "nobody"}, "unknown_headless_agent"),
    ],
)
def test_disallowed_combinations_are_refused_with_exit_7(proposer, reason):
    with pytest.raises(EvolveError) as error:
        headless.plan(proposer)
    assert error.value.code == 7 and reason in error.value.reason


def test_prompt_limits_come_from_the_matrix():
    assert headless.plan({"agent": "opencode"}).prompt_bytes == 120_000
    assert (
        headless.plan({"agent": "claude"}).prompt_bytes == headless.STDIN_PROMPT_BYTES
    )
    assert (
        headless.plan({"agent": "claude", "max_prompt_bytes": 5000}).prompt_bytes
        == 5000
    )


def test_exact_cli_mapping(tmp_path):
    plan = headless.plan(
        {
            "agent": "claude",
            "model": "claude-opus-4-5",
            "effort": "high",
            "timeout": "15m",
        }
    )
    space = tmp_path / "w"
    args = headless.cli_args(
        plan, space, space / "packet.md", schema_file=space / "s.json"
    )
    assert args == [
        "claude",
        "--prompt-file",
        str(space / "packet.md"),
        "--model",
        "claude-opus-4-5",
        "--reasoning-effort",
        "high",
        "--allow",
        "none",
        "--output-schema",
        str(space / "s.json"),
        "--work-dir",
        str(space),
        "--billing",
        "subscription",
        "--timeout",
        "900",
        "--usage",
    ]
    acp = headless.plan(
        {
            "agent": "acp",
            "acp_agent": "goose",
            "profile": "contained",
            "billing": "subscription",
        }
    )
    args = headless.cli_args(acp, space, space / "packet.md")
    assert args[args.index("--acp-agent") + 1] == "goose"
    assert "--docker" in args and "--billing" not in args


def test_sdk_mapping_builds_the_same_flags_as_the_cli(tmp_path):
    options = pytest.importorskip("headless_cli.options")
    space = tmp_path / "w"
    for combination, _ in ALLOWED:
        agent, mode, profile, trust = combination
        plan = headless.plan(
            {
                "agent": agent,
                "mode": mode,
                "profile": profile,
                "model": "m",
                "effort": "low",
            },
            trust_local=trust,
        )
        kwargs = headless.sdk_kwargs(
            plan,
            space,
            "PROMPT",
            schema_file=space / "s.json",
            container_name="ue-run-a-000001",
        )
        sdk_args, stdin = options.build_run_args(
            agent,
            **{
                k: v
                for k, v in kwargs.items()
                if k not in {"env", "check", "process_timeout_seconds"}
            },
        )
        cli = headless.cli_args(
            plan,
            space,
            space / "packet.md",
            schema_file=space / "s.json",
            container_name="ue-run-a-000001",
        )
        if plan.docker:
            # Headless takes the value as a separate argument.
            at = cli.index("--docker-arg")
            assert cli[at + 1] == "--name=ue-run-a-000001"
        # The SDK sends the prompt on stdin and billing in the environment.
        expected = [
            a for a in cli if a not in {"--prompt-file", str(space / "packet.md")}
        ]
        if plan.billing:
            expected = [a for a in expected if a not in {"--billing", plan.billing}]
            assert kwargs["env"]["HEADLESS_BILLING"] == plan.billing
        else:
            assert "HEADLESS_BILLING" not in kwargs["env"]
        assert stdin == "PROMPT"
        assert sorted(sdk_args) == sorted(expected), agent
        assert kwargs["process_timeout_seconds"] == plan.timeout_seconds + 30


@pytest.mark.parametrize(
    "variable,value,reason",
    [
        ("FAKE_HEADLESS_VERSION", "0.6.1", "headless_too_old"),
        ("FAKE_HEADLESS_PROTOCOL", "2", "protocol_mismatch"),
        ("FAKE_HEADLESS_UNAVAILABLE", "claude", "agent_unavailable"),
        ("FAKE_HEADLESS_CLAUDE_VERSION", "2.1.200 (Claude Code)", "claude_too_old"),
    ],
)
def test_preflight_refusals(variable, value, reason, tmp_path, fake, monkeypatch):
    monkeypatch.setenv(variable, value)
    with pytest.raises(EvolveError) as error:
        headless.preflight(invocation("claude"), workspace(tmp_path), binary=str(FAKE))
    assert error.value.code == 7 and reason in error.value.reason
    assert not fake()  # preflight never runs the agent


def test_preflight_requires_docker_only_when_contained(tmp_path, fake, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_DOCKER", "0")
    headless.preflight(invocation("opencode"), workspace(tmp_path), binary=str(FAKE))
    with pytest.raises(EvolveError, match="docker_unavailable"):
        headless.preflight(
            invocation("opencode", profile="contained"),
            workspace(tmp_path / "2"),
            binary=str(FAKE),
        )
    with pytest.raises(EvolveError, match="headless_not_found"):
        headless.preflight(
            invocation("opencode"),
            workspace(tmp_path / "3"),
            binary="/nonexistent/headless",
        )


def test_preflight_checks_the_attempts_container_arguments(tmp_path, fake, monkeypatch):
    calls = []
    real = headless._call
    monkeypatch.setattr(
        headless,
        "_call",
        lambda binary, args, env: calls.append(args) or real(binary, args, env),
    )
    # The fake, like Headless, rejects "--docker-arg=..." and a --docker-arg
    # without --docker, so a passing preflight proves the attempt's form.
    record = headless.preflight(
        invocation("opencode", profile="contained"),
        workspace(tmp_path),
        binary=str(FAKE),
    )
    assert record["effective"]["agent"] == "opencode"
    (printed,) = [args for args in calls if "--print-command" in args]
    assert printed[printed.index("--docker-arg") + 1] == "--name=ue-preflight"


def test_contained_cli_attempt_names_its_container(tmp_path, fake, monkeypatch):
    response = tmp_path / "answer.txt"
    response.write_text("an answer")
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    attempt = headless.run_cli(
        invocation("opencode", profile="contained"),
        workspace(tmp_path),
        binary=str(FAKE),
        container_name="ue-run-a-000001",
    )
    # Upstream Headless rejects "--docker-arg=--name=..." with exit 2.
    assert attempt.outcome == "ok", attempt.stderr
    argv = fake()[-1]["argv"]
    assert argv[argv.index("--docker-arg") + 1] == "--name=ue-run-a-000001"


@pytest.mark.parametrize(
    "version,release,refused",
    [
        ("2.4.4", True, True),
        ("2.4.4", False, False),
        ("1.14.25", False, False),
    ],
)
def test_opencode_requires_main_contract_not_fork_markers(
    version, release, refused, tmp_path, fake, monkeypatch
):
    monkeypatch.setenv("FAKE_HEADLESS_OPENCODE_VERSION", version)
    if release:
        monkeypatch.setenv("FAKE_HEADLESS_RELEASE", "1")
    plan = invocation("opencode")
    if refused:
        with pytest.raises(EvolveError) as error:
            headless.preflight(plan, workspace(tmp_path), binary=str(FAKE))
        assert error.value.code == 7
        assert "headless_opencode_contract_missing" in error.value.reason
    else:
        record = headless.preflight(plan, workspace(tmp_path), binary=str(FAKE))
        assert record["features"] == []
        assert record["contract"]["name"] == headless.OPENCODE_CONTRACT


def test_contained_opencode_does_not_claim_portable_auth_or_host_version(
    tmp_path, fake, monkeypatch
):
    monkeypatch.setenv("FAKE_HEADLESS_OPENCODE_VERSION", "2.4.4")
    record = headless.preflight(
        invocation("opencode", profile="contained"),
        workspace(tmp_path),
        binary=str(FAKE),
    )
    assert any("auth.json" in note for note in record["notes"])
    assert record["contract"]["native_major"] == 1
    assert record["contract"]["image_verified"] is False


def test_cli_attempt_records_normalized_usage(tmp_path, fake, monkeypatch):
    response = tmp_path / "answer.json"
    response.write_text(
        '{"schema":"universal-evolve/response/1","summary":"s","files":[]}'
    )
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    space = workspace(tmp_path)
    attempt = headless.run_cli(invocation("claude"), space, binary=str(FAKE))
    assert attempt.outcome == "ok" and attempt.final_message == response.read_text()
    assert attempt.usage["usage_status"] == "reported"
    assert (
        attempt.usage["input_tokens"] == 1200
        and attempt.usage["reasoning_tokens"] == 50
    )
    assert attempt.usage["cost"] == 0.0098
    assert attempt.usage["cost_basis"] == "api-list-price-estimate"
    assert attempt.usage["billing_attempts"] == 1
    assert attempt.usage["raw"]["usageStatus"] == "reported"
    (call,) = fake()
    assert call["billing"] == "subscription"
    assert call["argv"][call["argv"].index("--allow") + 1] == "none"
    assert (
        json.loads((space / "response.schema.json").read_text())
        == headless.RESPONSE_SCHEMA
    )


def test_retries_follow_the_plan(tmp_path, fake, monkeypatch):
    script = tmp_path / "script.json"
    script.write_text(json.dumps(["fail", "empty", "respond"]))
    monkeypatch.setenv("FAKE_HEADLESS_SCRIPT", str(script))
    space = workspace(tmp_path)
    plan = invocation("opencode")
    made = headless.attempts(
        lambda n: headless.run_cli(plan, space, number=n, binary=str(FAKE)), 3
    )
    assert [a.outcome for a in made] == ["failed", "empty", "ok"]
    assert all(a.usage["usage_status"] in {"reported", "missing"} for a in made)
    # Exit 78 (no billing route) is final, whatever the attempt limit.
    script.write_text(json.dumps(["billing", "respond"]))
    Path(str(script) + ".n").unlink()
    made = headless.attempts(
        lambda n: headless.run_cli(
            invocation("claude"), space, number=n, binary=str(FAKE)
        ),
        3,
    )
    assert [(a.outcome, a.exit_code, a.retryable) for a in made] == [
        ("billing_unavailable", 78, False)
    ]


def test_a_hung_agent_is_killed_at_the_outer_deadline(tmp_path, fake, monkeypatch):
    import time

    monkeypatch.setenv("FAKE_HEADLESS_MODE", "hang")
    monkeypatch.setattr(headless, "KILL_MARGIN", 1)
    plan = headless.plan({"agent": "opencode", "timeout": "1s"})
    start = time.monotonic()
    attempt = headless.run_cli(plan, workspace(tmp_path), binary=str(FAKE))
    assert attempt.outcome == "timeout" and attempt.retryable
    assert time.monotonic() - start < 10


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.parametrize("reported", [False, True])
def test_a_cancelled_call_ends_within_the_grace_and_keeps_reported_usage(
    tmp_path, fake, monkeypatch, reported
):
    import threading
    import time

    monkeypatch.setenv("FAKE_HEADLESS_MODE", "hang")
    if reported:
        monkeypatch.setenv("FAKE_HEADLESS_USAGE_ON_TERM", "1")
    cancel = threading.Event()

    def stop_when_dispatched():
        while not fake():
            time.sleep(0.05)
        cancel.set()

    threading.Thread(target=stop_when_dispatched, daemon=True).start()
    start = time.monotonic()
    attempt = headless.run_cli(
        invocation("claude"), workspace(tmp_path), binary=str(FAKE), cancel=cancel
    )
    assert attempt.outcome == "cancelled" and not attempt.retryable
    assert time.monotonic() - start < headless.TERM_GRACE + 5
    assert not alive(fake()[0]["pid"])
    # Usage stays what Headless reported; without a report it is missing, never zero.
    usage = attempt.usage
    if reported:
        assert usage["usage_status"] == "reported" and usage["cost"] == 0.0098
    else:
        assert usage["usage_status"] == "missing" and usage["cost"] is None


def test_a_call_that_finishes_is_not_cancelled(tmp_path, fake, monkeypatch):
    import threading

    monkeypatch.setenv("FAKE_HEADLESS_MODE", "slow")
    monkeypatch.setenv("FAKE_HEADLESS_SLEEP", "0.5")
    attempt = headless.run_cli(
        invocation("claude"),
        workspace(tmp_path),
        binary=str(FAKE),
        cancel=threading.Event(),
    )
    assert attempt.outcome == "ok" and attempt.final_message == "fake answer"
    assert attempt.usage["usage_status"] == "reported"


def test_the_real_sdk_drives_the_fake(tmp_path, fake, monkeypatch):
    pytest.importorskip("headless_cli")
    response = tmp_path / "answer.txt"
    response.write_text("an answer")
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(response))
    space = workspace(tmp_path)
    attempt = asyncio.run(
        headless.run_sdk(invocation("codex"), space, binary=str(FAKE))
    )
    assert attempt.outcome == "ok" and attempt.final_message == "an answer"
    assert (
        attempt.usage["output_tokens"] == 450 and attempt.usage["billing_attempts"] == 1
    )
    calls = fake()
    assert calls[-1]["billing"] == "subscription"
    assert calls[-1]["prompt_bytes"] == len((space / "packet.md").read_bytes())
    assert (
        "--sdk-format" in calls[-1]["argv"] and "--prompt-file" not in calls[-1]["argv"]
    )
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "billing")
    attempt = asyncio.run(
        headless.run_sdk(invocation("codex"), space, binary=str(FAKE))
    )
    assert (attempt.outcome, attempt.retryable) == ("billing_unavailable", False)
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "empty")
    attempt = asyncio.run(
        headless.run_sdk(invocation("codex"), space, binary=str(FAKE))
    )
    assert (attempt.outcome, attempt.retryable) == ("empty", True)
    monkeypatch.setenv("FAKE_HEADLESS_PROTOCOL", "2")
    attempt = asyncio.run(
        headless.run_sdk(invocation("codex"), space, binary=str(FAKE))
    )
    assert (attempt.outcome, attempt.retryable) == ("unavailable", False)


def test_files_mode_through_the_fake(tmp_path, fake, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "files")
    space = workspace(tmp_path)
    plan = headless.plan({"agent": "pi", "mode": "files", "profile": "contained"})
    attempt = headless.run_cli(plan, space, binary=str(FAKE))
    assert attempt.outcome == "ok"
    assert (
        space / "response/files/solution.py"
    ).read_text() == "def f():\n    return 1\n"
    assert "--docker" in fake()[0]["argv"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, {"usage_status": "missing", "input_tokens": None, "cost": None}),
        (
            {
                "usageStatus": "missing",
                "inputTokens": 0,
                "cost": None,
                "costBasis": None,
            },
            {
                "usage_status": "missing",
                "input_tokens": None,
                "cost": None,
                "cost_basis": None,
            },
        ),
        (
            {
                "usageStatus": "reported",
                "inputTokens": 10,
                "cost": {"total": 0.5},
                "costBasis": "native-reported",
            },
            {
                "usage_status": "reported",
                "input_tokens": 10,
                "cost": 0.5,
                "cost_basis": "native-reported",
            },
        ),
        (
            {
                "usageStatus": "reported",
                "inputTokens": -1,
                "cost": {"total": 1.0},
                "costBasis": "guess",
            },
            {"input_tokens": None, "cost": None, "cost_basis": None},
        ),
    ],
)
def test_usage_normalization(raw, expected):
    from universal_evolve.schemas import validate

    normalized = headless_usage.normalize(raw)
    validate("usage", normalized)
    assert normalized["raw"] == raw
    for key, value in expected.items():
        assert normalized[key] == value


def test_usage_line_is_split_from_the_final_message():
    message, usage = headless_usage.from_stdout(
        'line one\n{"answer": 1}\n{"usage": {"usageStatus": "reported", "outputTokens": 3}}\n'
    )
    assert message == 'line one\n{"answer": 1}'
    assert usage["output_tokens"] == 3
    message, usage = headless_usage.from_stdout('{"answer": 1}\n')
    assert message == '{"answer": 1}' and usage["usage_status"] == "missing"


def test_prompt_template_ships_the_same_normalizer(tmp_path):
    from universal_evolve import templates

    templates.init(tmp_path / "prompt-task", template="prompt")
    copied = (tmp_path / "prompt-task/eval/headless_usage.py").read_bytes()
    assert copied == Path(headless_usage.__file__).read_bytes()


def test_agents_do_not_inherit_the_harness_session_or_the_users_agent(
    tmp_path, fake, monkeypatch
):
    monkeypatch.setenv("OPENCODE_SESSION_ID", "ses_parent")
    monkeypatch.setenv("CLAUDECODE", "1")
    space = workspace(tmp_path)
    headless.run_cli(invocation("opencode"), space, binary=str(FAKE))
    (call,) = fake()
    assert call["inherited"] == []
    assert "opencode.json" in call["work_dir_files"]
    pinned = json.loads((space / "opencode.json").read_text())
    assert pinned["default_agent"] == "build"
    other = workspace(tmp_path / "claude")
    headless.run_cli(invocation("claude"), other, binary=str(FAKE))
    assert "opencode.json" not in fake()[-1]["work_dir_files"]


def test_no_tools_environment_keeps_native_binary_and_rejects_recursion(tmp_path):
    wrapper = tmp_path / "wrapper"
    native = tmp_path / "native"
    base = {
        "OPENCODE_CLI_BIN": str(native),
        "OPENCODE_BIN": "other",
        "HEADLESS_EXEC_WRAPPER": "bwrap",
    }
    env = headless.no_tools_environment(base, wrapper)
    assert env["OPENCODE_CLI_BIN"] == str(wrapper)
    assert env["UNIVERSAL_EVOLVE_OPENCODE_BIN"] == str(native)
    assert "OPENCODE_BIN" not in env and env["HEADLESS_EXEC_WRAPPER"] == "bwrap"
    assert base["OPENCODE_CLI_BIN"] == str(native)
    with pytest.raises(EvolveError, match="recursion"):
        headless.no_tools_environment({"OPENCODE_CLI_BIN": str(wrapper)}, wrapper)


def test_obsolete_binary_override_is_never_silently_ignored():
    with pytest.raises(EvolveError, match="obsolete_HEADLESS_AGENT_BIN"):
        headless.environment(
            invocation("opencode"), {"HEADLESS_AGENT_BIN": "/old/wrapper"}
        )


@pytest.mark.parametrize("protocol", [True, 1.0, 2, None])
def test_protocol_versions_require_exact_integers(protocol):
    from subprocess import CompletedProcess

    result = CompletedProcess(
        [],
        0,
        json.dumps(
            {
                "type": "result",
                "command": "check",
                "protocolVersion": protocol,
                "exitCode": 0,
                "data": {},
            }
        ),
        "",
    )
    with pytest.raises(EvolveError, match="protocol_mismatch"):
        headless._sdk_data(result, "check")


@pytest.mark.parametrize(
    "key,bad",
    [
        ("policies", []),
        ("permissions", []),
        (
            "policies",
            [
                {"action": "tool.use", "resource": "*", "effect": "deny"},
                {"action": "tool.use", "resource": "shell:*", "effect": "allow"},
            ],
        ),
    ],
)
def test_v2_contract_refuses_missing_or_weakened_policy(key, bad):
    import shlex

    config = {
        "permissions": [{"action": "*", "resource": "*", "effect": "deny"}],
        "policies": [{"action": "tool.use", "resource": "*", "effect": "deny"}],
        key: bad,
    }
    command = shlex.join(
        [
            "OPENCODE_CONFIG_CONTENT=" + json.dumps(config),
            "opencode",
            "run",
            "--standalone",
            "--title",
            "headless",
            "--archived",
        ]
    )
    with pytest.raises(EvolveError, match="contract_missing"):
        headless._opencode_contract(
            invocation("opencode"),
            {"opencodeVersion": 2, "command": command},
            {"version": "2.4.4"},
            {},
        )


@pytest.mark.parametrize("effort", headless.EFFORTS)
def test_efforts_validate_in_base_tiers_and_models(effort):
    from universal_evolve import schemas

    schemas.validate(
        "proposer-config",
        {
            "schema": "universal-evolve/proposer-config/1",
            "kind": "headless",
            "effort": effort,
            "models": [{"model": "m", "effort": effort}],
            "tiers": [{"name": "cheap", "operators": ["diff"], "effort": effort}],
        },
    )
    assert headless.plan({"agent": "opencode", "effort": effort}).effort == effort


def test_image_requires_containment_and_digest():
    with pytest.raises(EvolveError, match="requires_contained"):
        headless.plan({"docker_image": "image:latest"})
    with pytest.raises(EvolveError, match="pinned_by_digest"):
        headless.plan({"profile": "contained", "docker_image": "image:latest"})


def test_proposer_configuration_fences_image_changes_without_changing_old_digests():
    import hashlib

    from universal_evolve import techniques
    from universal_evolve.formats import dumps

    base = {"kind": "headless", "agent": "opencode", "profile": "contained"}
    old = {key: base.get(key) for key in (*techniques.BASE_KEYS, "models", "tiers")}
    assert (
        techniques.configuration(base)
        == hashlib.sha256(dumps(old).encode()).hexdigest()[:16]
    )
    assert techniques.configuration(
        {**base, "docker_image": "a"}
    ) != techniques.configuration({**base, "docker_image": "b"})


def test_timed_out_image_probe_removes_only_its_own_container(monkeypatch):
    from subprocess import CompletedProcess

    calls = []

    def call(binary, args, env, timeout=60):
        calls.append(args)
        if args[0] == "run":
            raise EvolveError("headless_timed_out", 7)
        return CompletedProcess([], 0, "", "")

    monkeypatch.setattr(headless, "_call", call)
    with pytest.raises(EvolveError, match="timed_out"):
        headless._image_version("probe@sha256:" + "f" * 64, {"PATH": "test-probe"})
    started, cleanup = calls
    name = next(arg.split("=", 1)[1] for arg in started if arg.startswith("--name="))
    assert name.startswith("ue-version-probe-")
    assert cleanup == ["rm", "-f", name]
