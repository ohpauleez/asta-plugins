"""The feature-default experiment's design and analysis (plan §17.6), no models."""

import itertools
import random
from pathlib import Path

import pytest

from universal_evolve import design, templates
from universal_evolve.config import load


def test_the_fraction_is_a_resolution_iv_design():
    rows = design.fraction()
    letters = list(rows[0])
    assert len(rows) == 16 and len({tuple(r.values()) for r in rows}) == 16
    for a in letters:
        assert sum(r[a] for r in rows) == 0
    # Main effects are orthogonal to each other and to every two-factor interaction.
    for a, b in itertools.combinations(letters, 2):
        assert sum(r[a] * r[b] for r in rows) == 0
    for a in letters:
        for b, c in itertools.combinations([x for x in letters if x != a], 2):
            assert sum(r[a] * r[b] * r[c] for r in rows) == 0


def test_implied_features_are_switched_on():
    letters = {"C": "periodic-notes", "D": "explore"}
    runs = design.configurations(letters, {"explore": "periodic-notes"})
    assert all(r["periodic-notes"] for r in runs if r["explore"])
    combos = {(r["periodic-notes"], r["explore"]) for r in runs}
    assert combos == {(False, False), (True, False), (True, True)}


@pytest.mark.parametrize(
    "p, df, expected",
    [(0.95, 10, 1.812461), (0.95, 23, 1.713872), (0.975, 5, 2.570582), (0.5, 7, 0.0)],
)
def test_student_t_quantiles(p, df, expected):
    assert design.t_quantile(p, df) == pytest.approx(expected, abs=1e-5)


def test_ols_recovers_main_effects_from_the_fraction():
    letters = dict(zip("ABCDEFGH", [f"f{i}" for i in range(8)]))
    truth = {"f0": 0.2, "f3": -0.1, "f5": 0.05}
    rng = random.Random(0)
    observations = []
    for _ in range(2):
        for run in design.configurations(letters):
            y = 0.4 + sum(v for f, v in truth.items() if run[f]) + rng.gauss(0, 0.02)
            observations.append((run, y))
    fit = design.ols(observations, list(letters.values()))
    for feature in letters.values():
        estimate = fit[feature]
        assert estimate["df"] == 32 - 9
        assert estimate["effect"] == pytest.approx(truth.get(feature, 0), abs=0.03)
        low, high = estimate["interval"]
        assert (low > 0) == (truth.get(feature, 0) > 0.03)
        assert (high < 0) == (truth.get(feature, 0) < -0.03)


def test_ols_reports_terms_that_never_vary_as_not_estimable():
    observations = [({"a": i % 2, "b": 0}, float(i % 2)) for i in range(6)]
    fit = design.ols(observations, ["a", "b"])
    assert fit["b"] is None and fit["a"]["effect"] == pytest.approx(1)
    assert design.ols(observations[:2], ["a"]) is None


def test_an_ensemble_entry_inherits_the_base_agent(tmp_path):
    task = tmp_path / "task"
    templates.init(task)
    _, config = load(
        Path(task),
        (
            'proposer.kind="headless"',
            'proposer.agent="opencode"',
            'proposer.model="github-copilot/gpt-6.1-sol"',
            'proposer.models=[{model="github-copilot/gpt-6.1-sol"},'
            '{model="github-copilot/gpt-6-luna",weight=0.5}]',
        ),
    )
    assert [m["model"] for m in config["proposer"]["models"]] == [
        "github-copilot/gpt-6.1-sol",
        "github-copilot/gpt-6-luna",
    ]


