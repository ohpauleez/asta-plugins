"""Zero-spend smoke orchestrator for a python-function task (no model calls)."""

import argparse
from pathlib import Path

from universal_evolve import engine, finalize, report
from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps
from universal_evolve.recovery import open_run, recover


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--proposals", type=int, default=5)
    parser.add_argument(
        "--profile", choices=["cooperative", "contained"], default="cooperative"
    )
    args = parser.parse_args()
    result = engine.start(
        args.task,
        args.run,
        work_root=args.work_root,
        overrides=(
            f"budget.proposals={args.proposals}",
            f'evaluation.profile="{args.profile}"',
        ),
    )
    store = open_run(Path(result["run"]))
    try:
        for _ in range(args.proposals):
            try:
                packet = engine.ask(store)
            except EvolveError as error:
                if error.code not in {4, 10}:
                    raise
                break
            files = engine.candidate_files(
                store, store.read()["packets"][packet["id"]]["parents"][0]
            )
            child = files["solution.py"].replace(
                b"return list(values)", b"return [x*x for x in values]"
            )
            response = dumps(
                {
                    "summary": "Deterministic mock improvement; scores come only from the engine.",
                    "files": [{"path": "solution.py", "content": child.decode()}],
                }
            ).encode()
            print(dumps(engine.tell(store, packet["id"], message=response)))
        recover(store)
        if store.read()["run"]["status"] == "active":
            engine.stop(store)
        recover(store)
        finalize.assess(store, seal=True)
        print(dumps(report.report(store)))
    finally:
        store.close()


if __name__ == "__main__":
    main()
