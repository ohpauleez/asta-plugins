#!/usr/bin/env python3
"""Draw a new target from a replicate's RNG seed: ``draw-target.py <seed>``.

It overwrites ``eval/secret/target.json`` next to this script. ``benchmark run``
copies the task into each cell's directory (``<campaign>/<cell>/task``, outside
every proposer workspace) and runs this script on the copy with the replicate's
RNG seed (manifest ``seed`` + replicate), so every arm of a replicate shares one
target and each cell records the seed and the target's SHA-256. The committed
target is only the default for ad hoc runs. The target is an evaluator input, so
changing it changes the evaluation identity, as it should.
"""

import json
import random
import sys
from pathlib import Path

MODULES = {
    "loader": ["csv", "json", "parquet", "sqlite", "xml", "avro"],
    "parser": ["regex", "grammar", "split", "streaming", "template", "tokenizer"],
    "model": ["linear", "tree", "forest", "boosted", "neural", "kernel"],
    "output": ["json", "yaml", "csv", "table", "binary", "html"],
    "cache": ["none", "memory", "disk", "redis", "lru", "ttl"],
    "scheduler": ["serial", "threads", "processes", "async", "batch", "cron"],
}

rng = random.Random(int(sys.argv[1]))
target = {module: rng.choice(options) for module, options in MODULES.items()}
path = Path(__file__).resolve().parent / "eval/secret/target.json"
path.write_text(json.dumps(target, indent=2) + "\n")