SPEC = {
    "tasks": {
        "adoption": ["t1", "t2", "t3"],
        "multiobjective": ["m1", "m2"],
        "smoke": ["s1"],
    },
    "unsupported": {"shinkaevolve": ["t3"]},
    "factorial": {
        "letters": dict(
            zip("ABCDEFGH", ["g0", "g1", "notes", "explore", "g4", "g5", "g6", "promo"])
        ),
        "implies": {"explore": "notes"},
    },
    "configurations": [
        {"name": "cfg-ens", "features": ["ensemble"]},
        {"name": "cfg-ucb", "features": ["ensemble", "ucb"]},
    ],
    "multiobjective": {"factors": ["pareto", "front-off"]},
    "settings": {
        **{f"g{i}": {"set": [f"search.g{i}=true"]} for i in (0, 1, 4, 5, 6)},
        "notes": {"set": ["search.notes.interval=4"]},
        "explore": {"set": ["search.explore={after=3}"]},
        "promo": {
            "set_by_task": {"t2": ['evaluate.promote={stage="main",top_k=2}']},
            "applies_to": ["t2"],
            "rule": "efficiency",
            "saves": "evaluator",
        },
        "ensemble": {"set": ["proposer.models=[]"], "rule": "configuration"},
        "ucb": {"set": ['search.bandit="ucb"'], "rule": "configuration"},
        "pareto": {"set": ['search.selection="pareto"']},
        "front-off": {
            "set": ["search.front_inspirations=false"],
            "rule": "capability_off",
        },
    },
    "rules": {
        "gain": 0.05,
        "regression": 0.02,
        "wins": 2,
        "noninferiority": 0.05,
        "valid_rate_drop": 0.05,
        "effort_ratio": 1.25,
        "saving": 0.15,
        "hypervolume_gain": 0.02,
    },
    "campaigns": {
        "sol": {
            "decides": True,
            "baseline_replicates": 3,
            "factorial_replicates": 2,
            "configuration_replicates": 2,
            "multiobjective_replicates": 3,
            "engines": ["openevolve", "shinkaevolve"],
            "engine_replicates": 3,
        },
        "luna": {
            "baseline_replicates": 5,
            "engines": ["openevolve"],
            "engine_replicates": 5,
        },
    },
}


def test_arms_cover_each_block_once():
    arms = design.arms(SPEC, "sol")
    names = [a["name"] for a in arms]
    assert names[0] == "v0" and len(names) == len(set(names))
    assert len([n for n in names if n.startswith("ff-")]) == 15
    v0 = arms[0]
    assert v0["tasks"] == ["t1", "t2", "t3", "s1", "m1", "m2"] and v0["replicates"] == 3
    explore = [a for a in arms if "explore" in a.get("techniques", [])]
    assert explore and all("notes" in a["techniques"] for a in explore)
    promo = [a for a in arms if "promo" in a.get("techniques", [])][0]
    assert promo["set_by_task"] == {"t2": ['evaluate.promote={stage="main",top_k=2}']}
    ucb = next(a for a in arms if a["name"] == "cfg-ucb")
    assert ucb["techniques"] == ["ensemble", "ucb"]
    assert ucb["set"] == ["proposer.models=[]", 'search.bandit="ucb"']
    mo = [a for a in arms if a["name"].startswith("mo-")]
    assert len(mo) == 3 and all(a["tasks"] == ["m1", "m2"] for a in mo)
    shinka = next(a for a in arms if a["name"] == "shinkaevolve")
    assert shinka["tasks"] == ["t1", "t2", "s1"] and shinka["replicates"] == 3
    luna = design.arms(SPEC, "luna")
    assert [a["name"] for a in luna] == ["v0", "openevolve"]
    assert luna[0]["replicates"] == 5


def simulate(arms, effects, *, noise=0.02, seed=1):
    rng = random.Random(seed)
    features = sorted({f for a in arms for f in a.get("techniques", [])})
    rows = []
    for arm in arms:
        if arm["kind"] != "native-message":
            continue
        on = set(arm.get("techniques", []))
        for task in arm["tasks"]:
            for replicate in range(arm["replicates"]):
                active = {f: f in on for f in features}
                gain = sum(effects.get(f, {}).get(task, 0) for f in on)
                launches = 20 * (0.5 if "promo" in on and task == "t2" else 1)
                rows.append(
                    {
                        "task": task,
                        "arm": arm["name"],
                        "replicate": replicate,
                        "status": "completed",
                        "mode": "live",
                        "phase": "development",
                        "scoring_identity": "test-oracle-" + str(replicate),
                        "features": active,
                        "measures": {
                            "budget_complete": True,
                            "history_complete": True,
                            "progress": 0.4 + gain + rng.gauss(0, noise),
                            "valid_rate": 0.9 + rng.gauss(0, 0.01),
                            "logical_proposals": 10,
                            "proposer_total_tokens_per_proposal": 1000
                            * (1 + rng.gauss(0, 0.02)),
                            "usage": {
                                "cost_by_basis": {"native-reported": 0.5},
                                "unknown_cost_records": 0,
                            },
                            "evaluator_launches": launches * (1 + rng.gauss(0, 0.02)),
                            "hypervolume": 0.7 + gain + rng.gauss(0, noise),
                            "best_combined_score": 0.8 + rng.gauss(0, noise / 4),
                        },
                    }
                )
    return rows


