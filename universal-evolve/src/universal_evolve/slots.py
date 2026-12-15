"""Limits on model calls in flight, shared by every process of a campaign.

``UNIVERSAL_EVOLVE_CALL_SLOTS`` names a directory and one or more pools of slots:

- ``<dir>:<N>[:<timeout seconds>]``: one pool, ``default``, of N slots for every model;
- ``{"directory": "<dir>", "pools": {"default": 16, "github-copilot/gpt-6-luna": 16},
  "timeout": 600}``: a pool per model, and ``default`` (if present) for the others.
  A model that no pool covers is not limited.

A call takes a slot from its model's pool (the model without any ``#variant``) just
before its process starts and holds it until the process has exited, so at most N
calls of that pool run at once across all processes sharing the directory. Each slot
is a lock file held with ``fcntl.flock``. A lock belongs to its open file: it is
released when the holder closes it or dies, and is never inherited by a child. A
holder that starts a process which would take the same slot passes ``held(env, model)``
to it, so the call is not counted twice. Without the variable, ``call_slot()`` does
nothing; with it, a missing directory is an error, never an unlimited call.
"""

import fcntl
import hashlib
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .errors import EvolveError

ENV = "UNIVERSAL_EVOLVE_CALL_SLOTS"
HELD = "UNIVERSAL_EVOLVE_CALL_SLOT_HELD"
DEFAULT = "default"
POLL_SECONDS = 0.25


def model_name(model) -> str | None:
    """The model a pool is keyed by: ``provider/model`` without ``#variant``."""
    if not model:
        return None
    return str(model).split("#", 1)[0].strip() or None


def pool(pools: dict, model=None) -> str | None:
    """The pool a call of ``model`` takes a slot from, or None when it is unlimited."""
    name = model_name(model)
    if name and name in pools:
        return name
    return DEFAULT if DEFAULT in pools else None


def _check(pools, timeout):
    if type(pools) is int:
        pools = {DEFAULT: pools}
    if (
        not isinstance(pools, dict)
        or not pools
        or any(
            not isinstance(name, str)
            or not name.strip()
            or "#" in name
            or type(size) is not int
            or size < 1
            for name, size in pools.items()
        )
    ):
        raise EvolveError(f"invalid_{ENV}_pools: {pools!r}", 2)
    if timeout is not None and (type(timeout) not in (int, float) or not timeout > 0):
        raise EvolveError(f"invalid_{ENV}_timeout: {timeout!r}", 2)
    return pools


def value(directory, pools, timeout=None) -> str:
    """The variable's value: the short form for one pool, JSON otherwise."""
    directory = str(Path(directory).resolve())
    pools = _check(pools, timeout)
    if set(pools) == {DEFAULT} and ":" not in directory:
        return f"{directory}:{pools[DEFAULT]}" + (
            "" if timeout is None else f":{timeout:g}"
        )
    return json.dumps(
        {
            "directory": directory,
            "pools": pools,
            **({} if timeout is None else {"timeout": timeout}),
        },
        sort_keys=True,
    )


def parse(raw: str) -> tuple[Path, dict, float | None]:
    """``(directory, pools, timeout)`` from the variable's value."""
    try:
        if raw.lstrip().startswith("{"):
            spec = json.loads(raw)
            if not isinstance(spec, dict) or set(spec) - {
                "directory",
                "pools",
                "timeout",
            }:
                raise ValueError(raw)
            directory, timeout = spec["directory"], spec.get("timeout")
            pools = _check(spec["pools"], timeout)
            if not isinstance(directory, str):
                raise ValueError(raw)
        else:
            parts = raw.rsplit(":", 2)
            if len(parts) == 3 and parts[1].isdigit():
                directory, size, timeout = parts[0], int(parts[1]), float(parts[2])
            else:
                directory, size = raw.rsplit(":", 1)
                size, timeout = int(size), None
            pools = _check({DEFAULT: size}, timeout)
    except (ValueError, KeyError, TypeError, EvolveError):
        raise EvolveError(f"invalid_{ENV}: {raw}", 2) from None
    if not directory:
        raise EvolveError(f"invalid_{ENV}: {raw}", 2)
    return Path(directory), pools, timeout


