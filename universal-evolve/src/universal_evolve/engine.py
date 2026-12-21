"""Phase-0 ask/tell API, evaluator-owned scoring and immutable research inputs."""

import hashlib
import os
import time
from difflib import SequenceMatcher
from pathlib import Path

from . import (
    __version__,
    evaluation,
    objectives,
    packets,
    responses,
    selection,
    techniques,
)
from . import config as configuration
from .errors import EvolveError, FenceLost
from .formats import (
    atomic_write,
    clone,
    directory,
    duration,
    ensure_directory,
    fsync_dir,
    identity,
    now,
    open_directory,
    publish_files,
    read_regular,
    read_tree,
    run_id,
    text,
    timestamp,
    toml_dump,
    walk_tree,
)
from .projector import run_record, sync
from .recovery import decisions, publication
from .store import (
    Store,
    emit,
    extend_limits,
    maintenance,
    owner,
    packet_outcome,
    refuse_unless_active,
    request_drain,
    request_stop,
    usage,
    values,
    view,
)


def require_search(state, *, accepting=False):
    """New packets need an active run; responses are accepted while winding down."""
    run = state["run"]
    if accepting and run["status"] in {"active", "draining", "stopping"}:
        return
    refuse_unless_active(run)


def candidate_files(store, cid):
    state = store.read()
    config = state["run"]["config"]["candidate"]
    files = read_tree(
        store.path / "candidates" / cid / "files", config["paths"], config["max_bytes"]
    )[0]
    if identity(files) != state["candidates"][cid]["identity"]:
        with store.tx("failed", {"candidate": cid}) as current:
            current["run"].update(status="failed", stop_reason="content_changed")
        raise EvolveError("content_changed", 1)
    return files


def find_original(state, digest):
    """The oldest candidate with these exact bytes that was, or is being, evaluated."""
    found = None
    for candidate in values(state["candidates"]):
        if (
            candidate["identity"] == digest
            and candidate.get("duplicate_of") is None
            and candidate.get("outcome") != "cancelled"
            and candidate["id"] in state["claims"]
            and (found is None or candidate["seq_created"] < found["seq_created"])
        ):
            found = candidate
    return found


def _candidate(
    store,
    cid,
    files,
    *,
    packet=None,
    origin="seed",
    island=0,
    parents=(),
    operator="seed",
    summary="",
    restored=False,
    ignored=(),
):
    state = store.read()
    generations = [state["candidates"][c]["generation"] for c in parents]
    primary = candidate_files(store, parents[0]) if parents else {}
    changed = added = removed = 0
    for path, content in files.items():
        previous = primary.get(path, b"")
        if content == previous:
            continue
        changed += 1
        old_lines, new_lines = (
            previous.splitlines(keepends=True),
            content.splitlines(keepends=True),
        )
        for operation, a, b, c, d in SequenceMatcher(
            None, old_lines, new_lines
        ).get_opcodes():
            if operation != "equal":
                removed += b - a
                added += d - c
    return {
        "schema": "universal-evolve/candidate/1",
        "id": cid,
        "packet": packet,
        "origin": origin,
        "parents": list(parents),
        "operator": operator,
        "island": island,
        "generation": max(generations) + 1 if generations else 0,
        "seq_created": store.seq + 1,
        "created": timestamp(),
        "identity": identity(files),
        "outcome": None,
        "outcome_reason": None,
        "proposer": {
            "kind": "in-session",
            "agent": None,
            "model": None,
            "effort": None,
            "mode": None,
            "profile": "cooperative",
            "harness_version": None,
        },
        "attempts": [],
        "valid": None,
        "score": None,
        "fitness": None,
        "metrics": {},
        "private": {},
        "gates": {},
        "screened_at": None,
        "stages": [],
        "duplicate_of": None,
        "fingerprint": None,
        "functional_duplicate_of": None,
        "restored_outside_regions": restored,
        "ignored_files": list(ignored),
        "diff": {"files": changed, "added": added, "removed": removed, "unit": "lines"},
        "instances": None,
        "summary": summary[:4000],
        "feedback": "",
        "usage": None,
        "eval_launches": 0,
        "eval_seconds": 0,
        "improved_best": False,
        "admitted_island": False,
        "verified": None,
    }


def _create_seed(store, index, files):
    """Publish one seed candidate and claim its evaluation (or mark it a duplicate)."""
    run = store.read()["run"]
    islands = run["config"]["search"]["islands"]
    # A model-generated (diverse) seed keeps the auxiliary call that wrote it.
    source = run.get("seed_provenance", {}).get(str(index))
    with publication(store):
        cid = store.allocate("c")
        publish_files(
            store.path / "candidates" / cid,
            {"files/" + p: b for p, b in files.items()},
        )
        record = _candidate(
            store,
            cid,
            files,
            island=index % islands,
            summary=source["summary"] if source else "",
        )
        if source:
            record["proposer"].update(source["proposer"])
            record.update(
                attempts=[source["attempt"]],
                usage={"records": source["usage"]},
                provenance={"kind": source["kind"], "attempt": source["attempt"]},
            )
        with store.tx(
            "candidate_created", {"candidate": cid, "origin": "seed"}
        ) as state:
            original = find_original(state, record["identity"])
            state["candidates"][cid] = record
            if original:
                record.update(outcome="duplicate", duplicate_of=original["id"])
            else:
                store.reserve_claim(state, cid, cid)
    return cid


def _check_seed_regions(config, seeds):
    """Every seed shares the primary seed's protected bytes, unless per-seed (§4.2)."""
    candidate = config["candidate"]
    if candidate["editable"] != "evolve-block" or candidate["protected"] != "shared":
        return
    strict = {**config, "search": {**config["search"], "outside_edits": "reject"}}
    for index, files in enumerate(seeds[1:], 1):
        try:
            responses.apply(seeds[0], dict(files), strict)
        except EvolveError as exc:
            raise EvolveError(
                f"seed_protected_regions_differ: seed {index}: {exc.reason}", 3
            ) from exc


def _seeds_finished(state):
    """Created -> active, or -> stopped when the evaluator itself failed on a seed."""
    errors = any(
        c["origin"] == "seed" and c["outcome"] in {"error", "cancelled"}
        for c in values(state["candidates"])
    )
    if errors:
        state["run"].update(status="stopped", stop_reason="seed_error")
        emit(state, "stopped", {"reason": "seed_error"})
    elif state["run"]["status"] == "created":
        state["run"]["status"] = "active"
    maintenance(state)


