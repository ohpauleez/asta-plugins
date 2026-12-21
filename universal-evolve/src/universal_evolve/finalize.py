from copy import deepcopy
from pathlib import Path

from . import engine, evaluation, selection
from .errors import EvolveError
from .formats import timestamp
from .projector import sync
from .store import next_id, values


def _select(state, *, k, candidates, products, front, distinct_fingerprints=False):
    if front:
        return [state["candidates"][cid] for cid in state["run"].get("front", [])]
    if candidates:
        selected = [state["candidates"].get(cid) for cid in dict.fromkeys(candidates)]
        if any(c is None or c["fitness"] is None for c in selected):
            raise EvolveError("verification_requires_ranked_candidates")
        return selected
    if products:
        return [
            state["candidates"][cid]
            for cid in dict.fromkeys(
                p["best"]["candidate"] for p in values(state["products"])
            )
        ]
    ordered = selection.ranked(values(state["candidates"]))
    if distinct_fingerprints:
        ordered = selection.distinct_fingerprints(ordered)
    return ordered[:k]


def assess(
    store,
    *,
    seal=False,
    k=None,
    candidates=(),
    products=False,
    front=False,
    distinct_fingerprints=False,
):
    if k is not None and k < 1:
        raise EvolveError("k_must_be_positive", 2)
    # --k chooses the top k; with another selector it would be silently ignored.
    if sum((k is not None, bool(candidates), products, front)) > 1:
        raise EvolveError("conflicting_candidate_selectors", 2)
    if distinct_fingerprints and (candidates or products or front):
        raise EvolveError("conflicting_candidate_selectors", 2)
    state = store.read()
    run, config = state["run"], state["run"]["config"]
    spec = config.get("final")
    if run["status"] == "failed":
        raise EvolveError("run_failed", 10)
    if seal:
        if run["status"] not in {"stopped", "sealed"}:
            raise EvolveError("finalize_requires_stopped_run", 10)
        if any(c["state"] == "claimed" for c in state["claims"].values()) or any(
            p["state"] in {"leased", "submitted"} for p in state["packets"].values()
        ):
            raise EvolveError("finalize_requires_quiescence", 10)
    elif not spec or spec["kind"] != "verify":
        raise EvolveError("verify_requires_verify_final", 3)
    if front and not config.get("objectives"):
        raise EvolveError("front_requires_objectives")
    options = {
        "k": 1 if k is None else k,
        "candidates": candidates,
        "products": products,
        "front": front,
        "distinct_fingerprints": distinct_fingerprints,
    }
    _select(state, **options)
    final_identity = None
    if spec:
        evaluation.preflight(config)
        if (
            evaluation.evaluation_identity(config, Path(run["task_dir"]))
            != run["evaluation_identity"]
        ):
            raise EvolveError("evaluation_identity_changed", 6)
        root = (Path(run["task_dir"]) / spec["dir"]).resolve()
        final_identity = evaluation.evaluation_identity(config, root, final=True)
        if (
            seal
            and spec["kind"] == "heldout"
            and spec["dataset_version"] in run.get("final_exposed", [])
        ):
            raise EvolveError("heldout_dataset_already_exposed_in_parent")
    with store.tx("sealed" if seal else "final_attempt_started") as current:
        # All final preconditions are rechecked at the sealing linearization point.
        if seal:
            if current["run"]["status"] not in {"stopped", "sealed"} or any(
                c["state"] == "claimed" for c in values(current["claims"])
            ):
                raise EvolveError("finalize_requires_quiescence", 10)
            current["run"].update(
                status="sealed",
                sealed_at=current["run"].get("sealed_at") or timestamp(),
            )
        # Chosen at the linearization point: a commit during verify cannot leave
        # the attempt with a stale front or top k.
        selected = _select(current, **options)
        fid = next_id(current, "f")
        current["finals"][fid] = {
            "id": fid,
            "kind": spec["kind"] if spec else "heldout",
            "dataset_version": spec["dataset_version"] if spec else None,
            "final_identity": final_identity,
            "started": timestamp(),
            "finished": None,
            "launches_used": 0,
            "status": "running",
            "candidates": [
                {"id": c["id"], "dev_fitness": c["fitness"], "final": None}
                for c in selected
            ],
        }
    # Even a process death here leaves the run sealed before any hidden result.
    sync(store)
    if spec:
        for candidate in selected:
            key = fid + ":" + candidate["id"]
            with store.tx(
                "final_attempt_started",
                {"attempt": fid, "candidate": candidate["id"], "kind": spec["kind"]},
            ) as current:
                store.reserve_claim(current, key, candidate["id"], final_attempt=fid)
            engine.evaluate_claim(store, key)
    with store.tx(
        "final_attempt_finished",
        {"attempt": fid, "kind": spec["kind"] if spec else "heldout"},
    ) as current:
        attempt = current["finals"][fid]
        attempt["finished"] = timestamp()
        attempt["launches_used"] = sum(
            launch["final_attempt"] == fid for launch in values(current["launches"])
        )
        attempt["status"] = (
            "completed"
            if spec and selected
            else "no_ranked_candidates"
            if spec
            else "no_final_evaluator"
        )
    sync(store)
    return store.read()["finals"][fid]


def fork(store, destination: Path, *, k=1, rng_seed=None, overrides=()):
    from . import config as configuration

    state = store.read()
    run = state["run"]
    selected = selection.ranked(state["candidates"].values())[:k]
    if not selected:
        raise EvolveError("no_ranked_candidates")
    exposed = set(run.get("final_exposed", []))
    exposed.update(
        a["dataset_version"]
        for a in state["finals"].values()
        if a["kind"] == "heldout" and a["launches_used"] > 0
    )
    config = deepcopy(run["config"])
    config.pop("engine")
    config["schema"] = "universal-evolve/task/1"
    if overrides:
        effective = configuration.apply_overrides(config, tuple(overrides))
        for field in ("root", "seeds"):
            if effective.get("candidate", {}).get(field) != config["candidate"].get(
                field
            ):
                raise EvolveError(f"fork_cannot_override: candidate.{field}")
    return engine.start(
        Path(run["task_dir"]),
        destination,
        rng_seed=run["rng_seed"] + 1 if rng_seed is None else rng_seed,
        work_root=Path(run["work_root"]),
        overrides=tuple(overrides),
        final_exposed=sorted(exposed),
        seed_files=[engine.candidate_files(store, c["id"]) for c in selected],
        raw_config=config,
        allow_project_work_root=run["config"]["engine"].get(
            "allow_project_work_root", False
        ),
    )
