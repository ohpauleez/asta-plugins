"""Physical evaluator launches. Only this module can supply ranked measurements."""

import hashlib
import math
import os
import resource
import selectors
import shutil
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import objectives
from .config import environment, input_files, runtime
from .errors import EvolveError, FenceLost
from .formats import (
    atomic_write,
    copy_regular,
    dumps,
    duration,
    fault,
    fsync_dir,
    hash_file,
    identity,
    loads,
    read_regular,
    read_tree,
    stat_key,
    walk_tree,
    write_plain,
)
from .schemas import validate
from .store import owner, process_start

# Inside bubblewrap only system directories are mounted, so commands are
# resolved against this PATH there, and fingerprinted the same way (§6.1).
SANDBOX_PATH = "/usr/local/bin:/usr/bin:/bin"
EXEC_LOG_BYTES = 16384
CANDIDATE_OUTCOMES = (
    ("cancelled", "cancelled"),
    ("timeout", "timeout"),
    ("error", "error"),
    ("ok-invalid", "invalid"),
    ("fault", "invalid"),
)


class DictCache:
    """In-memory stand-in for the store's identity cache."""

    def __init__(self):
        self.values = {}

    def cache_get(self, kind, key):
        return self.values.get((kind, key))

    def cache_put(self, kind, key, value):
        self.values[(kind, key)] = value


def aggregate(values: list[float], method: str, direction: str):
    if method == "mean":
        value = statistics.mean(values)
    elif method == "median":
        ordered = sorted(values)
        middle = len(ordered) // 2
        value = (
            ordered[middle]
            if len(ordered) % 2
            else statistics.mean(ordered[middle - 1 : middle + 1])
        )
    else:
        value = min(values) if direction == "maximize" else max(values)
    if not math.isfinite(value):
        raise EvolveError("non_finite_aggregate", 5)
    return value


def phase_runtime(config: dict, phase: str) -> str | None:
    """The containment runtime for a phase, or None when it runs on the host."""
    if config["evaluation"]["profile"] != "contained" or phase == "score":
        return None
    return config["evaluation"].get("runtime") or runtime(config)


