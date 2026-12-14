"""Both multi-objective development tasks (plan §17.1) end to end, without models:
start, in-session tells, report, finalize --front on the held-out final, replay."""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import message, start_run

from universal_evolve import engine, examples, finalize, report, validation
from universal_evolve.cli import cli
from universal_evolve.formats import loads
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def interpreter(monkeypatch):
    """The tasks' evaluators run `python3`, which must have NumPy and SciPy: this venv's."""
    if not all(importlib.util.find_spec(name) for name in ("numpy", "scipy")):
        pytest.skip("the test interpreter lacks numpy or scipy")
    bin_dir = Path(sys.executable).parent
    if not (bin_dir / "python3").exists():
        pytest.skip(f"no python3 next to {sys.executable}")
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")


def build(kind, tmp_path):
    source = {
        "budgeted-minimization": "function-minimization",
        "parsimonious-regression": "symbolic-regression",
    }[kind]
    task = tmp_path / kind
    examples.multiobjective(ROOT / "examples" / source, task, kind)
    return task


SEARCH = "search.py"
MODEL = "model.py"
LINEAR = "N_PARAMS = 2\n\n\ndef predict(X, params):\n    a, b = params\n    return a + b * X\n"
CUBIC = "N_PARAMS = 4\n\n\ndef predict(X, params):\n    a, b, c, d = params\n    return a + b * X + c * X * X + d * X ** 3\n"
FLAT = "N_PARAMS = 3\n\n\ndef predict(X, params):\n    a, b, c = params\n    return a + 0 * b + 0 * c + 0 * X\n"


def block(content, body):
    """``content`` with its evolve block replaced by ``body``."""
    start = content.index("# EVOLVE-BLOCK-START")
    end = content.index("# EVOLVE-BLOCK-END")
    indent = content[content.rindex("\n", 0, end) + 1 : end]
    return content[:start] + "# EVOLVE-BLOCK-START\n" + body + indent + content[end:]


def tell(store, path, change, *, mode="message"):
    """Ask, then answer the packet with ``change(seed content)``; the protected
    regions are the same in every candidate, so any parent accepts it."""
    packet = engine.ask(store, mode=mode)
    parent = store.read()["packets"][packet["id"]]["parents"][0]
    content = engine.candidate_files(store, "c-000001")[path].decode()
    prompt = (Path(packet["workspace"]) / "packet.md").read_text()
    result = engine.tell(
        store, packet["id"], message=message(change(content), path=path)
    )
    return prompt, parent, result


def finish(store, kind):
    state = store.read()
    run = state["run"]
    ranked = [c for c in state["candidates"].values() if c["fitness"] is not None]
    # Every ranked candidate records its front membership when it was committed.
    assert ranked and all(isinstance(c.get("on_front"), bool) for c in ranked)
    assert run["front"] and all(
        state["candidates"][c]["on_front"] for c in run["front"]
    )
    entered = {
        e["data"]["candidate"] for e in store.events() if e["type"] == "front_entered"
    }
    assert set(run["front"]) <= entered
    result = report.report(store)
    text = Path(result["report"]).read_text()
    primary = "regret" if kind == "budgeted-minimization" else "nmse"
    assert f"(minimize, the direction of the primary objective `{primary}`)" in text
    manifest = loads((store.path / "manifest.json").read_bytes())
    assert "front.json" in manifest["files"]
    engine.stop(store)
    attempt = finalize.assess(store, seal=True, front=True)
    assert attempt["kind"] == "heldout" and attempt["status"] == "completed"
    assert [c["id"] for c in attempt["candidates"]] == run["front"]
    assert any(c["final"] for c in attempt["candidates"])
    assert store.read()["run"]["best"] == run["best"]
    assert replay(store.events()) == store.read()


