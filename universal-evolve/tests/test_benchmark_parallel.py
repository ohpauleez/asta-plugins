"""Scheduled benchmark campaigns, multi-feature arms, designs and the planner (zero spend)."""

import hashlib
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from conftest import edit_task
from test_benchmark import finished_run, live_manifest, matrix, no_dispatch, row

from universal_evolve import benchmark, slots, templates
from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps, loads


def peak(intervals):
    events = sorted([(a, 1) for a, _ in intervals] + [(b, -1) for _, b in intervals])
    level = best = 0
    for _, change in events:
        level += change
        best = max(best, level)
    return best


def timed_exports(monkeypatch, seconds=0.4):
    """Each export step sleeps, records its interval and argv, then fails (no spend)."""
    intervals, argvs, lock = [], [], threading.Lock()

    def step(argv):
        if "export" in argv:
            began = time.monotonic()
            time.sleep(seconds)
            with lock:
                intervals.append((began, time.monotonic()))
                argvs.append(argv)
            raise subprocess.CalledProcessError(1, argv)

    no_dispatch(monkeypatch, step)
    return intervals, argvs


def flags(argv):
    return [argv[i + 1] for i, item in enumerate(argv) if item == "--set"]


# 1. Manifest keys.


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"concurrency": 2}, "parallel_benchmark_requires_cell_cost_usd"),
        ({"concurrency": 0, "cell_cost_usd": 0.5}, "invalid_benchmark_concurrency"),
        ({"cell_cost_usd": 2}, "invalid_benchmark_cell_cost_usd"),
        ({"cell_model_calls": 0}, "invalid_benchmark_cell_model_calls"),
        ({"max_model_calls": 0}, "invalid_benchmark_max_model_calls"),
        ({"max_model_calls": {"a/b#high": 2}}, "invalid_benchmark_max_model_calls"),
        ({"max_model_calls": {}}, "invalid_benchmark_max_model_calls"),
        ({"order": "random"}, "invalid_benchmark_order"),
        ({"order": "longest_first"}, "longest_first_requires_estimates"),
    ],
)
def test_scheduler_keys_are_validated(tmp_path, change, reason):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": "task"}],
        [{"name": "base", "kind": "native-message"}],
        **change,
    )
    with pytest.raises(EvolveError, match=reason):
        benchmark.manifest(path)


ALL = [{"name": "a", "path": "a"}, {"name": "b", "path": "b"}]


@pytest.mark.parametrize(
    "arm, reason",
    [
        ({"techniques": ["explore", "nope"]}, "invalid_benchmark_arm"),
        ({"techniques": []}, "invalid_benchmark_arm"),
        ({"techniques": ["explore", "explore"]}, "invalid_benchmark_arm"),
        ({"technique": "explore", "techniques": ["explore"]}, "invalid_benchmark_arm"),
        (
            # A multi-feature arm may set only switches of the techniques it names.
            {"techniques": ["explore"], "set": ["search.notes.interval=3"]},
            "invalid_benchmark_arm_overrides",
        ),
        (
            {"techniques": ["explore"], "set_by_task": {"a": ["search.dedup=1"]}},
            "invalid_benchmark_arm_overrides",
        ),
        ({"set_by_task": {"c": ['search.dedup="behavior"']}}, "arm_overrides"),
        ({"set_by_task": {"a": ["evaluate.repeats=1"]}}, "arm_overrides"),
        (
            {"tasks": ["a"], "set_by_task": {"b": ['search.dedup="behavior"']}},
            "invalid_benchmark_arm_overrides",
        ),
        ({"tasks": ["c"]}, "invalid_benchmark_arm_tasks"),
        ({"tasks": []}, "invalid_benchmark_arm_tasks"),
        ({"replicates": 4}, "invalid_benchmark_arm_replicates"),
        ({"replicates": 0}, "invalid_benchmark_arm_replicates"),
    ],
)
def test_arm_keys_are_validated(tmp_path, arm, reason):
    path = live_manifest(
        tmp_path,
        ALL,
        [{"name": "arm", "kind": "native-message", **arm}],
        replicates=3,
    )
    with pytest.raises(EvolveError, match=reason):
        benchmark.manifest(path)


