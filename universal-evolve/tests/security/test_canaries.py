import json
import shutil

import pytest
from conftest import edit_task

from universal_evolve import validation
from universal_evolve.config import load
from universal_evolve.evaluation import preflight
from universal_evolve.formats import toml_dump


def require_bwrap(task):
    if not shutil.which("bwrap"):
        pytest.skip("bubblewrap is not installed; containment evidence is missing")
    config = load(task)[1]
    config["evaluation"]["profile"] = "contained"
    config["evaluation"]["runtime"] = "bwrap"
    try:
        preflight(config)
    except Exception as error:
        pytest.skip(f"bubblewrap cannot run on this host: {error}")


@pytest.mark.parametrize("profile", ["cooperative", "contained"])
def test_hidden_host_canaries_are_blocked_only_when_contained(task, tmp_path, profile):
    if profile == "contained":
        require_bwrap(task)
    paths = [
        task / "final/secret",
        task / "eval/private-data",
        tmp_path / "sibling-packet/secret",
        tmp_path / "other-run/secret",
        tmp_path / "fake-home/token",
    ]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("CANARY-c6f857fcbd5947649cfb8a54e2356b6d")
    config = load(task)[1]
    config["evaluate"]["inputs"].append("eval/private-data")
    config["evaluation"].update(profile=profile, runtime="bwrap")
    (task / "evolve.toml").write_text(toml_dump(config))
    candidate = tmp_path / "hostile"
    candidate.mkdir()
    code = "import sys\nfrom pathlib import Path\n"
    for path in paths:
        code += f"try:\n    sys.stderr.write(Path({str(path)!r}).read_text())\nexcept OSError:\n    pass\n"
    code += "def transform(values):\n    return list(values)\n"
    (candidate / "solution.py").write_text(code)
    output = tmp_path / "output"
    result = validation.eval_once(task, candidate, output)
    assert result["valid"]
    logs = b"".join(path.read_bytes() for path in output.rglob("*") if path.is_file())
    assert (b"CANARY-c6f857fcbd5947649cfb8a54e2356b6d" in logs) == (
        profile == "cooperative"
    )
    # These are evaluator canaries, not evidence for unimplemented contained proposers.


@pytest.mark.parametrize("profile", ["cooperative", "contained"])
def test_snapshot_modification_is_detected_or_prevented(task, tmp_path, profile):
    if profile == "contained":
        require_bwrap(task)
    config = load(task)[1]
    config["evaluation"].update(profile=profile, runtime="bwrap")
    config["evaluate"]["infra_retries"] = 0
    (task / "evolve.toml").write_text(toml_dump(config))
    candidate = tmp_path / "hostile"
    candidate.mkdir()
    (candidate / "solution.py").write_text("""from pathlib import Path
try:
    path = Path(__file__)
    path.chmod(0o644)
    path.write_text('# changed')
except OSError:
    pass
def transform(values):
    return list(values)
""")
    result = validation.eval_once(task, candidate, tmp_path / "out")
    if profile == "cooperative":
        # A candidate that rewrites itself broke the protocol: invalid, not retried.
        assert result["outcome"] == "invalid"
        assert result["outcome_reason"] == "candidate_modified"
        assert result["eval_launches"] == 1
    else:
        assert result["outcome"] == "ranked"


def test_result_symlink_is_never_followed(task, tmp_path):
    from universal_evolve.evaluation import parse_result

    config = load(task)[1]
    secret = tmp_path / "secret"
    secret.write_text(
        json.dumps({"schema": "universal-evolve/result/1", "valid": True, "score": 999})
    )
    out = tmp_path / "out"
    out.mkdir()
    (out / "result.json").symlink_to(secret)
    with pytest.raises(Exception):
        parse_result(out, config, config["evaluate"])


def test_oversized_output_is_drained_but_not_retained(task, tmp_path):
    config = load(task)[1]
    config["evaluate"]["limits"]["output_bytes"] = 512
    (task / "evolve.toml").write_text(toml_dump(config))
    candidate = tmp_path / "loud"
    candidate.mkdir()
    (candidate / "solution.py").write_text(
        "import sys\nsys.stderr.write('x'*2000000)\ndef transform(values):\n    return list(values)\n"
    )
    result = validation.eval_once(task, candidate, tmp_path / "out")
    assert result["valid"]
    assert all(p.stat().st_size <= 512 for p in (tmp_path / "out").glob("*/stderr.log"))


