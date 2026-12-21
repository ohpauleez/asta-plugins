"""Content-addressed engine/environment and development-only task provenance."""

import hashlib
import json
import os
import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

from .config import input_files, load, self_check_files
from .errors import EvolveError
from .formats import dumps


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def engine_artifact():
    root = Path(__file__).parent
    files = {
        p.relative_to(root).as_posix(): _digest(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix not in {".pyc", ".pyo"}
    }
    packages = {}
    for name in (
        "click",
        "jsonschema",
        "numpy",
        "scipy",
        "headless-cli",
        "openevolve",
        "shinka-evolve",
    ):
        try:
            distribution = metadata.distribution(name)
            direct = json.loads(distribution.read_text("direct_url.json") or "{}")
            packages[name] = {
                "version": distribution.version,
                "revision": direct.get("vcs_info", {}).get("commit_id"),
            }
        except metadata.PackageNotFoundError:
            packages[name] = None
    node = None
    if executable := shutil.which("node"):
        path = Path(executable).resolve()
        node = {"executable": str(path), "sha256": _digest(path.read_bytes())}
    record = {
        "schema": "universal-evolve/engine-artifact/1",
        "files": files,
        "environment": {
            "python": sys.version,
            "executable": sys.executable,
            "platform": {"name": sys.platform, "uname": list(os.uname())},
            "node": node,
            "packages": packages,
        },
    }
    return {**record, "sha256": _digest(dumps(record).encode())}


def valid_artifact(record):
    if (
        not isinstance(record, dict)
        or record.get("schema") != "universal-evolve/engine-artifact/1"
    ):
        return False
    files = record.get("files")
    if (
        not isinstance(files, dict)
        or not {"design.py", "defaults.py", "packets.py", "evaluation.py"} <= set(files)
        or not isinstance(record.get("environment"), dict)
    ):
        return False
    if any(
        not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}", v)
        for v in files.values()
    ):
        return False
    return record.get("sha256") == _digest(
        dumps({k: v for k, v in record.items() if k != "sha256"}).encode()
    )


def valid_task_artifact(record):
    if (
        not isinstance(record, dict)
        or record.get("schema") != "universal-evolve/development-artifact/1"
    ):
        return False
    files = record.get("files")
    return (
        isinstance(files, dict)
        and bool(files)
        and all(
            isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
            for v in files.values()
        )
        and record.get("sha256") == _digest(dumps(files).encode())
    )


def task_artifact(task):
    """Hash only development inputs/context/seeds, never walk a final directory."""
    root, config = load(Path(task))
    sources = {
        "evolve.toml": root / "evolve.toml",
        config["task"]["description"]: root / config["task"]["description"],
    }
    sources.update(input_files(root, config["evaluate"]["inputs"]))
    sources.update(self_check_files(root, config))
    sources.update({name: root / name for name in config["context"]["files"]})
    for directory in [config["candidate"]["root"], *config["candidate"]["seeds"]]:
        for name in config["candidate"]["paths"]:
            sources[f"{directory}/{name}"] = root / directory / name
    if (root / "draw-target.py").exists():
        sources["draw-target.py"] = root / "draw-target.py"
    for name in ("task-version.json", "numerical-policy.json", "reference.json"):
        if (root / name).exists():
            sources[name] = root / name
    final_root = (root / config.get("final", {}).get("dir", "final")).resolve()
    for p in sources.values():
        if p.resolve().is_relative_to(final_root):
            raise EvolveError("final_data_in_development_provenance: " + str(p), 3)
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise EvolveError("unsafe_task_provenance_input: " + str(p), 3)
    files = {name: _digest(p.read_bytes()) for name, p in sorted(sources.items())}
    return {
        "schema": "universal-evolve/development-artifact/1",
        "files": files,
        "sha256": _digest(dumps(files).encode()),
    }