def test_multi_feature_and_restricted_arms_are_accepted(tmp_path):
    path = live_manifest(
        tmp_path,
        ALL,
        [
            {"name": "base", "kind": "native-message"},
            {"name": "one", "kind": "native-message", "techniques": ["explore"]},
            {
                "name": "both",
                "kind": "native-message",
                "techniques": ["explore", "periodic-notes", "map-elites-cells"],
                "set": ["search.explore={after=2}", "search.notes.interval=3"],
                "set_by_task": {
                    "a": [
                        'search.archive={descriptors=[{metric="m",lower=0,upper=1}],bins=4}'
                    ]
                },
                "tasks": ["a"],
                "replicates": 2,
            },
        ],
        replicates=3,
    )
    spec = benchmark.manifest(path)
    arms = {arm["name"]: arm for arm in spec["arms"]}
    assert arms["one"]["technique"] == "explore"
    assert "technique" not in arms["both"] and len(arms["both"]["techniques"]) == 3
    assert benchmark.design(spec)["both"] == {"tasks": ["a"], "replicates": 2}
    cells = [(t["name"], a["name"], r) for t, a, r in benchmark.design_cells(spec)]
    assert len(cells) == 3 * 2 + 3 * 2 + 2
    assert ("b", "both", 0) not in cells and ("a", "both", 2) not in cells


@pytest.mark.parametrize(
    "item, ok",
    [
        ("search.research.max_steps=1", True),
        ('search.research.mode="diligent"', True),
        ("search.research={after=3}", True),
        ("search.islands=1", False),
    ],
)
def test_the_research_trigger_owns_every_research_key(tmp_path, item, ok):
    path = live_manifest(
        tmp_path,
        ALL[:1],
        [
            {
                "name": "research",
                "kind": "native-message",
                "techniques": ["research-trigger"],
                "set": [item],
            }
        ],
    )
    if ok:
        assert benchmark.manifest(path)["arms"][0]["technique"] == "research-trigger"
    else:
        with pytest.raises(EvolveError, match="invalid_benchmark_arm_overrides"):
            benchmark.manifest(path)


def test_warnings_flag_large_oversubscription_and_unnamed_switches(tmp_path):
    arms = [
        {"name": "base", "kind": "native-message"},
        {
            "name": "explore",
            "kind": "native-message",
            "technique": "explore",
            "set": ["search.explore={after=2}", "search.notes.interval=3"],
        },
    ]
    common = {"cell_cost_usd": 0.1, "model": "p/sol"}
    fine = live_manifest(
        tmp_path, ALL[:1], arms, concurrency=16, max_model_calls=16, **common
    )
    warnings = benchmark.manifest_warnings(benchmark.manifest(fine))
    assert len(warnings) == 1 and "periodic-notes" in warnings[0]
    crowded = live_manifest(
        tmp_path, ALL[:1], arms, concurrency=17, max_model_calls=16, **common
    )
    warnings = benchmark.manifest_warnings(benchmark.manifest(crowded))
    assert any("more than 2 times the 'default' pool" in w for w in warnings)
    uncovered = live_manifest(
        tmp_path, ALL[:1], arms, max_model_calls={"p/luna": 4}, **common
    )
    warnings = benchmark.manifest_warnings(benchmark.manifest(uncovered))
    assert any("No call pool covers the proposer model p/sol" in w for w in warnings)


# 2. Scheduled cells.


def test_cells_overlap_in_time(task, tmp_path, monkeypatch):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": str(task)}],
        [{"name": "a", "kind": "openevolve"}, {"name": "b", "kind": "openevolve"}],
        concurrency=2,
        cell_cost_usd=0.5,
    )
    intervals, _ = timed_exports(monkeypatch)
    result = benchmark.run(path, tmp_path / "matrix")
    rows = loads((tmp_path / "matrix/matrix.json").read_bytes())["results"]
    assert [r["arm"] for r in rows] == ["a", "b"]
    assert [r["status"] for r in rows] == ["failed", "failed"]
    assert peak(intervals) == 2, intervals
    assert result["observed_cost"] == 0 and result["warnings"] == []