def _create_run(
    task,
    config,
    destination,
    seeds,
    *,
    frozen,
    work,
    rng_seed,
    allow_project_work_root=False,
    final_exposed=(),
    eval_identity,
    identity_cache=None,
    status="created",
):
    """Create the run directory, its frozen task snapshot, the store and the run document."""
    if destination is None:
        destination = Path(".asta/evolve") / (
            timestamp()[:10] + "-" + config["task"]["name"]
        )
    destination = destination.resolve()
    ensure_directory(destination.parent)
    try:
        # Atomic: of two concurrent starts on one path, exactly one proceeds.
        os.mkdir(destination)
    except FileExistsError as exc:
        raise EvolveError("run_path_exists") from exc
    fsync_dir(destination.parent)
    frozen_config = clone(config)
    frozen_config["candidate"]["root"] = "seeds/0"
    frozen_config["candidate"]["seeds"] = [f"seeds/{i}" for i in range(1, len(seeds))]
    frozen["evolve.toml"] = toml_dump(frozen_config).encode()
    for index, files in enumerate(seeds):
        for path, content in files.items():
            frozen[f"seeds/{index}/{path}"] = content
    publish_files(destination / "task", frozen)
    run_config = {
        **clone(config),
        "schema": "universal-evolve/run-config/1",
        "engine": {
            "task_dir": str(task),
            "work_root": str(work),
            "rng_seed": rng_seed,
            "allow_project_work_root": allow_project_work_root,
        },
    }
    atomic_write(destination / "run.toml", toml_dump(run_config))
    store = Store(destination, create=True)
    for (kind, key), value in (identity_cache.values if identity_cache else {}).items():
        store.cache_put(kind, key, value)
    limitations = []
    profile = config["evaluation"]["profile"]
    if profile == "cooperative":
        limitations += [
            "No confidentiality or host isolation; same-user candidates can forge results or read hidden data."
        ]
        if config["evaluation"]["cleanup"] == "process-group":
            limitations += ["Detached descendants can escape process-group cleanup."]
    elif (
        configuration.runtime(config) == "bwrap"
        and config["evaluation"]["cleanup"] != "systemd-scope"
    ):
        limitations += [
            "Bubblewrap aggregate memory/process limits are unenforced without a systemd scope."
        ]
    limitations += [
        "The evaluation identity does not cover installed libraries; pin them with an image or a lockfile in inputs.",
        "Development build; see docs/evidence.md for incomplete release gates.",
    ]
    try:
        with store.tx("run_started", {"version": __version__}) as state:
            state["run"] = {
                "id": run_id(),
                "config": run_config,
                "status": status,
                "started": timestamp(),
                "started_epoch": now(),
                "rng_seed": rng_seed,
                "work_root": str(work),
                "task_dir": str(task),
                "evaluation_identity": eval_identity,
                "issued": 0,
                "launched": 0,
                "final_launched": 0,
                "observed_cost": 0,
                "stagnation": 0,
                "islands": {str(i): [] for i in range(config["search"]["islands"])},
                "admissions": 0,
                "best": None,
                "sequences": {},
                "expected_seeds": len(seeds),
                "integrity": ("split" if "execute" in config["evaluate"] else "single")
                + "/"
                + profile,
                "profiles": {"evaluation": profile, "proposer": "cooperative"},
                "limitations": limitations,
                "final_exposed": list(final_exposed),
            }
    except BaseException:
        store.close()
        raise
    return store