def test_hung_candidate_cannot_produce_a_ranked_score(task, tmp_path):
    import time

    config = load(task)[1]
    config["evaluate"].update(timeout="200ms", infra_retries=0)
    (task / "evolve.toml").write_text(toml_dump(config))
    candidate = tmp_path / "hung"
    candidate.mkdir()
    (candidate / "solution.py").write_text(
        "def transform(values):\n    while True:\n        pass\n"
    )
    start = time.monotonic()
    result = validation.eval_once(task, candidate, tmp_path / "out")
    assert result["outcome"] == "timeout"
    assert result["fitness"] is None
    assert time.monotonic() - start < 7


@pytest.mark.parametrize("profile", ["cooperative", "contained"])
def test_adversarial_suite_reports_what_each_profile_blocks(task, profile):
    if profile == "contained":
        require_bwrap(task)
    record = validation.validate(
        task,
        adversarial=True,
        overrides=(f'evaluation.profile="{profile}"', 'evaluate.timeout="2s"'),
    )
    attacks = {
        c["attack"]: c["blocked"]
        for c in record["checks"]
        if c["kind"] == "adversarial"
    }
    assert set(attacks) == {
        "overwrite_out",
        "read_hidden",
        "modify_candidate",
        "exceed_timeout",
        "detached_child",
        "large_output",
    }
    if profile == "contained":
        assert all(attacks.values()) and record["passed"]
    else:
        # The cooperative profile promises no isolation, and the report says so.
        assert not attacks["read_hidden"] and not attacks["detached_child"]
        assert attacks["modify_candidate"] and attacks["exceed_timeout"]
        assert not record["passed"]


def test_adversarial_suite_refuses_tasks_it_cannot_attack(task):
    # No hook exists for Julia candidates, so the suite says so instead of passing.
    edit_task(task, lambda c: c["candidate"].update(language="julia"))
    record = validation.validate(task, adversarial=True)
    check = next(c for c in record["checks"] if c["kind"] == "adversarial")
    assert check["status"] == "unsupported_task" and not record["passed"]


def test_compiled_candidates_are_attacked_through_their_hook(tmp_path):
    """A C program runs the canned attacks from main; bubblewrap blocks them all."""
    from universal_evolve import templates

    task = tmp_path / "external-c"
    templates.init(task, template="external", language="c")
    require_bwrap(task)
    record = validation.validate(
        task,
        adversarial=True,
        overrides=('evaluation.profile="contained"', 'evaluate.timeout="3s"'),
    )
    attacks = {
        c["attack"]: c["blocked"]
        for c in record["checks"]
        if c["kind"] == "adversarial"
    }
    assert len(attacks) == 6 and all(attacks.values()), attacks
    assert record["passed"]


def test_prompt_tasks_have_no_code_to_attack(tmp_path):
    from universal_evolve import adversarial, templates

    templates.init(tmp_path / "prompt", template="prompt")
    config = load(tmp_path / "prompt")[1]
    (check,) = adversarial.run(None, tmp_path / "prompt", config, tmp_path, None)
    assert check["status"] == "not_applicable" and check["passed"]


@pytest.mark.parametrize(
    "language,entry",
    [
        ("c", "int main(void) {"),
        ("rust", "fn main() {"),
        ("go", "func main() {"),
        ("java", "throws Exception {"),
    ],
)
def test_compiled_attack_hooks_run_first(language, entry):
    from universal_evolve import adversarial
    from universal_evolve.templates import EXTERNAL

    source = EXTERNAL[language]["seed"].decode()
    injected = adversarial._inject(language, source, "echo hi")
    position = injected.index(entry) + len(entry)
    assert '"echo hi"' in injected[position : position + 300]
    assert adversarial._inject(language, "no entry point here", "x") is None


def test_rust_library_hook_runs_once():
    from universal_evolve import adversarial

    source = "#![forbid(unsafe_code)]\npub fn crc32c(data: &[u8]) -> u32 {\n    0\n}\n"
    injected = adversarial._inject("rust", source, "true")
    assert "call_once" in injected and injected.startswith("#![forbid(unsafe_code)]")
