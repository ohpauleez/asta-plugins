"""Initial-readiness cleanup contracts; no real models or Claude processes."""

import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest
from click.testing import CliRunner

from universal_evolve import (
    config,
    defaults,
    engine,
    headless_runtime,
    schemas,
    validation,
)
from universal_evolve.cli import cli
from universal_evolve.reference_pins import pins, requirements

ROOT = Path(__file__).resolve().parents[1]
FAKE = ROOT / "tests/fakes/headless"


def test_defaults_are_isolated_and_schema_annotations_agree(task):
    _, first = config.load(task)
    first["search"]["operators"]["diff"] = 99
    first["evaluate"]["stages"].append("oops")
    _, second = config.load(task)
    assert second["search"]["operators"] == defaults.SEARCH["operators"]
    assert second["evaluate"]["stages"] == defaults.EVALUATOR["stages"]
    for section, values in (
        ("evaluate", defaults.EVALUATOR),
        ("search", defaults.SEARCH),
        ("budget", defaults.BUDGET),
    ):
        for name, value in values.items():
            assert (
                schemas.schema("task")["properties"][section]["properties"][name][
                    "default"
                ]
                == value
            )


def test_xdg_work_root_and_explicit_override(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    assert defaults.work_directory() == tmp_path / "cache/universal-evolve/work"
    monkeypatch.delenv("XDG_CACHE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert defaults.work_directory() == tmp_path / "home/.cache/universal-evolve/work"


def test_evaluation_budget_covers_plan_retries_seeds_and_self_checks(task):
    _, c = config.load(task)
    c["evaluate"].update(stages=["quick", "main"], repeats=3, infra_retries=2)
    c["candidate"]["seeds"] = ["other"]
    c["search"]["init"] = {"diverse_seeds": True, "count": 4}
    assert config.evaluation_budget(c, 10) == 16 * 2 * 3 * 3
    c["evaluate"]["self_check"] = {"command": ["check"]}
    assert config.evaluation_budget(c, 10) == 16 * 2 * 3 * 3


def test_multi_file_message_contract_lists_all_paths(task, tmp_path):
    import tomllib

    from universal_evolve.formats import toml_dump

    raw = tomllib.loads((task / "evolve.toml").read_text())
    raw["candidate"].update(kind="files", paths=["solution.py", "helper.py"])
    (task / "seed/helper.py").write_text(
        "# EVOLVE-BLOCK-START\nx = 1\n# EVOLVE-BLOCK-END\n"
    )
    (task / "evolve.toml").write_text(toml_dump(raw))
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    from universal_evolve.recovery import open_run

    with closing(open_run(Path(result["run"]))) as store:
        packet = engine.ask(store, mode="message")
        text = (Path(packet["workspace"]) / "packet.md").read_text()
        response = json.loads(
            text.split("Return only JSON: ")[1].split(". Include every")[0]
        )
        assert [f["path"] for f in response["files"]] == raw["candidate"]["paths"]


def test_prepare_default_and_explicit_judge(tmp_path):
    for name, extra, model, effort in (
        ("default", [], defaults.JUDGE_MODEL, ""),
        (
            "override",
            [
                "--judge-model",
                "github-copilot/test",
                "--judge-effort",
                "minimal",
                "--judge-timeout",
                "10s",
            ],
            "github-copilot/test",
            "minimal",
        ),
    ):
        output = tmp_path / name
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/prepare-phase3.py"),
                str(output),
                "--headless",
                str(FAKE),
                *extra,
            ],
            check=True,
            capture_output=True,
        )
        rubric = json.loads((output / "judge-check/eval/rubric.json").read_text())
        assert rubric["model"] == model and rubric["effort"] == effort
        assert not rubric["authorize"]
        from universal_evolve import judge
        from universal_evolve.formats import duration

        _, c = config.load(output / "judge-check")
        assert duration(c["evaluate"]["score_timeout"]) == judge.phase_seconds(rubric)


def test_prepare_refuses_invalid_choice_before_creating_output(tmp_path):
    output = tmp_path / "invalid"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/prepare-phase3.py"),
            str(output),
            "--headless",
            str(FAKE),
            "--judge-model",
            "",
        ],
        capture_output=True,
    )
    assert result.returncode and not output.exists()


