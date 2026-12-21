"""Native unattended ask/tell loop with permanently counted physical calls.

Each thread has its own SQLite connection. Proposer calls run in registered,
disposable processes (with a named container when contained), outside any
transaction. A crash can repeat a call, never refund it or repeat an outcome.

Only limits, cost thresholds and the operator (stop, SIGINT, SIGTERM) stop a
run. Any other runner failure cancels the in-flight calls (still counted),
leaves their packets leased and the run as a crash would, and exits non-zero;
a later ``run`` resumes those packets.
"""

import base64
import contextlib
import fcntl
import os
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import engine, slots, techniques
from .auxiliary import due as notes_due
from .auxiliary import literature_check, notes, research
from .config import normalize, work_root
from .errors import EvolveError
from .formats import (
    atomic_write,
    clone,
    dumps,
    duration,
    loads,
    now,
    publish_files,
    timestamp,
    toml_dump,
)
from .projector import research_due, sync
from .proposers import headless
from .recovery import kill_record, open_run, publication, recover
from .store import maintenance, next_id, owner, process_start, usage, values

POLL = 0.1
# Seconds between a running attempt's maintenance transactions (stop grace,
# lease expiry and renewal). Cancellation by this runner is checked every POLL.
MAINTENANCE = 1.0
OUTPUT_BYTES = 32 * 1024**2
# Consecutive packet_too_large refusals, with nothing issued in between, after
# which the runner gives up (exit 12) and leaves the run active.
TOO_LARGE_LIMIT = 10
# Message mode sends each packet in one prompt; the default when unset (§4.4).
DEFAULT_PROMPT_BYTES = 120_000


def response_bytes(result):
    return (
        base64.b64decode(result["raw_message_b64"], validate=True)
        if "raw_message_b64" in result
        else result["final_message"].encode()
    )


def transport_warning(config, proposer, *, seed_bytes=None):
    """A legal candidate may not fit this proposer's prompt in message mode."""
    if proposer["mode"] != "message":
        return None
    limit = proposer.get("max_prompt_bytes") or DEFAULT_PROMPT_BYTES
    largest = config["candidate"]["max_bytes"]
    if largest <= limit:
        return None
    who = proposer.get("agent") or proposer["kind"]
    size_note = (
        f"; current seed is {seed_bytes} bytes" if seed_bytes is not None else ""
    )
    return (
        f"candidate.max_bytes ({largest}) exceeds the {who} prompt limit ({limit} bytes)"
        f"{size_note}: a valid candidate can become too large to send in message mode "
        f"(packet_too_large); set candidate.max_bytes <= {limit} if candidates stay smaller."
    )


