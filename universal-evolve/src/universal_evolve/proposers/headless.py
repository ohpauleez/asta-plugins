"""Shared Headless support for the bridge (Phase 1.2) and the proposer (Phase 2.3).

Plan §7.3. Everything here is checked against Headless 0.7.0:

- the capability matrix and the allowed mode × profile combinations;
- preflight: the version, the SDK protocol, ``--check`` and ``--print-command --json``;
- the exact option mapping, for the CLI and for the SDK (``headless_cli``);
- billing (Claude and Codex default to the subscription; exit 78 is final);
- usage, normalized to ``universal-evolve/usage/1``;
- attempts and retries.

Nothing here runs a model by itself: callers decide when to spend.
"""

import json
import os
import re
import signal
import subprocess
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import headless_usage, slots
from ..errors import EvolveError
from ..formats import duration

MINIMUM_HEADLESS = (0, 7, 0)
SDK_PROTOCOL = 1
# Fork features (Headless 0.7.1 fork) advertised by `headless capabilities`.
OPENCODE_V2_FEATURE = "opencode-v2"
OPENCODE_AUTH_SEED_FEATURE = "opencode-docker-auth-seed"
# Claude Code accepts --allow none (no tools) from this version on.
MINIMUM_CLAUDE_FOR_NONE = (2, 1, 299)
# Linux limits one argument to 128 KiB; argv agents get the prompt as one.
ARGV_PROMPT_BYTES = 120_000
# A practical budget for prompts sent on stdin, about 100k tokens.
STDIN_PROMPT_BYTES = 400_000
BILLING_UNAVAILABLE = 78
PREFLIGHT_FAILED = 7
# The outer kill fires this long after Headless's own --timeout.
KILL_MARGIN = 30
# Headless escalates its agent's group from SIGTERM to SIGKILL after 1 s and
# finishes after 2 s; wait longer before killing Headless itself.
TERM_GRACE = 3
# How often a cancellable call checks its cancellation.
CANCEL_POLL = 0.2


@dataclass(frozen=True)
class Capability:
    allow_none: bool
    output_schema: bool
    read_only: str
    prompt: str  # "stdin" or "argv"
    billing: bool


