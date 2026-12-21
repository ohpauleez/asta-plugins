import tempfile
import time
from pathlib import Path

from . import config as configuration
from . import evaluation, responses
from .errors import EvolveError
from .formats import atomic_write, dumps, identity, read_tree, run_id


def protected(root: Path, config: dict, files: dict) -> tuple[dict, bool]:
    """Apply the task's protected-region rule against the primary seed, as ``tell`` does.

    Returns the files to evaluate and whether anything was restored; raises
    ``EvolveError`` (``out_of_region``) when ``search.outside_edits = "reject"``.
    """
    seed = read_tree(
        root / config["candidate"]["root"],
        config["candidate"]["paths"],
        config["candidate"]["max_bytes"],
    )[0]
    return responses.apply(seed, dict(files), config)


def eval_once(
    task,
    candidate,
    destination: Path,
    *,
    overrides=(),
    max_launches=1000,
    counter=None,
    protect=False,
    expect_identity=None,
    rng_seed=0,
    candidate_id="c-000001",
):
    """The full development plan for one candidate, without a run.

    With ``protect``, edits outside the editable regions are restored (or the
    candidate is rejected) as for a proposal. With ``expect_identity``, a changed
    evaluator refuses with exit 6 instead of scoring under a different identity.
    """
    root, config = configuration.load(task, overrides)
    # Placeholders become subprocess arguments under a different cwd. Relative
    # output paths would otherwise be resolved twice inside scratch/.
    destination = destination.expanduser().resolve()
    evaluation.preflight(config)
    files = read_tree(
        candidate, config["candidate"]["paths"], config["candidate"]["max_bytes"]
    )[0]
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise EvolveError("evaluation_output_not_empty")
    cache = evaluation.DictCache()
    baseline = evaluation.evaluation_identity(config, root, cache=cache)
    if expect_identity is not None and baseline != expect_identity:
        raise EvolveError("evaluation_identity_changed", 6)
    restored = False
    if protect:
        try:
            files, restored = protected(root, config, files)
        except EvolveError as exc:
            result = {
                "schema": "universal-evolve/evaluation/1",
                "outcome": "out_of_region",
                "outcome_reason": exc.reason,
                "valid": False,
                "score": None,
                "fitness": None,
                "metrics": {},
                "private": {},
                "gates": {},
                "feedback": "Edits outside the editable regions are not allowed.",
                "instances": None,
                "stages": [],
                "eval_launches": 0,
                "eval_seconds": 0,
                "evaluation_identity": baseline,
                "candidate_identity": identity(files),
                "restored": False,
            }
            atomic_write(destination / "evaluation.json", dumps(result) + "\n")
            return result
    count = counter if counter is not None else [0]
    rid = run_id()

    def execute(stage, repeat, retry):
        if count[0] >= max_launches:
            raise EvolveError("validation_launch_limit", 4)
        if evaluation.evaluation_identity(config, root, cache=cache) != baseline:
            raise EvolveError("evaluation_identity_changed", 6)
        count[0] += 1
        lid = f"l-{count[0]:06d}"
        result = evaluation.launch(
            config,
            root,
            files,
            destination / lid,
            stage=stage,
            repeat=repeat,
            seed=evaluation.evaluation_seed(rng_seed, candidate_id, stage, repeat),
            run_id=rid,
            lid=lid,
        )
        return {**result, "id": lid}

    result = evaluation.plan(config, execute)
    result.update(
        schema="universal-evolve/evaluation/1",
        evaluation_identity=baseline,
        candidate_identity=identity(files),
        evaluation_seed_basis={"rng_seed": rng_seed, "candidate_id": candidate_id},
        restored=restored,
        integrity=("split" if "execute" in config["evaluate"] else "single")
        + "/"
        + config["evaluation"]["profile"],
    )
    atomic_write(destination / "evaluation.json", dumps(result) + "\n")
    return result


def worse_than_seed(result, baseline) -> bool:
    """A control passes when it is not ranked for its own sake, or ranks below the seed.

    ``invalid`` and ``screened_out`` are rejections by the evaluator. ``error``,
    ``timeout`` and ``cancelled`` show a broken evaluator or harness instead.
    """
    if result["outcome"] in {"invalid", "screened_out"}:
        return True
    return bool(
        result["valid"]
        and baseline["valid"]
        and result["fitness"] < baseline["fitness"]
    )