def configure(store, overrides, trust_local, binary, no_cost_limit=False):
    from .config import custom_provider_lacks_variants

    run = store.read()["run"]
    if run.get("import") or run["status"] not in {"active", "draining"}:
        raise EvolveError("run_" + run["status"], 10)
    raw = clone(run["config"])
    raw.pop("engine", None)
    raw["schema"] = "universal-evolve/task/1"
    was_in_session = raw["proposer"]["kind"] == "in-session"
    if was_in_session:
        # Never pick an unattended agent, model and spend on the operator's behalf.
        if not overrides.get("kind"):
            raise EvolveError(
                "run_requires_proposer: this run's proposer is in-session; "
                "pass --proposer headless or --proposer command",
                7,
            )
        if overrides["kind"] == "headless" and overrides.get("mode") is None:
            raw["proposer"]["mode"] = "message"
    model_changed = overrides.get("model") is not None and overrides.get(
        "model"
    ) != raw["proposer"].get("model")
    providers_changed = overrides.get(
        "opencode_providers"
    ) is not None and overrides.get("opencode_providers") != raw["proposer"].get(
        "opencode_providers"
    )
    raw["proposer"].update({k: v for k, v in overrides.items() if v is not None})
    if (
        overrides.get("effort") is None
        and (was_in_session or model_changed or providers_changed)
        and raw["proposer"].get("kind") == "headless"
        and raw["proposer"].get("agent", "opencode") == "opencode"
    ):
        providers_path = raw["proposer"].get("opencode_providers") or os.environ.get(
            "UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"
        )
        if custom_provider_lacks_variants(raw["proposer"].get("model"), providers_path):
            raw["proposer"]["effort"] = ""
    config = normalize(raw)
    proposer = config["proposer"]
    if (
        proposer["kind"] == "headless"
        and not config["budget"]["cost_usd"]
        and not no_cost_limit
    ):
        raise EvolveError(
            "cost_limit_required: set budget.cost_usd (start --set budget.cost_usd=N, "
            "or extend RUN --cost-usd N) or pass --no-cost-limit",
            7,
        )
    for packet in store.read()["packets"].values():
        if packet.get("managed") and packet["state"] == "leased":
            # Leased packets keep the base (and ensemble) they were issued under.
            previous = packet.get("proposer", {})
            expected = previous.get("configuration") or techniques.configuration(
                {**previous, "mode": packet["mode"]}
            )
            if expected != techniques.configuration(proposer):
                raise EvolveError("leased_packet_proposer_configuration_changed", 7)
    work = work_root(
        Path(run["work_root"]),
        run["config"]["engine"].get("allow_project_work_root", False),
    )
    preflight_dir = work / run["id"] / "preflight"
    preflight_dir.mkdir(parents=True, exist_ok=True)
    if proposer["kind"] == "headless":
        preflight_env = headless.provider_environment(
            proposer, os.environ, preflight_dir
        )
        invocation = headless.plan(proposer, trust_local=trust_local)
        record = headless.preflight(
            invocation, preflight_dir, binary=binary, env=preflight_env
        )
        # Headless --check detects the client, not a reachable daemon.
        if invocation.docker:
            try:
                result = subprocess.run(
                    ["docker", "info"], capture_output=True, timeout=10
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise EvolveError("docker_daemon_unavailable", 7) from exc
            if result.returncode:
                raise EvolveError("docker_daemon_unavailable", 7)
        proposer["max_prompt_bytes"] = invocation.prompt_bytes
        for choice in [*proposer.get("models", []), *proposer.get("tiers", [])]:
            headless.preflight(
                headless.plan(
                    techniques.resolve(proposer, choice), trust_local=trust_local
                ),
                preflight_dir,
                binary=binary,
            )
    else:
        import shutil

        executable = proposer["command"][0]
        if not shutil.which(executable):
            raise EvolveError("command_proposer_unavailable: " + executable, 7)
        record = {
            "kind": "command",
            "command": proposer["command"],
            "profile": "cooperative",
        }
    seed_candidates = [
        c
        for c in store.read()["candidates"].values()
        if c.get("origin") == "seed" and c.get("duplicate_of") is None
    ]
    seed_bytes = None
    if seed_candidates:
        try:
            seed_bytes = max(
                sum(len(v) for v in engine.candidate_files(store, c["id"]).values())
                for c in seed_candidates
            )
        except EvolveError:
            seed_bytes = None
    warning = transport_warning(config, proposer, seed_bytes=seed_bytes)
    warnings = [warning] if warning else []
    research_settings = config["search"].get("research")
    if research_settings and proposer["kind"] == "headless":
        # Checked without searching: the command exists and, for Asta, is logged in.
        literature = literature_check(research_settings)
        if not literature["available"]:
            raise EvolveError(
                "literature_command_unavailable: " + research_settings["command"][0], 7
            )
        if literature["authenticated"] is False:
            raise EvolveError(
                "literature_command_not_authenticated: run `asta auth login`", 7
            )
        if literature["authenticated"] is None and literature.get("detail"):
            warnings.append(
                "could not confirm that the literature command is authenticated ("
                + literature["detail"]
                + "); a failed search is recorded as research_failed"
            )
        record = {**record, "research": literature}
    elif research_settings:
        warnings.append(
            "search.research steps need a Headless proposer: this run only reports "
            "research_due"
        )
    record = {
        **record,
        "configured": timestamp(),
        "no_cost_limit": bool(no_cost_limit),
        "warnings": warnings,
    }
    with store.tx("proposer_configured", {"preflight": record}) as state:
        engine.require_search(state, accepting=True)
        current = state["run"]
        current["config"]["proposer"] = proposer
        current["profiles"]["proposer"] = proposer["profile"]
        current["proposer_preflight"] = record
        current["proposer_preflights"] = [
            *current.get("proposer_preflights", []),
            record,
        ]
        current["trust_local"] = trust_local
        if warning and warning not in current["limitations"]:
            current["limitations"] = [*current["limitations"], warning]
    # run.toml stays the configuration frozen at start (§4.6).
    atomic_write(
        store.path / "proposer.toml",
        toml_dump({"schema": "universal-evolve/proposer-config/1", **proposer}),
    )
    sync(store)
    return proposer, record


def announce(proposer, record, budget, label="run"):
    """One stderr line naming what will spend: agent, resolved model, limits."""
    effective = record.get("effective") or {}
    if proposer["kind"] == "headless":
        who = "headless " + proposer["agent"]
        model = effective.get("model") or proposer.get("model") or "agent default"
    else:
        who, model = "command " + " ".join(proposer["command"]), "n/a"
    cap = (
        f"${budget['cost_usd']:g} ({', '.join(budget['cost_bases'])})"
        if budget["cost_usd"]
        else "none"
    )
    print(
        f"universal-evolve {label}: {who}; model {model}; mode {proposer['mode']}; "
        f"profile {proposer['profile']}; concurrency {proposer['concurrency']}; "
        f"cost threshold {cap}",
        file=sys.stderr,
    )
    for warning in record.get("warnings", []) + record.get("notes", []):
        print(f"universal-evolve {label}: warning: " + warning, file=sys.stderr)


def begin_attempt(store, pid, proposer):
    with store.tx("attempt_started", {"packet": pid}) as state:
        maintenance(state)
        engine.require_search(state, accepting=True)
        packet = state["packets"][pid]
        if packet["state"] != "leased":
            raise EvolveError("lease_not_held", 11)
        if any(
            state["attempts"][aid]["state"] == "running"
            for aid in packet.get("attempt_ids", [])
        ):
            raise EvolveError("proposer_attempt_in_progress", 9)
        if (
            packet["attempts"]
            >= state["run"]["config"]["budget"]["attempts_per_packet"]
        ):
            raise EvolveError("proposer_attempts_exhausted", 4)
        aid = next_id(state, "a")
        packet["attempts"] += 1
        packet.setdefault("attempt_ids", []).append(aid)
        packet.update(managed=True, proposer=proposer)
        state["attempts"][aid] = {
            "id": aid,
            "packet": pid,
            "state": "running",
            "started": timestamp(),
            "owner": owner(),
            "process": None,
            "proposer": proposer,
        }
    return aid


def finish_attempt(store, aid, result):
    if store.read()["attempts"][aid]["state"] != "running":
        return False
    folder = store.path / "attempts" / aid
    publish_files(
        folder,
        {
            "prompt.md": (folder.with_name(aid + ".prompt")).read_bytes(),
            "response.txt": response_bytes(result),
            "usage.json": (dumps(result["usage"]) + "\n").encode(),
            "proposer.log": result.get("stderr", "").encode(),
        },
    )
    with store.tx(
        "attempt_finished", {"attempt": aid, "outcome": result["outcome"]}
    ) as state:
        attempt = state["attempts"][aid]
        if attempt["state"] != "running":
            return False
        identifiers = usage(
            state, [result["usage"]], {"attempt": aid, "packet": attempt["packet"]}
        )
        attempt.update(
            state="finished",
            finished=timestamp(),
            outcome=result["outcome"],
            seconds=result["seconds"],
            exit_code=result["exit_code"],
            usage=identifiers,
            content_present=True,
        )
        maintenance(state)
    return True


def _stop_worker(process, registered, container, reason):
    """Kill a running worker; after a clean exit only an abnormal end can leave a container."""
    if process.poll() is None or (container and (reason or process.returncode)):
        if registered:
            kill_record(registered)
        elif process.poll() is None:
            # Not yet registered: it is still blocked on stdin and ran nothing.
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)