CAPABILITIES = {
    "claude": Capability(
        True,
        True,
        "Read, Grep, Glob, LS, WebFetch, WebSearch (host-wide)",
        "stdin",
        True,
    ),
    "codex": Capability(True, True, "read-only sandbox plus web search", "stdin", True),
    "opencode": Capability(
        False,
        False,
        "read, glob, grep, webfetch, websearch (host-wide); edits, shell, subagents and Code Mode denied",
        "argv",
        False,
    ),
    "pi": Capability(False, False, "agent-specific", "argv", False),
    "cursor": Capability(False, False, "agent-specific", "argv", False),
    "antigravity": Capability(False, False, "agent-specific", "argv", False),
    "gemini": Capability(False, False, "plan mode", "stdin", False),
    "acp": Capability(False, False, "backend-specific", "stdin", False),
}
# The final message's shape in message mode (--output-schema, Claude and Codex).
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "schema": {"type": "string"},
        "summary": {"type": "string"},
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["schema", "summary", "files"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Invocation:
    """One agent configuration, resolved and checked against the matrix."""

    agent: str
    mode: str
    profile: str
    allow: str
    docker: bool
    output_schema: bool
    billing: str | None
    model: str | None
    effort: str | None
    timeout_seconds: int
    prompt_bytes: int
    acp_agent: str | None = None
    acp_command: str | None = None
    notes: tuple[str, ...] = field(default=())


def _refuse(reason: str):
    raise EvolveError(reason, PREFLIGHT_FAILED)


def plan(proposer: dict, *, trust_local: bool = False) -> Invocation:
    """Resolve ``[proposer]`` to an allowed combination, or refuse with exit 7."""
    agent = proposer.get("agent", "opencode")
    if agent not in CAPABILITIES:
        _refuse(f"unknown_headless_agent: {agent}")
    capability = CAPABILITIES[agent]
    mode = proposer.get("mode", "message")
    profile = proposer.get("profile", "cooperative")
    notes = []
    if agent == "acp" and not (
        proposer.get("acp_agent") or proposer.get("acp_command")
    ):
        _refuse("acp_requires_acp_agent_or_acp_command")
    output_schema = False
    if mode == "message" and profile == "cooperative":
        docker = False
        if capability.allow_none:
            allow, output_schema = "none", capability.output_schema
        else:
            allow = "read-only"
            notes.append(
                f"read-only allows {capability.read_only}: host-wide reads are possible"
            )
    elif mode == "message" and profile == "contained":
        # --allow none and --output-schema are unavailable with --docker.
        allow, docker = "read-only", True
    elif mode == "files" and profile == "contained":
        allow, docker = "yolo", True
        notes.append("the container mounts only the workspace")
    elif mode == "files" and profile == "cooperative":
        if not trust_local:
            _refuse("files_mode_on_the_host_requires_trust_local")
        allow, docker = "yolo", False
        notes.append("--trust-local: the agent runs with every tool on the host")
    else:
        _refuse(f"unsupported_combination: {mode} x {profile}")
    billing = proposer.get("billing", "subscription")
    if not capability.billing:
        if billing != "subscription":
            _refuse(f"billing_is_claude_and_codex_only: {agent}")
        billing = None
    limit = ARGV_PROMPT_BYTES if capability.prompt == "argv" else STDIN_PROMPT_BYTES
    requested = proposer.get("max_prompt_bytes") or 0
    if requested > limit:
        _refuse(f"max_prompt_bytes_above_{capability.prompt}_limit: {limit}")
    return Invocation(
        agent=agent,
        mode=mode,
        profile=profile,
        allow=allow,
        docker=docker,
        output_schema=output_schema,
        billing=billing,
        model=proposer.get("model") or None,
        effort=proposer.get("effort") or None,
        timeout_seconds=max(1, round(duration(proposer.get("timeout", "15m")))),
        prompt_bytes=requested or limit,
        acp_agent=proposer.get("acp_agent") or None,
        acp_command=proposer.get("acp_command") or None,
        notes=tuple(notes),
    )


# Variables by which a harness marks its own session. An agent started from
# inside one must not inherit them (Claude Code refuses to nest, for one).
HARNESS_SESSION = (
    "OPENCODE",
    "OPENCODE_SESSION_ID",
    "OPENCODE_TERMINAL",
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
)
# OpenCode applies the user's default_agent (often "plan", which refuses to
# write code) to `opencode run`. A project file in the workspace pins the agent;
# Headless's permissions (OPENCODE_CONFIG_CONTENT) still take precedence.
OPENCODE_WORKSPACE_CONFIG = {
    "$schema": "https://opencode.ai/config.json",
    "default_agent": "build",
}


def strip_harness(base) -> dict:
    """A copy of ``base`` without the variables by which a harness marks its session."""
    return {key: value for key, value in base.items() if key not in HARNESS_SESSION}


def environment(invocation: Invocation, base: dict | None = None) -> dict:
    """The agent's environment. Billing goes through HEADLESS_BILLING (the SDK has no argument)."""
    env = strip_harness(os.environ if base is None else base)
    env.pop("HEADLESS_BILLING", None)
    if invocation.billing:
        env["HEADLESS_BILLING"] = invocation.billing
    return env


def prepare_workspace(invocation: Invocation, workspace: Path):
    """Pin what an agent would otherwise take from the user's own configuration."""
    if invocation.agent == "opencode":
        config = workspace / "opencode.json"
        if not config.exists():
            config.write_text(json.dumps(OPENCODE_WORKSPACE_CONFIG, indent=2) + "\n")


# Headless mounts .config/opencode as a whole. It may contain service credentials,
# plugins or unrelated secrets, so never seed a container with the real directory.
# OpenCode v1 keeps provider logins in its XDG data directory; Headless seeds that
# file only with the fork's opencode-docker-auth-seed feature. OpenCode v2 keeps
# them in its database, which is never copied.
AUTH_FILES = {
    "claude": (".claude/.credentials.json", ".claude/auth.json"),
    "codex": (".codex/auth.json",),
    "opencode": (".local/share/opencode/auth.json",),
    "pi": (".pi/agent/auth.json",),
    "gemini": (".gemini/oauth_creds.json",),
}


@contextmanager
def contained_environment(invocation, workspace, base=None):
    """Stage named authentication files only; never copy host settings or a DB.

    DB-backed native authentication needs a portable container login. Copying the
    native database would disclose other sessions and invalidate containment.
    """
    env = environment(invocation, base)
    if not invocation.docker:
        yield env
        return
    from ..formats import read_regular

    with TemporaryDirectory(prefix=".ue-auth-", dir=workspace.parent) as temporary:
        source = Path(env.get("HOME", str(Path.home())))
        home = Path(temporary)
        home.chmod(0o700)
        for relative in AUTH_FILES.get(invocation.agent, ()):
            try:
                data = read_regular(source, relative, 1048576)
            except (OSError, EvolveError):
                continue
            destination = home / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            destination.chmod(0o600)
        for key in list(env):
            if key.startswith(("XDG_", "OPENCODE_")) or key in {
                "CODEX_HOME",
                "CLAUDE_CONFIG_DIR",
                "PI_CODING_AGENT_HOME",
                "GEMINI_HOME",
                "AWS_PROFILE",
                "GOOGLE_APPLICATION_CREDENTIALS",
            }:
                env.pop(key, None)
        # Retain front-end transport settings and only this agent's credentials.
        credentials = {
            "claude": {"ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"},
            "codex": {"OPENAI_API_KEY"},
            "opencode": {
                "GITHUB_TOKEN",
                "GH_TOKEN",
                "OPENAI_API_KEY",
                "ANTHROPIC_API_KEY",
            },
            "gemini": {"GEMINI_API_KEY", "GOOGLE_API_KEY"},
        }.get(invocation.agent, set())
        keep = credentials | {
            "PATH",
            "HOME",
            "LANG",
            "HEADLESS_BILLING",
            "DOCKER_HOST",
            "CONTAINER_HOST",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "NO_PROXY",
        }
        env = {key: value for key, value in env.items() if key in keep}
        env["HOME"] = str(home)
        yield env


def write_schema(directory: Path) -> Path:
    path = directory / "response.schema.json"
    path.write_text(json.dumps(RESPONSE_SCHEMA, indent=2) + "\n")
    return path


def cli_args(
    invocation: Invocation,
    workspace: Path,
    prompt_file: Path,
    *,
    schema_file: Path | None = None,
    print_command: bool = False,
    container_name: str | None = None,
) -> list[str]:
    """CLI arguments (without the executable), per the mapping table in §7.3."""
    args = [invocation.agent, "--prompt-file", str(prompt_file)]
    if invocation.model:
        args += ["--model", invocation.model]
    if invocation.effort:
        args += ["--reasoning-effort", invocation.effort]
    args += ["--allow", invocation.allow]
    if invocation.output_schema:
        if schema_file is None:
            raise ValueError("this invocation needs the response schema file")
        args += ["--output-schema", str(schema_file)]
    args += ["--work-dir", str(workspace)]
    if invocation.docker:
        args.append("--docker")
        if container_name:
            # Headless takes the value as the next argument, not after "=".
            args += ["--docker-arg", "--name=" + container_name]
    if invocation.acp_agent:
        args += ["--acp-agent", invocation.acp_agent]
    if invocation.acp_command:
        args += ["--acp-command", invocation.acp_command]
    if invocation.billing:
        args += ["--billing", invocation.billing]
    args += ["--timeout", str(invocation.timeout_seconds)]
    return args + (["--print-command", "--json"] if print_command else ["--usage"])


def sdk_kwargs(
    invocation: Invocation,
    workspace: Path,
    prompt: str,
    *,
    schema_file: Path | None = None,
    base_env: dict | None = None,
    container_name: str | None = None,
) -> dict:
    """Keyword arguments for ``headless_cli.AsyncHeadless.run`` (or ``Headless.run``)."""
    kwargs = {
        "prompt": prompt,
        "allow": invocation.allow,
        "work_dir": str(workspace),
        "docker": invocation.docker,
        "timeout_seconds": invocation.timeout_seconds,
        "process_timeout_seconds": invocation.timeout_seconds + KILL_MARGIN,
        "usage": True,
        "env": environment(invocation, base_env),
        "check": False,
    }
    if invocation.model:
        kwargs["model"] = invocation.model
    if invocation.effort:
        kwargs["reasoning_effort"] = invocation.effort
    if invocation.output_schema:
        if schema_file is None:
            raise ValueError("this invocation needs the response schema file")
        kwargs["output_schema"] = str(schema_file)
    if invocation.acp_agent:
        kwargs["acp_agent"] = invocation.acp_agent
    if invocation.acp_command:
        kwargs["acp_command"] = invocation.acp_command
    if invocation.docker and container_name:
        kwargs["docker_args"] = ["--name=" + container_name]
    return kwargs


def _version(text: str) -> tuple[int, ...] | None:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(part) for part in match.groups()) if match else None


