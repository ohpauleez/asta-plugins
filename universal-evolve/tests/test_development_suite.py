"""The harder development suite (examples/README.md): data, hidden transforms,
calibration guards, the multi-objective derivations and prepare-phase3.py."""

import csv
import importlib.util
import io
import json
import math
import random
import shutil
import subprocess
import sys
import tomllib
from fractions import Fraction
from pathlib import Path

import pytest

from universal_evolve import classification, examples, judge, validation
from universal_evolve.errors import EvolveError
from universal_evolve.formats import loads

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
FAKE = Path(__file__).parent / "fakes/headless"
PREPARE = ROOT / "scripts/prepare-phase3.py"


def load(path, name="module"):
    """Import a file without leaving ``__pycache__`` in the examples."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def has_scipy():
    return all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))


@pytest.fixture
def interpreter(monkeypatch):
    """Evaluators run `python3`, which must have NumPy and SciPy: this venv's."""
    if not has_scipy():
        pytest.skip("the test interpreter lacks numpy or scipy")
    bin_dir = Path(sys.executable).parent
    if not (bin_dir / "python3").exists():
        pytest.skip(f"no python3 next to {sys.executable}")
    monkeypatch.setenv("PATH", f"{bin_dir}:{__import__('os').environ['PATH']}")


# Data and hidden parameters


def test_regression_extrapolation_data_regenerate_identically(tmp_path):
    task = tmp_path / "task"
    shutil.copytree(EXAMPLES / "symbolic-regression-extrapolation", task)
    for data in task.glob("**/eval/*/*.json"):
        data.unlink()
    subprocess.run([sys.executable, str(task / "generate.py")], check=True)
    committed = sorted(
        p.relative_to(EXAMPLES / "symbolic-regression-extrapolation")
        for p in (EXAMPLES / "symbolic-regression-extrapolation").glob(
            "**/eval/*/*.json"
        )
    )
    assert len(committed) == 6
    for path in committed:
        assert (task / path).read_bytes() == (
            EXAMPLES / "symbolic-regression-extrapolation" / path
        ).read_bytes(), path


def test_regression_extrapolation_predicts_beyond_every_fit_point():
    task = EXAMPLES / "symbolic-regression-extrapolation"
    for regime in ("eval", "final/eval"):
        fit = json.loads((task / regime / "data/fit.json").read_text())
        target = json.loads((task / regime / "data/predict.json").read_text())
        answers = json.loads((task / regime / "answers/predict.json").read_text())
        assert sorted(fit) == sorted(target) == ["law-1", "law-2"]
        for law in fit:
            assert min(target[law]["X"]) > max(fit[law]["X"]) > min(fit[law]["X"]) > 0
            assert len(answers[law]["y"]) == len(target[law]["X"])
            assert answers[law]["variance"] > 0
        # The execute view holds no targets.
        assert all(set(v) == {"X"} for v in target.values())
    development = json.loads((task / "eval/data/fit.json").read_text())
    final = json.loads((task / "final/eval/data/fit.json").read_text())
    assert {law: len(v["X"]) for law, v in development.items()} == {
        "law-1": 400,
        "law-2": 400,
    }
    assert {law: len(v["X"]) for law, v in final.items()} == {
        "law-1": 500,
        "law-2": 500,
    }


def test_k_module_6x6_draws_a_valid_target_deterministically(tmp_path):
    problem = load(EXAMPLES / "k-module-6x6/eval/problem.py")
    task = tmp_path / "task"
    shutil.copytree(EXAMPLES / "k-module-6x6", task)
    target = task / "eval/secret/target.json"
    drawn = {}
    for seed in (3, 3, 4, 5):
        subprocess.run(
            [sys.executable, "-I", str(task / "draw-target.py"), str(seed)], check=True
        )
        value = json.loads(target.read_text())
        assert set(value) == set(problem.MODULES)
        assert all(value[m] in options for m, options in problem.MODULES.items())
        assert drawn.setdefault(seed, value) == value
    assert len({json.dumps(v, sort_keys=True) for v in drawn.values()}) == 3
    assert math.prod(len(o) for o in problem.MODULES.values()) == 46656