class _NoSlot(Exception):
    """The attempt's call-slot wait was cancelled; no worker is started."""


def physical_attempt(
    store, pid, config, trust_local, binary, cancel=None, workspace_override=None
):
    if pid is None:
        with store.tx("attempt_started", {"kind": "auxiliary"}) as state:
            if state["run"]["status"] not in {"created", "active", "draining"}:
                raise EvolveError("auxiliary_requires_search_state", 10)
            aid = next_id(state, "a")
            state["attempts"][aid] = {
                "id": aid,
                "packet": None,
                "kind": "auxiliary",
                "state": "running",
                "started": timestamp(),
                "owner": owner(),
                "process": None,
                "proposer": config,
            }
    else:
        aid = begin_attempt(store, pid, config)
    current = store.read()
    workspace = (
        Path(workspace_override)
        if workspace_override is not None
        else Path(current["packets"][pid]["workspace"])
    )
    lease = current["run"]["config"]["budget"]["lease"]
    prompt = (workspace / "packet.md").read_bytes()
    folder = store.path / "attempts"
    folder.mkdir(exist_ok=True)
    atomic_write(folder / (aid + ".prompt"), prompt)
    container = (
        "ue-" + current["run"]["id"] + "-" + aid
        if config["profile"] == "contained"
        else None
    )
    request = {
        "config": config,
        "workspace": str(workspace),
        "binary": binary,
        "trust_local": trust_local,
        "container": container,
    }
    process, registered, reason, detail = None, None, None, ""
    sidecars = [folder / (aid + suffix) for suffix in (".prompt", ".stdout", ".stderr")]
    # Take the model's call slot before the worker exists, so the wait is outside
    # the attempt's deadline (timeout + KILL_MARGIN from ``start``). The worker is
    # told the slot is held, so its run_cli or run_sdk does not take another.
    slot = contextlib.ExitStack()
    try:
        slot.enter_context(slots.call_slot(config.get("model"), cancel=cancel))
    except EvolveError as exc:
        reason, detail = "cancelled", exc.reason + "\n"
    start = time.monotonic()
    with (
        slot,
        sidecars[1].open("w+b") as stdout,
        sidecars[2].open("w+b") as stderr,
    ):
        try:
            if reason:
                raise _NoSlot()
            worker_env = slots.held(
                headless.strip_harness(os.environ), config.get("model")
            )
            if config.get("kind") == "headless":
                worker_env = headless.provider_environment(
                    config, worker_env, workspace.parent / "preflight"
                )
            process = subprocess.Popen(
                [sys.executable, "-m", "universal_evolve.proposers.worker"],
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
                env=worker_env,
            )
            registered = {
                **owner(),
                "pid": process.pid,
                "start": process_start(process.pid),
                "graceful": True,
            }
            if container:
                registered["container"] = ["docker", container]
            with store.tx("attempt_registered", {"attempt": aid}) as state:
                state["attempts"][aid]["process"] = registered
            # No proposer code can run before its process is durably registered.
            process.stdin.write((dumps(request) + "\n").encode())
            process.stdin.close()
            checked = start
            while process.poll() is None:
                if cancel is not None and cancel.is_set():
                    reason = "cancelled"
                    break
                if time.monotonic() - checked >= MAINTENANCE:
                    checked = time.monotonic()
                    with store.tx("proposer_checked") as state:
                        maintenance(state)
                    latest = store.read()
                    packet = latest["packets"].get(pid)
                    if (
                        packet is not None
                        and packet["state"] != "leased"
                        or packet is None
                        and latest["run"]["status"] in {"stopped", "sealed", "failed"}
                        or latest["attempts"][aid]["state"] != "running"
                    ):
                        reason = "cancelled"
                        break
                    # Keep at least half a lease ahead; renewal never stacks.
                    if (
                        packet is not None
                        and packet["lease_epoch"] - now() < duration(lease) / 2
                    ):
                        try:
                            engine.renew(store, pid, lease)
                        except EvolveError:
                            reason = "cancelled"
                            break
                if (
                    time.monotonic() - start
                    >= duration(config["timeout"]) + headless.KILL_MARGIN
                ):
                    reason = "timeout"
                    break
                if (
                    max(
                        os.fstat(stdout.fileno()).st_size,
                        os.fstat(stderr.fileno()).st_size,
                    )
                    > OUTPUT_BYTES
                ):
                    reason = "output_too_large"
                    break
                time.sleep(POLL)
        except _NoSlot:
            pass
        except OSError as exc:
            reason = "unavailable"
            detail = str(exc) + "\n"
        finally:
            if process:
                _stop_worker(process, registered, container, reason)
        stdout.seek(0)
        stderr.seek(0)
        detail += stderr.read(OUTPUT_BYTES).decode(errors="replace")
        try:
            result = loads(stdout.read(OUTPUT_BYTES)) if not reason else None
        except EvolveError:
            result = None
    if (
        not isinstance(result, dict)
        or not {
            "outcome",
            "usage",
            "final_message",
            "retryable",
            "seconds",
            "exit_code",
        }
        <= result.keys()
    ):
        result = {
            "outcome": reason or "failed",
            "retryable": reason != "cancelled",
            "exit_code": process.returncode if process else None,
            "final_message": "",
            # No worker started without a slot: nothing was called or spent.
            "usage": {
                "schema": "universal-evolve/usage/1",
                "usage_status": "missing" if process else "not_applicable",
            },
            "seconds": time.monotonic() - start,
            "stderr": detail[-4000:],
        }
    with publication(store):
        if finish_attempt(store, aid, result):
            # The published attempt is the durable record; the sidecars were
            # only crash-safe staging. Unpublished ones are kept as evidence.
            for sidecar in sidecars:
                sidecar.unlink(missing_ok=True)
            if config["mode"] == "message" and result["outcome"] == "ok":
                result["submission"] = "attempts/" + aid
    result["attempt"] = aid
    return result