def test_cost_admission_reserves_each_running_cells_cap(task, tmp_path, monkeypatch):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": str(task)}],
        [{"name": "oe", "kind": "openevolve"}],
        replicates=4,
        concurrency=3,
        cost_usd=1,
        cell_cost_usd=0.5,
    )
    intervals, argvs = timed_exports(monkeypatch, 0.3)
    benchmark.run(path, tmp_path / "matrix")
    recorded = loads((tmp_path / "matrix/matrix.json").read_bytes())
    # Three cell slots, but only two caps of $0.50 fit under $1 at once.
    assert peak(intervals) == 2 and len(intervals) == 4
    assert all("budget.cost_usd=0.5" in flags(argv) for argv in argvs)
    assert all("proposer.concurrency=2" in flags(argv) for argv in argvs)
    assert recorded["scheduler"]["concurrency"] == 3
    assert recorded["in_flight"] == [] and recorded["reserved_cost"] == 0
    assert [r["cost_cap_usd"] for r in recorded["results"]] == [0.5] * 4


class FinishedRun:
    """``run`` exits 0 at once; the cell's run was made by the fake ``start``."""

    pid = 0

    def __init__(self, argv, **kwargs):
        self.argv = argv

    def wait(self, timeout=None):
        return 0


def test_observed_cost_stops_cells_that_no_longer_fit(task, tmp_path, monkeypatch):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": str(task)}],
        [{"name": "base", "kind": "native-message"}],
        replicates=3,
        concurrency=2,
        cost_usd=1,
        cell_cost_usd=0.4,
    )
    starts, runs = [], []
    original = subprocess.Popen

    def step(argv):
        if "start" in argv:
            starts.append(argv)
            run = Path(argv[argv.index("--run") + 1])
            finished_run(task, run.parent, cost=0.6, name=run.name)

    def popen(argv, *args, **kwargs):
        if "universal_evolve.cli" in argv and "run" in argv:
            runs.append(argv)
            return FinishedRun(argv)
        return original(argv, *args, **kwargs)

    no_dispatch(monkeypatch, step)
    monkeypatch.setattr(benchmark.subprocess, "Popen", popen)
    result = benchmark.run(path, tmp_path / "matrix")
    rows = loads((tmp_path / "matrix/matrix.json").read_bytes())["results"]
    # $0 + 2 × $0.40 fits; after both report $0.60, a third $0.40 cap does not.
    assert [r["status"] for r in rows] == ["completed", "completed", "not_run"]
    assert rows[2]["reason"] == "total_cost_threshold_or_unknown_usage"
    assert result["observed_cost"] == pytest.approx(1.2)
    assert all("budget.cost_usd=0.4" in flags(argv) for argv in starts)
    assert all(argv[argv.index("--concurrency") + 1] == "2" for argv in runs)


def test_identity_is_registered_before_dispatch_under_concurrency(
    task, tmp_path, monkeypatch
):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": str(task)}],
        [
            {"name": "a", "kind": "openevolve"},
            {
                "name": "b",
                "kind": "openevolve",
                "technique": "pareto-selection",
                "set": ['search.selection="scalar"'],
            },
        ],
        concurrency=2,
        cell_cost_usd=0.5,
    )
    computing, lock = [], threading.Lock()

    def identity(task_path, overrides):
        with lock:
            computing.append(time.monotonic())
        time.sleep(0.3)
        return "b" if any(o.startswith("search.selection") for o in overrides) else "a"

    monkeypatch.setattr(benchmark, "scoring_identity", identity)
    _, argvs = timed_exports(monkeypatch, 0.05)
    benchmark.run(path, tmp_path / "matrix")
    rows = loads((tmp_path / "matrix/matrix.json").read_bytes())["results"]
    # Both computed at once; only the first to register may dispatch.
    assert max(computing) - min(computing) < 0.3
    skipped = [r for r in rows if r["status"] == "skipped"]
    assert len(skipped) == 1 and len(argvs) == 1
    assert skipped[0]["reason"] == "evaluation_identity_differs_across_arms"