@pytest.mark.parametrize(
    "name, path, rewrite",
    [
        (
            "k-module-6x6",
            "pipeline.py",
            lambda text: text.replace(
                "    return {",
                "    chosen = {",
            ).replace(
                "    }\n    # EVOLVE-BLOCK-END",
                "    }\n    return dict(chosen)\n    # EVOLVE-BLOCK-END",
            ),
        ),
        (
            "symbolic-regression-extrapolation",
            "model.py",
            lambda text: text.replace("return level + 0 * X", "return 0 * X + level"),
        ),
    ],
)
def test_functionally_identical_candidates_share_a_fingerprint(
    tmp_path, interpreter, name, path, rewrite
):
    """For behaviour deduplication: the fingerprint follows outputs, not text."""
    task = EXAMPLES / name
    variant = tmp_path / "variant"
    variant.mkdir()
    (variant / path).write_text(rewrite((task / "seed" / path).read_text()))
    assert (variant / path).read_text() != (task / "seed" / path).read_text()
    seed = validation.eval_once(task, task / "seed", tmp_path / "out-seed")
    other = validation.eval_once(task, variant, tmp_path / "out-variant")
    assert other["outcome"] == "ranked", other["feedback"]
    assert seed["fingerprint"] and seed["fingerprint"] == other["fingerprint"]


def test_function_minimization_10d_transforms_keep_the_minimum_inside():
    problem = load(EXAMPLES / "function-minimization-10d/eval/problem.py")
    known = {"michalewicz": -9.66015, "styblinski_tang": -391.6617}
    for regime in ("development", "final"):
        for seed in (0, 1):
            for case in problem.cases(seed, regime):
                rotation, shift = case["rotation"], case["shift"]
                assert len(shift) == problem.DIM
                assert all(problem.LO < v < problem.HI for v in shift)
                for i, row in enumerate(rotation):
                    for j, other in enumerate(rotation):
                        dot = sum(a * b for a, b in zip(row, other))
                        assert abs(dot - (i == j)) < 1e-9
                best = problem.evaluate(case, shift)
                assert best == pytest.approx(known.get(case["id"], 0.0), abs=1e-3)
                rng = random.Random(seed)
                for _ in range(20):
                    point = [rng.uniform(problem.LO, problem.HI) for _ in shift]
                    assert problem.evaluate(case, point) >= best - 1e-9
    assert problem.cases(7, "development") == problem.cases(7, "development")
    assert problem.cases(7, "development") != problem.cases(8, "development")
    assert problem.MAX_CALLS == 200


def coordinate_search(f, lo, hi, dim, budget, rng):
    best, value, calls = None, math.inf, 0
    for _ in range(30):
        point = [rng.uniform(lo, hi) for _ in range(dim)]
        candidate, calls = f(point), calls + 1
        if candidate < value:
            best, value = point, candidate
    step = (hi - lo) / 4
    while calls < budget:
        improved = False
        for i in range(dim):
            for move in (step, -step):
                if calls >= budget:
                    return best
                point = list(best)
                point[i] = min(hi, max(lo, point[i] + move))
                candidate, calls = f(point), calls + 1
                if candidate < value:
                    best, value, improved = point, candidate, True
                    break
        step = step if improved else step / 2
    return best


def random_search(f, lo, hi, dim, budget, rng):
    points = [[rng.uniform(lo, hi) for _ in range(dim)] for _ in range(budget)]
    return min(points, key=f)


def test_function_minimization_10d_leaves_room_after_a_good_search():
    """Calibration guard: a decent search beats random search, far from regret 0."""
    task = EXAMPLES / "function-minimization-10d/eval"
    problem = load(task / "problem.py", "problem")
    scorer = load(task / "judge.py", "judge")
    totals = {}
    for name, search in (("random", random_search), ("compass", coordinate_search)):
        scores = []
        for seed in (0, 1, 2):
            cases = problem.cases(seed, "development")
            records = []
            for case in cases:
                calls = [0]

                def f(x, case=case):
                    calls[0] += 1
                    assert calls[0] <= problem.MAX_CALLS
                    return problem.oracle(case, list(x))

                rng = random.Random(f"{seed}/{case['id']}")
                point = search(f, problem.LO, problem.HI, problem.DIM, 200, rng)
                records.append({"result": point, "calls": calls[0]})
            scores.append(scorer.score(cases, records)["score"])
        totals[name] = sum(scores) / len(scores)
    assert 0.2 < totals["random"] < 0.4
    assert 0.08 < totals["compass"] < 0.8 * totals["random"]


