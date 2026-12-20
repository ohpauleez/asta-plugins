"""Shinka's fixed Headless CLI shape, with policy and provenance enforced outside Shinka.

Plan §10.5. Shinka runs ``<command> <agent> --prompt-file P --work-dir W --allow
read-only --usage [--model M] [--reasoning-effort E]`` (``shinka/llm/providers/
headless.py``) and kills it at ``SHINKA_HEADLESS_TIMEOUT``. The shim pins the agent,
model and effort, applies the §7.3 permissions without an output schema (Shinka
parses plain text), enforces the prompt limit and the cost threshold, and runs
Headless in its own session, ending its whole process group (and container) on a
timeout or a signal before Shinka's own kill. Every call, refusals included, is a
row in the usage sidecar.
"""

import argparse
import contextlib
import dataclasses
import fcntl
import hashlib
import math
import os
import secrets
import signal
import socket
import subprocess
import tempfile
import threading
import time
import tomllib
from pathlib import Path

from . import defaults, slots
from .config import work_root
from .errors import EvolveError
from .formats import atomic_write, dumps, loads, timestamp
from .headless_usage import from_stdout, normalize
from .proposers import headless
from .recovery import GRACEFUL_SECONDS, kill_record
from .schemas import validate

SCHEMA = "universal-evolve/shim-config/1"
ROW_SCHEMA = "universal-evolve/shim-usage/1"
POLICY_KEYS = {
    "schema",
    "proposer",
    "headless",
    "sidecar",
    "work_root",
    "budget",
    "no_cost_limit",
    "shinka_timeout",
}
# Four Headless calls plus one optional immutable-image version probe (60 s each).
# Subsequent environment setup uses the process-local image-probe cache.
PREFLIGHT_SECONDS = (
    defaults.PREFLIGHT_CALLS * defaults.PREFLIGHT_CALL_SECONDS
    + defaults.IMAGE_PROBE_SECONDS
)
# Container removal, the final reap and the shim's own start-up.
CLEANUP_SECONDS = 30
# Exit codes of calls the shim refused before Headless ran (no spend). The cost
# refusal is exit 4, as for any budget limit, not Headless's 78 (billing).
COST_REFUSED = 4
PROMPT_TOO_LARGE = 12
DEADLINE_REFUSED = 75
TIMED_OUT = 124
UNAVAILABLE = 127
REFUSALS = {"cost_limit", "unknown_cost", "prompt_too_large", "deadline", "signalled"}
MISSING = {"schema": "universal-evolve/usage/1", "usage_status": "missing"}
NOT_APPLICABLE = {
    "schema": "universal-evolve/usage/1",
    "usage_status": "not_applicable",
}


def shinka_timeout(seconds: int) -> int:
    """``SHINKA_HEADLESS_TIMEOUT`` for a proposer timeout: the shim always finishes first.

    Shinka SIGKILLs the shim at this limit, which would orphan Headless. The shim
    needs its preflight, Headless's own timeout plus the outer kill margin, the
    SIGTERM grace and the clean-up.
    """
    return (
        seconds
        + headless.KILL_MARGIN
        + PREFLIGHT_SECONDS
        + GRACEFUL_SECONDS
        + CLEANUP_SECONDS
    )


def plan(proposer: dict) -> headless.Invocation:
    """The §7.3 combination for Shinka's calls, answering in plain text.

    Shinka applies SEARCH/REPLACE blocks or a fenced program from the final
    message (``shinka/edit``), so Claude and Codex keep ``--allow none`` but get no
    output schema: the engine's JSON response shape would be unusable to Shinka.
    """
    invocation = headless.plan({**proposer, "kind": "headless", "mode": "message"})
    return dataclasses.replace(invocation, output_schema=False)


def prompt_key(prompt: bytes) -> str:
    """Joins a call to Shinka's copy of its prompt.

    Shinka copies each prompt with ``read_text``, which turns ``\\r\\n`` and ``\\r``
    into ``\\n``; both sides hash the normalized bytes.
    """
    return hashlib.sha256(
        prompt.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    ).hexdigest()


def parse_sidecar(data: bytes) -> list[dict]:
    """Sidecar rows; a corrupt line is a row with ``missing`` usage, never dropped."""
    rows = []
    for number, line in enumerate(data.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("usage"), dict):
                raise EvolveError("not_a_sidecar_row")
            validate("usage", row["usage"])
        except EvolveError:
            row = {
                "schema": ROW_SCHEMA,
                "corrupt": True,
                "line": number,
                "outcome": "unknown",
                "usage": dict(MISSING),
            }
        rows.append(row)
    return rows


def _journal(path: Path) -> list[dict]:
    """Evaluator usage records; a corrupt line counts as ``missing`` usage."""
    records = []
    if path.exists():
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                usage = loads(line)["usage"]
                for record in usage:
                    validate("usage", record)
                records.extend(usage)
            except (EvolveError, KeyError, TypeError):
                records.append(dict(MISSING))
    return records