def start(
    task: Path,
    destination: Path | None = None,
    *,
    rng_seed=0,
    work_root=None,
    overrides=(),
    allow_project_work_root=False,
    seed_candidates=(),
    final_exposed=(),
    seed_files=None,
    raw_config=None,
    headless_binary="headless",
):
    if raw_config is None:
        task, config = configuration.load(task, overrides)
    else:
        task = task.resolve()
        config = configuration.normalize(
            configuration.apply_overrides(raw_config, overrides)
        )
    selected_runtime = evaluation.preflight(config)
    if config["search"].get("init", {}).get("diverse_seeds") and (
        config["proposer"]["kind"] != "headless" or config["budget"]["cost_usd"] <= 0
    ):
        raise EvolveError("diverse_seeds_require_explicit_headless_and_cost_limit", 7)
    if selected_runtime:
        config["evaluation"]["runtime"] = selected_runtime
    # Launches never inherit the caller's environment; freeze the base now.
    config["evaluation"]["environment"] = configuration.environment(config)
    if config["search"]["selection"] != "scalar" and not config.get("objectives"):
        raise EvolveError("pareto_selection_requires_objectives")
    work = configuration.work_root(
        work_root or configuration.defaults.work_directory(), allow_project_work_root
    )
    if (
        config["proposer"]["kind"] == "in-session"
        and config["proposer"]["profile"] != "cooperative"
    ):
        raise EvolveError("in_session_is_always_cooperative")
    roots = [
        task / config["candidate"]["root"],
        *(task / p for p in config["candidate"]["seeds"]),
        *(p.resolve() for p in seed_candidates),
    ]
    if len(roots) > 17:
        raise EvolveError("too_many_seeds")
    final_root = None
    if "final" in config:
        final_root = (task / config["final"]["dir"]).resolve()
        if not final_root.is_dir():
            raise EvolveError("final_directory_missing")
        for path in [*roots, *(task / p for p in config["context"]["files"])]:
            path = path.resolve()
            if path.is_relative_to(final_root) or final_root.is_relative_to(path):
                raise EvolveError("final_directory_overlap")
        for path in configuration.input_files(
            task, config["evaluate"]["inputs"]
        ).values():
            if path.resolve().is_relative_to(final_root):
                raise EvolveError("final_directory_in_development_inputs")
        final_inputs = configuration.input_files(final_root, config["final"]["inputs"])
        if set(
            configuration.input_files(final_root, config["final"]["execute_inputs"])
        ) - set(final_inputs):
            raise EvolveError("final_execute_inputs_must_be_final_inputs")
    all_inputs = configuration.input_files(task, config["evaluate"]["inputs"])
    if set(configuration.input_files(task, config["evaluate"]["execute_inputs"])) - set(
        all_inputs
    ):
        raise EvolveError("execute_inputs_must_be_hashed_inputs")
    seeds = []
    expected_paths = config["candidate"]["paths"]
    for root in seed_files if seed_files is not None else roots:
        if isinstance(root, dict):
            missing = [path for path in expected_paths if path not in root]
            if missing:
                raise EvolveError(f"parse_failed: missing_file: {missing[0]}")
            extra = sorted(set(root) - set(expected_paths))
            if extra:
                raise EvolveError(f"parse_failed: unexpected_file: {extra[0]}")
            files = {path: root[path] for path in expected_paths}
        else:
            files = read_tree(root, expected_paths, config["candidate"]["max_bytes"])[0]
        responses.apply(files, dict(files), config)
        seeds.append(files)
    _check_seed_regions(config, seeds)
    diverse_count = (
        config["search"].get("init", {}).get("count", 3)
        if config["search"].get("init", {}).get("diverse_seeds")
        else 0
    )
    if len(seeds) + diverse_count > 17:
        raise EvolveError("too_many_diverse_seeds", 3)
    required = (
        (len(seeds) + diverse_count)
        * configuration.plan_size(config["evaluate"])
        * (config["evaluate"]["infra_retries"] + 1 if diverse_count else 1)
    )
    if config["budget"]["evaluations"] < required:
        raise EvolveError("evaluation_budget_cannot_cover_seeds", 4)
    identity_cache = evaluation.DictCache()
    eval_identity = evaluation.evaluation_identity(config, task, cache=identity_cache)
    auxiliary_preflight = None
    if diverse_count:
        from .auxiliary import preflight

        # A misconfigured proposer fails here (exit 7), before the run exists.
        auxiliary_preflight = preflight(config, headless_binary, work)
    frozen = {
        config["task"]["description"]: read_regular(
            task, config["task"]["description"], 16 * 1024**2
        )
    }
    for path in config["context"]["files"]:
        frozen[path] = read_regular(task, path, 16 * 1024**2)
    for rel, source in configuration.self_check_files(task, config).items():
        if final_root is not None and source.resolve().is_relative_to(final_root):
            raise EvolveError("final_directory_in_self_check")
        frozen[rel] = read_regular(task, rel, 16 * 1024**2)
    for content in frozen.values():
        text(content)
    store = _create_run(
        task,
        config,
        destination,
        seeds,
        frozen=frozen,
        work=work,
        rng_seed=rng_seed,
        allow_project_work_root=allow_project_work_root,
        final_exposed=final_exposed,
        eval_identity=eval_identity,
        identity_cache=identity_cache,
    )
    try:
        for index, files in enumerate(seeds):
            cid = _create_seed(store, index, files)
            if cid in store.read()["claims"]:
                evaluate_claim(store, cid)
        if config["search"].get("init", {}).get("diverse_seeds") and not any(
            c["outcome"] in {"error", "cancelled"}
            for c in store.read()["candidates"].values()
        ):
            from .auxiliary import diverse_seeds

            diverse_seeds(store, seeds, headless_binary, auxiliary_preflight)
        with store.tx("seed_evaluated") as state:
            _seeds_finished(state)
        sync(store)
        return {"run": str(store.path), **status(store)}
    finally:
        store.close()


def status(store):
    state, seq = store.snapshot()
    return run_record(state, seq)


def ask(store, *, mode="files", managed=False):
    with decisions(store):
        return _ask(store, mode=mode, managed=managed)


def _ask(store, *, mode, managed=False):
    with store.tx("leases_checked") as state:
        maintenance(state)
    state = store.read()
    require_search(state)
    budget = state["run"]["config"]["budget"]
    if state["run"]["issued"] >= budget["proposals"]:
        raise EvolveError("proposal_budget_exhausted", 4)
    pid = store.allocate("p")
    # Issuance is serialized, so this committed snapshot is what decides; a
    # replay of the log up to decision_state_seq recomputes the same decision.
    state, decision_state_seq = store.snapshot()
    sequence = int(pid[2:])
    decision = selection.decide(state, sequence)
    if managed:
        effective = techniques.proposer(state, sequence, decision)
        state = {
            **state,
            "run": {
                **state["run"],
                "config": {**state["run"]["config"], "proposer": effective},
            },
        }
        mode = effective["mode"]
    parents = {
        role: candidate_files(store, cid)
        for role, cid in zip(("parent", "secondary"), decision["parents"])
    }
    inspirations = {
        cid: candidate_files(store, cid) for cid in decision["inspirations"]
    }
    config = state["run"]["config"]
    source_paths = [config["task"]["description"], *config["context"]["files"]]
    frozen = {
        p: read_regular(store.path / "task", p, 16 * 1024**2) for p in source_paths
    }
    primary = state["candidates"][decision["parents"][0]]
    grandparent = (
        (primary["parents"][0], candidate_files(store, primary["parents"][0]))
        if primary["parents"]
        else None
    )
    lease = now() + duration(budget["lease"])
    try:
        packet, files = packets.render(
            state,
            pid,
            decision,
            parents,
            inspirations,
            frozen,
            mode=mode,
            lease=lease,
            grandparent=grandparent,
            artifacts=visible_artifacts(store, state, primary["id"]),
            managed=managed,
        )
    except EvolveError as exc:
        if exc.code == 12:
            with store.tx("packet_too_large", {"packet": pid}):
                pass
        raise
    workspace = Path(state["run"]["work_root"]) / state["run"]["id"] / pid
    # Workspaces are not authority. Build before the issuance transaction and
    # recheck all limits there; failures consume no logical proposal.
    packets.workspace(workspace, files)
    store.issue_packet(
        {
            "schema": "universal-evolve/packet-row/1",
            "id": pid,
            "created": packet["created"],
            "state": "leased",
            "outcome": None,
            "lease_epoch": lease,
            "lease_expires": timestamp(lease),
            "attempts": 0,
            "workspace": str(workspace),
            "mode": mode,
            "packet": packet,
            **({"managed": True, "proposer": config["proposer"]} if managed else {}),
            "decision_state_seq": decision_state_seq,
            **decision,
        }
    )
    sync(store)
    return {"id": pid, "workspace": str(workspace), "lease_expires": timestamp(lease)}