def host_environment(config: dict) -> dict:
    """What a host process (an evaluator, or a container client) is given."""
    env = {**environment(config), "PYTHONHASHSEED": "0"}
    for name in config["evaluation"]["pass_env"]:
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def client_environment(config: dict) -> dict:
    """Container clients and systemd-run need their own variables, not the workload."""
    env = host_environment(config)
    for name in (
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
        "DOCKER_HOST",
        "DOCKER_CONFIG",
        "CONTAINER_HOST",
        "CONTAINERS_CONF",
    ):
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def fingerprint(config: dict, spec: dict, key: str, cache=None) -> dict:
    """The executable a phase will actually run, resolved where it will run."""
    binary = spec[key][0]
    if "{" in binary:
        raise EvolveError(f"evaluator_executable_unavailable: {binary}", 5)
    kind = phase_runtime(config, "score" if key == "score" else "execute")
    if kind in {"podman", "docker"}:
        # The image (pinned by digest, and part of the identity) supplies it.
        return {"argv0": binary, "runtime": kind}
    search = SANDBOX_PATH if kind == "bwrap" else environment(config)["PATH"]
    resolved = shutil.which(binary, path=search)
    if not resolved:
        raise EvolveError(f"evaluator_executable_unavailable: {binary}", 5)
    real = str(Path(resolved).resolve())
    current = stat_key(os.stat(real))
    cached = cache.cache_get("runtime", resolved) if cache else None
    if cached and cached["stat"] == current:
        version, code = cached["version"], cached["exit"]
    else:
        try:
            probe = subprocess.run(
                [resolved, "--version"],
                capture_output=True,
                timeout=5,
                check=False,
                env=host_environment(config),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EvolveError(f"runtime_version_unavailable: {binary}", 5) from exc
        version = (probe.stdout + probe.stderr).decode("utf-8", errors="replace")[:4096]
        code = probe.returncode
        if cache:
            cache.cache_put(
                "runtime", resolved, {"stat": current, "version": version, "exit": code}
            )
    # The path as found matters too: a virtual environment's python3 is a link to
    # the system interpreter, but imports other libraries.
    return {
        "found": resolved,
        "path": real,
        "version": version,
        "exit": code,
        "runtime": kind or "host",
    }


def evaluation_identity(config: dict, root: Path, *, final=False, cache=None):
    """The hash that every ranked score in a run shares (§6.1).

    With a cache, files and executables whose stat key is unchanged are not
    re-read. Without one (``start`` and ``finalize``), everything is re-hashed.
    """
    spec = config["final" if final else "evaluate"]
    hashes = {}
    for name, path in input_files(root, spec["inputs"]).items():
        current = stat_key(os.stat(path, follow_symlinks=False))
        cached = cache.cache_get("file", str(path)) if cache else None
        if cached and cached["stat"] == current:
            hashes[name] = cached["sha256"]
            continue
        digest, observed = hash_file(path)
        hashes[name] = digest
        if cache:
            cache.cache_put("file", str(path), {"stat": observed, "sha256": digest})
    material = {
        "evaluator": spec,
        "evaluation": config["evaluation"],
        "objectives": config.get("objectives"),
        "combine": {k: v for k, v in config["task"].items() if k.startswith("combine")},
        "runtime": {
            key: fingerprint(config, spec, key, cache)
            for key in ("command", "execute", "score")
            if key in spec
        },
        "files": hashes,
    }
    if final:
        material["kind"] = spec["kind"]
    return hashlib.sha256(dumps(material).encode()).hexdigest()


def remove_owned_tree(path: Path):
    """Only called on engine-created staging trees, never on supplied roots."""
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or not path.is_dir():
        path.unlink()
        return
    writable(path)
    shutil.rmtree(path)


def writable(path: Path):
    for directory, dirs, _ in os.walk(path, followlinks=False):
        os.chmod(directory, 0o700)
        for name in dirs:
            entry = Path(directory) / name
            if not entry.is_symlink():
                os.chmod(entry, 0o700)


def readonly(path: Path):
    for directory, _, files in os.walk(path):
        for name in files:
            entry = Path(directory) / name
            if not entry.is_symlink():
                entry.chmod(0o444)
        Path(directory).chmod(0o555)


def materialize(root: Path, files: dict[str, bytes]):
    """Scratch copies (snapshots, workspaces) are rebuilt, never recovered: no fsync."""
    root.mkdir(parents=True)
    for name, content in files.items():
        write_plain(root / name, content)


def bwrap_arguments(spec: dict) -> list[str]:
    """The sandbox every bubblewrap launch (and the preflight probe) starts from."""
    args = [
        "bwrap",
        "--die-with-parent",
        "--new-session",
        "--unshare-all",
        "--clearenv",
    ]
    if spec["network"]:
        args.append("--share-net")
    # /etc/alternatives holds only the symlinks Debian-family systems use for
    # tools such as cc and java; the rest of /etc stays hidden.
    for system in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc/alternatives"):
        if Path(system).exists():
            args += ["--ro-bind", system, system]
    return args + [
        "--size",
        str(spec["limits"]["disk_mb"] * 1024**2),
        "--tmpfs",
        "/tmp",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
    ]


def preflight(config: dict):
    selected = runtime(config)
    if selected == "bwrap":
        # Probe with the same options a launch uses (--size needs bubblewrap 0.9+).
        probe = subprocess.run(
            [
                *bwrap_arguments(config["evaluate"]),
                "--setenv",
                "PATH",
                SANDBOX_PATH,
                "--chdir",
                "/tmp",
                "--",
                "true",
            ],
            capture_output=True,
            timeout=10,
            check=False,
            env=client_environment(config),
        )
        if probe.returncode:
            raise EvolveError(
                "bubblewrap_unavailable (version 0.9.0 or later is required): "
                + probe.stderr.decode(errors="replace")[:1000],
                5,
            )
    elif selected:
        probe = subprocess.run(
            [selected, "info"],
            capture_output=True,
            timeout=15,
            check=False,
            env=client_environment(config),
        )
        if probe.returncode:
            raise EvolveError(f"{selected}_unavailable", 5)
    if config["evaluation"]["cleanup"] == "systemd-scope":
        probe = subprocess.run(
            ["systemctl", "--user", "show-environment"],
            capture_output=True,
            timeout=5,
            check=False,
            env=client_environment(config),
        )
        if probe.returncode:
            raise EvolveError("systemd_user_manager_unavailable", 5)
    return selected


# Python preexec_fn is unsafe when the runner launches evaluators from threads:
# a child can inherit an interpreter/library lock and deadlock before Popen even
# returns, so its process cannot be registered and its claim cannot heartbeat.
# Apply exactly the same limits in a fresh, single-threaded trusted interpreter,
# after registration and before exec of any evaluator/candidate/container client.
LAUNCH_GATE = """
import json, os, resource, sys
if os.read(0, 1) != b'!':
    sys.exit(0)
limits = json.loads(sys.argv[1])
if sys.argv[2] == '1':
    cpu = limits['cpu_seconds']
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 5))
    if limits['memory_mb']:
        resource.setrlimit(resource.RLIMIT_AS, (limits['memory_mb'] * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits['file_bytes'],) * 2)
resource.setrlimit(resource.RLIMIT_NOFILE, (limits['open_files'],) * 2)
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
os.execvpe(sys.argv[3], sys.argv[3:], os.environ)
"""


def kill_process(
    process: subprocess.Popen, container: tuple[str, str] | None = None, scope=None
):
    if container:
        binary, label = container
        for action in ([binary, "kill", label], [binary, "rm", "-f", label]):
            try:
                subprocess.run(action, capture_output=True, timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
    if scope:
        subprocess.run(
            ["systemctl", "--user", "kill", "--signal=KILL", scope],
            capture_output=True,
            timeout=5,
            check=False,
        )
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    # Kill the group even if its leader already exited.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=5)


def _cpu_seconds(usage) -> float:
    return usage.ru_utime + usage.ru_stime


def process(
    command,
    env,
    scratch: Path,
    timeout: float,
    limits: dict,
    logs: Path,
    tick,
    *,
    container=None,
    scope=None,
    started=None,
    wrapped=False,
):
    """Run one phase. ``env`` is the complete environment: nothing is inherited."""
    logs.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    before = _cpu_seconds(resource.getrusage(resource.RUSAGE_CHILDREN))
    # The trusted wrapper waits for registration. EOF on a parent crash means
    # no evaluator code runs in the Popen -> process-record publication gap.
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            LAUNCH_GATE,
            dumps(limits),
            "1" if container is None else "0",
            *command,
        ],
        cwd=scratch,
        env=env,
        start_new_session=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    selector = selectors.DefaultSelector()
    streams = {}
    status = "ok"
    try:
        if started:
            started(
                {
                    **owner(),
                    "pid": child.pid,
                    "start": process_start(child.pid),
                    "container": list(container) if container else None,
                    "scope": scope,
                }
            )
        child.stdin.write(b"!")
        child.stdin.close()
        for name, stream in (("stdout", child.stdout), ("stderr", child.stderr)):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, name)
            streams[name] = [(logs / (name + ".log")).open("wb"), 0]
        fault("during_launch")
        last_tick = 0.0
        while child.poll() is None or selector.get_map():
            # Polling the store is cheap but not free: at most four times a second.
            if time.monotonic() - last_tick >= 0.25:
                last_tick = time.monotonic()
                if tick():
                    status = "killed"
                    kill_process(child, container, scope)
            if status == "ok" and time.monotonic() - start > timeout:
                status = "timeout"
                kill_process(child, container, scope)
            for key, _ in selector.select(0.1):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                output, written = streams[key.data]
                kept = chunk[: max(0, limits["output_bytes"] - written)]
                output.write(kept)
                streams[key.data][1] += len(kept)
            if status != "ok":
                break
            # Detached children can keep inherited pipes open after the leader exits.
            # The launch deadline still applies to the drain loop.
        child.wait(timeout=5)
        code = child.returncode
        if wrapped and 128 < code < 160:
            # bubblewrap and container clients report a signal as 128 + n.
            code = 128 - code
        if status == "ok" and code:
            used = _cpu_seconds(resource.getrusage(resource.RUSAGE_CHILDREN)) - before
            if code == -signal.SIGXCPU or (
                code == -signal.SIGKILL and used >= limits["cpu_seconds"] - 0.5
            ):
                status = "timeout"
            elif code < 0:
                try:
                    status = "signal:" + signal.Signals(-code).name
                except ValueError:
                    status = f"signal:{-code}"
            else:
                status = f"exit:{code}"
    except BaseException:
        kill_process(child, container, scope)
        raise
    finally:
        selector.close()
        for stream in (child.stdout, child.stderr):
            stream.close()
        for output, _ in streams.values():
            output.flush()
            os.fsync(output.fileno())
            output.close()
    return status, time.monotonic() - start


