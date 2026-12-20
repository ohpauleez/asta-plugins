"""Headless installation provenance. Versions alone do not identify main builds."""

import hashlib
import json
import re
import shutil
from importlib import metadata
from pathlib import Path


def parse_sdk_pin(dependencies):
    for dependency in dependencies:
        match = re.search(
            r"headless-cli\s*@\s*git\+(https://[^#;\s]+)@([0-9a-f]{40})#subdirectory=python",
            dependency,
        )
        if match:
            return {"repository": match[1], "revision": match[2]}
    return {"repository": None, "revision": None}


def sdk_pin():
    """Read the canonical pin from installed package metadata (no duplicated SHA)."""
    try:
        dependencies = metadata.requires("universal-evolve") or []
    except metadata.PackageNotFoundError:
        # Source-only tooling/tests; a wheel always uses its own metadata.
        import tomllib

        project = Path(__file__).resolve().parents[2] / "pyproject.toml"
        dependencies = tomllib.loads(project.read_text())["project"][
            "optional-dependencies"
        ]["headless"]
    return parse_sdk_pin(dependencies)


def sdk_provenance():
    try:
        distribution = metadata.distribution("headless-cli")
    except metadata.PackageNotFoundError:
        return None
    try:
        direct = json.loads(distribution.read_text("direct_url.json") or "null")
    except (ValueError, OSError):
        direct = None
    vcs = direct.get("vcs_info", {}) if isinstance(direct, dict) else {}
    return {
        "version": distribution.version,
        "revision": vcs.get("commit_id"),
        "source": direct,
    }


def cli_provenance(binary, env):
    resolved = shutil.which(str(binary), path=env.get("PATH"))
    result = {
        "executable": resolved,
        "sha256": None,
        "build_sha256": None,
        "patch": None,
    }
    if not resolved:
        return result
    path = Path(resolved).resolve()
    try:
        result["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        root = path.parent.parent
        package = json.loads((root / "package.json").read_text())
        if (
            path.parent.name == "dist"
            and package.get("name") == "@roberttlange/headless"
        ):
            digest = hashlib.sha256()
            patch = root / "universal-evolve-patch.json"
            if patch.exists():
                result["patch"] = {
                    "id": json.loads(patch.read_text())["id"],
                    "sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
                }
            for item in sorted(
                [
                    root / "package.json",
                    root / "package-lock.json",
                    *([patch] if patch.exists() else []),
                    *path.parent.rglob("*.js"),
                ]
            ):
                name = item.relative_to(root).as_posix().encode()
                data = item.read_bytes()
                digest.update(
                    len(name).to_bytes(8, "big")
                    + name
                    + len(data).to_bytes(8, "big")
                    + data
                )
            result["build_sha256"] = digest.hexdigest()
    except (OSError, ValueError):
        pass  # Unknown provenance is never asserted to equal the supported pin.
    return result