def test_a_signal_stops_measures_and_records_every_running_cell(
    task, tmp_path, monkeypatch
):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": str(task)}],
        [{"name": "a", "kind": "openevolve"}, {"name": "b", "kind": "openevolve"}],
        replicates=2,
        concurrency=2,
        cell_cost_usd=0.25,
    )
    real = benchmark._step
    pids = tmp_path / "pids"

    def step(argv, env, timeout, log):
        if "export" in argv:
            real(
                [
                    sys.executable,
                    "-c",
                    f"import os, time; open({str(pids)!r}, 'a').write(str(os.getpid()) + '\\n'); time.sleep(60)",
                ],
                env,
                timeout,
                log,
            )

    monkeypatch.setattr(benchmark, "_step", step)

    def signal_when_running():
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if pids.exists() and len(pids.read_text().split()) == 2:
                break
            time.sleep(0.05)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=signal_when_running, daemon=True).start()
    began = time.monotonic()
    with pytest.raises(EvolveError, match="interrupted_no_automatic_replay"):
        benchmark.run(path, tmp_path / "matrix")
    assert time.monotonic() - began < 30
    for pid in map(int, pids.read_text().split()):
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    recorded = loads((tmp_path / "matrix/matrix.json").read_bytes())
    stopped = [r for r in recorded["results"] if r.get("interrupted")]
    assert [r["status"] for r in stopped] == ["failed", "failed"]
    assert {r["reason"] for r in stopped} == {"interrupted_cell_not_replayed"}
    (interruption,) = recorded["interruptions"]
    assert interruption["cells"] == sorted(
        f"task-{r['arm']}-{r['replicate']}" for r in stopped
    )
    assert recorded["in_flight"] == []
    # Resuming never replays them; the other cells run.
    _, argvs = timed_exports(monkeypatch, 0)
    benchmark.run(path, tmp_path / "matrix")
    rows = loads((tmp_path / "matrix/matrix.json").read_bytes())["results"]
    assert len(rows) == 4 and len(argvs) == 2
    assert [r for r in rows if r.get("interrupted")] == stopped


def test_call_pools_reach_cells_and_their_evaluators(task, tmp_path, monkeypatch):
    path = live_manifest(
        tmp_path,
        [{"name": "task", "path": str(task)}],
        [{"name": "a", "kind": "openevolve"}, {"name": "b", "kind": "openevolve"}],
        concurrency=2,
        cell_cost_usd=0.5,
        max_model_calls={"default": 4, "p/luna": 2},
        cell_model_calls=3,
    )
    environments, argvs = [], []

    def step(argv, env, timeout, log):
        environments.append(env)
        argvs.append(argv)
        raise subprocess.CalledProcessError(1, argv)

    no_dispatch(monkeypatch)
    monkeypatch.setattr(benchmark, "_step", step)
    benchmark.run(path, tmp_path / "matrix")
    rows = loads((tmp_path / "matrix/matrix.json").read_bytes())["results"]
    directory, pools, _ = slots.parse(environments[0][slots.ENV])
    assert pools == {"default": 4, "p/luna": 2}
    assert directory == (tmp_path / "matrix/call-slots").resolve()
    assert slots.pool_directory(directory, "p/luna").is_dir()
    # Evaluators get the variable too, in every arm, so identities still agree.
    assert all(
        'evaluation.pass_env=["UNIVERSAL_EVOLVE_CALL_SLOTS"]' in flags(argv)
        for argv in argvs
    )
    assert rows[0]["scoring_identity"] == rows[1]["scoring_identity"]
    assert rows[0]["cell_model_calls"] == 3
    assert all("proposer.concurrency=3" in flags(argv) for argv in argvs)


# 3. Multi-feature arms, per-task switches and designs.