def pool_directory(directory, name) -> Path:
    """Where a pool's lock files live: one subdirectory per pool."""
    if name == DEFAULT:
        return Path(directory) / DEFAULT
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "pool"
    return Path(directory) / f"{slug}-{hashlib.sha256(name.encode()).hexdigest()[:8]}"


def configure(directory, pools, timeout=None) -> str:
    """Create the directory and its pools; return the variable's value."""
    pools = _check(pools, timeout)
    for name in pools:
        pool_directory(directory, name).mkdir(parents=True, exist_ok=True)
    return value(directory, pools, timeout)


def held(environ, model=None) -> dict:
    """A child's environment when its parent already holds the slot for its call."""
    raw = environ.get(ENV)
    if not raw:
        return dict(environ)
    name = pool(parse(raw)[1], model)
    return {**environ, HELD: name} if name else dict(environ)


def _path(directory: Path, index: int) -> Path:
    return directory / f"slot-{index}.lock"


def _try(directory: Path, index: int):
    descriptor = os.open(
        _path(directory, index), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600
    )
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(descriptor)
        return None
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def acquire(directory, size, *, timeout=None, poll=POLL_SECONDS, cancel=None):
    """Block until one of ``size`` slots in ``directory`` is free.

    Returns ``(descriptor, index)``; free it with ``release``. Raises ``EvolveError``
    (exit 4) after ``timeout`` seconds or when ``cancel`` (a ``threading.Event``) is
    set while waiting, and (exit 5) when the directory's parent does not exist.
    """
    directory = Path(directory)
    try:
        directory.mkdir(exist_ok=True)
    except FileNotFoundError:
        raise EvolveError(f"call_slot_directory_unavailable: {directory}", 5) from None
    deadline = None if timeout is None else time.monotonic() + timeout
    # Each thread starts at a different slot, so waiters do not all probe slot 0.
    offset = (os.getpid() + threading.get_ident()) % size
    while True:
        for step in range(size):
            index = (offset + step) % size
            descriptor = _try(directory, index)
            if descriptor is not None:
                os.ftruncate(descriptor, 0)
                os.write(
                    descriptor, f"pid {os.getpid()} since {time.time():.3f}\n".encode()
                )
                return descriptor, index
        if cancel is not None and cancel.is_set():
            raise EvolveError("model_call_slot_wait_cancelled", 4)
        if deadline is not None and time.monotonic() >= deadline:
            raise EvolveError(
                f"model_call_slot_timeout: all {size} slots in {directory} were busy "
                f"for {timeout:g} s",
                4,
            )
        time.sleep(
            poll if deadline is None else max(0, min(poll, deadline - time.monotonic()))
        )


def release(descriptor):
    """Free a slot taken by ``acquire``."""
    try:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


@contextmanager
def call_slot(
    model=None, *, timeout=None, poll=POLL_SECONDS, cancel=None, environ=None
):
    """Hold a slot of ``model``'s pool for the body; do nothing without a limit.

    Yields ``(pool, index)``, or None when no pool covers the model, no limit is
    configured, or a parent process holds the slot for this one. ``timeout``
    defaults to the variable's own (none: wait until a slot is free).
    """
    environ = os.environ if environ is None else environ
    raw = environ.get(ENV)
    if not raw:
        yield None
        return
    directory, pools, default = parse(raw)
    name = pool(pools, model)
    if name is None or environ.get(HELD) == name:
        yield None
        return
    if not directory.is_dir():
        raise EvolveError(f"call_slot_directory_unavailable: {directory}", 5)
    descriptor, index = acquire(
        pool_directory(directory, name),
        pools[name],
        timeout=default if timeout is None else timeout,
        poll=poll,
        cancel=cancel,
    )
    try:
        yield name, index
    finally:
        release(descriptor)


def in_use(raw: str) -> dict:
    """How many slots of each pool are held now (a snapshot, for reports and tests)."""
    directory, pools, _ = parse(raw)
    busy = {}
    for name, size in pools.items():
        folder = pool_directory(directory, name)
        busy[name] = 0
        for index in range(size):
            if not _path(folder, index).exists():
                continue
            descriptor = _try(folder, index)
            if descriptor is None:
                busy[name] += 1
            else:
                release(descriptor)
    return busy