def sandbox(config, spec, phase, locations, command, run_id, lid, *, env, task_mounts):
    """Wrap a command for its runtime. Returns (argv, placeholder map, container)."""
    selected = phase_runtime(config, phase)
    if not selected:
        return command, locations, None
    mapped = {
        key: f"/ue/{key}" for key in locations if key not in {"stage", "repeat", "seed"}
    }
    mapped.update(
        {k: locations[k] for k in ("stage", "repeat", "seed") if k in locations}
    )
    writable_keys = {"scratch", "exec_out" if phase == "execute" else "out"}
    mounts = {
        key: value
        for key, value in locations.items()
        if key in mapped
        and key not in {"stage", "repeat", "seed"}
        and not (key == "task" and task_mounts is not None)
    }
    inside = {
        "HOME": "/tmp",
        "TMPDIR": "/tmp",
        "LANG": env["LANG"],
        **{k: v for k, v in env.items() if k in config["evaluation"]["pass_env"]},
        **spec["env"],
        **{"EVOLVE_" + k.upper(): str(v) for k, v in mapped.items()},
    }
    if selected == "bwrap":
        args = bwrap_arguments(spec)
        for key, path in mounts.items():
            args += [
                "--bind" if key in writable_keys else "--ro-bind",
                str(path),
                mapped[key],
            ]
        for name, path in (task_mounts or {}).items():
            args += ["--ro-bind", str(path), "/ue/task/" + name]
        if task_mounts is not None and not task_mounts:
            args += ["--dir", "/ue/task"]
        for key, value in {"PATH": SANDBOX_PATH, **inside}.items():
            args += ["--setenv", key, value]
        args += ["--chdir", mapped["scratch"], "--"]
        return args + command, mapped, None
    name = f"ue-{run_id}-{lid}"
    args = [
        selected,
        "run",
        "--rm",
        "--name",
        name,
        "--read-only",
        "--pids-limit",
        "512",
        "--cpus",
        "1",
        "--label",
        f"universal-evolve.run={run_id}",
        "--label",
        f"universal-evolve.launch={lid}",
        "--tmpfs",
        f"/tmp:rw,size={spec['limits']['disk_mb']}m",
    ]
    if spec["limits"]["memory_mb"]:
        args += ["--memory", f"{spec['limits']['memory_mb']}m"]
    if selected == "podman":
        args += ["--userns=keep-id"]
    args += ["--user", f"{os.getuid()}:{os.getgid()}"]
    if not spec["network"]:
        args += ["--network", "none"]
    for key, path in mounts.items():
        args += [
            "--volume",
            f"{path}:{mapped[key]}:{'rw' if key in writable_keys else 'ro'}",
        ]
    for key, value in inside.items():
        args += ["--env", f"{key}={value}"]
    args += ["--workdir", mapped["scratch"], spec["container"]["image"]]
    return args + command, mapped, (selected, name)