def visible_artifacts(store, state, cid, limit=262144) -> dict[str, bytes]:
    """Artifacts the evaluator marked visible, from the candidate's last scored launch."""
    launches = [
        launch
        for launch in state["launches"].values()
        if launch["candidate"] == cid
        and not launch.get("final_attempt")
        and launch.get("outcome") in {"ok-valid", "ok-invalid", "timeout"}
        and launch.get("result", {}).get("artifacts")
    ]
    if not launches:
        return {}
    launch = max(launches, key=lambda row: int(row["id"][2:]))
    found, total = {}, 0
    for artifact in launch["result"]["artifacts"]:
        if not artifact.get("visible"):
            continue
        try:
            content = read_regular(
                store.path / "launches" / launch["id"] / "artifacts",
                artifact["path"],
                limit - total,
            )
        except EvolveError:
            continue
        found[artifact["path"]] = content
        total += len(content)
    return found


def renew(store, pid, by="30m"):
    result = store.renew_packet(pid, by)
    sync(store)
    return result


def abandon(store, pid):
    result = store.abandon_packet(pid)
    sync(store)
    return result


def _submit(
    store,
    pid,
    files,
    summary,
    *,
    restored=False,
    no_wait=False,
    origin="packet",
    failure=None,
    usage_record=None,
    proposer=None,
    extras=(),
    raw_response=None,
    submission=None,
):
    with publication(store):
        # A managed message response is already published with its attempt.
        if raw_response is not None and submission is None:
            submission = "submissions/" + store.allocate("s")
            publish_files(store.path / submission, raw_response)
        cid = None
        if files is not None:
            cid = store.allocate("c")
            publish_files(
                store.path / "candidates" / cid,
                {"files/" + p: b for p, b in files.items()},
            )
        packet = store.read()["packets"][pid]
        record = (
            _candidate(
                store,
                cid,
                files,
                packet=pid,
                origin=origin,
                island=packet["island"],
                parents=packet["parents"],
                operator=packet["operator"],
                summary=summary,
                restored=restored,
                ignored=extras,
            )
            if cid
            else None
        )
        with store.tx("submission_received", {"packet": pid}) as state:
            maintenance(state)
            require_search(state, accepting=True)
            packet = state["packets"][pid]
            if packet["outcome"] is not None:
                return {"id": pid, "outcome": packet["outcome"], "replayed": True}
            if packet["state"] not in (
                {"submitted"} if origin == "inject" else {"leased"}
            ):
                raise EvolveError("in_progress", 9)
            packet.update(
                state="submitted", submitted=timestamp(), ignored_files=list(extras)
            )
            if submission and raw_response is not None:
                packet.update(
                    submission=submission, submission_identity=identity(raw_response)
                )
            if (
                origin == "packet"
                and usage_record is None
                and not packet.get("managed")
            ):
                usage_record = {
                    "schema": "universal-evolve/usage/1",
                    "usage_status": "missing",
                    "cost": None,
                    "cost_basis": None,
                }
            if usage_record:
                usage(state, [usage_record], {"packet": pid, "candidate": cid})
                if record:
                    record["usage"] = usage_record
            if failure:
                packet_outcome(state, packet, failure[0], failure[1])
            else:
                if proposer:
                    # Only the route; never a run's whole models/tiers lists.
                    record["proposer"].update(
                        {
                            k: v
                            for k, v in proposer.items()
                            if k in techniques.ROUTE_KEYS
                        }
                    )
                record["proposer"]["profile"] = packet.get("proposer", {}).get(
                    "profile", "cooperative"
                )
                record["proposer"]["mode"] = packet.get("mode")
                if packet.get("repair_root"):
                    record["repair_root"] = packet["repair_root"]
                record["attempts"] = list(packet.get("attempt_ids", []))
                if packet.get("managed"):
                    record["usage"] = {
                        "records": [
                            uid
                            for aid in record["attempts"]
                            for uid in state["attempts"][aid].get("usage", [])
                        ]
                    }
                original = find_original(state, record["identity"])
                state["candidates"][cid] = record
                packet["candidate"] = cid
                if original:
                    record.update(outcome="duplicate", duplicate_of=original["id"])
                    packet_outcome(state, packet, "duplicate", original["id"])
                else:
                    # Resolves the packet if the plan no longer fits (§5.3).
                    store.claim_or_resolve(state, packet, cid)
            maintenance(state)
    if cid and not no_wait and not failure:
        if cid in store.read()["claims"]:
            evaluate_claim(store, cid)
        # Finish any evaluation a crashed command left behind.
        evaluate_pending(store, orphaned_only=True)
    sync(store)
    packet = store.read()["packets"][pid]
    return {
        "id": pid,
        "candidate": cid,
        "outcome": packet["outcome"] or "in_progress",
        "replayed": False,
    }


def read_response(workspace: Path, paths: list[str], limit: int):
    """Read a files-mode response through one descriptor per directory.

    Every component is opened relative to the workspace without following links,
    so swapping ``response`` or ``files`` for a symlink mid-read cannot redirect
    the engine (§4.5).
    """
    with directory(workspace) as root:
        try:
            response = open_directory("response", root)
        except FileNotFoundError as exc:
            raise EvolveError("parse_failed: missing_file: response") from exc
        except OSError as exc:
            raise EvolveError("unsafe_response: response") from exc
        try:
            found = walk_tree(response)
            try:
                files_fd = open_directory("files", response)
            except FileNotFoundError as exc:
                raise EvolveError("parse_failed: missing_file: response/files") from exc
            except OSError as exc:
                raise EvolveError("unsafe_response: response/files") from exc
            try:
                child, extras = read_tree(files_fd, paths, limit)
            finally:
                os.close(files_fd)
            summary = ""
            if "summary.md" in found:
                summary = text(read_regular(response, "summary.md", 65536))[:4000]
        finally:
            os.close(response)
    return child, summary, extras