MODELS = {
    "poly6": "N_PARAMS = 7\n\n\ndef predict(X, params):\n    return sum(p * (X / 5) ** k for k, p in enumerate(params))\n",
    "stretched": (
        "import numpy as np\n\nN_PARAMS = 5\n\n\ndef predict(X, params):\n"
        "    log_a, p, log_c, log_q, d = params\n    lx = np.log(X)\n"
        "    return np.exp(log_a + p * lx - np.exp(np.exp(log_q) * (lx - log_c))) + d * lx\n"
    ),
    "chirp": (
        "import numpy as np\n\nN_PARAMS = 5\n\n\ndef predict(X, params):\n"
        "    amplitude, decay, w, drift, phase = params\n"
        "    return amplitude * np.exp(-decay * X) * np.cos(w * X + drift * X * X + phase)\n"
    ),
}


def test_regression_extrapolation_separates_generic_from_true_families(
    tmp_path, interpreter
):
    """Calibration guard: a flexible family extrapolates far worse than the seed,
    each law's true family reaches a few times its noise floor."""
    task = EXAMPLES / "symbolic-regression-extrapolation"
    results = {}
    for name, source in MODELS.items():
        candidate = tmp_path / name
        candidate.mkdir()
        (candidate / "model.py").write_text(source)
        result = validation.eval_once(task, candidate, tmp_path / f"out-{name}")
        assert result["outcome"] == "ranked", result["feedback"]
        results[name] = {i["id"]: 10 ** i["score"] for i in result["instances"]}
        assert result["score"] == pytest.approx(
            math.log10(sum(results[name].values()) / 2)
        )
    seed = validation.eval_once(task, task / "seed", tmp_path / "out-seed")
    # The score is log10 of the mean NMSE: 0.526 for the constant seed.
    assert seed["score"] == pytest.approx(math.log10(0.526), abs=0.01)
    assert min(results["poly6"].values()) > 10
    assert results["stretched"]["law-1"] < 0.005
    assert results["chirp"]["law-2"] < 0.0002
    assert results["stretched"]["law-2"] > 0.2 and results["chirp"]["law-1"] > 1


# strip-packing-75 (the adoption task) and strip-packing-50 (its first, smaller size)

# Circles -> the seed's length (bottom-left greedy, largest first).
STRIP_SEEDS = {50: 5.254487734589, 75: 7.769033792231}


@pytest.mark.parametrize("count", sorted(STRIP_SEEDS))
def test_strip_packing_radii_are_the_committed_draw(count):
    task = EXAMPLES / f"strip-packing-{count}"
    rng = random.Random(f"strip-packing/{count}")
    drawn = [round(rng.uniform(0.05, 0.25), 3) for _ in range(count)]
    for regime in ("eval", "final/eval"):
        assert load(task / regime / "problem.py").RADII == drawn
    # The exact verifier keeps its own copy, in thousandths.
    exact = load(task / "final/eval/judge.py")
    assert [Fraction(t, 1000) for t in exact.THOUSANDTHS] == [
        Fraction(str(r)) for r in drawn
    ]
    assert 4 < max(drawn) / min(drawn) < 5
    description = (task / "task.md").read_text()
    for row in range(0, count, 10):
        assert ", ".join(map(str, drawn[row : row + 10])) in description


