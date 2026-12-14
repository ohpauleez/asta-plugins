#!/usr/bin/env python3
"""Regenerate the golden example of every schema kind (Phase 0.1).

Most examples come from a real run: ``circle-packing-26`` driven by the mock
proposer, then verified and sealed, and the export manifest from a real export.
The import manifest (an import needs an OpenEvolve run) and inputs no run writes
are written by hand here. Host paths become ``/home/user/...``.
``tests/test_schemas.py`` checks that every kind has an example and that each
validates.
"""

import json
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

from click.testing import CliRunner

from universal_evolve import engine, finalize, headless_usage, schemas, validation
from universal_evolve.cli import cli
from universal_evolve.compat import openevolve as exporter
from universal_evolve.formats import loads
from universal_evolve.proposers.mock import MockProposer, drive
from universal_evolve.recovery import open_run

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src/universal_evolve/schemas/examples"
HOME = "/home/user"


def first_line(path: Path) -> dict:
    return loads(path.read_bytes().splitlines()[0])


def last_line(path: Path) -> dict:
    return loads(path.read_bytes().splitlines()[-1])


def main():
    work = Path(tempfile.mkdtemp(prefix="ue-golden-"))
    examples = {}
    try:
        task = work / "circle-packing-26"
        shutil.copytree(ROOT / "examples/circle-packing-26", task)
        examples["task"] = tomllib.loads((task / "evolve.toml").read_text())
        record = validation.validate(
            task,
            negatives=[task / "negatives/overlapping"],
            traps=[("nan-radius", task / "traps/nan-radius")],
        )
        for check in record["checks"]:
            check.pop("result", None)
        examples["validation"] = record
        (task / "validation.json").unlink()
        result = engine.start(
            task,
            work / "run",
            work_root=work / "work",
            rng_seed=7,
            overrides=("budget.proposals=6",),
        )
        store = open_run(Path(result["run"]))
        note = work / "note.md"
        note.write_text("Larger circles fit in the corners.\n")
        packet = engine.ask(store)
        examples["packet"] = loads(
            (Path(packet["workspace"]) / "packet.json").read_bytes()
        )
        engine.abandon(store, packet["id"])
        drive(store, MockProposer(7), 5, inject_dir=task / "seed", note_file=note)
        finalize.assess(store, k=1)
        finalize.assess(store, seal=True, k=1)
        run = store.path
        examples["run-config"] = tomllib.loads((run / "run.toml").read_text())
        examples["run"] = loads((run / "run.json").read_bytes())
        examples["best"] = loads((run / "best/best.json").read_bytes())
        examples["final"] = loads((run / "final.json").read_bytes())
        examples["candidate"] = last_line(run / "candidates.jsonl")
        examples["packet-row"] = last_line(run / "packets.jsonl")
        examples["event"] = first_line(run / "events.jsonl")
        examples["product"] = last_line(run / "products.jsonl")
        examples["note"] = dict(list(store.read()["notes"].values())[-1])
        launch = sorted((run / "launches").iterdir())[0]
        examples["result"] = loads((launch / "result.json").read_bytes())
        store.close()
        exporter.export(task, work / "export", no_cost_limit=True)
        examples["export-manifest"] = loads((work / "export/export.json").read_bytes())
    finally:
        shutil.rmtree(work, ignore_errors=True)
    examples["proposer-config"] = {
        "schema": "universal-evolve/proposer-config/1",
        "kind": "headless",
        "agent": "claude",
        "model": "",
        "effort": "high",
        "mode": "message",
        "profile": "cooperative",
        "billing": "subscription",
        "timeout": "15m",
        "concurrency": 2,
        "max_prompt_bytes": 0,
    }
    examples["export-options"] = {
        "schema": "universal-evolve/export-options/1",
        "to": "openevolve",
        "out": f"{HOME}/exports/circle-packing-26",
        "llm": "headless",
        "agent": "claude",
        "effort": "high",
        "billing": "subscription",
    }
    examples["response"] = {
        "schema": "universal-evolve/response/1",
        "summary": "Shrink the corner circles and grow the centre ones.",
        "edits": [
            {
                "path": "pack.py",
                "search": "radius = 1 / 12 - 1e-9",
                "replace": "radius = 1 / 12 - 1e-10",
            }
        ],
    }
    examples["usage"] = headless_usage.normalize(
        {
            "agent": "claude",
            "provider": "anthropic",
            "model": "claude-opus-4-5",
            "inputTokens": 18234,
            "cacheReadTokens": 12000,
            "cacheWriteTokens": 0,
            "outputTokens": 2311,
            "reasoningOutputTokens": 512,
            "totalTokens": 33057,
            "usageStatus": "reported",
            "cost": {
                "input": 0.0273,
                "cacheRead": 0.0018,
                "cacheWrite": 0,
                "output": 0.0578,
                "total": 0.0869,
            },
            "costBasis": "api-list-price-estimate",
            "pricingSource": "models.dev",
            "pricingStatus": "priced",
            "billing": {"attempts": [{"route": "subscription"}]},
        }
    )
    examples["import-manifest"] = {
        "schema": "universal-evolve/import-manifest/1",
        "engine": "openevolve",
        "engine_version": "0.4.1",
        "engine_commit": "e833158b1732a8cbad19eb1893212495ef9ff194",
        "id_map": {
            "05945b7a-6d2a-4e94-9ad4-8888a600b679": "c-000001",
            "614635ab-fce7-4901-9afd-8dfbfdd1d085": "c-000002",
        },
        "unresolved_parents": [],
        "history_complete": True,
        "history_incomplete_reasons": [],
        "evaluation_mismatches": [],
        "bridge_requests": 2,
        "bridge_requests_unjoined": 0,
        "iterations": 2,
        "imported": "2026-12-11T21:00:00.000Z",
    }
    output = CliRunner().invoke(cli, ["doctor"]).output
    examples["doctor"] = json.loads(output)
    missing = set(schemas.REGISTRY) - set(examples)
    if missing:
        sys.exit(f"no example for: {sorted(missing)}")
    OUT.mkdir(exist_ok=True)
    for kind, value in sorted(examples.items()):
        text = json.dumps(value, indent=2, sort_keys=True) + "\n"
        text = (
            text.replace(str(work), HOME + "/evolve")
            .replace(sys.executable, "/usr/bin/python3")
            .replace(str(Path.home()), HOME)
        )
        schemas.validate(kind, json.loads(text))
        (OUT / f"{kind}.json").write_text(text)
    print(f"wrote {len(examples)} examples to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
