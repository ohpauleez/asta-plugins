#!/usr/bin/env python3
"""Copy the shared Python harness into every example that uses it.

An example uses the harness when its ``eval/`` (or ``final/eval/``) directory
has a ``problem.py``. ``--check`` fails if any copy differs, without writing.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "src/universal_evolve/templates/harness"
FILES = ("execute.py", "worker.py", "score.py")


def main(check: bool) -> int:
    stale = []
    for problem in sorted((ROOT / "examples").glob("*/**/eval/problem.py")):
        for name in FILES:
            target = problem.parent / name
            source = (HARNESS / name).read_bytes()
            if not target.exists() or target.read_bytes() != source:
                stale.append(target.relative_to(ROOT))
                if not check:
                    target.write_bytes(source)
    for path in stale:
        print(("stale: " if check else "updated: ") + str(path))
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv[1:]))
