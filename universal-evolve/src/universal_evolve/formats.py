"""Byte-preserving formats and POSIX publication primitives."""

import hashlib
import json
import math
import os
import re
import secrets
import shutil
import stat
import struct
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .errors import EvolveError


def now() -> float:
    return datetime.now(UTC).timestamp()


def timestamp(value: float | None = None) -> str:
    return (
        datetime.fromtimestamp(now() if value is None else value, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def run_id() -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz234567"
    return f"r-{datetime.now(UTC):%Y%m%d}-" + "".join(
        secrets.choice(alphabet) for _ in range(6)
    )


def duration(value: str) -> float:
    match = re.fullmatch(r"(\d+)(ms|s|m|h)", value)
    if not match:
        raise EvolveError(f"invalid_duration: {value}")
    return int(match[1]) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[match[2]]


def numbers(value):
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeError as exc:
            raise EvolveError("invalid_utf8_string") from exc
    if isinstance(value, float) and not math.isfinite(value):
        raise EvolveError("non_finite_number")
    if type(value) is int and abs(value) > 2**53:
        raise EvolveError("integer_out_of_range")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise EvolveError("json_object_key_must_be_string")
            numbers(key)
            numbers(item)
    elif isinstance(value, list):
        for item in value:
            numbers(item)
    return value


def text(data: bytes) -> str:
    try:
        result = data.decode("utf-8")
    except UnicodeError as exc:
        raise EvolveError("invalid_utf8") from exc
    if result.startswith("\ufeff"):
        raise EvolveError("utf8_bom")
    return result


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvolveError(f"duplicate_json_key: {key}")
        result[key] = value
    return result


def loads(data: str | bytes):
    try:
        return numbers(
            json.loads(
                text(data) if isinstance(data, bytes) else data,
                object_pairs_hook=_pairs,
            )
        )
    except (ValueError, RecursionError) as exc:
        raise EvolveError(f"invalid_json: {exc}") from exc


def dumps(value) -> str:
    numbers(value)
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def store_dumps(value) -> str:
    """Compact canonical JSON for engine-written documents (already validated)."""
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def clone(value):
    """A deep copy of JSON-shaped data; much faster than copy.deepcopy."""
    kind = type(value)
    if kind is dict:
        return {key: clone(item) for key, item in value.items()}
    if kind is list:
        return [clone(item) for item in value]
    return value


def path_name(value: str) -> str:
    if not isinstance(value, str) or not value or len(value.encode()) > 1024:
        raise EvolveError(f"invalid_path: {value!r}")
    for part in value.split("/"):
        if part in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9._+-]{1,255}", part):
            raise EvolveError(f"invalid_path: {value!r}")
    return value


def candidate_paths(paths: list[str]) -> list[str]:
    seen = set()
    for path in paths:
        path_name(path)
        if path.lower() in seen:
            raise EvolveError(f"case_colliding_path: {path}")
        seen.add(path.lower())
    for path in paths:
        if any(other.startswith(path + "/") for other in paths):
            raise EvolveError(f"file_directory_collision: {path}")
    return paths


def identity(files: dict[str, bytes]) -> str:
    candidate_paths(list(files))
    digest = hashlib.sha256(b"universal-evolve/candidate-id/1\n")
    for path in sorted(files, key=lambda x: x.encode()):
        name, content = path.encode(), files[path]
        digest.update(struct.pack(">Q", len(name)) + name)
        digest.update(struct.pack(">Q", len(content)) + content)
    return digest.hexdigest()


DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def open_directory(name, dir_fd: int | None = None) -> int:
    """Open one directory without following a link at its last component."""
    return os.open(name, DIRECTORY_FLAGS, dir_fd=dir_fd)


@contextmanager
def directory(root):
    """A directory descriptor for a path, or an already open descriptor (not closed)."""
    if isinstance(root, int):
        yield root
        return
    try:
        fd = open_directory(root)
    except FileNotFoundError as exc:
        raise EvolveError("parse_failed: missing_file") from exc
    except OSError as exc:
        raise EvolveError("unsafe_response: root") from exc
    try:
        yield fd
    finally:
        os.close(fd)


def read_regular(root, relative: str, limit: int) -> bytes:
    """Open every component relative to a directory descriptor, never following links.

    ``root`` is a path or an open directory descriptor. Resolving once and then
    working from descriptors means a concurrent rename or symlink swap cannot
    redirect the read outside ``root``.
    """
    path_name(relative)
    try:
        with directory(root) as base:
            parts = relative.split("/")
            fd = base
            try:
                for part in parts[:-1]:
                    child = open_directory(part, fd)
                    if fd != base:
                        os.close(fd)
                    fd = child
                leaf = os.open(
                    parts[-1],
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                    dir_fd=fd,
                )
            finally:
                if fd != base:
                    os.close(fd)
            try:
                info = os.fstat(leaf)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise EvolveError("unsafe_response: not_regular_or_hardlinked")
                if info.st_size > limit:
                    raise EvolveError("size_limit")
                with os.fdopen(leaf, "rb", closefd=False) as stream:
                    content = stream.read(limit + 1)
                if len(content) > limit:
                    raise EvolveError("size_limit")
                return content
            finally:
                os.close(leaf)
    except OSError as exc:
        raise EvolveError(
            f"unsafe_or_missing_file: {relative}: {exc.strerror}"
        ) from exc


def walk_tree(root, *, max_depth=64) -> dict[str, os.stat_result]:
    """Every regular file below ``root``, found through descriptors only.

    Any link, device, FIFO, socket or hard-linked file anywhere in the tree is an
    error, whether or not anyone would read it.
    """
    found = {}

    def visit(fd, prefix, depth):
        if depth > max_depth:
            raise EvolveError("unsafe_response: too_deep")
        with os.scandir(fd) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            relative = prefix + name
            if stat.S_ISDIR(info.st_mode):
                child = open_directory(name, fd)
                try:
                    opened = os.fstat(child)
                    if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                        raise EvolveError("unsafe_response: changed_during_read")
                    visit(child, relative + "/", depth + 1)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                found[relative] = info
            else:
                raise EvolveError("unsafe_response: special_file")

    try:
        with directory(root) as fd:
            visit(fd, "", 0)
    except FileNotFoundError as exc:
        raise EvolveError("parse_failed: missing_file") from exc
    except OSError as exc:
        raise EvolveError(f"unsafe_response: {exc.strerror}") from exc
    return found


def read_tree(root, paths: list[str], limit: int, *, exact=False):
    """Inspect the entire tree; never open unpermitted files."""
    candidate_paths(paths)
    with directory(root) as fd:
        found = set(walk_tree(fd))
        missing = set(paths) - found
        if missing:
            raise EvolveError(
                "parse_failed: missing_file: " + ", ".join(sorted(missing))
            )
        extras = sorted(found - set(paths))
        if exact and extras:
            raise EvolveError("parse_failed: extra_files: " + ", ".join(extras))
        files = {}
        remaining = limit
        for path in paths:
            files[path] = read_regular(fd, path, remaining)
            remaining -= len(files[path])
        return files, extras


def hash_file(path: Path) -> tuple[str, list[int]]:
    """Streaming SHA-256 of a regular file, with the stat key used for caching."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise EvolveError(f"unsafe_input: {path}")
        digest = hashlib.sha256()
        while chunk := os.read(fd, 1 << 20):
            digest.update(chunk)
        return digest.hexdigest(), stat_key(info)
    finally:
        os.close(fd)


def stat_key(info: os.stat_result) -> list[int]:
    """(size, mtime, ctime, inode, device): ctime cannot be set by unprivileged users."""
    return [info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino, info.st_dev]


def copy_regular(source: Path, destination: Path):
    """Stream one regular file without following a link; no fsync (scratch trees)."""
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise EvolveError(f"unsafe_input: {source}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(fd, "rb", closefd=False) as reader:
            with destination.open("xb") as writer:
                shutil.copyfileobj(reader, writer, 1 << 20)
    finally:
        os.close(fd)


def write_plain(path: Path, content: bytes):
    """Write a scratch file. Scratch trees are rebuilt, never recovered, so no fsync."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(content)


def fsync_dir(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def ensure_directory(path: Path):
    """Persist newly created ancestor entries, not just the leaf directory."""
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        directory.mkdir(exist_ok=True)
        fsync_dir(directory)
        fsync_dir(directory.parent)


def atomic_write(path: Path, content: str | bytes):
    ensure_directory(path.parent)
    tmp = path.with_name(path.name + "." + secrets.token_hex(6) + ".tmp")
    try:
        with tmp.open("xb") as stream:
            stream.write(content.encode() if isinstance(content, str) else content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        fsync_dir(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def fault(point: str):
    if os.environ.get("ASTA_EVOLVE_FAULT") == point:
        os._exit(91)


def publish_files(destination: Path, files: dict[str, bytes]):
    """Unique publication names permit concurrent writers without shared tmp trees."""
    candidate_paths(list(files))
    ensure_directory(destination.parent)
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.mkdir()
    for name, content in files.items():
        atomic_write(temporary / name, content)
    for directory, _, _ in os.walk(temporary, topdown=False):
        fsync_dir(Path(directory))
    fault("after_content_write")
    os.rename(temporary, destination)
    fsync_dir(destination.parent)


def toml_dump(value: dict) -> str:
    """The engine's TOML subset: tables, arrays, scalar values, inline objects."""

    def scalar(item):
        if isinstance(item, dict):
            return (
                "{"
                + ", ".join(f"{json.dumps(k)} = {scalar(v)}" for k, v in item.items())
                + "}"
            )
        if isinstance(item, list):
            return "[" + ", ".join(scalar(v) for v in item) + "]"
        return json.dumps(item, ensure_ascii=False, allow_nan=False)

    lines = []

    def table(data, prefix):
        for key, item in data.items():
            if not isinstance(item, dict):
                lines.append(f"{json.dumps(key)} = {scalar(item)}")
        for key, item in data.items():
            if isinstance(item, dict):
                path = [*prefix, key]
                lines.append("\n[" + ".".join(json.dumps(p) for p in path) + "]")
                table(item, path)

    table(value, [])
    return "\n".join(lines) + "\n"
