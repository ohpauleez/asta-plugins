import itertools
import random

import pytest
from conftest import edit_task

from universal_evolve import engine, finalize, objectives, report
from universal_evolve.formats import dumps
from universal_evolve.projector import replay
from universal_evolve.recovery import open_run


def config(method="weighted"):
    return {
        "task": {"combine": method, "combine_resolution": 0.1},
        "objectives": [
            {
                "name": "a",
                "direction": "maximize",
                "lower": 0,
                "upper": 10,
                "priority": 1,
            },
            {
                "name": "b",
                "direction": "minimize",
                "lower": 0,
                "upper": 10,
                "priority": 2,
            },
        ],
    }


@pytest.mark.parametrize("method", ["weighted", "chebyshev", "lexicographic"])
def test_combinations(method):
    result = objectives.combine(config(method), {"a": 12, "b": 2})
    assert result["normalized"] == {"a": 1, "b": 0.8} and result["clipped"] == ["a"]
    assert result["score"] == pytest.approx(
        {"weighted": 0.9, "chebyshev": 0.8, "lexicographic": 118 / 121}[method]
    )


def test_lexicographic_matches_tuple_order_exhaustively():
    cfg = config("lexicographic")
    points = list(itertools.product(range(11), repeat=2))
    scores = [
        objectives.combine(cfg, {"a": a, "b": 10 - b})["score"] for a, b in points
    ]
    assert all(a < b for a, b in zip(scores, scores[1:]))
    cfg["task"]["combine_resolution"] = 0.001
    cfg["objectives"] = [
        {
            "name": str(i),
            "direction": "maximize",
            "lower": 0,
            "upper": 1000,
            "priority": i,
        }
        for i in range(4)
    ]
    rng = random.Random(34)
    tuples = sorted(
        set(tuple(rng.randrange(1001) for _ in range(4)) for _ in range(1000))
    )
    scores = [
        objectives.combine(cfg, dict(zip(map(str, range(4)), values)))["score"]
        for values in tuples
    ]
    assert scores == sorted(scores) and len(set(scores)) == len(scores)


def candidate(i, point):
    return {
        "id": str(i),
        "seq_created": i,
        "fitness": 1,
        "normalized": {str(j): v for j, v in enumerate(point)},
    }


def test_front_matches_brute_force_and_ties():
    rng = random.Random(71)
    for dimension in range(2, 5):
        for _ in range(60):
            rows = [
                candidate(i, [rng.randrange(5) / 4 for _ in range(dimension)])
                for i in range(24)
            ]
            expected = [
                c
                for c in rows
                if not any(
                    objectives.dominates(objectives.vector(other), objectives.vector(c))
                    or (
                        other["seq_created"] < c["seq_created"]
                        and objectives.vector(other) == objectives.vector(c)
                    )
                    for other in rows
                )
            ]
            assert objectives.front(rows) == expected


def test_hypervolume_matches_grid_reference():
    rng = random.Random(59)
    for dimension in range(2, 5):
        for _ in range(30):
            points = [
                tuple(rng.randrange(5) / 4 for _ in range(dimension)) for _ in range(8)
            ]
            expected = (
                sum(
                    any(
                        all(p[i] >= cell[i] / 4 for i in range(dimension))
                        for p in points
                    )
                    for cell in itertools.product(range(1, 5), repeat=dimension)
                )
                / 4**dimension
            )
            assert objectives.hypervolume(points) == pytest.approx(expected)


def test_front_capacity_is_deterministic_and_preserves_extremes():
    rows = [candidate(i, [i / 100, 1 - i / 100]) for i in range(101)]
    chosen = objectives.front(rows, 8)
    assert len(chosen) == 8 and chosen[0]["id"] == "0" and chosen[-1]["id"] == "100"
    assert chosen == objectives.front(list(reversed(rows)), 8)


def test_large_finite_bounds_and_weights_do_not_overflow():
    cfg = config()
    for definition in cfg["objectives"]:
        definition.update(lower=-1e308, upper=1e308, weight=1e308)
    result = objectives.combine(cfg, {"a": 0, "b": 0})
    assert result["normalized"] == {"a": 0.5, "b": 0.5} and result["score"] == 0.5


