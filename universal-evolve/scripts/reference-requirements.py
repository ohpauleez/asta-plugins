"""Print supported immutable adapter dependencies for CI/install tooling."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from universal_evolve.reference_pins import requirements  # noqa: E402

if __name__ == "__main__":
    print("\n".join(requirements()))