def validate_submission(
    store,
    pid,
    *,
    message=None,
    run_public_check=True,
    cancel=None,
):
    """Dry-run structural, region, syntax and optional public self-check validation.

    Always checks the exact post-application bytes ``tell`` would evaluate, runs
    any executable ``evaluate.self_check`` through the engine's own sandbox,
    frozen minimal environment, process registration, cancellation polling, and
    streaming output cap. Never commits ``tell``, never touches hidden/development
    evaluator data, and never supplies a ranking score (§0 Goal 5, §7.2).
    """
    import math
    import secrets
    import tempfile

    state = store.read()
    packet = state["packets"].get(pid)
    if not packet or packet["state"] != "leased":
        raise EvolveError("lease_not_held", 11)
    config = state["run"]["config"]
    parent = candidate_files(store, packet["parents"][0])
    try:
        if message is not None:
            child, _ = responses.parse(message, parent)
        else:
            child, _, _ = read_response(
                Path(packet["workspace"]),
                list(parent),
                config["candidate"]["max_bytes"],
            )
        child, restored = responses.apply(parent, child, config)
    except EvolveError as exc:
        return {
            "packet": pid,
            "ok": False,
            "stage": _classify(exc.reason),
            "reason": exc.reason,
            "restored_outside_regions": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": exc.reason,
        }
    syntax_error = responses.check_syntax(child, config["candidate"]["language"])
    if syntax_error:
        return {
            "packet": pid,
            "ok": False,
            "stage": "syntax",
            "reason": syntax_error,
            "restored_outside_regions": restored,
            "exit_code": 1,
            "stdout": "",
            "stderr": syntax_error,
        }
    check = config["evaluate"].get("self_check")
    proposer_profile = (
        packet.get("proposer", {}).get("profile", "cooperative")
        if packet.get("managed")
        else "cooperative"
    )
    if not run_public_check or not check or proposer_profile != "cooperative":
        return {
            "packet": pid,
            "ok": True,
            "stage": "ok",
            "reason": None,
            "restored_outside_regions": restored,
            "exit_code": 0,
            "stdout": "",
            "stderr": "",
        }
    frozen_task = (store.path / "task").resolve()
    check_files = configuration.self_check_files(frozen_task, config)
    timeout_s = duration(check.get("timeout", "30s"))
    spec = {
        **config["evaluate"],
        "timeout": check.get("timeout", "30s"),
        "limits": {
            **config["evaluate"]["limits"],
            "cpu_seconds": max(1, math.ceil(2 * timeout_s)),
        },
    }
    check_id = f"sc-{pid}-{secrets.token_hex(4)}"
    with tempfile.TemporaryDirectory(prefix="ue-self-check-") as scratch:
        root = Path(scratch)
        candidate_dir = root / "candidate"
        work_scratch = root / "scratch"
        logs_dir = root / "logs"
        work_scratch.mkdir()
        evaluation.materialize(candidate_dir, child)
        evaluation.readonly(candidate_dir)
        locations = {
            "candidate": candidate_dir,
            "scratch": work_scratch,
            "task": frozen_task,
        }
        base_env = evaluation.host_environment(config)
        wrapped_runtime = evaluation.phase_runtime(config, "execute")
        argv, mapped, container = evaluation.sandbox(
            config,
            spec,
            "execute",
            locations,
            list(check["command"]),
            state["run"]["id"],
            check_id,
            env=base_env,
            task_mounts=check_files if wrapped_runtime == "bwrap" else None,
        )
        if wrapped_runtime in {"podman", "docker"}:
            task_view = root / "task-view"
            evaluation._task_view(frozen_task, check_files, task_view)
            locations["task"] = task_view
            argv, mapped, container = evaluation.sandbox(
                config,
                spec,
                "execute",
                locations,
                list(check["command"]),
                state["run"]["id"],
                check_id,
                env=base_env,
                task_mounts=None,
            )
        argv = [
            arg.replace("{workspace}", str(mapped["scratch"]))
            .replace("{candidate}", str(mapped["candidate"]))
            .replace("{scratch}", str(mapped["scratch"]))
            .replace("{task}", str(mapped["task"]))
            for arg in argv
        ]
        if wrapped_runtime:
            launch_env = evaluation.client_environment(config)
        else:
            launch_env = {
                **base_env,
                **spec["env"],
                "TMPDIR": str(work_scratch),
                "EVOLVE_CANDIDATE": str(candidate_dir),
                "EVOLVE_SCRATCH": str(work_scratch),
                "EVOLVE_TASK": str(frozen_task),
            }

        def started(record):
            with store.tx(
                "self_check_started", {"check": check_id, "packet": pid}
            ) as current:
                checks = dict(current["run"].get("self_checks") or {})
                checks[check_id] = {"owner": owner(), "process": record}
                current["run"]["self_checks"] = checks

        def tick():
            if cancel is not None and cancel.is_set():
                return True
            latest = store.read()
            if latest["run"]["status"] in {"stopping", "stopped", "sealed", "failed"}:
                return True
            pkt = latest["packets"].get(pid)
            return not pkt or pkt["state"] != "leased"

        try:
            proc_status, _ = evaluation.process(
                argv,
                launch_env,
                work_scratch,
                timeout_s,
                spec["limits"],
                logs_dir,
                tick,
                container=container,
                started=started,
                wrapped=bool(wrapped_runtime),
            )
            stdout = (
                (logs_dir / "stdout.log").read_bytes().decode("utf-8", errors="replace")
                if (logs_dir / "stdout.log").exists()
                else ""
            )
            stderr = (
                (logs_dir / "stderr.log").read_bytes().decode("utf-8", errors="replace")
                if (logs_dir / "stderr.log").exists()
                else ""
            )
        finally:
            try:
                with store.tx("self_check_finished", {"check": check_id}) as current:
                    checks = dict(current["run"].get("self_checks") or {})
                    if check_id in checks:
                        checks.pop(check_id, None)
                        current["run"]["self_checks"] = checks
            except Exception:
                pass
            evaluation.remove_owned_tree(candidate_dir)
            if (root / "task-view").exists():
                evaluation.remove_owned_tree(root / "task-view")
    if proc_status == "timeout":
        return {
            "packet": pid,
            "ok": False,
            "stage": "self_check",
            "reason": "self_check_timeout",
            "restored_outside_regions": restored,
            "exit_code": 124,
            "stdout": stdout[-16384:],
            "stderr": stderr[-16384:] or "self_check_timeout",
        }
    if proc_status == "killed":
        return {
            "packet": pid,
            "ok": False,
            "stage": "self_check",
            "reason": "self_check_cancelled",
            "restored_outside_regions": restored,
            "exit_code": 137,
            "stdout": stdout[-16384:],
            "stderr": stderr[-16384:] or "self_check_cancelled",
        }
    if proc_status != "ok":
        code = (
            int(proc_status.split(":", 1)[1]) if proc_status.startswith("exit:") else 1
        )
        detail = (stderr or stdout).strip()[-2000:]
        return {
            "packet": pid,
            "ok": False,
            "stage": "self_check",
            "reason": f"self_check_failed ({proc_status}): {detail}"
            if detail
            else f"self_check_failed ({proc_status})",
            "restored_outside_regions": restored,
            "exit_code": code,
            "stdout": stdout[-16384:],
            "stderr": stderr[-16384:],
        }
    return {
        "packet": pid,
        "ok": True,
        "stage": "ok",
        "reason": None,
        "restored_outside_regions": restored,
        "exit_code": 0,
        "stdout": stdout[-16384:],
        "stderr": stderr[-16384:],
    }