def _call(binary, args, env, timeout=60):
    try:
        return subprocess.run(
            [binary, *args], capture_output=True, text=True, env=env, timeout=timeout
        )
    except FileNotFoundError:
        _refuse(f"headless_not_found: {binary}")
    except subprocess.TimeoutExpired:
        _refuse(f"headless_timed_out: {' '.join(args[:2])}")


def _sdk_data(result, command):
    try:
        envelope = json.loads(result.stdout)
    except ValueError:
        _refuse(f"headless_{command}_not_sdk_json")
    if (
        not isinstance(envelope, dict)
        or envelope.get("protocolVersion") != SDK_PROTOCOL
        or envelope.get("type") != "result"
        or envelope.get("command") != command
        or not isinstance(envelope.get("data"), dict)
    ):
        _refuse(f"headless_sdk_protocol_mismatch: {command}")
    return envelope["data"]


def preflight(
    invocation: Invocation,
    workspace: Path,
    *,
    binary: str = "headless",
    env: dict | None = None,
) -> dict:
    """Check everything an attempt needs, without running the agent. Refuses with exit 7.

    The returned record (versions, the agent's check row, and the effective
    command from ``--print-command --json``) belongs in ``run.json``.
    """
    env = environment(invocation, env)
    version_text = _call(binary, ["--version"], env).stdout.strip()
    version = _version(version_text)
    if version is None or version < MINIMUM_HEADLESS:
        _refuse(f"headless_too_old: {version_text or 'unknown'} (0.7.0 or later)")
    capabilities = _sdk_data(
        _call(binary, ["capabilities", "--sdk-format", "json"], env), "capabilities"
    )
    if invocation.agent not in capabilities.get("agents", []):
        _refuse(f"headless_does_not_know_agent: {invocation.agent}")
    features = sorted(capabilities.get("features") or [])
    check = _sdk_data(_call(binary, ["--check", "--sdk-format", "json"], env), "check")
    row = next(
        (a for a in check.get("agents", []) if a.get("agent") == invocation.agent), None
    )
    if not row or not row.get("available"):
        _refuse(f"agent_unavailable: {invocation.agent}")
    notes = []
    if invocation.agent == "opencode":
        found = _version(str(row.get("version")))
        if (
            not invocation.docker
            and found
            and found[0] >= 2
            and OPENCODE_V2_FEATURE not in features
        ):
            # Upstream 0.7.0 passes v1-only flags, and a v2 background service
            # ignores the read-only permissions Headless supplies.
            _refuse(
                f"headless_lacks_opencode_v2_support: OpenCode {row.get('version')} "
                "needs the Headless fork 0.7.1 or later"
            )
        if invocation.docker and OPENCODE_AUTH_SEED_FEATURE not in features:
            notes.append(
                "this Headless does not seed OpenCode's auth.json into containers; "
                "only API-key variables can authenticate"
            )
    if invocation.agent == "claude" and invocation.allow == "none":
        found = _version(str(row.get("version")))
        if found is None or found < MINIMUM_CLAUDE_FOR_NONE:
            _refuse(
                f"claude_too_old_for_allow_none: {row.get('version')} (2.1.299 or later)"
            )
    docker = check.get("docker") or {}
    if invocation.docker and not docker.get("available"):
        _refuse("docker_unavailable_for_contained_proposer")
    schema = write_schema(workspace) if invocation.output_schema else None
    prompt = workspace / "packet.md"
    created = not prompt.exists()
    if created:
        prompt.write_text("preflight\n")
    try:
        printed = _call(
            binary,
            cli_args(
                invocation,
                workspace,
                prompt,
                schema_file=schema,
                print_command=True,
                # Exercise the attempt's exact container-name arguments.
                container_name="ue-preflight" if invocation.docker else None,
            ),
            env,
        )
    finally:
        if created:
            prompt.unlink()
    try:
        effective = json.loads(printed.stdout)
    except ValueError:
        effective = None
    if printed.returncode or not isinstance(effective, dict):
        _refuse("print_command_failed: " + (printed.stderr or printed.stdout)[-500:])
    if effective.get("agent") != invocation.agent:
        _refuse(f"print_command_agent_mismatch: {effective.get('agent')}")
    return {
        "headless_version": ".".join(map(str, version)),
        "sdk_protocol": SDK_PROTOCOL,
        "features": features,
        "agent": row,
        "docker": docker if invocation.docker else None,
        "effective": effective,
        "invocation": asdict(invocation),
        "capability": asdict(CAPABILITIES[invocation.agent]),
        "notes": notes,
    }