def parse_result(out: Path, config: dict, spec: dict):
    result = validate(
        "result",
        loads(read_regular(out, "result.json", spec["limits"]["result_bytes"])),
    )
    effective = result["valid"] and all(result.get("gates", {}).values())
    if config.get("objectives"):
        if "score" in result or (
            effective
            and set(result.get("objectives", {}))
            != {o["name"] for o in config["objectives"]}
        ):
            raise EvolveError("invalid_objective_result")
    elif "objectives" in result or (effective and "score" not in result):
        raise EvolveError("missing_score_or_unexpected_objectives")
    if len(result.get("feedback", "").encode()) > 16384:
        raise EvolveError("feedback_bytes_exceeded")
    instances = result.get("instances", [])
    if len({item["id"] for item in instances}) != len(instances):
        raise EvolveError("duplicate_instance")
    artifacts, size = {}, 0
    for artifact in result.get("artifacts", []):
        content = read_regular(
            out, artifact["path"], spec["limits"]["artifacts_bytes"] - size
        )
        size += len(content)
        artifacts[artifact["path"]] = content
    for product in result.get("products", []):
        if len(dumps(product.get("data", {})).encode()) > 4096:
            raise EvolveError("product_data_too_large")
        if "artifact" in product and product["artifact"] not in artifacts:
            raise EvolveError("product_artifact_missing")
    for record in result.get("usage", []):
        validate("usage", record)
    return result, "ok-valid" if effective else "ok-invalid", artifacts