def _unknown(record: dict) -> bool:
    return record.get("usage_status") == "missing" or (
        record.get("usage_status") != "not_applicable" and record.get("cost") is None
    )


def load_policy(path) -> dict:
    policy = tomllib.loads(Path(path).read_text())
    if (
        set(policy) - POLICY_KEYS
        or policy.get("schema") != SCHEMA
        or not {"proposer", "headless", "sidecar", "work_root", "budget"} <= set(policy)
    ):
        raise EvolveError("invalid_shim_policy", 3)
    validate(
        "proposer-config",
        {"schema": "universal-evolve/proposer-config/1", **policy["proposer"]},
    )
    if not policy["proposer"].get("model"):
        raise EvolveError("shim_policy_requires_a_pinned_model", 7)
    if not policy["budget"]["cost_usd"] > 0 and not policy.get("no_cost_limit"):
        raise EvolveError(
            "cost_limit_required: export with budget.cost_usd > 0 or --no-cost-limit", 7
        )
    return policy


def _arguments(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("agent", nargs="?")
    parser.add_argument("--prompt-file", type=Path)
    parser.add_argument("--work-dir")
    parser.add_argument("--allow", choices=["read-only"])
    parser.add_argument("--usage", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--reasoning-effort")
    parser.add_argument("--check", action="store_true")
    try:
        return parser.parse_args(argv)
    except SystemExit as exc:
        raise EvolveError("unsupported_shinka_headless_arguments", 2) from exc


def _outer_timeout(policy) -> float:
    """The limit at which Shinka kills the shim: its environment, else the export's."""
    try:
        value = float(os.environ["SHINKA_HEADLESS_TIMEOUT"])
        if value > 0:
            return value
    except (KeyError, ValueError):
        pass
    return float(policy.get("shinka_timeout") or math.inf)


class _Cancelled(BaseException):
    pass


@contextlib.contextmanager
def _signals(state):
    """SIGTERM, SIGINT and SIGHUP cancel the call while one runs, else wait for it."""

    def handler(signum, frame):
        state["signal"] = signum
        if state.get("armed"):
            raise _Cancelled(signum)

    if threading.current_thread() is not threading.main_thread():
        yield
        return
    names = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    previous = {name: signal.signal(name, handler) for name in names}
    try:
        yield
    finally:
        for name, value in previous.items():
            signal.signal(name, value)


def _terminate(process, container):
    """SIGTERM Headless's process group; SIGKILL after a grace longer than the SDK's 2 s."""
    if process.returncode is not None and process.stdout.closed:
        return "", ""  # it had finished when the signal came
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        output = process.communicate(timeout=GRACEFUL_SECONDS)
    except subprocess.TimeoutExpired:
        output = None
    if container:
        _remove_container(container)
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    if output is None:
        try:
            output = process.communicate(timeout=GRACEFUL_SECONDS)
        except subprocess.TimeoutExpired:
            # A descendant left the group and still holds the pipes.
            output = ("", "")
    return output


def _remove_container(name):
    # As the native runner does for a contained attempt (recovery.kill_record).
    kill_record(
        {
            "host": socket.gethostname(),
            "pid": None,
            "start": None,
            "container": ["docker", name],
        }
    )


def _execute(command, workspace, env, timeout, container, state):
    """Run Headless in its own session. Returns (stdout, stderr, exit code, outcome).

    The outcome is ``None`` when Headless finished by itself.
    """
    if state.get("signal"):
        return "", "", None, "signalled"
    try:
        process = subprocess.Popen(
            command,
            cwd=workspace,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError as exc:
        return "", str(exc), None, "unavailable"
    outcome = None
    try:
        state["armed"] = True
        try:
            if state.get("signal"):
                raise _Cancelled(state["signal"])
            stdout, stderr = process.communicate(timeout=timeout)
        finally:
            state["armed"] = False
    except subprocess.TimeoutExpired:
        outcome = "timeout"
    except _Cancelled:
        outcome = "cancelled"
    if outcome is None:
        if container and process.returncode:
            _remove_container(container)
        return stdout, stderr, process.returncode, None
    stdout, stderr = _terminate(process, container)
    return stdout or "", stderr or "", None, outcome


def _outcome(row: dict) -> str:
    """A finished call's outcome, as the native runner classifies attempts."""
    if row.get("outcome"):
        return row["outcome"]
    code = row.get("exit_code")
    if code is None:
        return "unknown"
    return "ok" if code == 0 else "billing_unavailable" if code == 78 else "failed"


def run(policy_path, argv):
    started = time.monotonic()
    policy = load_policy(policy_path)
    args = _arguments(argv)
    pinned = policy["proposer"]
    if not args.check:
        # Shinka passes what its route names; anything but the export's pin is refused.
        for key, value in (
            ("agent", args.agent),
            ("model", args.model),
            ("effort", args.reasoning_effort),
        ):
            if (value or "") != (pinned.get(key) or ""):
                raise EvolveError(f"shinka_route_differs_from_pinned_policy: {key}", 7)
    invocation = plan(pinned)
    root = work_root(Path(policy["work_root"]))
    root.mkdir(parents=True, exist_ok=True)
    sidecar = Path(policy["sidecar"])
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shinka-", dir=root) as directory:
        workspace = Path(directory)
        headless.prepare_workspace(invocation, workspace)
        record = headless.preflight(invocation, workspace, binary=policy["headless"])
        if args.check:
            return "available\n", 0
        if not args.prompt_file or not args.usage:
            raise EvolveError("shinka_prompt_and_usage_required", 2)
        prompt = args.prompt_file.read_bytes()
        row = {
            "schema": ROW_SCHEMA,
            "prompt": args.prompt_file.name,
            "prompt_key": prompt_key(prompt),
            "prompt_bytes": len(prompt),
            "at": timestamp(),
            "usage": dict(MISSING),
            "outcome": None,
            "exit_code": None,
            "preflight": record,
        }
        state = {}
        # This is an advisory serialization lock, not a database transaction.
        # A killed shim releases it. Shinka itself already serializes these calls.
        with sidecar.with_suffix(".lock").open("a+b") as lock, _signals(state):
            fcntl.flock(lock, fcntl.LOCK_EX)
            prefix = sidecar.read_bytes() if sidecar.exists() else b""

            def write(update):
                row.update(update)
                atomic_write(sidecar, prefix + (dumps(row) + "\n").encode())

            refusal = _refusal(policy, invocation, prompt, prefix, sidecar, started)
            if refusal is None and state.get("signal"):
                refusal = (
                    "signalled",
                    128 + state["signal"],
                    "signalled before the call",
                )
            if refusal:
                outcome, code, detail = refusal
                write(
                    {
                        "outcome": outcome,
                        "exit_code": code,
                        "detail": detail,
                        "usage": dict(NOT_APPLICABLE),
                    }
                )
                return "", code
            (workspace / "packet.md").write_bytes(prompt)
            container = "ue-shim-" + secrets.token_hex(6) if invocation.docker else None
            command = [
                policy["headless"],
                *headless.cli_args(
                    invocation,
                    workspace,
                    workspace / "packet.md",
                    container_name=container,
                ),
            ]
            # Crash before the terminal write leaves a counted unknown attempt.
            write({"container": container})
            # Shinka makes one call at a time; a crowded pool delays it before its
            # own deadline starts. The slot is released once Headless has exited.
            with slots.call_slot(invocation.model):
                begun = time.monotonic()
                with headless.contained_environment(invocation, workspace) as env:
                    stdout, stderr, code, outcome = _execute(
                        command,
                        workspace,
                        env,
                        invocation.timeout_seconds + headless.KILL_MARGIN,
                        container,
                        state,
                    )
                seconds = time.monotonic() - begun
            if outcome is None:
                message, usage = from_stdout(stdout)
                outcome = headless._classify(
                    1, code, message, usage, seconds, stderr
                ).outcome
            elif outcome in {"signalled", "unavailable"}:
                usage = dict(NOT_APPLICABLE)  # Headless never started
            else:
                # A cancelled or timed-out call may have spent: its usage is unknown.
                usage = normalize(None)
            write(
                {
                    "usage": usage,
                    "outcome": outcome,
                    "exit_code": code,
                    "seconds": round(seconds, 3),
                    "stderr": stderr[-4000:],
                }
            )
        if state.get("signal"):
            return "", 128 + state["signal"]
        if outcome == "timeout":
            return "", TIMED_OUT
        if outcome == "unavailable":
            return "", UNAVAILABLE
        return stdout, code


def _refusal(policy, invocation, prompt, prefix, sidecar, started):
    """Why the shim will not run this call, as (outcome, exit code, detail), or None."""
    if len(prompt) > invocation.prompt_bytes:
        return (
            "prompt_too_large",
            PROMPT_TOO_LARGE,
            f"{len(prompt)} > {invocation.prompt_bytes} bytes",
        )
    budget = policy["budget"]
    if budget["cost_usd"] > 0:
        rows = parse_sidecar(prefix)
        evaluator = _journal(sidecar.parent / "evaluation-usage.jsonl")
        records = [r["usage"] for r in rows] + evaluator
        counted = sum(
            r.get("cost") or 0
            for r in records
            if r.get("cost_basis") in budget["cost_bases"]
        )
        if counted >= budget["cost_usd"]:
            return "cost_limit", COST_REFUSED, f"{counted} >= {budget['cost_usd']}"
        if budget["unknown_cost"] == "stop" and any(map(_unknown, records)):
            return "unknown_cost", COST_REFUSED, "usage of an earlier call is unknown"
    left = (
        _outer_timeout(policy)
        - (time.monotonic() - started)
        - GRACEFUL_SECONDS
        - CLEANUP_SECONDS
    )
    if left < invocation.timeout_seconds + headless.KILL_MARGIN:
        return (
            "deadline",
            DEADLINE_REFUSED,
            f"SHINKA_HEADLESS_TIMEOUT leaves {max(0, round(left))} s; "
            f"the call needs {invocation.timeout_seconds + headless.KILL_MARGIN} s",
        )
    return None