def two_tasks(tmp_path, task):
    other = tmp_path / "other"
    templates.init(other)
    return [{"name": "task", "path": str(task)}, {"name": "other", "path": str(other)}]


def test_rows_record_features_switches_model_and_design(task, tmp_path, monkeypatch):
    archive = 'search.archive={descriptors=[{metric="m",lower=0,upper=1}],bins=4}'
    path = live_manifest(
        tmp_path,
        two_tasks(tmp_path, task),
        [
            {"name": "base", "kind": "openevolve"},
            {
                "name": "combo",
                "kind": "openevolve",
                "techniques": ["explore", "periodic-notes", "map-elites-cells"],
                "set": ["search.explore={after=2}", "search.notes.interval=3"],
                "set_by_task": {"task": [archive]},
                "replicates": 1,
            },
        ],
        replicates=2,
        effort="medium",
    )
    _, argvs = timed_exports(monkeypatch, 0)
    benchmark.run(path, tmp_path / "matrix")
    recorded = loads((tmp_path / "matrix/matrix.json").read_bytes())
    rows = {(r["task"], r["arm"], r["replicate"]): r for r in recorded["results"]}
    assert set(rows) == {
        *((t, "base", r) for t in ("task", "other") for r in (0, 1)),
        ("task", "combo", 0),
        ("other", "combo", 0),
    }
    combo = rows["task", "combo", 0]
    assert combo["features"] == {
        name: name in {"explore", "periodic-notes", "map-elites-cells"}
        for name in benchmark.TECHNIQUE_SWITCHES
    }
    assert not any(rows["task", "base", 0]["features"].values())
    assert combo["techniques"] == ["explore", "periodic-notes", "map-elites-cells"]
    assert "technique" not in combo and archive in combo["switches"]
    assert archive not in rows["other", "combo", 0]["switches"]
    assert {r["model"] for r in rows.values()} == {"test"}
    assert {r["effort"] for r in rows.values()} == {"medium"}
    # Technique switches never change the scoring identity.
    assert combo["scoring_identity"] == rows["task", "base", 0]["scoring_identity"]
    by_cell = {argv[argv.index("--out") + 1]: flags(argv) for argv in argvs}
    assert archive in by_cell[str(tmp_path / "matrix/task-combo-0/export")]
    assert archive not in by_cell[str(tmp_path / "matrix/other-combo-0/export")]
    assert recorded["design"]["combo"] == {"tasks": ["task", "other"], "replicates": 1}


def test_promotion_is_left_out_of_the_scoring_identity(task):
    edit_task(
        task,
        lambda c: c["evaluate"].update(
            stages=["quick", "main"], thresholds={"quick": 0}
        ),
    )
    promote = 'evaluate.promote={stage="main",top_k=1}'
    assert benchmark.scoring_identity(task, [promote]) == benchmark.scoring_identity(
        task, []
    )


def test_adoption_treats_an_absence_by_design_as_not_in_design():
    tasks = benchmark.SINGLE_OBJECTIVE_TASKS
    rows = matrix(tasks, lambda t, r: 0.6 if t in tasks[:2] else 0.5, replicates=7)
    rows = [r for r in rows if not (r["arm"] == "tech" and r["task"] == tasks[4])]
    for r in rows:
        if r["arm"] == "base" and r["replicate"] >= 5:
            r["status"] = "failed"
    full = {"tasks": list(tasks), "replicates": 7}
    design = {"base": full, "tech": {"tasks": list(tasks[:4]), "replicates": 5}}
    decision = benchmark.adoption(rows, "base", "tech", design=design)
    assert decision["tasks"][tasks[4]] == {
        "decision": "not_in_design",
        "arms": ["tech"],
    }
    # Replicates 5 and 6 are not the technique's: the base arm's failures there
    # do not count, and the other tasks pair on 0..4.
    assert all(decision["tasks"][t]["decision"] == "evaluated" for t in tasks[:4])
    assert decision["decision"] == "insufficient_evidence" and not decision["adopt"]
    # Without the design the same rows are incomplete, as before.
    undesigned = benchmark.adoption(rows, "base", "tech")
    assert undesigned["tasks"][tasks[4]]["decision"] == "incomplete_replicates"