def final_checks(root: Path, config: dict) -> list[dict]:
    """Check the [final] configuration without running it (no hidden result leaks)."""
    if "final" not in config:
        return []
    spec = config["final"]
    final_root = (root / spec["dir"]).resolve()
    check = {"kind": "final_configuration", "passed": True}
    try:
        if not final_root.is_dir():
            raise EvolveError("final_directory_missing")
        inputs = configuration.input_files(final_root, spec["inputs"])
        if set(configuration.input_files(final_root, spec["execute_inputs"])) - set(
            inputs
        ):
            raise EvolveError("final_execute_inputs_must_be_final_inputs")
        for key in ("command", "execute", "score"):
            if key in spec:
                evaluation.fingerprint(config, spec, key)
        check["cpu_seconds"] = spec["limits"]["cpu_seconds"]
    except EvolveError as exc:
        check.update(passed=False, reason=exc.reason)
    return [check]


def _check_seed_regions(root: Path, config: dict, roots: list[Path]) -> list[dict]:
    """Verify seed marker structure and shared protected bytes, as ``start`` does."""
    candidate = config["candidate"]
    seeds = []
    checks = []
    for index, seed_dir in enumerate(roots):
        try:
            files = read_tree(seed_dir, candidate["paths"], candidate["max_bytes"])[0]
            responses.apply(files, dict(files), config)
            seeds.append((index, files))
        except EvolveError as exc:
            checks.append(
                {
                    "kind": "seed_regions",
                    "seed": index,
                    "passed": False,
                    "reason": exc.reason,
                }
            )
    if (
        seeds
        and seeds[0][0] == 0
        and candidate["editable"] == "evolve-block"
        and candidate["protected"] == "shared"
    ):
        strict = {**config, "search": {**config["search"], "outside_edits": "reject"}}
        primary = seeds[0][1]
        for index, files in seeds[1:]:
            try:
                responses.apply(primary, dict(files), strict)
            except EvolveError as exc:
                checks.append(
                    {
                        "kind": "seed_regions",
                        "seed": index,
                        "passed": False,
                        "reason": f"seed_protected_regions_differ: seed {index}: {exc.reason}",
                    }
                )
    return checks or [{"kind": "seed_regions", "passed": True}]


def validate(
    task,
    *,
    negatives=(),
    traps=(),
    repeats=1,
    max_launches=100,
    overrides=(),
    adversarial=False,
):
    root, config = configuration.load(task, overrides)
    checks, scores = [], []
    counter, start = [0], time.monotonic()
    if repeats < 1:
        raise EvolveError("repeats_must_be_positive", 2)
    with tempfile.TemporaryDirectory(prefix="ue-validate-") as temporary:
        directory = Path(temporary)
        roots = [
            root / config["candidate"]["root"],
            *(root / p for p in config["candidate"]["seeds"]),
        ]
        checks.extend(_check_seed_regions(root, config, roots))
        baseline = None
        for index, candidate in enumerate(roots):
            for repetition in range(repeats):
                result = eval_once(
                    task,
                    candidate,
                    directory / f"seed-{index}-{repetition}",
                    overrides=overrides,
                    max_launches=max_launches,
                    counter=counter,
                )
                checks.append(
                    {
                        "kind": "seed",
                        "seed": index,
                        "repeat": repetition,
                        "passed": result["valid"],
                        "result": result,
                    }
                )
                if index == 0:
                    baseline = result
                    if result["score"] is not None:
                        scores.append(result["score"])
        for kind, label, candidate in [("negative", str(p), p) for p in negatives] + [
            ("trap", label, p) for label, p in traps
        ]:
            result = eval_once(
                task,
                candidate,
                directory / f"control-{len(checks)}",
                overrides=overrides,
                max_launches=max_launches,
                counter=counter,
            )
            checks.append(
                {
                    "kind": kind,
                    "label": label,
                    "passed": worse_than_seed(result, baseline),
                    "result": result,
                }
            )
        checks += final_checks(root, config)
        if adversarial:
            from . import adversarial as attacks

            def evaluate(candidate, output):
                return eval_once(
                    task,
                    candidate,
                    output,
                    overrides=overrides,
                    max_launches=max_launches,
                    counter=counter,
                )

            checks += attacks.run(task, root, config, directory, evaluate)
    record = {
        "schema": "universal-evolve/validation/1",
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "launches": counter[0],
        "seconds": time.monotonic() - start,
        "determinism_spread": max(scores) - min(scores) if scores else None,
        "profile": config["evaluation"]["profile"],
    }
    if not record["passed"]:
        record.update(code=3, reason="validation_failed")
    atomic_write(root / configuration.VALIDATION_FILE, dumps(record) + "\n")
    return record