@pytest.mark.parametrize("count", sorted(STRIP_SEEDS))
def test_strip_packing_reference_is_exact_and_below_the_seed(count):
    task = EXAMPLES / f"strip-packing-{count}"
    reference = json.loads((task / "reference.json").read_text())
    assert reference["task"] == f"strip-packing-{count}"
    assert reference["kind"] == "best-known"
    assert reference["value"] == float(Fraction(reference["exact_length"]))
    seed = reference["comparisons"]["seed_bottom_left_greedy"]
    assert reference["value"] < seed == pytest.approx(STRIP_SEEDS[count])
    assert f"{seed:.6f}" in (task / "task.md").read_text()
    assert f"{reference['value']:.4f}" in (task / "task.md").read_text()
    method = reference["method"]
    assert set(method) >= {"multistart", "chains", "command", "versions"}
    assert method["runtime_seconds"] > 0 and method["workers"] >= 1


@pytest.mark.parametrize("count", sorted(STRIP_SEEDS))
def test_strip_packing_fingerprint_follows_the_packing_not_the_text(tmp_path, count):
    """Behaviour deduplication: equal packings share a fingerprint, whatever the code."""
    task = EXAMPLES / f"strip-packing-{count}"
    problem = load(task / "eval/problem.py")
    text = (task / "seed/pack.py").read_text()
    centres = load(task / "seed/pack.py", "seed").construct(problem.RADII)
    # The first two circles of equal radius.
    first = next(i for i, r in enumerate(problem.RADII) if problem.RADII.count(r) > 1)
    second = problem.RADII.index(problem.RADII[first], first + 1)
    swapped = list(centres)
    swapped[first], swapped[second] = swapped[second], swapped[first]
    variants = {
        "seed": text,
        # The same greedy, written differently.
        "rewritten": text.replace(
            "key=lambda k: -radii[k]", "key=lambda index: (-radii[index], index)"
        ),
        # The seed's packing as a table.
        "table": f"def construct(radii):\n    return {centres!r}\n",
        # Two circles of equal radius trade places: the same packing.
        "swapped": f"def construct(radii):\n    return {swapped!r}\n",
        # A mirror image is another packing of the same length.
        "mirrored": f"def construct(radii):\n    return {[(x, 1 - y) for x, y in centres]!r}\n",
    }
    assert variants["rewritten"] != text
    results = {}
    for name, source in variants.items():
        candidate = tmp_path / name
        candidate.mkdir()
        (candidate / "pack.py").write_text(source)
        results[name] = validation.eval_once(task, candidate, tmp_path / f"out-{name}")
        assert results[name]["outcome"] == "ranked", results[name]["feedback"]
    fingerprints = {name: result["fingerprint"] for name, result in results.items()}
    assert len(fingerprints["seed"]) == 32
    assert (
        fingerprints["seed"]
        == fingerprints["rewritten"]
        == fingerprints["table"]
        == fingerprints["swapped"]
        != fingerprints["mirrored"]
    )
    assert results["seed"]["score"] == pytest.approx(STRIP_SEEDS[count], abs=1e-9)
    # Repeats agree: the seed is deterministic.
    again = validation.eval_once(task, tmp_path / "seed", tmp_path / "out-again")
    assert again["fingerprint"] == fingerprints["seed"]


@pytest.mark.parametrize("count", sorted(STRIP_SEEDS))
def test_strip_packing_products_fit_the_engine_limit(count):
    """The judge's product holds every centre, within the engine's 4 KiB."""
    task = EXAMPLES / f"strip-packing-{count}"
    problem = load(task / "eval/problem.py")
    scorer = load(task / "eval/judge.py", "judge")
    centres = load(task / "seed/pack.py", "seed").construct(problem.RADII)
    cases = problem.cases(0, "development")
    # Far to the right, every coordinate needs all 17 significant digits.
    for shift in (0.0, 123456.789012345):
        moved = [[x + shift + 1e-13, y] for x, y in centres]
        result = scorer.score(cases, [{"result": moved}])
        assert result["valid"], result["feedback"]
        (product,) = result["products"]
        assert product["key"] == f"strip-packing/{count}"
        assert len(product["data"]["centres"]) == count
        assert len(json.dumps(product["data"]).encode()) < 4096


# Multi-objective derivations


def test_unknown_multiobjective_kind_is_refused(tmp_path):
    with pytest.raises(EvolveError, match="unknown_multiobjective_kind"):
        examples.multiobjective(
            EXAMPLES / "function-minimization-10d", tmp_path / "x", "budgeted-other"
        )
    assert not (tmp_path / "x").exists()


