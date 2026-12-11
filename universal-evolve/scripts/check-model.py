"""Run pinned TLC. Downloads only on explicit --download, with SHA-256 checking."""

import argparse
import hashlib
import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path

URL = "https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar"
SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"
ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--jar",
        type=Path,
        default=CACHE / "universal-evolve" / "tla2tools-1.7.4.jar",
    )
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--workers", default="1")
    args = parser.parse_args()
    if not args.jar.exists():
        if not args.download:
            parser.error(
                "TLC jar missing: provide --jar or explicitly allow --download"
            )
        args.jar.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=60) as response:
            content = response.read(10 * 1024**2)
        if hashlib.sha256(content).hexdigest() != SHA256:
            raise SystemExit("TLC download checksum mismatch")
        args.jar.write_bytes(content)
    if hashlib.sha256(args.jar.read_bytes()).hexdigest() != SHA256:
        raise SystemExit("TLC jar checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="ue-tlc-") as directory:
        command = [
            "java",
            "-Xmx4g",
            "-XX:+UseParallelGC",
            "-Djava.io.tmpdir=" + directory,
            "-cp",
            str(args.jar.resolve()),
            "tlc2.TLC",
            "-workers",
            args.workers,
            "-config",
            "Protocol.cfg" if args.full else "Small.cfg",
            "-metadir",
            directory + "/states",
            "Protocol.tla",
        ]
        raise SystemExit(
            subprocess.run(command, cwd=ROOT / "tla", check=False).returncode
        )


if __name__ == "__main__":
    main()