def test_controlled_eval_once_seed_basis_preserves_default(task, tmp_path):
    a = validation.eval_once(task, task / "seed", tmp_path / "a")
    b = validation.eval_once(
        task, task / "seed", tmp_path / "b", rng_seed=0, candidate_id="c-000001"
    )
    assert a["score"] == b["score"]
    assert a["evaluation_identity"] == b["evaluation_identity"]
    assert a["evaluation_seed_basis"] == {"rng_seed": 0, "candidate_id": "c-000001"}
    result = CliRunner().invoke(
        cli,
        [
            "eval-once",
            str(task),
            str(task / "seed"),
            "--out",
            str(tmp_path / "c"),
            "--rng-seed",
            "42",
            "--candidate-id",
            "c-000009",
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["evaluation_seed_basis"]["rng_seed"] == 42


def test_relative_eval_once_output_is_resolved_before_launch(
    task, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    r = validation.eval_once(task, task / "seed", Path("relative-output"))
    assert r["valid"], r
    assert (tmp_path / "relative-output/evaluation.json").exists()


def test_pins_are_bundled_and_immutable():
    for p in pins().values():
        assert len(p["revision"]) == 40
    assert len(requirements()) == 2
    assert headless_runtime.parse_sdk_pin(["unrelated"]) == {
        "repository": None,
        "revision": None,
    }


def test_doctor_uses_authoritative_reference_pins():
    result = CliRunner().invoke(cli, ["doctor"])
    assert result.exit_code == 0, result.output
    r = json.loads(result.output)
    assert r["reference_pins"] == pins()
    assert r["phase"] == 3 and r["phase_acceptance"] == "pending"
    assert r["openevolve"]["pinned_commit"] == pins()["openevolve"]["revision"]


def test_install_patch_is_exact_and_audit_versions_are_locked(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "installer", ROOT / "scripts/install-headless.py"
    )
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    source = ROOT / "src/universal_evolve"
    manifest = json.loads((source / "headless-patch.json").read_text())
    (tmp_path / "src").mkdir()
    (tmp_path / "src/check.ts").write_text(manifest["source_replacements"][0]["old"])
    (tmp_path / "package.json").write_text(
        '{"dependencies":{"zod":"^4.2.0"},"overrides":{"uuid":"^14.0.0"}}'
    )
    installer.apply_patch(tmp_path)
    assert "HEADLESS_CHECK_AGENTS" in (tmp_path / "src/check.ts").read_text()
    with pytest.raises(SystemExit, match="exactly once"):
        installer.apply_patch(tmp_path)
    lock = json.loads((source / "headless-lock.json").read_text())["packages"]
    for name, version in {**manifest["overrides"], **manifest["dependencies"]}.items():
        if not version.startswith("$"):
            assert lock["node_modules/" + name]["version"] == version


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGKILL])
def test_authentication_staging_cleans_after_abrupt_owner_death(tmp_path, signum):
    home, work = tmp_path / "host", tmp_path / "work"
    work.mkdir()
    auth = home / ".local/share/opencode/auth.json"
    auth.parent.mkdir(parents=True)
    auth.write_text("authentication-canary")
    db = auth.with_name("opencode.db")
    db.write_text("database-must-not-be-copied")
    code = f"""
import json, time
from pathlib import Path
from universal_evolve.proposers import headless
invocation = headless.plan({{'agent':'opencode','profile':'contained'}})
with headless.contained_environment(invocation, Path({str(work)!r}), {{'HOME':{str(home)!r}}}) as env:
    print(json.dumps(env), flush=True)
    time.sleep(120)
"""
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        line = process.stdout.readline()
        assert line
        staged = Path(json.loads(line)["HOME"])
        assert (
            staged / ".local/share/opencode/auth.json"
        ).read_text() == "authentication-canary"
        assert not (staged / ".local/share/opencode/opencode.db").exists()
        os.killpg(process.pid, signum)
        process.wait(timeout=10)
        deadline = time.monotonic() + 10
        while staged.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not staged.exists()
        assert auth.exists() and db.exists()
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()


def test_opencode_only_ci_does_not_install_claude():
    package = json.loads((ROOT.parent / "ci-tools/opencode/package.json").read_text())
    assert set(package["dependencies"]) == {"@opencode/cli"}
    workflow = (ROOT.parent / ".github/workflows/evolve.yml").read_text()
    assert "install-ci-clis.sh --opencode-only" in workflow
    assert "reference-requirements.py" in workflow


def test_extra_judge_response_keys_cannot_change_ranking(monkeypatch):
    from universal_evolve import judge

    monkeypatch.setattr(
        judge,
        "call",
        lambda *args, **kwargs: (
            {
                "acceptable": True,
                "simplicity": 1,
                "feedback": "ok",
                "extra": "not allowed",
            },
            {"schema": "universal-evolve/usage/1", "usage_status": "not_applicable"},
        ),
    )
    r = judge.assess({"rubric": "trusted"}, "untrusted")
    assert r["gates"]["judge_acceptable"]
    assert r["metrics"] == {"judge_simplicity": 1}
    assert "score" not in r and "fitness" not in r and "extra" not in r