def _classify(reason: str) -> str:
    if reason.startswith("out_of_region"):
        return "out_of_region"
    if reason.startswith(("unsafe", "symlink")):
        return "unsafe_response"
    return "parse_failed"


def tell(
    store,
    pid,
    *,
    message=None,
    no_wait=False,
    usage_record=None,
    proposer=None,
    submission=None,
):
    """Submit, evaluate and commit. ``submission`` names an already published
    folder holding ``message`` as ``response.txt`` (a managed attempt's)."""
    with store.tx("leases_checked") as state:
        maintenance(state)
    state = store.read()
    if state["run"]["status"] in {"sealed", "failed"}:
        raise EvolveError("run_" + state["run"]["status"], 10)
    packet = state["packets"].get(pid)
    if not packet:
        raise EvolveError("unknown_packet", 11)
    if packet["outcome"] is not None:
        return {"id": pid, "outcome": packet["outcome"], "replayed": True}
    if packet["state"] == "submitted":
        raise EvolveError("in_progress", 9)
    config = state["run"]["config"]
    parent = candidate_files(store, packet["parents"][0])
    failure, child, summary, restored, extras = None, None, "", False, []
    raw_response = (
        {"response.txt": message if isinstance(message, bytes) else message.encode()}
        if message is not None
        else None
    )
    try:
        if message is not None:
            child, summary = responses.parse(message, parent)
        else:
            child, summary, extras = read_response(
                Path(packet["workspace"]),
                list(parent),
                config["candidate"]["max_bytes"],
            )
            raw_response = {"files/" + path: content for path, content in child.items()}
            raw_response["summary.md"] = summary.encode()
        child, restored = responses.apply(parent, child, config)
    except EvolveError as exc:
        failure, child = (_classify(exc.reason), exc.reason), None
    return _submit(
        store,
        pid,
        child,
        summary,
        restored=restored,
        no_wait=no_wait,
        failure=failure,
        usage_record=usage_record,
        proposer=proposer,
        extras=extras,
        raw_response=raw_response,
        submission=submission if message is not None else None,
    )


def fail(store, pid, reason):
    """Resolve a leased packet as ``error`` without a candidate (no proposal content)."""
    return _submit(store, pid, None, "", failure=("error", reason))


def _primary_seed(store):
    state = store.read()
    seeds = sorted(
        (c for c in state["candidates"].values() if c["origin"] == "seed"),
        key=lambda c: c["seq_created"],
    )
    return candidate_files(store, seeds[0]["id"])


def inject(store, source: Path, *, island=None, no_wait=False, note_file=None):
    with decisions(store):
        state = store.read()
        require_search(state)
        run = state["run"]
        selected_island = (
            run["issued"] % run["config"]["search"]["islands"]
            if island is None
            else island
        )
        if not 0 <= selected_island < run["config"]["search"]["islands"]:
            raise EvolveError("invalid_island", 2)
        pid = store.allocate("p")
        store.issue_packet(
            {
                "id": pid,
                "operator": "inject",
                "state": "submitted",
                "outcome": None,
                "island": selected_island,
                "parents": [],
                "created": timestamp(),
                "attempts": 0,
            }
        )
    if note_file:
        note_add(store, note_file, author="inject:" + pid)
    config = store.read()["run"]["config"]
    files, failure, restored = None, None, False
    try:
        files = read_tree(
            source,
            config["candidate"]["paths"],
            config["candidate"]["max_bytes"],
            exact=True,
        )[0]
        shared = (
            config["candidate"]["editable"] == "evolve-block"
            and config["candidate"]["protected"] == "shared"
        )
        # Injections keep the primary seed's protected bytes, like any proposal.
        reference = _primary_seed(store) if shared else files
        files, restored = responses.apply(reference, dict(files), config)
    except EvolveError as exc:
        files, failure = None, (_classify(exc.reason), exc.reason)
    return _submit(
        store,
        pid,
        files,
        "Injected candidate",
        restored=restored,
        no_wait=no_wait,
        origin="inject",
        failure=failure,
    )


def note_add(
    store,
    file: Path,
    *,
    author="operator",
    usage_record=None,
    attempt=None,
    attempts=None,
    research_step=False,
):
    from .projector import improvements

    content = file.read_bytes()
    if len(content) > 65536:
        raise EvolveError("note_too_large")
    content_text = text(content)
    # An auxiliary summary links the recorded attempt that wrote it; a research
    # note also links every attempt of its step.
    link = {"attempt": attempt} if attempt else {}
    if attempts:
        link["attempts"] = list(attempts)
    with decisions(store), publication(store):
        nid = store.allocate("n")
        row = {
            "schema": "universal-evolve/note/1",
            "id": nid,
            "sha256": hashlib.sha256(content).hexdigest(),
            "size": len(content),
            "author": author,
            "created": timestamp(),
            "content": content_text,
            **link,
        }
        event_data = {
            "note": nid,
            "sha256": row["sha256"],
            "size": len(content),
            "author": author,
            **link,
        }
        with store.tx("note_added", event_data) as state:
            if state["run"]["status"] in {"sealed", "failed"}:
                raise EvolveError("run_" + state["run"]["status"], 10)
            if len(state["notes"]) >= 1000:
                raise EvolveError("note_limit", 4)
            if research_step:
                research = state["run"]["config"]["search"].get("research")
                done = state["run"].get("research") or {}
                episode = improvements(state)
                if done.get("episode") == episode:
                    raise EvolveError("research_step_already_recorded", 4)
                step = done.get("steps", 0) + 1
                if research and done.get("steps", 0) >= research.get("max_steps", 2):
                    raise EvolveError("research_step_limit", 4)
                state["run"]["research"] = {
                    "steps": step,
                    "episode": episode,
                }
                row["research_step"] = step
                event_data["research_step"] = step
            state["notes"][nid] = row
            if usage_record:
                usage(state, [usage_record], {"note": nid})
    sync(store)
    return {k: v for k, v in row.items() if k != "content"}