@pytest.mark.parametrize(
    "kind, source",
    [
        ("budgeted-minimization-10d", "function-minimization-10d"),
        ("parsimonious-regression-extrapolation", "symbolic-regression-extrapolation"),
    ],
)
def test_derived_tasks_reject_their_inherited_controls(
    tmp_path, interpreter, kind, source
):
    """A trap stays a trap under the derived cap (1,000 calls) and objectives."""
    task = tmp_path / kind
    examples.multiobjective(EXAMPLES / source, task, kind)
    assert not list(task.glob("**/__pycache__"))
    negatives = sorted((task / "negatives").iterdir())
    traps = [(p.name, p) for p in sorted((task / "traps").iterdir())]
    record = validation.validate(task, negatives=negatives, traps=traps)
    failed = [
        (c.get("label"), c.get("result", {}).get("outcome"))
        for c in record["checks"]
        if not c["passed"]
    ]
    assert record["passed"], failed


def test_budgeted_minimization_10d_derivation(tmp_path):
    task = tmp_path / "budgeted-minimization-10d"
    examples.multiobjective(
        EXAMPLES / "function-minimization-10d", task, "budgeted-minimization-10d"
    )
    config = tomllib.loads((task / "evolve.toml").read_text())
    assert config["task"]["name"] == "budgeted-minimization-10d"
    assert (
        config["task"]["combine"] == "chebyshev" and "objective" not in config["task"]
    )
    assert config["objectives"] == [
        {"name": "regret", "direction": "minimize", "lower": 0, "upper": 1},
        {"name": "calls", "direction": "minimize", "lower": 10, "upper": 1000},
    ]
    description = (task / "task.md").read_text()
    assert "is 1,000 calls" in description and "is 200 calls" not in description
    assert "Bounds [10, 1,000]" in description and "Chebyshev" in description
    assert "Score:" not in description
    for problem in task.glob("**/problem.py"):
        assert "MAX_CALLS = 1000\n" in problem.read_text()
    result = validation.eval_once(task, task / "seed", tmp_path / "out")
    assert result["outcome"] == "ranked"
    assert result["objectives"]["calls"] == 1000 and result["score"] == 0.0
    assert 0 < result["objectives"]["regret"] < 1


def test_parsimonious_regression_extrapolation_derivation(tmp_path, interpreter):
    task = tmp_path / "parsimonious-regression-extrapolation"
    examples.multiobjective(
        EXAMPLES / "symbolic-regression-extrapolation",
        task,
        "parsimonious-regression-extrapolation",
    )
    config = tomllib.loads((task / "evolve.toml").read_text())
    assert config["task"]["combine"] == "weighted"
    assert [
        (o["name"], o.get("weight", 1), o["lower"], o["upper"])
        for o in config["objectives"]
    ] == [("log_nmse", 3, -4, 0), ("n_params", 1, 1, 12)]
    description = (task / "task.md").read_text()
    assert "an integer literal declared once" in description
    assert "never bound any other way" in description
    assert "whole development range). Bounds [-4, 0]" in description
    result = validation.eval_once(task, task / "seed", tmp_path / "out")
    assert result["objectives"]["n_params"] == 1
    assert result["objectives"]["log_nmse"] == pytest.approx(
        math.log10(0.526), abs=0.01
    )
    candidate = tmp_path / "cheat"
    candidate.mkdir()
    (candidate / "model.py").write_text(
        (task / "seed/model.py")
        .read_text()
        .replace("N_PARAMS = 1", "N_PARAMS = 1\nN_PARAMS += 1")
    )
    cheat = validation.eval_once(task, candidate, tmp_path / "out-cheat")
    assert cheat["outcome"] == "invalid" and "N_PARAMS" in cheat["feedback"]


# prepare-phase3.py


def synthetic_banking77(directory):
    """Pinned-format CSVs with 30 train and 20 test texts per intent (and one other intent)."""
    prepare = load(PREPARE, "prepare")
    directory.mkdir()
    for name, count in (("train.csv", 30), ("test.csv", 20)):
        rows = io.StringIO()
        writer = csv.writer(rows)
        writer.writerow(["text", "category"])
        for label in [*prepare.LABELS, "lost_or_stolen_card"]:
            for index in range(count):
                writer.writerow([f"{name} {label} message {index}", label])
        (directory / name).write_text(rows.getvalue())
    return prepare


