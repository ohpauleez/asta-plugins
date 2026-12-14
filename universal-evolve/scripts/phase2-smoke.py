#!/usr/bin/env python3
"""Zero-model-spend native loop smoke on circle-packing-26, not live acceptance.

    phase2-smoke.py OUTPUT --work-root /outside/project/work

Uses a trusted deterministic command proposer and contained bubblewrap evaluation.
The deliberately conservative grid variants test records/lifecycle, not search
quality or any technique-adoption decision.
"""

import argparse
import json
import shutil
import sys
import tomllib
from pathlib import Path

from universal_evolve import engine, finalize, report, runner
from universal_evolve.formats import toml_dump
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run
from universal_evolve.schemas import validate
from universal_evolve.store import check

PROPOSER = """from pathlib import Path
import json
packet = json.loads(Path("packet.json").read_text())
parent = Path("parent/pack.py").read_text()
number = int(packet["id"][2:])
child = parent.replace("radius = 1 / 12 - 1e-9", f"radius = 1 / 12 - 1e-9 - {number} * 1e-8", 1)
Path("response/files/pack.py").write_text(child)
Path("response/summary.md").write_text("Conservative unique grid variant; no model call.")
Path("usage.json").write_text(json.dumps({"schema":"universal-evolve/usage/1","usage_status":"not_applicable"}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--work-root", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    source = Path(__file__).resolve().parents[1] / "examples/circle-packing-26"
    task = args.output / "task"
    shutil.copytree(source, task)
    final = args.output / "independent-verifier"
    shutil.move(str(task / "final"), final)
    proposer = args.output / "propose.py"
    proposer.write_text(PROPOSER)
    config = tomllib.loads((task / "evolve.toml").read_text())
    config["final"]["dir"] = str(final.resolve())
    config["evaluation"] = {"profile": "contained", "runtime": "bwrap"}
    config["proposer"] = {
        "kind": "command",
        "mode": "files",
        "command": [sys.executable, str(proposer.resolve())],
        "usage_file": "{workspace}/usage.json",
        "concurrency": 2,
    }
    config["budget"].update(proposals=50, evaluations=100)
    (task / "evolve.toml").write_text(toml_dump(config))
    path = Path(
        engine.start(task, args.output / "run", work_root=args.work_root)["run"]
    )
    status = runner.run(path)
    store = open_run(path)
    try:
        check(store.read())
        assert replay(store.events()) == store.read()
        assert status["status"] == "stopped" and status["budgets"]["issued"] == 50
        assert (
            status["history_complete"] and status["funnel"]["proposer_attempts"] == 50
        )
        final_result = finalize.assess(store, seal=True, k=3)
        validate("run", engine.status(store))
        artifacts = report.report(store)
        print(
            json.dumps(
                {
                    "kind": "zero-model-spend-smoke-not-live-acceptance",
                    "run": str(path),
                    "funnel": status["funnel"],
                    "profiles": status["profiles"],
                    "usage": status["usage"],
                    "final_status": final_result["status"],
                    "report": artifacts,
                }
            )
        )
    finally:
        store.close()


if __name__ == "__main__":
    main()