def test_single_technique_adoption_is_unchanged_by_a_full_design():
    tasks = benchmark.SINGLE_OBJECTIVE_TASKS
    rows = matrix(tasks, lambda t, r: 0.6 if t in tasks[:2] else 0.5 + 0.01 * (r - 2))
    full = {"tasks": list(tasks), "replicates": 5}
    with_design = benchmark.adoption(
        rows, "base", "tech", design={"base": full, "tech": full}
    )
    assert with_design == benchmark.adoption(rows, "base", "tech")
    assert with_design["adopt"]


def test_calibration_and_report_handle_multi_feature_rows(tmp_path):
    combo = {
        **row("good", "combo", 0, 0.9),
        "techniques": ["explore", "periodic-notes"],
        "features": {"explore": True, "periodic-notes": True},
    }
    rows = [row("good", "native-message", 0, 0.5), combo]
    assert [c["arm"] for c in benchmark.calibration(rows)] == ["native-message"]
    benchmark.report(rows, tmp_path, "development")
    text = (tmp_path / "DEV_REPORT.md").read_text()
    assert "## Arm features" in text and "| combo | explore, periodic-notes |" in text


# 4. Estimates and the planner.


def recorded_export(task, tmp_path):
    """An OpenEvolve export cell with bridge attempts and engine evaluations."""
    export = tmp_path / "cell/export"
    export.mkdir(parents=True)
    finished_run(task, export, cost=0.3, name="run")
    (export / "export.json").write_text(dumps({"proposer": {"model": "p/sol"}}))
    (export / "openevolve_output").mkdir()
    (export / "openevolve_output/bridge-usage.jsonl").write_text(
        "\n".join(
            dumps({"model": "p/sol", "outcome": outcome, "seconds": seconds})
            for outcome, seconds in (("ok", 60), ("failed", 30), ("cost_limit", 0))
        )
        + "\n"
    )
    (export / "evaluations").mkdir()
    for name, usage in (("a", [{"provider": "p", "model": "luna"}]), ("b", [])):
        (export / f"evaluations/{name}.json").write_text(
            dumps({"eval_seconds": 120, "evaluator_usage": usage})
        )
    return export / "run"


def test_call_seconds_come_from_the_records(task, tmp_path):
    run = recorded_export(task, tmp_path)
    assert benchmark.call_seconds(run) == {
        "proposer": {"p/sol": 90},
        "evaluator": {"p/luna": 120},
    }


def test_estimates_from_matrices_prefer_the_latest_campaign(task, tmp_path):
    run = recorded_export(task, tmp_path)
    spec = live_manifest(
        tmp_path,
        [{"name": "t", "path": "t"}],
        [{"name": "oe", "kind": "openevolve"}, {"name": "x", "kind": "native-message"}],
        model="p/sol",
    )

    def cell(started, seconds, cost, arm="oe", **extra):
        return {
            "task": "t",
            "arm": arm,
            "replicate": 0,
            "status": "completed",
            "started": started,
            "wall_seconds": seconds,
            "run": str(run),
            "measures": {
                "logical_proposals": 10,
                "proposal_budget": 10,
                "usage": {
                    "cost_by_basis": {"native-reported": cost},
                    "by_status": {"reported": 1},
                },
            },
            **extra,
        }

    old, new = tmp_path / "old.json", tmp_path / "new.json"
    digest = hashlib.sha256(spec.read_bytes()).hexdigest()
    old.write_text(
        dumps({"manifest_sha256": digest, "results": [cell("2026-12-01", 600, 1)]})
    )
    new.write_text(
        dumps(
            {
                "manifest_sha256": digest,
                "results": [
                    cell("2026-12-02", 1200, 0.5),
                    cell("2026-12-02", 1800, 0.7),
                    cell("2026-12-02", 60, 0, arm="x", technique="explore"),
                ],
            }
        )
    )
    value = benchmark.derive_estimates([new, old], [spec])
    (entry,) = value["estimates"]
    assert (entry["task"], entry["kind"], entry["model"]) == (
        "t",
        "openevolve",
        "p/sol#high",
    )
    assert entry["cells"] == 2 and entry["source"] == str(new.resolve())
    assert entry["superseded"] == [str(old.resolve())]
    assert entry["minutes_per_proposal"] == pytest.approx(2.5)
    assert entry["minutes_per_proposal_max"] == pytest.approx(3)
    assert entry["cost_usd_per_proposal"] == pytest.approx(0.06)
    assert entry["call_minutes_per_proposal"] == {
        "proposer": {"p/sol": pytest.approx(0.15)},
        "evaluator": {"p/luna": pytest.approx(0.2)},
    }
    assert value["skipped"][0]["reason"] == "technique arm"