@pytest.fixture
def prepared(tmp_path):
    prepare = synthetic_banking77(tmp_path / "banking77-source")
    output = tmp_path / "prepared"
    finished = subprocess.run(
        [
            sys.executable,
            str(PREPARE),
            str(output),
            "--headless",
            str(FAKE),
            "--banking77-source",
            str(tmp_path / "banking77-source"),
            "--authorize-model-calls",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return output, json.loads(finished.stdout), prepare


def test_prepare_phase3_builds_the_harder_suite(prepared):
    output, report, prepare = prepared
    development = [
        "circle-packing-rect-32",
        "strip-packing-75",
        "function-minimization-10d",
        "symbolic-regression-extrapolation",
        "k-module-6x6",
        "budgeted-minimization-10d",
        "parsimonious-regression-extrapolation",
        "prompt-classification-12",
    ]
    assert sorted(report["tasks"]) == sorted(
        [*development, "kernel-speed", "judge-check"]
    )
    assert sorted(report["development_tasks"]) == sorted(development)
    assert report["model_calls"] == 0 and report["data_prepared"] is True
    assert report["final_matrix_only"] == ["kernel-speed"]
    # Above the calibration band: kept for smoke tests and comparison, not adoption.
    assert report["smoke_tasks"] == ["circle-packing-rect-32"]
    for name in report["tasks"]:
        assert (output / name / "evolve.toml").is_file(), name
        assert not list((output / name).glob("**/__pycache__"))
    references = report["references"]
    assert sorted(references) == sorted(development)
    packing = json.loads(
        (EXAMPLES / "circle-packing-rect-32/reference.json").read_text()
    )
    assert references["circle-packing-rect-32"] == {
        "reference_fitness": packing["value"],
        "reference_kind": "best-known",
        "reference_source": packing["source"],
    }
    assert 4.1 < packing["value"] < 4.2
    strip = json.loads((EXAMPLES / "strip-packing-75/reference.json").read_text())
    assert references.pop("strip-packing-75") == {
        "reference_fitness": -strip["value"],
        "reference_kind": "best-known",
        "reference_source": strip["source"] + " Fitness is minus the length.",
    }
    regression = references.pop("symbolic-regression-extrapolation")
    assert regression["reference_kind"] == "best-known"
    assert regression["reference_fitness"] == pytest.approx(-math.log10(0.000255451))
    for name in development[1:]:
        if name in references:
            assert references[name]["reference_kind"] == "theoretical"
    assert references["function-minimization-10d"]["reference_fitness"] == 0
    assert references["k-module-6x6"]["reference_fitness"] == 1


def test_regression_reference_is_the_true_laws_noise_floor():
    spec = importlib.util.spec_from_file_location(
        "generate", EXAMPLES / "symbolic-regression-extrapolation/generate.py"
    )
    generate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generate)
    task = EXAMPLES / "symbolic-regression-extrapolation/eval"
    inputs = json.loads((task / "data/predict.json").read_text())
    answers = json.loads((task / "answers/predict.json").read_text())
    nmse = [
        sum(
            (law(x) - y) ** 2
            for x, y in zip(inputs[name]["X"], answers[name]["y"], strict=True)
        )
        / len(answers[name]["y"])
        / answers[name]["variance"]
        for name, (law, *_) in generate.LAWS.items()
    ]
    module = importlib.util.spec_from_file_location(
        "prepare", ROOT / "scripts/prepare-phase3.py"
    )
    prepare = importlib.util.module_from_spec(module)
    module.loader.exec_module(prepare)
    assert sum(nmse) / 2 == pytest.approx(prepare.NOISE_FLOOR_NMSE, rel=1e-12)


def test_prompt_classification_12_is_disjoint_versioned_and_generic(prepared):
    output, _, prepare = prepared
    task = output / "prompt-classification-12"
    config = tomllib.loads((task / "evolve.toml").read_text())
    assert config["task"]["name"] == "prompt-classification-12"
    assert config["final"]["dataset_version"] == prepare.DATASET_VERSION
    assert config["final"]["dataset_version"].endswith("-twelve-intents-v3")
    development = json.loads((task / "data.json").read_text())
    final = json.loads((Path(config["final"]["dir"]) / "data.json").read_text())
    labels = prepare.LABELS
    assert len(labels) == len(set(labels)) == 12
    assert len(development) == 240 and len(final) == 204
    for rows, count in ((development, 20), (final, 17)):
        assert all(sum(r["label"] == label for r in rows) == count for label in labels)
    assert not {r["id"] for r in development} & {r["id"] for r in final}
    assert not {r["text"] for r in development} & {r["text"] for r in final}
    # Never grouped by label: the classifier would read the label off its neighbours.
    for rows in (development, final):
        assert [r["id"] for r in rows] == sorted(r["id"] for r in rows)
        assert len({r["label"] for r in rows[:24]}) >= 8
    # Development comes from train.csv; final starts with test.csv.
    assert all(r["text"].startswith("train.csv") for r in development)
    assert all(r["text"].startswith("test.csv") for r in final)
    # A screening stage for promotion in development only.
    assert config["evaluate"]["stages"] == ["quick", "main"]
    assert config["evaluate"]["thresholds"] == {"quick": 0.5}
    assert "stages" not in config["final"] and "thresholds" not in config["final"]
    assert json.loads((task / "model.json").read_text())["screen"] == {
        "stage": "quick",
        "per_label": 5,
    }
    final_model = Path(config["final"]["dir"]) / "model.json"
    assert "screen" not in json.loads(final_model.read_text())
    for directory in (task, Path(config["final"]["dir"])):
        model = json.loads((directory / "model.json").read_text())
        assert model["model"] == "github-copilot/gpt-6-luna" and model["effort"] == ""
        assert model["labels"] == labels
        assert model["prompt_sha256"] == judge.template_sha256(classification.PROMPT)
        assert model["wrapper_sha256"] == judge.wrapper_sha256()
        assert model["timeout"] == prepare.MODEL_TIMEOUT
    seed = (task / "seed/prompt.md").read_text()
    words = {w for label in labels for w in label.split("_") if len(w) > 4}
    assert not any(label in seed for label in labels)
    assert not any(word in seed.lower() for word in words), seed
    assert (task / "negative/prompt.md").read_text().endswith("card_arrival.")
    description = (task / "task.md").read_text()
    assert all(f"`{label}`" in description for label in labels)
    provenance = json.loads((output / "banking77/provenance.json").read_text())
    assert provenance["dataset_version"] == prepare.DATASET_VERSION
    assert provenance["labels"] == labels


@pytest.mark.parametrize("answer, accuracy", [("gold", 1.0), ("constant", 1 / 12)])
def test_prompt_classification_12_scores_one_call_per_repeat(
    prepared, tmp_path, monkeypatch, answer, accuracy
):
    output, _, prepare = prepared
    task = output / "prompt-classification-12"
    development = json.loads((task / "data.json").read_text())
    labels = {
        r["id"]: r["label"] if answer == "gold" else "card_arrival" for r in development
    }
    (tmp_path / "answer").write_text(json.dumps({"labels": labels}))
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(tmp_path / "answer"))
    monkeypatch.setenv("FAKE_HEADLESS_LOG", str(tmp_path / "log.jsonl"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    out = tmp_path / "out"
    out.mkdir()
    classification.evaluate(task, task / "seed", out)
    result = loads((out / "result.json").read_bytes())
    assert result["valid"] and result["score"] == pytest.approx(accuracy)
    calls = [
        json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()
    ]
    runs = [c for c in calls if "prompt_bytes" in c]
    assert len(runs) == 1
    argv = runs[0]["argv"]
    assert argv[argv.index("--model") + 1] == "github-copilot/gpt-6-luna"
    assert "--reasoning-effort" not in argv
    # All 240 texts in one prompt, well inside the argv limit for OpenCode.
    assert runs[0]["prompt_bytes"] < 60_000