@pytest.mark.parametrize("selection", ["scalar", "pareto"])
def test_native_multiobjective_run_front_replay_and_verify(task, tmp_path, selection):
    definitions = [
        {key: value for key, value in o.items() if key != "priority"}
        for o in config()["objectives"]
    ]
    edit_task(
        task,
        lambda c: (
            c["task"].pop("objective"),
            c["task"].update(combine="weighted"),
            c.update(objectives=definitions, search={"selection": selection}),
            c["final"].update(kind="verify"),
        ),
    )
    for judge in task.glob("**/judge.py"):
        judge.write_text(
            judge.read_text()
            + "\n_previous = score\ndef score(cases, records):\n    result = _previous(cases, records)\n    value = result.pop('score', None)\n    if result.get('valid'): result['objectives'] = {'a': value, 'b': 2}\n    return result\n"
        )
    path = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")["run"]
    store = open_run(__import__("pathlib").Path(path))
    try:
        packet = engine.ask(store, mode="message")
        parent = engine.candidate_files(store, "c-000001")["solution.py"].decode()
        engine.tell(
            store,
            packet["id"],
            message=dumps(
                {
                    "summary": "changed",
                    "files": [
                        {
                            "path": "solution.py",
                            "content": parent.replace(
                                "return values", "return [x*x for x in values]"
                            ),
                        }
                    ],
                }
            ).encode(),
        )
        assert store.read()["run"]["front"]
        before = store.read()["run"]["best"]
        assert finalize.assess(store, front=True)["status"] == "completed"
        assert store.read()["run"]["best"] == before
        report.report(store)
        assert (store.path / "front.json").exists()
        assert replay(store.events()) == store.read()
    finally:
        store.close()


def test_lexicographic_levels_are_exact_when_the_step_is_not_decimal():
    cfg = config("lexicographic")
    cfg["objectives"] = cfg["objectives"][:1]
    cfg["objectives"][0].update(upper=3)
    for steps in (3, 7, 9):
        cfg["task"]["combine_resolution"] = 1 / steps
        cfg["objectives"][0].update(upper=steps)
        # value k on [0, steps] normalizes to k/steps: exactly level k.
        assert [
            objectives.combine(cfg, {"a": k})["score"] * (steps + 1)
            for k in range(steps + 1)
        ] == list(range(steps + 1))


def reference_front(candidates, capacity=64):
    """The plan's definition, recomputed from scratch after every removal."""
    unique = {}
    for c in sorted(candidates, key=lambda c: c["seq_created"]):
        unique.setdefault(objectives.vector(c), c)
    selected = [
        c
        for point, c in unique.items()
        if not any(objectives.dominates(other, point) for other in unique)
    ]
    while len(selected) > capacity:
        distances = objectives.crowding(selected)
        selected.remove(
            min(selected, key=lambda c: (distances[c["id"]], -c["seq_created"]))
        )
    return sorted(selected, key=lambda c: c["seq_created"])


def reference_volume(points):
    points = sorted(set(tuple(p) for p in points if all(x > 0 for x in p)))
    if not points:
        return 0.0
    if len(points[0]) == 1:
        return max(p[0] for p in points)
    previous, terms = 0.0, []
    for level in sorted({p[0] for p in points}):
        terms.append(
            (level - previous)
            * reference_volume([p[1:] for p in points if p[0] >= level])
        )
        previous = level
    return __import__("math").fsum(terms)


def test_fast_front_and_volume_equal_the_definitions_exactly():
    rng = random.Random(83)
    for trial in range(300):
        m, n = rng.choice([2, 3, 4]), rng.randrange(1, 140)
        levels = rng.choice([3, 5, 50, None])

        def draw():
            return rng.randrange(levels + 1) / levels if levels else rng.random()

        rows = [
            candidate(s, [draw() for _ in range(m)])
            for s in rng.sample(range(10_000), n)
        ]
        if trial % 2:  # anti-correlated: most points are on the front
            for row in rows:
                x = draw()
                row["normalized"].update({"0": x, "1": 1 - x})
        if trial % 7 == 0:  # an objective with zero width
            for row in rows:
                row["normalized"]["0"] = 0.5
        capacity = rng.choice([2 * m, 9, 64])
        assert objectives.front(rows, capacity) == reference_front(rows, capacity)
        points = [objectives.vector(r) for r in rows[:40]]
        assert objectives.hypervolume(points) == reference_volume(points)


def test_large_fronts_and_repeated_volumes_are_cheap():
    import time

    rows = [candidate(i, [i / 2000, 1 - i / 2000]) for i in range(2000)]
    started = time.perf_counter()
    assert len(objectives.front(rows)) == 64
    assert time.perf_counter() - started < 0.5  # 2.2 s when truncation was naive
    rng = random.Random(5)
    points = [tuple(rng.random() for _ in range(4)) for _ in range(64)]
    hits = objectives._cached.cache_info().hits
    first = objectives.hypervolume(points)
    assert objectives.hypervolume(list(reversed(points))) == first
    assert objectives._cached.cache_info().hits == hits + 1