def _split_sections(markdown: str) -> list[tuple[str, str]]:
    """Split a packet into ``(heading, body)`` pairs on top-level ``# `` lines."""
    sections: list[tuple[str, list[str]]] = []
    for line in markdown.splitlines(keepends=True):
        if line.startswith("# "):
            sections.append((line.strip(), [line]))
        elif sections:
            sections[-1][1].append(line)
        else:
            sections.append(("", [line]))
    return [(heading, "".join(lines).rstrip() + "\n") for heading, lines in sections]


def _repair_prompt(workspace: Path, previous: bytes, validation: dict, config: dict):
    """Build a section-aware repair prompt that preserves mandatory sections.

    Never truncates ``# Repair Required``, ``# Objectives``, primary ``# parent``
    files, or ``# Response``. Returns ``None`` if mandatory sections alone cannot
    fit ``max_prompt_bytes`` so the caller skips repair cleanly.
    """
    from . import defaults

    maximum = config.get("max_prompt_bytes") or defaults.ARGV_PROMPT_BYTES
    if config.get("kind") == "headless":
        maximum = headless.plan(config).prompt_bytes
    original = (workspace / "packet.md").read_text(encoding="utf-8", errors="replace")
    prev_text = previous.decode("utf-8", errors="replace")
    error = validation.get("reason") or validation.get("stage") or "validation_failed"
    repair_section = (
        "# Repair Required",
        "# Repair Required\n\n"
        f"Your previous response failed pre-submission validation (`{validation.get('stage')}`):\n\n"
        f"```\n{error[:2000]}\n```\n\n"
        "Fix ONLY this validation/syntax/marker/self-check error and return a complete, "
        "valid response following the `# Response` format below. Do not report a score.\n",
    )
    sections = _split_sections(original)
    prev_section = (
        "# Your Previous Response",
        "# Your Previous Response\n\n" + prev_text.strip() + "\n",
    )

    def _mandatory(heading: str) -> bool:
        return heading in {
            "# Repair Required",
            "# Objectives",
            "# Response",
        } or heading.startswith("# parent ")

    ordered = [repair_section, prev_section, *sections]

    def _render(items: list[tuple[str, str]]) -> str:
        return "\n".join(body for _, body in items)

    if len(_render(ordered).encode("utf-8")) <= maximum:
        return _render(ordered)

    # Drop optional sections in reverse priority order (matching §4.4).
    drop_order = (
        lambda h: h.startswith(("# Inspiration ", "# Evaluation of inspiration ")),
        lambda h: h in {"# Run notes", "# Archive summary"},
        lambda h: h.startswith(("# Context: ", "# Artifact: ")),
        lambda h: h.startswith(
            ("# secondary ", "# Evaluation of the secondary parent ")
        ),
        lambda h: h.startswith("# Proposal "),
        lambda h: h.startswith("# Feedback on the parent "),
        lambda h: h == "# Task",
    )
    kept = list(ordered)
    for predicate in drop_order:
        if len(_render(kept).encode("utf-8")) <= maximum:
            return _render(kept)
        kept = [item for item in kept if _mandatory(item[0]) or not predicate(item[0])]

    # Trim the previous response excerpt to fit remaining space, or drop it.
    without_prev = [item for item in kept if item[0] != "# Your Previous Response"]
    base_bytes = len(_render(without_prev).encode("utf-8"))
    if base_bytes > maximum:
        return None
    room = maximum - base_bytes - 128
    if room > 200:
        trimmed = prev_text.encode("utf-8")[:room].decode("utf-8", errors="ignore")
        prev_trimmed = (
            "# Your Previous Response",
            "# Your Previous Response (truncated)\n\n" + trimmed + "\n",
        )
        candidate_items = [without_prev[0], prev_trimmed, *without_prev[1:]]
        if len(_render(candidate_items).encode("utf-8")) <= maximum:
            return _render(candidate_items)
    return _render(without_prev)