@dataclass
class Attempt:
    number: int
    # ok, empty, failed, timeout, billing_unavailable, unavailable, cancelled
    outcome: str
    retryable: bool
    exit_code: int | None
    final_message: str
    usage: dict
    seconds: float
    stderr: str = ""


def _classify(number, code, message, usage, seconds, stderr) -> Attempt:
    if code == BILLING_UNAVAILABLE:
        outcome, retryable = "billing_unavailable", False
    elif code:
        outcome, retryable = "failed", True
    elif not message.strip():
        outcome, retryable = "empty", True
    else:
        outcome, retryable = "ok", False
    return Attempt(
        number, outcome, retryable, code, message, usage, seconds, stderr[-4000:]
    )


def run_cli(
    invocation: Invocation,
    workspace: Path,
    *,
    number: int = 1,
    binary: str = "headless",
    prompt_file: Path | None = None,
    env: dict | None = None,
    container_name: str | None = None,
    cancel=None,
) -> Attempt:
    """One attempt through the CLI. The outer kill fires at timeout + ``KILL_MARGIN`` s.

    ``cancel`` (a ``threading.Event``) ends the call early: Headless's group gets
    SIGTERM, then SIGKILL after ``TERM_GRACE`` s, and the attempt is ``cancelled``
    with the usage Headless reported, if any, else ``missing``.
    """
    prompt_file = prompt_file or workspace / "packet.md"
    prepare_workspace(invocation, workspace)
    schema = write_schema(workspace) if invocation.output_schema else None
    # A slot of the model's pool (UNIVERSAL_EVOLVE_CALL_SLOTS) is held from just
    # before Headless starts until it has exited. The wait is outside the call's
    # own timeout and its recorded seconds; no slot, no call, nothing spent.
    try:
        slot = slots.call_slot(invocation.model, cancel=cancel)
        slot.__enter__()
    except EvolveError as exc:
        return Attempt(
            number,
            "cancelled" if "cancelled" in exc.reason else "unavailable",
            False,
            None,
            "",
            {
                "schema": "universal-evolve/usage/1",
                "usage_status": "not_applicable",
                "raw": {"reason": exc.reason},
            },
            0.0,
            exc.reason,
        )
    try:
        return _run_cli(
            invocation,
            workspace,
            number,
            binary,
            prompt_file,
            schema,
            env,
            container_name,
            cancel,
        )
    finally:
        slot.__exit__(None, None, None)