def _tail(path: Path, limit: int) -> bytes:
    if not path.exists():
        return b""
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - limit))
        return stream.read(limit)


def _task_view(task: Path, paths: dict, view: Path):
    remove_owned_tree(view)
    view.mkdir()
    for name, source in paths.items():
        copy_regular(source, view / name)
    readonly(view)


def _check_exec_out(exec_out: Path, limit: int):
    """Untrusted output must be plain files within the cap before the scorer reads it."""
    total = sum(info.st_size for info in walk_tree(exec_out).values())
    if total > limit:
        raise EvolveError("exec_out_too_large")


def _sanitize_exec_out(exec_out: Path, limit: int) -> list[str]:
    """Keep only regular, unlinked files within the cap in the run record."""
    if not exec_out.exists():
        return []
    writable(exec_out)
    dropped, total = [], 0
    for directory, dirs, names in os.walk(exec_out, topdown=True, followlinks=False):
        for name in [*dirs, *names]:
            entry = Path(directory) / name
            info = entry.lstat()
            relative = entry.relative_to(exec_out).as_posix()
            if entry.is_dir() and not entry.is_symlink():
                entry.chmod(0o755)
                continue
            if entry.is_file() and not entry.is_symlink() and info.st_nlink == 1:
                entry.chmod(0o644)
                total += info.st_size
                continue
            dropped.append(relative)
            entry.unlink()
        dirs[:] = [d for d in dirs if (Path(directory) / d).is_dir()]
    if total > limit:
        shutil.rmtree(exec_out)
        exec_out.mkdir()
        dropped.append("* (larger than limits.artifacts_bytes)")
    return dropped


