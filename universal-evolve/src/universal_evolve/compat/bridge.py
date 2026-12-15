"""``bridge openevolve``: answer OpenEvolve's manual-mode queue through Headless (plan §10.3).

OpenEvolve, with ``llm.manual_mode``, writes each LLM request to
``<output>/manual_tasks_queue/<uuid>.json`` and polls for ``<uuid>.answer.json``
every 0.5 s, with no timeout. So the bridge answers every request:

- each request runs through Headless in message mode, with inline rendering, in a
  fresh empty workspace outside any project, under the §7.3 rules (capability
  preflight, prompt size, billing policy), with retries;
- a failure, an oversized prompt, or a spent cost threshold gets an empty answer,
  which OpenEvolve records as a failed iteration, and an event;
- every attempt is an auxiliary attempt with its usage, in ``bridge-usage.jsonl``.

OpenEvolve deletes and recreates the queue when it starts, so the bridge watches
``<output>`` and tolerates the queue appearing late. It stops on SIGTERM or SIGINT,
when the watched process exits, or after ``idle`` seconds with nothing to do. A
stop dispatches nothing more and cancels the calls in flight (SIGTERM to Headless,
then SIGKILL after its grace); each keeps its usage row, and gets no answer.
"""

import json
import os
import shutil
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import __version__
from ..errors import EvolveError
from ..formats import duration, loads, timestamp
from ..proposers import headless
from .openevolve import prompt_key

PREFACE = (
    "Reply with your answer as plain text. Everything you need is in this message; "
    "there are no files to read and no commands to run.\n\n"
)
NOT_DISPATCHED = {
    "schema": "universal-evolve/usage/1",
    "usage_status": "not_applicable",
}


def settings_from(export_dir: Path | None, overrides: dict) -> dict:
    """The proposer settings: the export's, then any given on the command line."""
    base = {
        "agent": "opencode",
        "model": "",
        "effort": "",
        "billing": "subscription",
        "profile": "cooperative",
        "timeout": "15m",
        "concurrency": 2,
        "attempts_per_packet": 2,
        "max_prompt_bytes": 0,
        "cost_usd": 0,
        "cost_bases": ["native-reported"],
        "unknown_cost": "stop",
    }
    if export_dir and (export_dir / "export.json").is_file():
        base["evaluation_usage"] = str(export_dir / "evaluation-usage.jsonl")
        manifest = loads((export_dir / "export.json").read_bytes())
        base.update(
            {k: v for k, v in manifest.get("proposer", {}).items() if v is not None}
        )
        base.update(manifest.get("budget", {}))
    base.update({k: v for k, v in overrides.items() if v is not None})
    return base


def _alive(pid: int | None) -> bool:
    if pid is None:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        # An exited child that its parent has not reaped yet still answers kill 0.
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return True
    return state != "Z"


