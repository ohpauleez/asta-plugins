#!/usr/bin/env python3
"""Draw a new target from a replicate's RNG seed: ``draw-target.py <seed>``.

The benchmark runner (Phase 3) draws one per replicate and keeps it outside the
task directory. The target is an evaluator input, so changing it changes the
evaluation identity, as it should.
"""

import json
import random
import sys
from pathlib import Path

MODULES = {
    "loader": ["csv", "json", "parquet", "sqlite", "xml"],
    "parser": ["regex", "grammar", "split", "streaming", "template"],
    "model": ["linear", "tree", "forest", "boosted", "neural"],
    "output": ["json", "yaml", "csv", "table", "binary"],
}

rng = random.Random(int(sys.argv[1]))
target = {module: rng.choice(options) for module, options in MODULES.items()}
path = Path(__file__).resolve().parent / "eval/secret/target.json"
path.write_text(json.dumps(target, indent=2) + "\n")