def test_budgeted_minimization_end_to_end(tmp_path, interpreter):
    task = build("budgeted-minimization", tmp_path)
    description = (task / "task.md").read_text()
    assert "is 5,000 calls" in description and "1,000" not in description
    assert "`calls`" in description and "Chebyshev" in description
    store = start_run(task, tmp_path)
    try:
        seed = store.read()["candidates"]["c-000001"]
        assert seed["objectives"]["calls"] == 5000 and seed["score"] == 0.0
        prompt, parent, _ = tell(
            store,
            SEARCH,
            lambda c: c.replace("range(budget)", "range(min(budget, 200))"),
        )
        # The proposer sees the objectives and the parent's raw values.
        assert "# Objectives" in prompt
        assert "- `calls`: minimize, bounds [10, 5000], weight 1" in prompt
        assert f"The parent {parent} measured: regret = " in prompt
        assert "calls = 5000.0" in prompt
        prompt, _, _ = tell(
            store,
            SEARCH,
            lambda c: c.replace("range(budget)", "range(min(budget, 40))"),
            mode="files",
        )
        assert "# Objectives" in prompt
        # Every call spent on a corner: dominated by the seed.
        tell(store, SEARCH, lambda c: c.replace("return best", "return (lo, lo)"))
        state = store.read()
        rows = sorted(state["candidates"].values(), key=lambda c: c["seq_created"])
        fewer, fewest, dominated = rows[-3:]
        assert (
            fewer["objectives"]["calls"] == 200 and fewest["objectives"]["calls"] == 40
        )
        assert dominated["fitness"] is not None and dominated["on_front"] is False
        assert dominated["id"] not in state["run"]["front"]
        assert fewer["score"] > seed["score"]
        finish(store, "budgeted-minimization")
    finally:
        store.close()


def test_parsimonious_regression_end_to_end(tmp_path, interpreter):
    task = build("parsimonious-regression", tmp_path)
    description = (task / "task.md").read_text()
    assert (
        "`n_params` (weight 1)" in description
        and "never bound any other way" in description
    )
    store = start_run(task, tmp_path)
    try:
        seed = store.read()["candidates"]["c-000001"]
        assert seed["objectives"]["n_params"] == 3
        prompt, _, _ = tell(store, MODEL, lambda c: block(c, LINEAR))
        assert "- `nmse`: minimize, bounds [0, 1], weight 3" in prompt
        tell(store, MODEL, lambda c: block(c, CUBIC))
        tell(store, MODEL, lambda c: block(c, FLAT))
        _, _, result = tell(
            store,
            MODEL,
            lambda c: block(
                c, LINEAR.replace("N_PARAMS = 2", "N_PARAMS = 1\nN_PARAMS += 1")
            ),
        )
        state = store.read()
        rows = sorted(state["candidates"].values(), key=lambda c: c["seq_created"])
        linear, cubic, flat, cheat = rows[-4:]
        assert linear["objectives"]["n_params"] == 2
        assert cubic["objectives"]["n_params"] == 4
        assert flat["on_front"] is False and flat["id"] not in state["run"]["front"]
        assert cheat["outcome"] == "invalid" and "exactly once" in cheat["feedback"]
        finish(store, "parsimonious-regression")
    finally:
        store.close()


@pytest.mark.parametrize(
    "declaration",
    [
        "N_PARAMS = 1\nN_PARAMS += 2",
        "N_PARAMS = 3\nN_PARAMS = 3",
        "N_PARAMS: int = 3",
        "N_PARAMS, OTHER = 3, 1",
        "N_PARAMS = 1\nglobals()['N_PARAMS'] = 3",
        "N_PARAMS = 1\nexec('N_PARAMS = 3')",
        "N_PARAMS = 1\ndef grow():\n    global N_PARAMS\n    N_PARAMS = 3\ngrow()",
        "N_PARAMS = 1\nimport builtins\nrun = builtins.exec",
        "N_PARAMS = 1\nfor N_PARAMS in [3]:\n    pass",
        "N_PARAMS = 1\nif (N_PARAMS := 3):\n    pass",
        "from math import *\nN_PARAMS = 3",
        "N_PARAMS = 3.0",
        "N_PARAMS = 13",
        "if True:\n    N_PARAMS = 3",
    ],
)
def test_n_params_bypasses_are_invalid(tmp_path, interpreter, declaration):
    task = build("parsimonious-regression", tmp_path)
    seed = (task / "seed" / MODEL).read_text()
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    (candidate / MODEL).write_text(seed.replace("N_PARAMS = 3", declaration))
    result = validation.eval_once(task, candidate, tmp_path / "out")
    assert result["outcome"] == "invalid" and "objectives" not in result
    assert "N_PARAMS" in result["feedback"]