def propose(path, pid, config, trust_local, binary, cancel=None):
    import tempfile

    cancel = cancel or threading.Event()
    store = open_run(path)
    config = store.read()["packets"][pid].get("proposer", config)
    try:
        limit = store.read()["run"]["config"]["budget"]["attempts_per_packet"]
        validation_retries = int(config.get("validation_retries") or 0)
        repairs = 0
        result = None
        repair_prompt = None
        packet_workspace = Path(store.read()["packets"][pid]["workspace"])
        while store.read()["packets"][pid]["attempts"] < limit:
            if cancel.is_set():
                return
            try:
                if repair_prompt is not None:
                    with tempfile.TemporaryDirectory(
                        prefix=f"{pid}-repair-", dir=packet_workspace.parent
                    ) as tmp_dir:
                        (Path(tmp_dir) / "packet.md").write_text(
                            repair_prompt, encoding="utf-8"
                        )
                        result = physical_attempt(
                            store,
                            pid,
                            config,
                            trust_local,
                            binary,
                            cancel,
                            workspace_override=tmp_dir,
                        )
                else:
                    result = physical_attempt(
                        store, pid, config, trust_local, binary, cancel
                    )
            except EvolveError:
                if store.read()["packets"][pid]["outcome"] is not None:
                    return
                raise
            # The runner is failing: leave the packet leased for a restart.
            if cancel.is_set():
                return
            packet = store.read()["packets"][pid]
            if packet["outcome"] is not None:
                return
            if result["outcome"] == "ok":
                if (
                    config["mode"] == "message"
                    and validation_retries > 0
                    and repairs < validation_retries
                    and packet["attempts"] < limit
                    and store.read()["run"]["status"] in {"active", "draining"}
                ):
                    raw_msg = response_bytes(result)
                    checked = engine.validate_submission(
                        store, pid, message=raw_msg, cancel=cancel
                    )
                    if not checked["ok"]:
                        with store.tx(
                            "attempt_validation_failed",
                            {
                                "packet": pid,
                                "attempt": result["attempt"],
                                "stage": checked["stage"],
                                "reason": (checked.get("reason") or "")[:500],
                            },
                        ):
                            pass
                        sync(store)
                        if checked.get("reason") == "self_check_cancelled":
                            break
                        next_prompt = _repair_prompt(
                            packet_workspace, raw_msg, checked, config
                        )
                        if next_prompt is None:
                            break
                        repairs += 1
                        repair_prompt = next_prompt
                        continue
                break
            if not result["retryable"]:
                break
            if store.read()["run"]["status"] not in {"active", "draining"}:
                break
        if cancel.is_set() or store.read()["packets"][pid]["outcome"] is not None:
            return
        if result and result["outcome"] == "ok":
            engine.tell(
                store,
                pid,
                message=response_bytes(result) if config["mode"] == "message" else None,
                proposer=config,
                submission=result.get("submission"),
            )
        else:
            engine.fail(
                store,
                pid,
                "proposer_" + (result["outcome"] if result else "attempts_exhausted"),
            )
    finally:
        store.close()