def test_the_analysis_adopts_only_credible_pre_registered_wins():
    arms = design.arms(SPEC, "sol")
    effects = {
        "g0": {"t1": 0.2, "t2": 0.15, "t3": 0.0},  # two credible wins: default on
        "g1": {"t1": 0.2, "t2": 0.0, "t3": -0.2},  # a credible regression: stays off
        "explore": {"t1": 0.1, "t2": 0.1, "t3": 0.1},
        "pareto": {"m1": 0.05, "m2": 0.05},
        "front-off": {"m1": -0.1, "m2": 0.0},
    }
    rows = simulate(arms, effects)
    result = design.analyse(rows, SPEC, planned=design.planned_cells(arms))
    decisions = result["decisions"]
    assert result["missing_tasks"] == []
    assert decisions["g0"]["decision"] == "default_on"
    assert decisions["g1"]["decision"] == "stays_off" and decisions["g1"][
        "regressions"
    ] == ["t3"]
    assert decisions["explore"]["decision"] == "default_on"
    assert decisions["notes"]["decision"] == "stays_off"
    # Promotion halves evaluator launches on its one task with no loss of progress.
    assert decisions["promo"]["decision"] == "default_on"
    assert decisions["promo"]["tasks"]["t2"]["launches"]["ratio"] == pytest.approx(
        0.5, abs=0.05
    )
    assert decisions["ensemble"]["decision"] == "not_recommended"
    assert decisions["pareto"]["decision"] == "default_on"
    assert decisions["front-off"]["decision"] == "stays_on"
    effects["front-off"] = {"m1": 0.1, "m2": 0.0}
    rows = simulate(arms, effects)
    decisions = design.analyse(rows, SPEC, planned=design.planned_cells(arms))[
        "decisions"
    ]
    assert decisions["front-off"]["decision"] == "default_turned_off"


def test_a_missing_cell_makes_the_task_insufficient():
    arms = design.arms(SPEC, "sol")
    rows = simulate(arms, {})
    rows = [r for r in rows if not (r["task"] == "t1" and r["arm"] == "ff-05")]
    result = design.analyse(rows, SPEC, planned=design.planned_cells(arms))
    assert result["missing_tasks"] == ["t1"]
    assert result["decisions"]["g0"]["decision"] == "insufficient_evidence"
    assert result["decisions"]["promo"]["decision"] != "insufficient_evidence"


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("campaign", ["sol", "luna"])
def test_the_registered_design_yields_valid_manifests(tmp_path, campaign):
    from universal_evolve import benchmark
    from universal_evolve.formats import dumps, loads

    spec = loads((ROOT / "benchmarks/design.json").read_bytes())
    names = (
        spec["tasks"]["adoption"]
        + spec["tasks"]["smoke"]
        + spec["tasks"]["multiobjective"]
    )
    base = {
        "schema": "universal-evolve/benchmark/1",
        "mode": "live",
        "authorize": True,
        "replicates": 1,
        "proposals": 10,
        "cost_usd": 1,
        "model": "placeholder",
        "work_root": str(tmp_path / "work"),
        "tasks": [
            {
                "name": name,
                "path": str(tmp_path / name),
                "reference_fitness": 1,
                "reference_kind": "theoretical",
                "reference_source": "test",
            }
            for name in names
        ],
        "arms": [{"name": "v0", "kind": "native-message"}],
        "estimates": "estimates.json",
    }
    (tmp_path / "estimates.json").write_text(
        dumps({"schema": "universal-evolve/benchmark-estimates/1", "entries": []})
    )
    value = design.manifest(spec, campaign, base)
    path = tmp_path / "manifest.json"
    path.write_text(dumps(value))
    checked = benchmark.manifest(path)
    assert [a["name"] for a in checked["arms"]] == [a["name"] for a in value["arms"]]
    assert checked["model"] == spec["campaigns"][campaign]["model"]
    planned = design.planned_cells(value["arms"])
    if campaign == "sol":
        assert len([a for a in value["arms"] if a["name"].startswith("ff-")]) == 15
        # Baseline 8 tasks x 3, screen 15 x 5 x 1, configurations 4 x 5 x 2 + 1 x 1 x 2,
        # multi-objective 3 x 2 x 3, engines (6 + 5) x 3.
        assert len(planned) == 24 + 75 + 42 + 18 + 33
    else:
        assert len(planned) == 40 + 30 + 25
    registered = {
        r["name"]
        for r in loads((ROOT / "benchmarks/techniques.json").read_bytes())[
            "registrations"
        ]
    }
    assert {f for a in value["arms"] for f in a.get("techniques", [])} <= registered