def estimates_file(tmp_path, entries):
    path = tmp_path / "estimates.json"
    path.write_text(dumps({"schema": benchmark.ESTIMATES_SCHEMA, "estimates": entries}))
    return path


def entry(task, minutes, cost=0.01, calls=None, kind="native-message"):
    """Per-proposal values for a 10-proposal cell of ``minutes`` minutes."""
    return {
        "task": task,
        "kind": kind,
        "model": "p/sol#high",
        "cell_model_calls": 2,
        "cost_usd_per_proposal": cost,
        "cost_usd_per_proposal_max": cost * 2,
        "minutes_per_proposal": minutes / 10,
        "minutes_per_proposal_max": minutes / 10,
        "call_minutes_per_proposal": calls,
    }


def plan_for(tmp_path, entries, tasks=("t",), replicates=4, **extra):
    for name in tasks:
        templates.init(tmp_path / name)
    path = live_manifest(
        tmp_path,
        [{"name": name, "path": name} for name in tasks],
        [{"name": "base", "kind": "native-message"}],
        **{
            "replicates": replicates,
            "proposals": 10,
            "cost_usd": 100,
            "model": "p/sol",
            **extra,
        },
    )
    return benchmark.plan(path, estimates_file(tmp_path, entries))


def test_plan_without_limits_is_bound_by_cell_concurrency(tmp_path):
    value = plan_for(tmp_path, [entry("t", 10)], concurrency=2, cell_cost_usd=1)
    expected = value["totals"]["expected"]
    assert expected["wall_minutes"] == pytest.approx(20)
    assert expected["binding_constraint"] == "cell_concurrency"
    assert expected["cost_usd"] == pytest.approx(0.4)
    assert value["totals"]["high"]["cost_usd"] == pytest.approx(0.8)
    first, last = value["critical_path"]
    assert first["finish_minute"] == last["start_minute"] == pytest.approx(10)
    assert last["finish_minute"] == pytest.approx(20)
    assert value["cells"][3]["start_minute"] == pytest.approx(10)
    assert all(c["estimate"]["match"] == "task, kind and model" for c in value["cells"])
    assert not any(c.get("config_error") for c in value["cells"])


def test_plan_shares_a_crowded_call_pool(tmp_path):
    calls = {"proposer": {"p/sol": 1.0}, "evaluator": {}}  # 10 call-minutes per cell
    value = plan_for(
        tmp_path,
        [entry("t", 10, calls=calls)],
        concurrency=4,
        cell_cost_usd=1,
        max_model_calls=1,
    )
    expected = value["totals"]["expected"]
    assert expected["wall_minutes"] == pytest.approx(40)
    assert expected["binding_constraint"] == "calls:default"
    assert expected["call_minutes"] == {"p/sol": pytest.approx(40)}
    assert expected["utilization"]["pools"]["default"]["saturated"] == pytest.approx(1)


def test_plan_limits_each_model_by_its_own_pool(tmp_path):
    calls = {"proposer": {"p/sol": 1.0}, "evaluator": {"p/luna": 0.5}}
    value = plan_for(
        tmp_path,
        [entry("t", 10, calls=calls)],
        concurrency=4,
        cell_cost_usd=1,
        max_model_calls={"default": 8, "p/luna": 1},
    )
    expected = value["totals"]["expected"]
    # Four cells each keep half a classifier call in flight: two at a time fit.
    assert expected["binding_constraint"] == "calls:p/luna"
    assert expected["wall_minutes"] == pytest.approx(20)
    assert expected["lower_bounds_minutes"]["calls:default"] == pytest.approx(5)