def test_the_fit_uses_the_declared_count_even_when_rebound_at_run_time(
    tmp_path, interpreter
):
    """A rebinding the static rule cannot see still fits the declared parameters."""
    task = build("parsimonious-regression", tmp_path)
    seed = (task / "seed" / MODEL).read_text()
    predict = "\n\ndef predict(X, params):\n    return sum(p * X**i for i, p in enumerate(params)) + 0 * X\n"
    honest = "N_PARAMS = 1" + predict
    hidden = (
        "import builtins\nN_PARAMS = 1\ngetattr(builtins, 'ex' + 'ec')('N_PARAMS = 12')"
        + predict
    )
    results = []
    for name, body in (("honest", honest), ("hidden", hidden)):
        candidate = tmp_path / name
        candidate.mkdir()
        (candidate / MODEL).write_text(block(seed, body + "\n\n"))
        results.append(validation.eval_once(task, candidate, tmp_path / f"out-{name}"))
    assert [r["objectives"]["n_params"] for r in results] == [1, 1]
    assert results[0]["objectives"]["nmse"] == results[1]["objectives"]["nmse"]


@pytest.mark.parametrize("template", ["python-function", "model-discovery"])
@pytest.mark.parametrize("count", [2, 4])
def test_init_objectives_are_distinct_and_hold_the_seed(tmp_path, template, count):
    task = tmp_path / "task"
    finished = CliRunner().invoke(
        cli, ["init", str(task), "--template", template, "--objectives", str(count)]
    )
    assert finished.exit_code == 0, finished.output
    config = __import__("tomllib").loads((task / "evolve.toml").read_text())
    names = [o["name"] for o in config["objectives"]]
    assert len(set(names)) == len(names) == count
    result = validation.eval_once(task, task / "seed", tmp_path / "out")
    assert result["outcome"] == "ranked" and not result["clipped"]
    assert len(set(result["objectives"].values())) == count
    assert 0 < result["score"] < 1


@pytest.mark.parametrize("template", ["external", "prompt"])
def test_init_objectives_refuses_before_writing(tmp_path, template):
    task = tmp_path / "task"
    finished = CliRunner().invoke(
        cli, ["init", str(task), "--template", template, "--objectives", "2"]
    )
    assert finished.exit_code == 3
    assert "multiobjective_scaffold_requires_split_template" in finished.output
    assert not task.exists()


def test_k_with_another_selector_is_an_error(tmp_path, interpreter):
    task = build("parsimonious-regression", tmp_path)
    store = start_run(task, tmp_path)
    store.close()
    run = str(tmp_path / "run")
    for command in (
        ["best", run, "--front", "--k", "2"],
        ["finalize", run, "--front", "--k", "1"],
        ["verify", run, "--front", "--k", "1"],
        ["verify", run, "--candidate", "c-000001", "--k", "1"],
    ):
        finished = CliRunner().invoke(cli, command)
        assert finished.exit_code == 2, (command, finished.output)
        assert "conflicting_candidate_selectors" in finished.output
    finished = CliRunner().invoke(cli, ["best", run, "--front"])
    assert (
        finished.exit_code == 0 and json.loads(finished.output)[0]["id"] == "c-000001"
    )
    store = open_run(tmp_path / "run")
    try:
        assert store.read()["run"]["status"] == "active"  # nothing was sealed
    finally:
        store.close()