def _verification(attempt, result):
    """What a candidate row keeps from a verify attempt; the rest is in final.json."""
    return {
        "attempt": attempt,
        "outcome": result["outcome"],
        "outcome_reason": result.get("outcome_reason"),
        "valid": result["valid"],
        "score": result["score"],
        "fitness": result["fitness"],
    }


def evaluate_claim(store, key):
    state = store.read()
    claim = state["claims"][key]
    if claim.get("reclaiming"):
        raise EvolveError("claim_reclaiming", 9)
    fence = store.acquire(key)
    if fence is None:
        return
    state = store.read()
    config, run = state["run"]["config"], state["run"]
    final = claim["final_attempt"]
    candidate_id = claim["candidate"]
    task = Path(run["task_dir"])
    if final:
        task = (task / config["final"]["dir"]).resolve()
    expected_identity = (
        state["finals"][final]["final_identity"]
        if final
        else run["evaluation_identity"]
    )
    files = candidate_files(store, candidate_id)
    interval = min(10, duration(config["evaluation"]["claim_ttl"]) / 3)
    last_heartbeat = time.monotonic()

    def tick():
        nonlocal last_heartbeat
        if time.monotonic() - last_heartbeat >= interval:
            cancel = store.heartbeat(key, fence)
            last_heartbeat = time.monotonic()
            return cancel
        # Stops need not wait for the next heartbeat; one row is cheap to read.
        current = store.claim_row(key)
        if not current or current["fence"] != fence or current["state"] != "claimed":
            raise FenceLost()
        return current.get("cancel_requested", False)

    def execute(stage, repeat, retry):
        if (store.claim_row(key) or {}).get("budget_exhausted"):
            return {
                "outcome": "error",
                "outcome_reason": "retry_budget_exhausted",
                "result": {},
            }
        try:
            current_identity = evaluation.evaluation_identity(
                config, task, final=bool(final), cache=store
            )
        except (EvolveError, OSError):
            current_identity = None
        if current_identity != expected_identity:
            with store.tx(
                "identity_mismatch", {"reason": "evaluation_identity_changed"}
            ) as current:
                request_stop(current, "evaluation_identity_changed")
                for pending_key, pending in view(current["claims"]):
                    if not pending["final_attempt"] and pending["state"] == "claimed":
                        current["claims"][pending_key]["cancel_requested"] = True
            raise EvolveError("evaluation_identity_changed", 6)
        try:
            lid = None
            while lid is None:
                if tick():
                    return {
                        "outcome": "cancelled",
                        "outcome_reason": "stop_or_reclaim",
                        "result": {},
                    }
                lid = store.start_launch(key, fence, stage, repeat, retry)
                if lid is None:
                    time.sleep(0.05)
        except EvolveError as exc:
            if exc.code == 4:
                return {
                    "outcome": "error",
                    "outcome_reason": "final_budget_exhausted"
                    if final
                    else "retry_budget_exhausted",
                    "result": {},
                }
            if exc.code == 10:
                return {
                    "outcome": "cancelled",
                    "outcome_reason": str(exc),
                    "result": {},
                }
            raise

        def started(process):
            with store.tx("launch_process_started", {"launch": lid}) as current:
                store.fence(current, key, fence)
                current["launches"][lid]["process"] = process

        temporary = store.path / "launches" / (lid + ".tmp")
        temporary.parent.mkdir(exist_ok=True)
        result = evaluation.launch(
            config,
            task,
            files,
            temporary,
            stage=stage,
            repeat=repeat,
            seed=evaluation.evaluation_seed(
                run["rng_seed"], candidate_id, stage, repeat
            ),
            run_id=run["id"],
            lid=lid,
            tick=tick,
            started=started,
            final=bool(final),
        )
        with publication(store):
            evaluation.publish_launch(temporary, store.path / "launches" / lid)
            store.finish_launch(
                key,
                fence,
                lid,
                {**result, "final_attempt": final, "content_present": True},
            )
        return {**result, "id": lid}

    plan_config = clone(config)
    if final:
        plan_config["evaluate"] = config["final"]
    identity_changed = False
    promotions = []
    try:

        def promotion(stage, score):
            # Recorded with the snapshot seq, so a replay recomputes it.
            snapshot, seq = store.snapshot()
            decision = {
                **techniques.promotion(snapshot, candidate_id, stage, score, config),
                "state_seq": seq,
            }
            with store.tx("promotion_decided", {"candidate": candidate_id, **decision}):
                pass
            promotions.append(decision)
            return decision["promoted"]

        result = evaluation.plan(
            plan_config,
            execute,
            promote=promotion
            if not final and "promote" in plan_config["evaluate"]
            else None,
        )
        if promotions:
            result["promotion"] = promotions[-1]
        if promotions and not promotions[-1]["promoted"]:
            # The last stage never ran: no empty stage entry, and no repair.
            skipped, screen = promotions[-1]["stage"], promotions[-1]["screen_stage"]
            result.update(
                outcome_reason="not_promoted",
                screened_at=screen,
                stages=[s for s in result["stages"] if s["stage"] != skipped],
                feedback=f"Not promoted to stage {skipped}: its {screen} score is "
                f"outside its island's top {promotions[-1]['top_k']}.\n"
                + result["feedback"].removeprefix(
                    f"Screened out at stage {skipped}.\n"
                ),
            )
    except EvolveError as exc:
        if isinstance(exc, FenceLost):
            raise
        if exc.code != 6:
            raise
        result = {
            "outcome": "cancelled",
            "outcome_reason": str(exc),
            "valid": False,
            "score": None,
            "fitness": None,
            "metrics": {},
            "stages": [],
        }
        identity_changed = True
    with store.tx(
        "final_candidate_outcome" if final else "candidate_outcome",
        {"candidate": candidate_id},
    ) as current:
        store.release_claim(current, key, fence)
        physical = [row for row in values(current["launches"]) if row["claim"] == key]
        result["eval_launches"] = len(physical)
        result["eval_seconds"] = (
            sum(row["seconds"] for row in physical)
            if all("seconds" in row for row in physical)
            else None
        )
        if final:
            attempt = current["finals"][final]
            for entry in attempt["candidates"]:
                if entry["id"] == candidate_id:
                    entry["final"] = {
                        **result,
                        "launches": [launch["id"] for launch in physical],
                    }
                    if (
                        result["outcome"] == "error"
                        and result.get("outcome_reason") == "final_budget_exhausted"
                    ):
                        entry["final"]["outcome"] = "budget_exhausted"
            if attempt["kind"] == "verify":
                current["candidates"][candidate_id]["verified"] = _verification(
                    final, result
                )
                for product_key, product in view(current["products"]):
                    if product["best"]["candidate"] == candidate_id:
                        current["products"][product_key]["verified"] = final
        else:
            candidate = current["candidates"][candidate_id]
            candidate.update(result)
            if current["run"]["config"]["search"].get("repair", {}).get("immediate"):
                # Fresh until the next issuance (techniques.fresh_failure).
                candidate["resolved_issued"] = current["run"]["issued"]
            if candidate["fitness"] is not None:
                fingerprint = candidate.get("fingerprint")
                if fingerprint:
                    previous = [
                        c
                        for c in values(current["candidates"])
                        if c["id"] != candidate["id"]
                        and c.get("fitness") is not None
                        and c.get("fingerprint") == fingerprint
                    ]
                    if previous:
                        candidate["functional_duplicate_of"] = min(
                            previous, key=lambda c: c["seq_created"]
                        )["id"]
                selection.admit(current, candidate)
                objectives.update_front(current)
            record_products(current, candidate)
            if candidate["packet"]:
                packet = current["packets"][candidate["packet"]]
                packet["improved_best"] = candidate.get("improved_best", False)
                packet_outcome(
                    current,
                    packet,
                    candidate["outcome"],
                    candidate.get("outcome_reason"),
                )
                techniques.reward(current, packet)
            target = config["task"].get("target")
            if (
                target is not None
                and candidate["fitness"] is not None
                and (
                    candidate["score"] >= target
                    if objectives.direction(config) == "maximize"
                    else candidate["score"] <= target
                )
            ):
                request_drain(current, "target")
        maintenance(current)
    sync(store)
    if identity_changed:
        raise EvolveError("evaluation_identity_changed", 6)
    return result


