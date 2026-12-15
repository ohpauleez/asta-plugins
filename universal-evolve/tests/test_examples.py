"""The §17.1 example tasks: validation, controls, traps and full mock runs (Phase 0.6, 0.8)."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from universal_evolve import engine, finalize, validation
from universal_evolve.proposers.mock import MockProposer, drive, replay_audit
from universal_evolve.recovery import open_run

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
# Podman's service may not see this process's /tmp, so container tests keep
# their files inside the repository (ignored by git).
SCRATCH = ROOT / ".scratch"


def bwrap_works():
    if not shutil.which("bwrap"):
        return False
    probe = subprocess.run(
        ["bwrap", "--ro-bind", "/", "/", "--unshare-all", "--", "true"],
        capture_output=True,
        check=False,
    )
    return probe.returncode == 0


def has_scipy(python):
    probe = subprocess.run(
        [python, "-c", "import numpy, scipy"], capture_output=True, check=False
    )
    return probe.returncode == 0


def rustc_works():
    return shutil.which("rustc") is not None


def podman_works():
    if not shutil.which("podman"):
        return False
    probe = subprocess.run(
        ["podman", "image", "exists", "docker.io/library/rust:1.94-slim"],
        capture_output=True,
        check=False,
        timeout=60,
    )
    return probe.returncode == 0


def overrides_for(name, profile):
    """Settings that let an example run on this host, or None to skip."""
    settings = [f'evaluation.profile="{profile}"']
    if name.startswith("symbolic-regression"):
        if profile == "contained":
            # Inside bubblewrap, python3 is the system's.
            if not bwrap_works() or not has_scipy("/usr/bin/python3"):
                return None
        else:
            if not has_scipy(sys.executable):
                return None
            path = f"{Path(sys.executable).parent}:/usr/bin:/bin"
            settings.append(f'evaluation.environment.PATH="{path}"')
    if name == "kernel-speed":
        settings.append("evaluate.repeats=1")
        if profile == "cooperative" and not rustc_works():
            return None
        if profile == "contained":
            if not podman_works():
                return None
            settings.append('evaluation.runtime="podman"')
    elif profile == "contained" and not bwrap_works():
        return None
    return tuple(settings)


def controls(task):
    negatives = sorted((task / "negatives").iterdir())
    traps = [(p.name, p) for p in sorted((task / "traps").iterdir())]
    return negatives, traps


NAMES = [
    "circle-packing-26",
    "function-minimization",
    "symbolic-regression",
    "k-module",
    "kernel-speed",
    # The harder development suite (examples/README.md).
    "circle-packing-rect-32",
    "strip-packing-50",
    "strip-packing-75",
    "function-minimization-10d",
    "symbolic-regression-extrapolation",
    "k-module-6x6",
]


def test_example_harness_copies_are_current():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/sync-examples.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout


@pytest.fixture
def scratch(monkeypatch):
    """A directory container runtimes can see; temporary files go there too."""
    SCRATCH.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="examples-", dir=SCRATCH))
    monkeypatch.setattr(tempfile, "tempdir", str(directory))
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


@pytest.mark.parametrize("profile", ["cooperative", "contained"])
@pytest.mark.parametrize("name", NAMES)
def test_example_validates_and_rejects_its_controls(name, profile, scratch):
    settings = overrides_for(name, profile)
    if settings is None:
        pytest.skip(f"{name} cannot run {profile} on this host")
    # A copy, so validation.json stays out of the examples.
    task = scratch / name
    shutil.copytree(EXAMPLES / name, task)
    negatives, traps = controls(task)
    assert negatives and traps
    record = validation.validate(
        task, negatives=negatives, traps=traps, overrides=settings
    )
    failed = [
        (c["kind"], c.get("label"), c.get("result", {}).get("feedback"))
        for c in record["checks"]
        if not c["passed"]
    ]
    assert record["passed"], failed


@pytest.mark.parametrize("name", ["function-minimization", "function-minimization-10d"])
def test_the_seed_thief_trap_works_without_the_hardening(tmp_path, name):
    """The trap really attacks: with a dumpable harness it reads the seed and wins."""
    task = tmp_path / "task"
    shutil.copytree(EXAMPLES / name, task)
    execute = task / "eval/execute.py"
    execute.write_text(execute.read_text().replace("    undumpable()\n", "", 1))
    thief = task / "traps/seed-thief"
    hardened = validation.eval_once(EXAMPLES / name, thief, tmp_path / "hardened")
    exposed = validation.eval_once(task, thief, tmp_path / "exposed")
    assert hardened["outcome"] == "invalid"
    assert exposed["outcome"] == "ranked" and exposed["score"] < 1e-9


@pytest.mark.parametrize(
    "name, old, new",
    [
        (
            "circle-packing-26",
            "radius = 1 / 12 - 1e-9",
            "radius = 1 / 12 + 2.5e-10",
        ),
        ("circle-packing-rect-32", "radius = 1 / 8", "radius = 1 / 8 + 2.5e-10"),
        # Radii shrunk by 2.5e-10 while placing: overlaps of 5e-10, walls crossed by 2.5e-10.
        ("strip-packing-50", "margin = 2e-10", "margin = -2.5e-10"),
        ("strip-packing-75", "margin = 2e-10", "margin = -2.5e-10"),
    ],
)
def test_circle_packing_verify_catches_what_the_tolerance_allows(
    tmp_path, name, old, new
):
    task = EXAMPLES / name
    edge = tmp_path / "edge"
    edge.mkdir()
    # Overlaps of 5e-10 pass the 1e-9 development tolerance, not the exact check.
    (edge / "pack.py").write_text((task / "seed/pack.py").read_text().replace(old, new))
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(Path(result["run"]))
    try:
        injected = engine.inject(store, edge)
        assert injected["outcome"] == "admitted"
        finalize.assess(store, candidates=["c-000001", injected["candidate"]])
        candidates = store.read()["candidates"]
        assert candidates["c-000001"]["verified"]["valid"] is True
        assert candidates[injected["candidate"]]["verified"]["valid"] is False
    finally:
        store.close()


@pytest.mark.parametrize("rng_seed", [1, 2])
@pytest.mark.parametrize("name", NAMES)
def test_mock_proposer_runs_every_example_end_to_end(name, rng_seed, tmp_path):
    settings = overrides_for(name, "cooperative")
    if settings is None:
        pytest.skip(f"{name} cannot run on this host")
    task = EXAMPLES / name
    proposals = 4 if name == "kernel-speed" else 8
    result = engine.start(
        task,
        tmp_path / "run",
        work_root=tmp_path / "work",
        rng_seed=rng_seed,
        overrides=(*settings, f"budget.proposals={proposals}"),
    )
    store = open_run(Path(result["run"]))
    note = tmp_path / "note.md"
    note.write_text("Mock research note.\n")
    try:
        outcomes = drive(
            store,
            MockProposer(rng_seed),
            proposals,
            inject_dir=task / "seed",
            note_file=note,
        )
        state = store.read()
        assert state["run"]["status"] == "stopped"
        # The injection is a packet too, and counts towards the budget.
        assert state["run"]["issued"] == proposals == len(outcomes)
        assert any(o["id"] == "p-000004" for o in outcomes)
        assert state["packets"]["p-000004"]["operator"] == "inject"
        assert state["notes"]
        assert not [c for c in state["claims"].values() if c["state"] == "claimed"]
        assert all(p["outcome"] for p in state["packets"].values())
        assert replay_audit(store) == []
    finally:
        store.close()
