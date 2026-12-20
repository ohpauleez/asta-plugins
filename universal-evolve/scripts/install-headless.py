"""Build the CLI at the SDK dependency's commit, without changing global tools.

Run from any directory: python3 universal-evolve/scripts/install-headless.py
Requires Git, Node.js >=22 and npm. Installs no SDK and makes no model calls.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from universal_evolve import defaults, headless_runtime  # noqa: E402


def dependency_pin():
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    dependencies = tomllib.loads(project.read_text())["project"][
        "optional-dependencies"
    ]["headless"]
    pin = headless_runtime.parse_sdk_pin(dependencies)
    if len(dependencies) != 1 or not pin["revision"]:
        raise SystemExit(
            "Headless SDK must have one immutable Git dependency with subdirectory=python"
        )
    return pin["repository"], pin["revision"]


def apply_patch(destination):
    """Exact replacements on a fresh checkout only; refuse drift or double patching."""
    source = Path(__file__).resolve().parents[1] / "src/universal_evolve"
    manifest_path = source / "headless-patch.json"
    patch = json.loads(manifest_path.read_text())
    for replacement in patch["source_replacements"]:
        path = destination / replacement["path"]
        text = path.read_text()
        if text.count(replacement["old"]) != 1:
            raise SystemExit(f"Patch does not apply exactly once: {path}")
        path.write_text(text.replace(replacement["old"], replacement["new"]))
    package_path = destination / "package.json"
    package = json.loads(package_path.read_text())
    package["dependencies"].update(patch["dependencies"])
    package.setdefault("overrides", {}).update(patch["overrides"])
    package_path.write_text(json.dumps(package, indent=2) + "\n")
    lock = source / "headless-lock.json"
    if not lock.exists():
        raise SystemExit("Reviewed Headless lockfile is missing")
    shutil.copyfile(lock, destination / "package-lock.json")
    shutil.copyfile(manifest_path, destination / "universal-evolve-patch.json")


def main():
    url, revision = dependency_pin()
    parser = argparse.ArgumentParser(description=__doc__)
    patch_id = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "src/universal_evolve/headless-patch.json"
        ).read_text()
    )["id"]
    parser.add_argument(
        "--destination",
        type=Path,
        default=defaults.cache_root() / "tools" / patch_id / revision,
    )
    parser.add_argument(
        "--source",
        type=Path,
        help="Clone an existing reference checkout rather than the network",
    )
    parser.add_argument(
        "--print-pin",
        action="store_true",
        help="Print the pin without installing anything",
    )
    args = parser.parse_args()
    if args.print_pin:
        print(
            json.dumps(
                {"repository": url, "revision": revision, "sdk_subdirectory": "python"}
            )
        )
        return
    for executable in ("git", "node", "npm"):
        if not shutil.which(executable):
            raise SystemExit(f"{executable} is required")
    version = subprocess.check_output(["node", "--version"], text=True).strip()
    if int(version.lstrip("v").split(".")[0]) < 22:
        raise SystemExit("Headless requires Node.js >=22")
    destination = args.destination.expanduser().resolve()
    if destination.exists():
        # A local patch intentionally makes the checkout dirty. Do not overwrite
        # an existing tree, even one previously installed by this helper.
        raise SystemExit("Destination exists; choose a new --destination")
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "clone",
                "--no-checkout",
                str(args.source.resolve()) if args.source else url,
                str(destination),
            ],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(destination), "checkout", "--detach", revision],
            check=True,
        )
    apply_patch(destination)
    subprocess.run(["npm", "ci", "--ignore-scripts"], cwd=destination, check=True)
    subprocess.run(["npm", "audit", "--audit-level=low"], cwd=destination, check=True)
    subprocess.run(["npm", "run", "build"], cwd=destination, check=True)
    binary = destination / "dist/cli.js"
    subprocess.run([str(binary), "capabilities", "--sdk-format", "json"], check=True)
    print(f"Headless CLI: {binary}")
    print(
        f"Pass --headless {binary}, or expose this executable as headless in a directory on PATH."
    )


if __name__ == "__main__":
    main()