def evaluate_pending(store, *, orphaned_only=False):
    """Evaluate claims nobody owns: deferred tells, and those a crash left behind."""
    processed = []
    for key, claim in list(store.read()["claims"].items()):
        if claim["state"] != "claimed" or claim.get("owner") or claim.get("reclaiming"):
            continue
        if orphaned_only and not claim.get("orphaned"):
            continue
        try:
            evaluate_claim(store, key)
            processed.append(key)
        except EvolveError as exc:
            if exc.code != 9:
                raise
    return processed


def record_products(state, candidate):
    run = state["run"]
    ranking = run["config"]["evaluate"]["stages"][-1]
    for launch in values(state["launches"]):
        if (
            launch["candidate"] != candidate["id"]
            or launch["stage"] != ranking
            or launch["outcome"] != "ok-valid"
            or launch["final_attempt"]
        ):
            continue
        for product in launch.get("result", {}).get("products", []):
            key = product["key"]
            producer = {
                "candidate": candidate["id"],
                "launch": launch["id"],
                "score": product.get("score"),
                "data": product.get("data"),
                "artifact": product.get("artifact"),
            }
            if key not in state["products"]:
                state["products"][key] = {
                    "key": key,
                    "best": producer,
                    "producers": 1,
                    "producer_ids": [candidate["id"]],
                    "first_seen": candidate["id"],
                    "verified": None,
                }
                emit(state, "product_recorded", {"key": key, **producer})
            else:
                row = state["products"][key]
                if candidate["id"] not in row["producer_ids"]:
                    row["producer_ids"].append(candidate["id"])
                    row["producers"] += 1
                score, old = producer["score"], row["best"]["score"]
                older_tie = (
                    score == old
                    and candidate["seq_created"]
                    < state["candidates"][row["best"]["candidate"]]["seq_created"]
                )
                if older_tie or (
                    score is not None
                    and (
                        old is None
                        or (
                            score > old
                            if run["config"]["task"]["objective"] == "maximize"
                            else score < old
                        )
                    )
                ):
                    row["best"] = producer
                    row["verified"] = None
                    emit(state, "product_recorded", {"key": key, **producer})


def work(store):
    state = store.read()
    if state["run"]["status"] in {"sealed", "failed"}:
        raise EvolveError("run_" + state["run"]["status"], 10)
    if state["run"]["status"] == "created":
        # Complete interrupted seed publication using the frozen bytes, never
        # reread mutable source seeds on restart.
        config = state["run"]["config"]
        while True:
            state = store.read()
            index = sum(c["origin"] == "seed" for c in state["candidates"].values())
            if index >= state["run"]["expected_seeds"]:
                break
            files = read_tree(
                store.path / "task" / "seeds" / str(index),
                config["candidate"]["paths"],
                config["candidate"]["max_bytes"],
            )[0]
            _create_seed(store, index, files)
    processed = evaluate_pending(store)
    state = store.read()
    if state["run"]["status"] == "created" and all(
        c["outcome"] is not None for c in state["candidates"].values()
    ):
        with store.tx("seed_evaluated") as current:
            _seeds_finished(current)
    sync(store)
    return {"processed": processed}


def stop(store):
    with store.tx("operator_stop", {"reason": "operator"}) as state:
        if state["run"]["status"] not in {"active", "draining", "stopping"}:
            raise EvolveError("invalid_run_state", 10)
        request_stop(state, "operator")
        maintenance(state)
    sync(store)
    return status(store)


def extend(store, limits: dict):
    with store.tx("budget_extended", {"limits": limits}) as state:
        extend_limits(state, limits)
    sync(store)
    return status(store)