def test_plan_follows_cost_admission_and_flags_capped_cells(tmp_path):
    value = plan_for(
        tmp_path,
        [entry("t", 10, cost=0.03)],
        concurrency=4,
        cost_usd=1.2,
        cell_cost_usd=0.5,
    )
    expected = value["totals"]["expected"]
    # Two $0.50 caps fit under $1.20; after both report $0.30, one more fits, then
    # $0.90 + $0.50 does not.
    assert expected["wall_minutes"] == pytest.approx(20)
    assert expected["cells_run"] == 3 and expected["cells_not_admitted"] == ["t-base-3"]
    assert expected["cost_usd"] == pytest.approx(0.9)
    assert expected["cost_blocked_minutes"] == pytest.approx(20)
    # At twice the cost, cells would stop at their cap.
    assert value["totals"]["high"]["cells_capped"] == ["t-base-0", "t-base-1"]
    capped = plan_for(
        tmp_path / "capped", [entry("t", 10, cost=0.06)], cell_cost_usd=0.5
    )
    assert any("more than their cap" in w for w in capped["warnings"])


def test_longest_first_starts_long_cells_first(tmp_path):
    entries = [entry("a", 10), entry("b", 10), entry("c", 20)]
    common = {"tasks": ("a", "b", "c"), "replicates": 1, "concurrency": 2}
    manifest_order = plan_for(tmp_path / "manifest", entries, cell_cost_usd=1, **common)
    assert [c["task"] for c in manifest_order["cells"]] == ["a", "b", "c"]
    assert manifest_order["totals"]["expected"]["wall_minutes"] == pytest.approx(30)
    longest = plan_for(
        tmp_path / "longest",
        entries,
        cell_cost_usd=1,
        order="longest_first",
        estimates="estimates.json",
        **common,
    )
    assert [c["task"] for c in longest["cells"]] == ["c", "a", "b"]
    assert longest["totals"]["expected"]["wall_minutes"] == pytest.approx(20)


def test_plan_falls_back_and_reports_configuration_errors(tmp_path):
    templates.init(tmp_path / "t")
    path = live_manifest(
        tmp_path,
        [{"name": "t", "path": "t"}],
        [
            {"name": "base", "kind": "native-message"},
            {
                "name": "explore",
                "kind": "native-message",
                "techniques": ["explore"],
                "set": ["search.explore={after=2}"],
            },
            {"name": "shinka", "kind": "shinkaevolve"},
        ],
        model="p/other",
        proposals=10,
    )
    value = benchmark.plan(path, estimates_file(tmp_path, [entry("u", 10)]))
    cells = {c["arm"]: c for c in value["cells"]}
    assert cells["base"]["estimate"]["match"] == "kind, other tasks and models"
    assert cells["shinka"]["expected"] is None
    assert "explore_requires_notes_interval" in cells["explore"]["config_error"]
    assert any("configuration that does not load" in w for w in value["warnings"])
    assert any("no estimate" in w for w in value["warnings"])
    # Without estimates the plan still lists the cells.
    assert benchmark.plan(path)["totals"] is None


def test_plan_cli_prints_json(tmp_path):
    templates.init(tmp_path / "t")
    path = live_manifest(
        tmp_path,
        [{"name": "t", "path": "t"}],
        [{"name": "base", "kind": "native-message"}],
        model="p/sol",
    )
    estimates = estimates_file(tmp_path, [entry("t", 10)])
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "universal_evolve.cli",
            "benchmark",
            "plan",
            str(path),
            "--estimates",
            str(estimates),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    value = loads(result.stdout)
    assert value["schema"] == benchmark.PLAN_SCHEMA
    assert value["totals"]["expected"]["wall_minutes"] == pytest.approx(1)