def _run_cli(
    invocation,
    workspace,
    number,
    binary,
    prompt_file,
    schema,
    env,
    container_name,
    cancel,
) -> Attempt:
    start = time.monotonic()
    try:
        process = subprocess.Popen(
            [
                binary,
                *cli_args(
                    invocation,
                    workspace,
                    prompt_file,
                    schema_file=schema,
                    container_name=container_name,
                ),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=environment(invocation, env),
            cwd=workspace,
            start_new_session=True,
        )
    except OSError as exc:
        return Attempt(
            number,
            "unavailable",
            False,
            None,
            "",
            headless_usage.normalize(None),
            0.0,
            str(exc),
        )
    try:
        stdout, stderr, ended = wait(
            process, invocation.timeout_seconds + KILL_MARGIN, cancel
        )
    except BaseException:
        # The caller was signalled; this CLI has its own session. SIGTERM first so
        # Headless forwards it to the agent's detached group before it exits.
        _terminate(process)
        raise
    if ended == "timeout":
        return Attempt(
            number,
            "timeout",
            True,
            None,
            "",
            headless_usage.normalize(None),
            time.monotonic() - start,
            stderr[-4000:],
        )
    if ended == "cancelled":
        # The call may have spent: keep what Headless reported, never a zero.
        _, usage = headless_usage.from_stdout(stdout)
        return Attempt(
            number,
            "cancelled",
            False,
            None,
            "",
            usage,
            time.monotonic() - start,
            stderr[-4000:],
        )
    message, usage = headless_usage.from_stdout(stdout)
    return _classify(
        number, process.returncode, message, usage, time.monotonic() - start, stderr
    )


def wait(process, seconds: float, cancel=None) -> tuple[str, str, str | None]:
    """(stdout, stderr, how it ended) for a process in its own session.

    ``how`` is None when the process exited by itself, else ``timeout`` (after
    ``seconds``) or ``cancelled`` (``cancel`` was set); both end its group with
    ``_terminate``. Without ``cancel`` this is one blocking ``communicate``.
    """
    deadline = time.monotonic() + seconds
    while True:
        if cancel is not None and cancel.is_set():
            return (*_terminate(process), "cancelled")
        left = deadline - time.monotonic()
        if left <= 0:
            return (*_terminate(process), "timeout")
        try:
            stdout, stderr = process.communicate(
                timeout=left if cancel is None else min(left, CANCEL_POLL)
            )
        except subprocess.TimeoutExpired:
            continue
        return stdout, stderr, None


def _terminate(process) -> tuple[str, str]:
    """SIGTERM Headless's group, then SIGKILL after ``TERM_GRACE`` seconds."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        return process.communicate(timeout=TERM_GRACE)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        return process.communicate(timeout=TERM_GRACE)
    except subprocess.TimeoutExpired:
        # A descendant left the group and still holds the pipes.
        process.wait()
        return "", ""


async def run_sdk(
    invocation: Invocation,
    workspace: Path,
    *,
    number: int = 1,
    binary: str | None = None,
    env: dict | None = None,
    container_name: str | None = None,
) -> Attempt:
    """One attempt through the Python SDK (``pip install universal-evolve[headless]``).

    The SDK starts from ``os.environ`` and only adds ``env`` to it, so it cannot
    remove a variable. Callers that need an exact environment (contained
    proposers) must replace ``os.environ`` first, as the disposable worker does.
    """
    from headless_cli import (
        AsyncHeadless,
        HeadlessError,
        HeadlessNotFoundError,
        HeadlessProtocolError,
        HeadlessVersionError,
    )

    prompt = (workspace / "packet.md").read_text()
    prepare_workspace(invocation, workspace)
    schema = write_schema(workspace) if invocation.output_schema else None
    kwargs = sdk_kwargs(
        invocation,
        workspace,
        prompt,
        schema_file=schema,
        base_env=env,
        container_name=container_name,
    )
    start = time.monotonic()

    def failed(outcome, retryable, detail, code=None):
        return Attempt(
            number,
            outcome,
            retryable,
            code,
            "",
            headless_usage.normalize(None),
            time.monotonic() - start,
            str(detail)[-4000:],
        )

    try:
        client = AsyncHeadless(binary, env=kwargs["env"])
        result = await client.run(invocation.agent, **kwargs)
    except (subprocess.TimeoutExpired, TimeoutError) as exc:
        return failed("timeout", True, exc)
    except (HeadlessNotFoundError, HeadlessVersionError, HeadlessProtocolError) as exc:
        # The installation is wrong, which no retry fixes.
        return failed("unavailable", False, exc)
    except HeadlessError as exc:
        code = exc.result.returncode or 1
        return failed(
            "billing_unavailable" if code == BILLING_UNAVAILABLE else "failed",
            code != BILLING_UNAVAILABLE,
            exc,
            code,
        )
    code = result.command.returncode
    if result.sdk is not None and getattr(result.sdk, "exit_code", 0):
        code = code or result.sdk.exit_code
    return _classify(
        number,
        code,
        result.final_message,
        headless_usage.normalize(result.usage),
        time.monotonic() - start,
        result.command.stderr,
    )


def attempts(run_one, limit: int) -> list[Attempt]:
    """Retry non-zero exits, timeouts and empty answers, up to ``limit`` attempts.

    ``run_one(number)`` makes one attempt. Parse failures are the caller's: they
    are the packet's outcome and are never retried, so their rate stays visible.
    """
    made = []
    for number in range(1, limit + 1):
        attempt = run_one(number)
        made.append(attempt)
        if attempt.outcome == "ok" or not attempt.retryable:
            break
    return made