def runner_failed(store, exc):
    reason = exc.reason if isinstance(exc, EvolveError) else repr(exc)
    try:
        with store.tx("runner_failed", {"reason": reason[:500]}):
            pass
        sync(store)
    except Exception:
        pass


def run(
    path: Path,
    *,
    overrides=None,
    trust_local=False,
    binary="headless",
    no_cost_limit=False,
):
    path = path.resolve()
    # Do not create a directory for an invalid run.
    if not (path / "state.sqlite").is_file():
        raise EvolveError("not_a_run: " + str(path))
    with (path / "run.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise EvolveError("run_locked", 8) from exc
        store = open_run(path)
        previous = {}
        interrupted = threading.Event()
        cancel = threading.Event()
        configured = False
        try:
            config, record = configure(
                store, overrides or {}, trust_local, binary, no_cost_limit
            )
            configured = True
            announce(config, record, store.read()["run"]["config"]["budget"])
            if threading.current_thread() is threading.main_thread():
                for sig in (signal.SIGINT, signal.SIGTERM):
                    previous[sig] = signal.signal(sig, lambda *_: interrupted.set())
            too_large = 0
            with ThreadPoolExecutor(max_workers=config["concurrency"]) as pool:
                pending = {}
                try:
                    while True:
                        if interrupted.is_set():
                            # The operator's stop, also mid-summary: never a failure.
                            if store.read()["run"]["status"] in {
                                "active",
                                "draining",
                                "stopping",
                            }:
                                engine.stop(store)
                            interrupted.clear()
                        recover(store)
                        for future in list(pending):
                            if future.done():
                                pending.pop(future)
                                future.result()
                        state = store.read()
                        # A due summary or research step holds new packets until
                        # in-flight work drains.
                        due = config["kind"] == "headless" and notes_due(state)
                        researching = (
                            config["kind"] == "headless"
                            and not due
                            and research_due(state)
                        )
                        held = due or researching
                        if held and not pending:
                            # A failed summary or step is recorded, never a runner
                            # failure; an interrupt cancels it and is handled at the top.
                            if not interrupted.is_set():
                                if due:
                                    notes(store, config, binary, interrupted)
                                else:
                                    research(store, config, binary, interrupted)
                            continue
                        if (
                            state["run"]["status"] in {"stopped", "sealed", "failed"}
                            and not pending
                        ):
                            break
                        busy = set(pending.values())
                        # Reuse leased packets from a crashed runner; attempts stay consumed.
                        reusable = [
                            p["id"]
                            for p in values(state["packets"])
                            if p.get("managed")
                            and p["state"] == "leased"
                            and p["id"] not in busy
                        ]
                        while (
                            not held
                            and not interrupted.is_set()
                            and len(pending) < config["concurrency"]
                        ):
                            if reusable:
                                pid = reusable.pop(0)
                            else:
                                try:
                                    pid = engine.ask(
                                        store, mode=config["mode"], managed=True
                                    )["id"]
                                except EvolveError as exc:
                                    if (
                                        exc.code in {4, 10}
                                        or exc.reason == "max_active_packets"
                                    ):
                                        break
                                    if exc.code != 12:
                                        raise
                                    # One slot did not fit (§4.4); ask records it and
                                    # consumes nothing. Each ask draws afresh.
                                    too_large += 1
                                    if too_large >= TOO_LARGE_LIMIT:
                                        raise EvolveError(
                                            f"packet_too_large_repeated: {too_large} "
                                            "consecutive packets exceeded the prompt limit",
                                            12,
                                        ) from exc
                                    continue
                                too_large = 0
                            pending[
                                pool.submit(
                                    propose,
                                    path,
                                    pid,
                                    config,
                                    trust_local,
                                    binary,
                                    cancel,
                                )
                            ] = pid
                        if not pending:
                            engine.work(store)
                        sync(store)
                        time.sleep(POLL)
                except BaseException:
                    # In-flight calls stop now and stay counted.
                    cancel.set()
                    raise
            return engine.status(store)
        except (KeyboardInterrupt, SystemExit):
            # Interrupts that bypassed the handler are the operator's decision.
            if configured and store.read()["run"]["status"] in {
                "active",
                "draining",
                "stopping",
            }:
                engine.stop(store)
            raise
        except BaseException as exc:
            # Not the operator's decision: leave the run as a crash would.
            if configured:
                runner_failed(store, exc)
            raise
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
            store.close()