def launch(
    config: dict,
    task: Path,
    files: dict[str, bytes],
    directory: Path,
    *,
    stage: str,
    repeat: int,
    seed: int,
    run_id: str,
    lid: str,
    tick=lambda: False,
    started=None,
    final=False,
):
    """One stage × repeat, including both split phases. Never trusts a score in a response.

    Outcomes:
    - ``ok-valid`` / ``ok-invalid``: the (trusted) scorer's verdict;
    - ``timeout``: the candidate ran out of time (not retried);
    - ``fault``: the candidate broke the protocol, e.g. modified its snapshot
      (not retried; the candidate is ``invalid``);
    - ``error``: the evaluator or the infrastructure failed (retryable);
    - ``cancelled``: stopped or reclaimed.
    """
    spec = config["final" if final else "evaluate"]
    directory.mkdir()
    snapshot, scratch, out, exec_out, task_view = (
        directory / key for key in ("candidate", "scratch", "out", "exec_out", "task")
    )
    exec_log = directory / "exec_log.txt"
    for path in (scratch, out, exec_out):
        path.mkdir()
    materialize(snapshot, files)
    readonly(snapshot)
    elapsed, outcome, reason, result, artifacts = 0.0, "error", None, {}, {}
    feedback, retryable, dropped = None, False, []
    try:
        phases = ["execute", "score"] if "execute" in spec else ["command"]
        execute_status = "ok"
        for phase in phases:
            if tick():
                outcome, reason = "cancelled", "stop_or_reclaim"
                break
            kind = phase_runtime(config, phase)
            inputs = spec["execute_inputs"] if phase == "execute" else spec["inputs"]
            paths = input_files(task, inputs)
            task_mounts = None
            if kind == "bwrap":
                task_mounts = paths
            else:
                _task_view(task, paths, task_view)
            if phase == "score":
                try:
                    _check_exec_out(exec_out, spec["limits"]["artifacts_bytes"])
                except EvolveError as exc:
                    outcome, reason = "fault", "unsafe_exec_out: " + exc.reason
                    feedback = (
                        "The candidate left a link, a special file or too much "
                        "output in its output directory."
                    )
                    break
                readonly(exec_out)
                write_plain(
                    exec_log,
                    _tail(directory / "execute" / "stderr.log", EXEC_LOG_BYTES),
                )
                exec_log.chmod(0o444)
            locations = {
                "candidate": str(snapshot),
                "scratch": str(scratch),
                "out": str(out),
                "exec_out": str(exec_out),
                "task": str(task_view),
                "stage": stage,
                "repeat": str(repeat),
                "seed": str(seed),
            }
            if phase == "execute":
                locations.pop("out")
            if phase == "score":
                locations["exec_log"] = str(exec_log)
            env = host_environment(config)
            arguments, mapped, container = sandbox(
                config,
                spec,
                phase,
                locations,
                spec[phase],
                run_id,
                lid,
                env=env,
                task_mounts=task_mounts,
            )
            expanded = []
            for arg in arguments:
                for key in (
                    "candidate",
                    "out",
                    "exec_out",
                    "exec_log",
                    "scratch",
                    "stage",
                    "repeat",
                    "seed",
                    "task",
                ):
                    token = "{" + key + "}"
                    if token in arg:
                        if key not in mapped:
                            raise EvolveError(f"unavailable_placeholder: {key}")
                        arg = arg.replace(token, str(mapped[key]))
                expanded.append(arg)
            arguments = expanded
            if kind is None:
                process_env = {
                    **env,
                    "TMPDIR": str(scratch),
                    **spec["env"],
                    **{"EVOLVE_" + key.upper(): v for key, v in locations.items()},
                }
            else:
                process_env = client_environment(config)
            if phase == "score":
                process_env["EVOLVE_EXECUTE_STATUS"] = execute_status
            scope = None
            if config["evaluation"]["cleanup"] == "systemd-scope":
                scope = f"universal-evolve-{run_id}-{lid}-{phase}.scope"
                if kind is None:
                    process_env.update(
                        {
                            k: v
                            for k, v in client_environment(config).items()
                            if k not in process_env
                        }
                    )
                properties = ["-p", "TasksMax=512"]
                if spec["limits"]["memory_mb"]:
                    properties += ["-p", f"MemoryMax={spec['limits']['memory_mb']}M"]
                arguments = [
                    "systemd-run",
                    "--user",
                    "--scope",
                    "--collect",
                    "--quiet",
                    "--unit",
                    scope,
                    *properties,
                    "--",
                    *arguments,
                ]
            phase_timeout = duration(
                spec["score_timeout"] if phase == "score" else spec["timeout"]
            )
            status, seconds = process(
                arguments,
                process_env,
                scratch,
                phase_timeout,
                spec["limits"],
                directory / phase,
                tick,
                container=container,
                scope=scope,
                started=started,
                wrapped=kind is not None,
            )
            elapsed += seconds
            if status == "killed":
                outcome, reason = "cancelled", "stop_or_reclaim"
                break
            if phase == "execute":
                execute_status = status
                continue
            if status != "ok":
                if phase == "command" and status == "timeout":
                    outcome, reason = "timeout", "timeout"
                    feedback = f"Timed out after {spec['timeout']}."
                else:
                    outcome, reason, retryable = "error", f"{phase}_{status}", True
                break
            try:
                result, outcome, artifacts = parse_result(out, config, spec)
            except EvolveError as exc:
                outcome, reason, retryable = "error", exc.reason, True
                break
            feedback = result.get("feedback")
            if execute_status == "timeout":
                outcome, reason = "timeout", "execute_timeout"
                feedback = feedback or f"Timed out after {spec['timeout']}."
            elif execute_status != "ok" and outcome == "ok-invalid":
                reason = "execute_" + execute_status
        if outcome != "cancelled":
            try:
                after, _ = read_tree(
                    snapshot, list(files), config["candidate"]["max_bytes"]
                )
                modified = identity(after) != identity(files)
            except EvolveError:
                modified = True
            if modified:
                outcome, reason, retryable = "fault", "candidate_modified", False
                feedback = "The candidate modified its own files during evaluation."
    except (EvolveError, OSError, ValueError) as exc:
        if isinstance(exc, FenceLost):
            raise
        outcome, reason, retryable = "error", str(exc), True
    finally:
        if not result and (out / "result.json").exists():
            try:
                diagnostic = loads(
                    read_regular(out, "result.json", spec["limits"]["result_bytes"])
                )
                records = diagnostic.get("usage", [])
                for record in records:
                    validate("usage", record)
                if records:
                    result = {
                        "schema": "universal-evolve/result/1",
                        "valid": False,
                        "usage": records,
                    }
            except (OSError, EvolveError, AttributeError, TypeError):
                pass
        for path in (snapshot, scratch, task_view, out):
            remove_owned_tree(path)
        try:
            dropped = _sanitize_exec_out(exec_out, spec["limits"]["artifacts_bytes"])
        except OSError:
            remove_owned_tree(exec_out)
            dropped = ["* (could not be cleaned)"]
        if exec_log.exists():
            exec_log.chmod(0o644)
    # Keep only protocol-approved output; result.json itself is canonicalized.
    for name, content in artifacts.items():
        atomic_write(directory / "artifacts" / name, content)
    if result:
        atomic_write(directory / "result.json", dumps(result) + "\n")
    for name in ("stdout", "stderr"):
        content = b"".join(
            (directory / phase / (name + ".log")).read_bytes()
            for phase in ("execute", "score", "command")
            if (directory / phase / (name + ".log")).exists()
        )
        atomic_write(
            directory / (name + ".log"), content[: spec["limits"]["output_bytes"]]
        )
    return {
        "outcome": outcome,
        "outcome_reason": reason,
        "retryable": retryable,
        "feedback": feedback,
        "result": result,
        "seconds": elapsed,
        "stage": stage,
        "repeat": repeat,
        "exec_out_dropped": dropped,
    }


