#!/usr/bin/env python3
"""Drive a native run with a Headless agent, for comparisons with exported engines.

This is an experiment harness, not the Phase 2 proposer: it has no lease
renewal, no `run` lock and no contained profile. Each of N worker threads asks
for a message-mode packet, sends its `packet.md` to Headless under the §7.3
rules, and tells the final message, with the usage of every attempt. It stops
when the run drains or the bridge-style cost threshold is reached.

    native-headless-run.py TASK --run DIR --agent opencode --model M --proposals 20
"""

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from universal_evolve import engine
from universal_evolve.errors import EvolveError
from universal_evolve.proposers import headless
from universal_evolve.recovery import open_run


def combined(attempts):
    """One usage/1 record for all of a packet's attempts; unknowns stay unknown."""
    records = [a.usage for a in attempts]
    reported = all(r["usage_status"] == "reported" for r in records)
    total = {
        "schema": "universal-evolve/usage/1",
        "usage_status": "reported" if reported else "missing",
    }
    for key in (
        "input_tokens",
        "cache_read_tokens",
        "cache_write_tokens",
        "output_tokens",
        "reasoning_tokens",
    ):
        values = [r.get(key) for r in records]
        total[key] = sum(values) if reported and None not in values else None
    bases = {r.get("cost_basis") for r in records}
    costs = [r.get("cost") for r in records]
    single = len(bases) == 1 and None not in bases and None not in costs
    total["cost"] = sum(costs) if single else None
    total["cost_basis"] = bases.pop() if single else None
    total["provider"] = records[-1].get("provider")
    total["model"] = records[-1].get("model")
    total["billing_attempts"] = None
    total["raw"] = [r.get("raw") for r in records]
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("task", type=Path)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--agent", default="opencode")
    parser.add_argument("--model", default="")
    parser.add_argument("--effort", default="")
    parser.add_argument("--timeout", default="15m")
    parser.add_argument("--proposals", type=int, default=20)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--attempts", type=int, default=2)
    parser.add_argument("--cost-usd", type=float, default=0)
    parser.add_argument(
        "--cost-bases", default="native-reported,api-list-price-estimate"
    )
    parser.add_argument("--rng-seed", type=int, default=0)
    parser.add_argument("--log", type=Path, required=True, help="JSONL of attempts")
    parser.add_argument("--headless", default="headless")
    parser.add_argument("--set", dest="overrides", action="append", default=[])
    args = parser.parse_args()

    invocation = headless.plan(
        {
            "kind": "headless",
            "agent": args.agent,
            "model": args.model,
            "effort": args.effort,
            "mode": "message",
            "profile": "cooperative",
            "timeout": args.timeout,
        }
    )
    bases = args.cost_bases.split(",")
    overrides = [
        f"budget.proposals={args.proposals}",
        f"budget.cost_usd={args.cost_usd}",
        "budget.cost_bases=" + json.dumps(bases),
        *args.overrides,
    ]
    started = time.time()
    result = engine.start(
        args.task,
        args.run,
        work_root=args.work_root,
        rng_seed=args.rng_seed,
        overrides=overrides,
    )
    preflight_dir = args.work_root / "preflight"
    preflight_dir.mkdir(parents=True, exist_ok=True)
    headless.preflight(invocation, preflight_dir, binary=args.headless)
    lock = threading.Lock()
    proposer = {
        "kind": "headless",
        "agent": invocation.agent,
        "model": invocation.model,
        "effort": invocation.effort,
        "mode": "message",
    }

    def log(row):
        with lock, args.log.open("a") as stream:
            stream.write(json.dumps({"at": time.time(), **row}) + "\n")

    def worker(_):
        store = open_run(Path(result["run"]))
        try:
            while True:
                try:
                    packet = engine.ask(store, mode="message")
                except EvolveError as error:
                    if error.code in {4, 10}:
                        return
                    raise
                workspace = Path(packet["workspace"])
                made = headless.attempts(
                    lambda n: headless.run_cli(
                        invocation, workspace, number=n, binary=args.headless
                    ),
                    args.attempts,
                )
                for attempt in made:
                    log(
                        {
                            "packet": packet["id"],
                            "attempt": attempt.number,
                            "outcome": attempt.outcome,
                            "seconds": round(attempt.seconds, 3),
                            "usage": attempt.usage,
                        }
                    )
                final = made[-1]
                message = final.final_message.encode() if final.outcome == "ok" else b""
                told = engine.tell(
                    store,
                    packet["id"],
                    message=message,
                    usage_record=combined(made),
                    proposer=proposer,
                )
                log({"packet": packet["id"], "told": told.get("outcome")})
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        list(pool.map(worker, range(args.concurrency)))
    store = open_run(Path(result["run"]))
    try:
        engine.work(store)
        status = engine.status(store)
    finally:
        store.close()
    print(
        json.dumps(
            {
                "run": result["run"],
                "seconds": round(time.time() - started, 1),
                "status": status["status"],
                "stop_reason": status["stop_reason"],
                "best": status["best"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