def test_tiers_and_models_load_before_run_makes_the_proposer_headless(tmp_path):
    """Benchmark arms set them at `start`; `run` then sets the Headless proposer."""
    task = tmp_path / "task"
    templates.init(task)
    _, config = load(
        Path(task),
        (
            'proposer.tiers=[{name="cheap",operators=["diff"],'
            'model="github-copilot/gpt-6-luna"}]',
        ),
    )
    assert config["proposer"]["kind"] == "in-session"
    assert config["proposer"]["tiers"][0]["name"] == "cheap"


def test_design_and_decide_commands(tmp_path):
    import json

    from click.testing import CliRunner

    from universal_evolve.cli import cli
    from universal_evolve.formats import dumps, loads

    spec = tmp_path / "spec.json"
    spec.write_text(
        dumps(
            {
                **SPEC,
                "proposals": 10,
                "campaigns": {
                    "sol": {
                        **SPEC["campaigns"]["sol"],
                        "model": "m",
                        "effort": "high",
                        "cost_usd": 5,
                    }
                },
            }
        )
    )
    base = tmp_path / "base.json"
    base.write_text(
        dumps(
            {
                "schema": "universal-evolve/benchmark/1",
                "mode": "live",
                "tasks": [
                    {"name": t, "path": t, "reference_fitness": 1}
                    for t in ["t1", "t2", "t3", "s1", "m1", "m2"]
                ],
            }
        )
    )
    out = tmp_path / "manifest.json"
    result = CliRunner().invoke(
        cli,
        [
            "benchmark",
            "design",
            str(spec),
            "--campaign",
            "sol",
            "--base",
            str(base),
            "--out",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output
    manifest = loads(out.read_bytes())
    assert manifest["model"] == "m" and manifest["replicates"] == 3
    assert manifest["authorize"] is False
    manifest["authorize"] = True  # Synthetic fixture simulates explicit study approval.
    out.write_text(dumps(manifest))
    rows = simulate(manifest["arms"], {"g0": {"t1": 0.2, "t2": 0.2, "t3": 0.0}})
    matrix = tmp_path / "matrix.json"
    import hashlib

    from universal_evolve.provenance import engine_artifact

    for row in rows:
        row.update(model="m", effort="high")
        row["features"].update(
            {name: row["features"].get(name, False) for name in SPEC["settings"]}
        )
        if row["task"] != "t2":
            row["features"]["promo"] = False
        row["measures"].update(
            reference_fitness=1,
            seed_fitness=0,
            best_fitness=row["measures"]["progress"],
            proposal_budget=10,
        )
    matrix.write_text(
        dumps(
            {
                "schema": "universal-evolve/benchmark-matrix/1",
                "results": rows,
                "manifest_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                "feature_study": manifest["feature_study"],
                "unknown_usage": False,
                "headless_runtime": {"engine_artifact": engine_artifact()},
                "task_artifacts": {
                    t["name"]: {
                        "schema": "universal-evolve/development-artifact/1",
                        "files": {"evolve.toml": "0" * 64},
                        "sha256": hashlib.sha256(
                            dumps({"evolve.toml": "0" * 64}).encode()
                        ).hexdigest(),
                    }
                    for t in manifest["tasks"]
                },
            }
        )
    )
    result = CliRunner().invoke(
        cli,
        [
            "benchmark",
            "decide",
            str(matrix),
            "--spec",
            str(spec),
            "--manifest",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output
    decisions = json.loads(result.output)["decisions"]
    assert decisions["g0"]["decision"] == "default_on"
    assert decisions["g1"]["decision"] == "stays_off"