def plan(config: dict, execute, *, promote=None):
    """Pure orchestration over an injected physical-launch function."""
    spec, direction = config["evaluate"], objectives.direction(config)
    stages, launches = [], []
    outcome, screened = None, None
    ranking_results = []
    for stage in spec["stages"]:
        if (
            promote
            and stages
            and stage == spec["promote"]["stage"]
            and not promote(stage, stages[-1]["score"])
        ):
            outcome, screened = "screened_out", stage
            stages.append(
                {"stage": stage, "valid": False, "score": None, "launches": []}
            )
            break
        finals, stage_launches = [], []
        for repeat in range(spec["repeats"]):
            for retry in range(spec["infra_retries"] + 1):
                result = execute(stage, repeat, retry)
                launches.append(result)
                stage_launches.append(result.get("id"))
                # Only evaluator and infrastructure failures are retried. A
                # candidate that crashes, hangs or cheats is not.
                if (
                    not (result["outcome"] == "error" and result.get("retryable"))
                    or retry == spec["infra_retries"]
                    or result.get("outcome_reason")
                    in {"retry_budget_exhausted", "final_budget_exhausted"}
                ):
                    break
            finals.append(result)
        outcomes = {r["outcome"] for r in finals}
        valid = outcomes == {"ok-valid"}
        combined = {}
        if valid and config.get("objectives"):
            raw = {
                o["name"]: aggregate(
                    [r["result"]["objectives"][o["name"]] for r in finals],
                    spec["aggregate"],
                    o["direction"],
                )
                for o in config["objectives"]
            }
            combined = objectives.combine(config, raw)
        score = (
            combined["score"]
            if combined
            else (
                aggregate(
                    [r["result"]["score"] for r in finals], spec["aggregate"], direction
                )
                if valid
                else None
            )
        )
        stages.append(
            {
                "stage": stage,
                "valid": valid,
                "score": score,
                "launches": stage_launches,
                **combined,
            }
        )
        for launch_outcome, candidate_outcome in CANDIDATE_OUTCOMES:
            if launch_outcome in outcomes:
                outcome = candidate_outcome
                break
        if not valid:
            break
        if stage != spec["stages"][-1]:
            threshold = spec["thresholds"][stage]
            if score < threshold if direction == "maximize" else score > threshold:
                outcome, screened = "screened_out", stage
                break
        else:
            ranking_results = finals
    last = next(
        (r.get("result", {}) for r in reversed(launches) if r.get("result")), {}
    )
    feedback = next(
        (r["feedback"] for r in reversed(launches) if r.get("feedback")), ""
    )
    score = stages[-1]["score"] if ranking_results else None
    instances = None
    if ranking_results and all("instances" in r["result"] for r in ranking_results):
        grouped = [
            {i["id"]: i for i in r["result"]["instances"]} for r in ranking_results
        ]
        if all(set(group) == set(grouped[0]) for group in grouped):
            instances = [
                {
                    "id": key,
                    "valid": all(g[key]["valid"] for g in grouped),
                    "score": aggregate(
                        [g[key]["score"] for g in grouped],
                        spec["aggregate"],
                        objectives.instance_direction(config),
                    ),
                }
                for key in grouped[0]
            ]
    fingerprints = {r["result"].get("fingerprint") for r in ranking_results}
    return {
        "outcome": outcome or "ranked",
        "evaluator_usage": [
            record
            for launch in launches
            for record in launch.get("result", {}).get("usage", [])
        ],
        **(
            {k: stages[-1][k] for k in ("objectives", "normalized", "clipped")}
            if ranking_results and config.get("objectives")
            else {}
        ),
        "outcome_reason": next(
            (
                r.get("outcome_reason")
                for r in reversed(launches)
                if r.get("outcome_reason")
            ),
            None,
        ),
        "valid": bool(ranking_results),
        "score": score,
        "fitness": score if direction == "maximize" or score is None else -score,
        "stages": stages,
        "screened_at": screened,
        "metrics": last.get("metrics", {}),
        "private": last.get("private", {}),
        "gates": last.get("gates", {}),
        "feedback": (f"Screened out at stage {screened}.\n" if screened else "")
        + feedback[: config["search"]["feedback_max_chars"]],
        "instances": instances,
        "fingerprint": next(iter(fingerprints)) if len(fingerprints) == 1 else None,
        "eval_launches": len([r for r in launches if r.get("id")]),
        "eval_seconds": sum(r.get("seconds", 0) for r in launches),
    }


def evaluation_seed(run_seed, cid, stage, repeat):
    return int.from_bytes(
        hashlib.sha256(dumps([run_seed, cid, stage, repeat]).encode()).digest()[:4],
        "big",
    )


def publish_launch(temporary: Path, destination: Path):
    for directory, _, names in os.walk(temporary):
        for name in names:
            path = Path(directory) / name
            if path.is_file() and not path.is_symlink():
                with path.open("rb") as stream:
                    os.fsync(stream.fileno())
        fsync_dir(Path(directory))
    os.rename(temporary, destination)
    fsync_dir(destination.parent)
    fault("after_launch_before_finish_tx")