class Bridge:
    def __init__(
        self,
        output: Path,
        settings: dict,
        *,
        binary="headless",
        work_root: Path,
        pid=None,
        idle="30m",
        trust_local=False,
        poll=0.2,
    ):
        self.output = output.resolve()
        self.queue = self.output / "manual_tasks_queue"
        self.settings = settings
        self.binary = binary
        self.pid = pid
        self.idle = duration(idle)
        self.poll = poll
        self.invocation = headless.plan(
            {
                "kind": "headless",
                "mode": "message",
                **{
                    k: settings[k]
                    for k in (
                        "agent",
                        "model",
                        "effort",
                        "billing",
                        "profile",
                        "timeout",
                        "max_prompt_bytes",
                    )
                },
                **{
                    k: settings[k]
                    for k in ("acp_agent", "acp_command")
                    if settings.get(k)
                },
            },
            trust_local=trust_local,
        )
        self.work = (
            work_root.expanduser().resolve()
            / "bridge"
            / f"{os.getpid()}-{int(time.time())}"
        )
        self.lock = threading.Lock()
        self.cost = 0.0
        self.evaluation_cost = 0.0
        self.spending_stopped = None
        self.handled = set()
        self.requests = 0
        # Set by a signal or when the watched process exits; cancels calls in flight.
        self.stopping = threading.Event()
        self.stop_reason = None

    def stop(self, reason: str):
        """Dispatch nothing more and cancel the calls in flight."""
        self.stop_reason = self.stop_reason or reason
        self.stopping.set()

    # -- records ------------------------------------------------------------------

    def _append(self, name: str, row: dict):
        with self.lock:
            self.output.mkdir(parents=True, exist_ok=True)
            with (self.output / name).open("a", encoding="utf-8") as stream:
                stream.write(
                    json.dumps({"at": timestamp(), **row}, sort_keys=True) + "\n"
                )
                stream.flush()
                os.fsync(stream.fileno())

    def event(self, kind: str, **data):
        self._append("bridge-events.jsonl", {"event": kind, **data})

    def check(self) -> dict:
        """The §7.3 preflight, recorded in ``bridge.json``. Refuses with exit 7."""
        self.work.mkdir(parents=True, exist_ok=True)
        probe = self.work / "preflight"
        probe.mkdir(exist_ok=True)
        try:
            record = headless.preflight(self.invocation, probe, binary=self.binary)
        finally:
            shutil.rmtree(probe, ignore_errors=True)
        self.output.mkdir(parents=True, exist_ok=True)
        (self.output / "bridge.json").write_text(
            json.dumps(
                {
                    "schema": "universal-evolve/bridge/1",
                    "engine": "openevolve",
                    "universal_evolve_version": __version__,
                    "checked": timestamp(),
                    "settings": self.settings,
                    "preflight": record,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        return record

    # -- one request --------------------------------------------------------------

    def _answer(self, task_id: str, answer: str):
        target = self.queue / f"{task_id}.answer.json"
        temporary = self.queue / f".{task_id}.answer.json.{os.getpid()}.tmp"
        try:
            temporary.write_text(json.dumps({"answer": answer}), encoding="utf-8")
            os.replace(temporary, target)
        except FileNotFoundError:
            # OpenEvolve recreated the queue (a new run): this request is gone.
            self.event("orphaned", task=task_id)

    def _spending_allowed(self) -> str | None:
        path = Path(
            self.settings.get(
                "evaluation_usage", str(self.output.parent / "evaluation-usage.jsonl")
            )
        )
        evaluation_records = []
        if path.exists():
            for line in path.read_text().splitlines():
                try:
                    evaluation_records.extend(loads(line)["usage"])
                except (ValueError, KeyError, EvolveError):
                    evaluation_records.append({"usage_status": "missing"})
        with self.lock:
            self.evaluation_cost = sum(
                r.get("cost") or 0
                for r in evaluation_records
                if r.get("cost_basis") in self.settings["cost_bases"]
            )
            limit = float(self.settings.get("cost_usd") or 0)
            if (
                limit > 0
                and self.settings["unknown_cost"] == "stop"
                and any(
                    r.get("usage_status") == "missing"
                    or r.get("usage_status") != "not_applicable"
                    and r.get("cost") is None
                    for r in evaluation_records
                )
            ):
                self.spending_stopped = self.spending_stopped or "unknown_cost"
            if limit > 0 and self.cost + self.evaluation_cost >= limit:
                self.spending_stopped = self.spending_stopped or "cost_usd"
            return self.spending_stopped

    def _account(self, record: dict):
        limit = float(self.settings.get("cost_usd") or 0)
        with self.lock:
            if (
                record.get("cost") is not None
                and record.get("cost_basis") in self.settings["cost_bases"]
            ):
                self.cost += record["cost"]
            if (
                limit > 0
                and (
                    record["usage_status"] == "missing"
                    or record["usage_status"] != "not_applicable"
                    and record.get("cost") is None
                )
                and self.settings["unknown_cost"] == "stop"
            ):
                self.spending_stopped = self.spending_stopped or "unknown_cost"
            if limit > 0 and self.cost + self.evaluation_cost >= limit:
                self.spending_stopped = self.spending_stopped or "cost_usd"

    def handle(self, path: Path):
        task_id = path.name[: -len(".json")]
        if self.stopping.is_set():
            return  # submitted before the stop, never dispatched
        with self.lock:
            self.requests += 1
        try:
            task = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.event("unreadable", task=task_id, reason=str(exc))
            self._answer(task_id, "")
            return
        messages = task.get("messages") or []
        system = next(
            (m.get("content", "") for m in messages if m.get("role") == "system"), ""
        )
        user = "\n\n".join(
            m.get("content", "") for m in messages if m.get("role") == "user"
        )
        key = prompt_key(system, user)
        created = task.get("created_at")
        prompt = PREFACE + (task.get("display_prompt") or f"{system}\n\n{user}")
        size = len(prompt.encode())
        stopped = self._spending_allowed()
        if stopped:
            self.event(
                "empty_answer",
                task=task_id,
                task_created=created,
                prompt_key=key,
                reason=stopped,
            )
            self._answer(task_id, "")
            return
        if size > self.invocation.prompt_bytes:
            self.event(
                "empty_answer",
                task=task_id,
                task_created=created,
                prompt_key=key,
                reason="packet_too_large",
                bytes=size,
                limit=self.invocation.prompt_bytes,
            )
            self._answer(task_id, "")
            return
        workspace = self.work / task_id
        workspace.mkdir(parents=True)
        (workspace / "packet.md").write_text(prompt, encoding="utf-8")

        dispatched = []

        def attempt(number):
            if self.stopping.is_set():
                # Nothing runs, so there is no usage row either.
                return headless.Attempt(
                    number, "cancelled", False, None, "", dict(NOT_DISPATCHED), 0.0
                )
            if number > 1 and self._spending_allowed():
                return headless.Attempt(
                    number,
                    "cost_limit",
                    False,
                    None,
                    "",
                    {
                        "schema": "universal-evolve/usage/1",
                        "usage_status": "not_applicable",
                        "raw": {"reason": "cost_limit_before_dispatch"},
                    },
                    0.0,
                )
            made = headless.run_cli(
                self.invocation,
                workspace,
                number=number,
                binary=self.binary,
                cancel=self.stopping,
            )
            dispatched.append(made)
            if made.outcome != "cost_limit":
                self._account(made.usage)
            self._append(
                "bridge-usage.jsonl",
                {
                    "schema": "universal-evolve/bridge-attempt/1",
                    "kind": "auxiliary",
                    "task": task_id,
                    "task_created": created,
                    "prompt_key": key,
                    "attempt": number,
                    "outcome": made.outcome,
                    "exit_code": made.exit_code,
                    "seconds": round(made.seconds, 3),
                    "agent": self.invocation.agent,
                    "model": self.invocation.model,
                    "usage": made.usage,
                    "stderr": made.stderr[-2000:],
                },
            )
            return made

        try:
            made = headless.attempts(attempt, int(self.settings["attempts_per_packet"]))
        finally:
            shutil.rmtree(workspace, ignore_errors=True)
        final = made[-1]
        if final.outcome == "cancelled":
            # The bridge is stopping: no answer, and nothing is retried.
            self.event(
                "cancelled",
                task=task_id,
                task_created=created,
                prompt_key=key,
                reason=self.stop_reason,
                attempts=len(dispatched),
            )
        elif final.outcome == "ok":
            self._answer(task_id, final.final_message)
            self.event(
                "answered", task=task_id, prompt_key=key, attempts=len(made), bytes=size
            )
        else:
            self._answer(task_id, "")
            self.event(
                "empty_answer",
                task=task_id,
                task_created=created,
                prompt_key=key,
                reason=final.outcome,
                attempts=len(made),
            )

    # -- the loop -----------------------------------------------------------------

    def pending(self) -> list[Path]:
        if not self.queue.is_dir():
            return []
        found = []
        for path in self.queue.glob("*.json"):
            name = path.name
            if name.startswith(".") or name.endswith(".answer.json"):
                continue
            task_id = name[: -len(".json")]
            if (
                task_id in self.handled
                or (self.queue / f"{task_id}.answer.json").exists()
            ):
                continue
            found.append(path)
        return sorted(found, key=lambda p: p.stat().st_mtime if p.exists() else 0)

    def run(self) -> dict:
        self.work.mkdir(parents=True, exist_ok=True)
        self.event(
            "started", pid=os.getpid(), watching=self.pid, agent=self.invocation.agent
        )
        previous = {}
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGTERM, signal.SIGINT):
                previous[sig] = signal.signal(sig, lambda *_: self.stop("signal"))
        last_activity, futures = time.monotonic(), set()
        pool = ThreadPoolExecutor(max_workers=int(self.settings["concurrency"]))
        try:
            while not self.stopping.is_set():
                # Before submitting anything: OpenEvolve may be gone with work queued.
                if not _alive(self.pid):
                    self.stop("watched_process_exited")
                    break
                futures = {f for f in futures if not f.done()}
                for path in self.pending():
                    self.handled.add(path.name[: -len(".json")])
                    futures.add(pool.submit(self.handle, path))
                    last_activity = time.monotonic()
                if futures:
                    last_activity = time.monotonic()
                elif time.monotonic() - last_activity > self.idle:
                    self.event("idle", seconds=self.idle)
                    self.stop_reason = "idle"
                    break
                time.sleep(self.poll)
        finally:
            # Calls in flight end within Headless's termination grace; queued ones never start.
            self.stopping.set()
            pool.shutdown(wait=True, cancel_futures=True)
            for sig, handler in previous.items():
                signal.signal(sig, handler)
        shutil.rmtree(self.work, ignore_errors=True)
        summary = {
            "reason": self.stop_reason,
            "requests": self.requests,
            "observed_cost": round(self.cost + self.evaluation_cost, 6),
            "spending_stopped": self.spending_stopped,
        }
        self.event("stopped", **summary)
        return summary


def bridge_openevolve(
    output: Path, *, export_dir=None, check_only=False, **options
) -> dict:
    output = output.resolve()
    if export_dir is None and (output.parent / "export.json").is_file():
        export_dir = output.parent
    settings = settings_from(export_dir, options.pop("overrides", {}))
    if (
        not check_only
        and not float(settings.get("cost_usd") or 0) > 0
        and not settings.get("no_cost_limit")
    ):
        # As for native `run` and both exports: spending needs a threshold or an opt-out.
        raise EvolveError(
            "cost_limit_required: set budget.cost_usd (--cost-usd N) "
            "or pass --no-cost-limit",
            7,
        )
    work_root = (
        options.pop("work_root", None)
        or Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
        / "universal-evolve"
        / "work"
    )
    from ..config import work_root as checked_work_root

    bridge = Bridge(
        output, settings, work_root=checked_work_root(Path(work_root)), **options
    )
    record = bridge.check()
    if check_only:
        return {
            "checked": True,
            "effective": record["effective"],
            "invocation": record["invocation"],
        }
    if bridge.invocation.prompt_bytes <= 0:
        raise EvolveError("max_prompt_bytes_must_be_positive", 2)
    return bridge.run()
