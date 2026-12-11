"""Read-only reporting (Phase 0.7): curve, instances, provenance, plot and --version."""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import improved

from universal_evolve import __version__, engine, report
from universal_evolve.errors import EvolveError

ROOT = Path(__file__).resolve().parents[1]
PASSTHROUGH = ROOT.parent / "src/asta/utils/passthrough.py"


def test_report_has_curve_instances_and_provenance(started):
    for body in (b"[x*x + 0.1 for x in values]", b"[x*x for x in values]"):
        packet = engine.ask(started)
        engine.tell(
            started, packet["id"], message=improved(started, packet["id"], body=body)
        )
    record = report.report(started)
    text = Path(record["report"]).read_text()
    curve = json.loads((started.path / "curve.json").read_text())
    # Commit order: the seed first, then each told candidate.
    assert [p["candidate"] for p in curve] == ["c-000001", "c-000002", "c-000003"]
    assert curve[0]["improved"] and curve[1]["improved"]
    assert curve[-1]["best_score"] == min(
        c["score"] for c in started.read()["candidates"].values() if c["valid"]
    )
    assert "## Best-so-far development curve (commit order)" in text
    assert "| best |" in text and "| worst |" in text
    assert "## Timing and environment" in text and '"launch_seconds_total"' in text
    manifest = json.loads(Path(record["manifest"]).read_text())
    assert {"report.md", "curve.json"} <= set(manifest["files"])


def test_extreme_instances_follow_the_objective():
    candidate = {
        "instances": [
            {"id": str(i), "valid": True, "score": float(i)} for i in range(12)
        ]
    }
    best, worst = report.extreme_instances(candidate, "minimize")
    assert [i["id"] for i in best] == ["0", "1", "2", "3", "4"]
    assert [i["id"] for i in worst] == ["7", "8", "9", "10", "11"]
    best, worst = report.extreme_instances(candidate, "maximize")
    assert best[0]["id"] == "11" and worst[-1]["id"] == "0"
    assert report.extreme_instances({"instances": None}, "minimize") == ([], [])


def test_plot_is_optional(started, monkeypatch):
    if importlib.util.find_spec("matplotlib"):
        record = report.report(started, with_plot=True)
        assert Path(record["plot"]).read_bytes().startswith(b"\x89PNG")
    monkeypatch.setitem(sys.modules, "matplotlib", None)
    with pytest.raises(EvolveError, match="plot_requires_matplotlib") as error:
        report.report(started, with_plot=True)
    assert error.value.code == 2


def installed():
    executable = Path(sys.executable).parent / "universal-evolve"
    return executable if executable.exists() else shutil.which("universal-evolve")


def test_version_output_format():
    executable = installed()
    if not executable:
        pytest.skip("the universal-evolve script is not installed")
    output = subprocess.run(
        [str(executable), "--version"], capture_output=True, text=True, check=True
    ).stdout
    # One line, "universal-evolve, version X.Y.Z[...]": what passthroughs parse.
    assert re.fullmatch(r"universal-evolve, version \d+\.\d+\.\d+\S*\n", output)
    assert __version__ in output


def test_version_through_the_asta_passthrough_stub():
    """``asta evolve`` (Phase 2.5) reads the version with asta's own helpers."""
    executable = installed()
    if not executable or not PASSTHROUGH.exists():
        pytest.skip("needs the installed script and the asta-plugins checkout")
    spec = importlib.util.spec_from_file_location("passthrough", PASSTHROUGH)
    passthrough = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(passthrough)
    except ImportError as error:
        pytest.skip(f"asta's passthrough helpers need {error.name}")
    version = passthrough.get_installed_version(Path(executable))
    assert version == __version__
    assert passthrough.version_meets_minimum(version, "0.1.0")
    assert not passthrough.version_meets_minimum(version, "0.2.0")