def test_on_front_is_recorded_for_every_ranked_commit():
    state = {
        "run": {
            "config": {**config(), "search": {"front_capacity": 64}},
            "front": [],
        },
        "candidates": {},
    }

    def commit(i, point):
        state["candidates"][str(i)] = candidate(i, point)
        objectives.update_front(state)
        return [(kind, data["candidate"]) for kind, data in state.pop("_emit", [])]

    assert commit(1, [0.5, 0.5]) == [("front_entered", "1")]
    assert commit(2, [0.4, 0.4]) == []  # dominated
    assert commit(3, [0.6, 0.6]) == [("front_left", "1"), ("front_entered", "3")]
    on_front = {cid: c["on_front"] for cid, c in state["candidates"].items()}
    # Membership when committed; later changes are events only.
    assert on_front == {"1": True, "2": False, "3": True}
    assert state["run"]["front"] == ["3"]


def test_instances_aggregate_in_the_primary_objectives_direction(task):
    from universal_evolve import config as configuration
    from universal_evolve import evaluation

    definitions = [
        {key: value for key, value in o.items() if key != "priority"}
        for o in config()["objectives"]
    ]
    definitions.reverse()  # the primary (first declared) objective, b, is minimized
    edit_task(
        task,
        lambda c: (
            c["task"].pop("objective"),
            c["task"].update(combine="weighted"),
            c["evaluate"].update(repeats=2, aggregate="worst"),
            c.update(objectives=definitions),
        ),
    )
    _, cfg = configuration.load(task)
    assert objectives.instance_direction(cfg) == "minimize"

    def execute(stage, repeat, retry):
        return {
            "id": f"l-{repeat}",
            "outcome": "ok-valid",
            "result": {
                "objectives": {"a": 1, "b": 1},
                "instances": [{"id": "x", "valid": True, "score": [0.2, 0.7][repeat]}],
            },
        }

    result = evaluation.plan(cfg, execute)
    assert result["instances"] == [{"id": "x", "valid": True, "score": 0.7}]


def test_front_inspirations_never_lose_a_slot(task):
    from universal_evolve import config as configuration
    from universal_evolve import selection

    _, cfg = configuration.load(task)
    cfg["search"].update(islands=2, inspirations=5, epsilon=0.1)
    cfg["objectives"] = config()["objectives"]
    rows = {}
    for i in range(12):
        row = candidate(i, [i / 11, 1 - i / 11])
        row.update(id=f"c{i}", origin="packet", outcome="admitted", fitness=0.5)
        rows[row["id"]] = row
    state = {
        "run": {
            "config": cfg,
            "rng_seed": 7,
            "issued": 0,
            "stagnation": 0,
            "islands": {
                "0": ["c0", "c1", "c2", "c3"],
                "1": [f"c{i}" for i in range(4, 12)],
            },
            "front": [f"c{i}" for i in range(4, 12)],
        },
        "candidates": rows,
    }
    for sequence in range(300):
        decision = selection.decide(state, sequence)
        chosen = decision["inspirations"]
        assert len(chosen) == len(set(chosen)) == 5, (sequence, decision)
        assert not set(chosen) & set(decision["parents"])
        assert chosen[2] in state["run"]["front"]


def test_verify_front_is_chosen_when_the_attempt_starts(task, tmp_path, monkeypatch):
    from conftest import improved

    from universal_evolve import evaluation

    definitions = [
        {key: value for key, value in o.items() if key != "priority"}
        for o in config()["objectives"]
    ]
    edit_task(
        task,
        lambda c: (
            c["task"].pop("objective"),
            c["task"].update(combine="weighted"),
            c.update(objectives=definitions),
            c["final"].update(kind="verify"),
        ),
    )
    for judge in task.glob("**/judge.py"):
        judge.write_text(
            judge.read_text()
            + "\n_previous = score\ndef score(cases, records):\n    result = _previous(cases, records)\n    value = result.pop('score', None)\n    if result.get('valid'): result['objectives'] = {'a': value, 'b': 2}\n    return result\n"
        )
    path = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")["run"]
    store = open_run(__import__("pathlib").Path(path))
    try:
        assert store.read()["run"]["front"] == ["c-000001"]
        packet = engine.ask(store, mode="message")
        # Larger "a" (here the error) is better: this child dominates the seed.
        response = improved(store, packet["id"], body=b"[x*x + 3 for x in values]")
        original, calls = evaluation.preflight, []

        def preflight(config):
            if not calls:
                calls.append(engine.tell(store, packet["id"], message=response))
            return original(config)

        monkeypatch.setattr(evaluation, "preflight", preflight)
        attempt = finalize.assess(store, front=True)
        front = store.read()["run"]["front"]
        assert calls and front == ["c-000002"]
        assert [c["id"] for c in attempt["candidates"]] == front
    finally:
        store.close()
