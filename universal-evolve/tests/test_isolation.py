"""Isolation and integrity of launches and responses (review I1-I7, C12, M7)."""

import os
import shutil
import signal
import sys
from pathlib import Path

import pytest
from conftest import edit_task

from universal_evolve import engine, evaluation, responses, validation
from universal_evolve.config import load, normalize


def hostile(tmp_path, body):
    candidate = tmp_path / "hostile"
    candidate.mkdir()
    (candidate / "solution.py").write_text(
        body + "\ndef transform(values):\n    return list(values)\n"
    )
    return candidate


def logs(directory):
    return b"".join(p.read_bytes() for p in directory.rglob("*") if p.is_file())


def test_cooperative_launches_do_not_inherit_the_environment(
    task, tmp_path, monkeypatch
):
    monkeypatch.setenv("UE_TEST_SECRET", "secret-7f3a")
    candidate = hostile(
        tmp_path,
        "import os, sys\nsys.stderr.write('SEEN=' + os.environ.get('UE_TEST_SECRET', 'none'))",
    )
    validation.eval_once(task, candidate, tmp_path / "plain")
    assert b"secret-7f3a" not in logs(tmp_path / "plain")
    assert b"SEEN=none" in logs(tmp_path / "plain")
    edit_task(
        task,
        lambda c: c.setdefault("evaluation", {}).update(pass_env=["UE_TEST_SECRET"]),
    )
    validation.eval_once(task, candidate, tmp_path / "passed")
    assert b"SEEN=secret-7f3a" in logs(tmp_path / "passed")


def test_the_environment_is_frozen_into_the_run(task, tmp_path, monkeypatch):
    from conftest import start_run

    store = start_run(task, tmp_path)
    try:
        frozen = store.read()["run"]["config"]["evaluation"]["environment"]
        assert frozen["PATH"] == os.environ["PATH"]
        # A different PATH in a later command changes nothing.
        monkeypatch.setenv("PATH", "/nonexistent:" + os.environ["PATH"])
        from conftest import improve

        assert improve(store)["outcome"] == "admitted"
    finally:
        store.close()


def test_executables_are_fingerprinted_where_they_run(task, tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "python3").write_text("#!/bin/sh\necho fake-python 9.9\n")
    (fake / "python3").chmod(0o755)
    config = load(task)[1]
    config["evaluation"]["environment"] = {"PATH": f"{fake}:/usr/bin:/bin"}
    host = evaluation.fingerprint(config, config["evaluate"], "execute")
    assert host["path"] == str(fake / "python3") and "fake-python" in host["version"]
    config["evaluation"].update(profile="contained", runtime="bwrap")
    sandboxed = evaluation.fingerprint(config, config["evaluate"], "execute")
    assert sandboxed["runtime"] == "bwrap"
    assert not sandboxed["path"].startswith(str(fake))
    # The trusted scorer still runs on the host.
    assert evaluation.fingerprint(config, config["evaluate"], "score")["path"] == str(
        fake / "python3"
    )
    config["evaluation"]["runtime"] = "podman"
    assert evaluation.fingerprint(config, config["evaluate"], "execute") == {
        "argv0": "python3",
        "runtime": "podman",
    }


def test_bubblewrap_preflight_uses_the_launch_options(task, monkeypatch):
    config = load(task)[1]
    config["evaluation"].update(profile="contained", runtime="bwrap")
    calls = []

    class Done:
        returncode = 0
        stderr = b""

    monkeypatch.setattr(evaluation, "runtime", lambda _config: "bwrap")
    monkeypatch.setattr(
        evaluation.subprocess, "run", lambda args, **_: calls.append(args) or Done()
    )
    evaluation.preflight(config)
    assert {"--size", "--tmpfs", "--clearenv", "--proc"} <= set(calls[0])


def test_unchanged_inputs_are_not_rehashed(started, task, monkeypatch):
    from conftest import improve

    hashed = []
    original = evaluation.hash_file
    monkeypatch.setattr(
        evaluation, "hash_file", lambda path: hashed.append(path) or original(path)
    )
    assert improve(started)["outcome"] == "admitted"
    assert hashed == []
    # Touching a file is a stat change, so it is re-hashed once; same bytes, same run.
    os.utime(task / "eval/score.py")
    packet = engine.ask(started)
    from conftest import improved

    engine.tell(
        started,
        packet["id"],
        message=improved(started, packet["id"], body=b"[x*x + 0 for x in values]"),
    )
    assert [p.name for p in hashed] == ["score.py"]
    assert started.read()["run"]["status"] == "active"


def test_unsafe_execute_output_is_a_candidate_fault(task, tmp_path):
    candidate = hostile(
        tmp_path,
        # The harness hides EVOLVE_*; {exec_out} is a sibling of the working directory.
        "import os\nos.symlink('/etc/passwd', '../exec_out/link')",
    )
    result = validation.eval_once(task, candidate, tmp_path / "out")
    assert result["outcome"] == "invalid"
    assert result["outcome_reason"].startswith("unsafe_exec_out")
    assert result["eval_launches"] == 1
    published = tmp_path / "out/l-000001/exec_out"
    assert not any(p.is_symlink() for p in published.rglob("*"))
    shutil.rmtree(tmp_path / "out")  # the record is deletable (no read-only leftovers)


def test_response_reads_cannot_be_redirected_mid_read(started, tmp_path, monkeypatch):
    packet = engine.ask(started)
    workspace = Path(packet["workspace"])
    evil = tmp_path / "evil"
    (evil / "files").mkdir(parents=True)
    (evil / "files/solution.py").write_text("STOLEN")
    original = engine.walk_tree

    def swap_after_check(root):
        found = original(root)
        # The race the descriptor-based reader must survive.
        os.rename(workspace / "response", workspace / "response.real")
        os.symlink(evil, workspace / "response")
        return found

    monkeypatch.setattr(engine, "walk_tree", swap_after_check)
    child, _, _ = engine.read_response(workspace, ["solution.py"], 1 << 20)
    assert child["solution.py"] != b"STOLEN"
    assert child["solution.py"].startswith(b"def transform")


def test_signals_are_classified_by_cause(tmp_path):
    limits = normalize(
        {
            "schema": "universal-evolve/task/1",
            "task": {"name": "x", "description": "t.md", "objective": "maximize"},
            "candidate": {
                "kind": "file",
                "root": "s",
                "paths": ["a.py"],
                "language": "python",
            },
            "evaluate": {"command": ["python3"], "inputs": ["e"], "timeout": "30s"},
            "budget": {"proposals": 1, "evaluations": 1},
        }
    )["evaluate"]["limits"]
    env = {"PATH": os.environ["PATH"]}

    def run(code, name, **changes):
        status, _ = evaluation.process(
            [sys.executable, "-c", code],
            env,
            tmp_path,
            30,
            {**limits, **changes},
            tmp_path / name,
            lambda: False,
        )
        return status

    assert run(f"import os; os.kill(os.getpid(), {signal.SIGKILL})", "kill") == (
        "signal:SIGKILL"
    )
    assert run("while True: pass", "cpu", cpu_seconds=1) == "timeout"
    assert run("raise SystemExit(3)", "exit") == "exit:3"


def test_limits_have_a_separate_file_size_and_optional_memory_cap(task):
    config = load(task)[1]
    limits = config["evaluate"]["limits"]
    assert limits["file_bytes"] == limits["disk_mb"] * 1024**2
    edit_task(
        task, lambda c: c["evaluate"].setdefault("limits", {}).update(memory_mb=0)
    )
    assert load(task)[1]["evaluate"]["limits"]["memory_mb"] == 0


def test_final_inherits_only_settings_not_paths_or_limits(task):
    def change(config):
        config["evaluate"].update(
            stages=["quick", "main"],
            thresholds={"quick": 100.0},
            limits={"memory_mb": 2048, "cpu_seconds": 7},
        )
        config["final"].pop("execute_inputs")
        config["final"]["timeout"] = "10m"

    edit_task(task, change)
    final = load(task)[1]["final"]
    assert final["stages"] == ["main"] and final["thresholds"] == {}
    assert final["execute_inputs"] == []
    assert (
        final["limits"]["memory_mb"] == 2048
    )  # an explicit evaluate limit carries over
    assert final["limits"]["cpu_seconds"] == 1200  # recomputed from final.timeout
    assert "workers" not in final


def test_a_lone_json_fence_is_the_json_form():
    parent = {"prompt.md": b"Old prompt"}
    reply = b'```json\n{"summary":"s","files":[{"path":"prompt.md","content":"Be concise."}]}\n```\n'
    assert responses.parse(reply, parent) == ({"prompt.md": b"Be concise."}, "s")
    # Other fences are still files.
    fenced = b"```text path=prompt.md\nBe brief.\n```\n"
    assert responses.parse(fenced, parent)[0] == {"prompt.md": b"Be brief.\n"}


def test_screened_out_controls_are_worse_than_the_seed(task, tmp_path):
    def change(config):
        config["evaluate"].update(stages=["quick", "main"], thresholds={"quick": 100.0})

    edit_task(task, change)
    negative = tmp_path / "negative"
    negative.mkdir()
    (negative / "solution.py").write_text(
        "def transform(values):\n    return [1000.0 for _ in values]\n"
    )
    record = validation.validate(task, negatives=[negative])
    control = next(c for c in record["checks"] if c["kind"] == "negative")
    assert control["result"]["outcome"] == "screened_out"
    assert control["passed"] and record["passed"]


def test_validation_checks_the_final_configuration(task):
    edit_task(task, lambda c: c["final"].update(execute_inputs=["eval/missing.py"]))
    record = validation.validate(task)
    check = next(c for c in record["checks"] if c["kind"] == "final_configuration")
    assert not check["passed"] and not record["passed"]


@pytest.mark.parametrize("name", ["validation.json"])
def test_validation_output_is_never_an_input(task, name):
    edit_task(task, lambda c: c["evaluate"].update(inputs=["eval/*.py", "*.json"]))
    (task / "data.json").write_text("{}")
    from universal_evolve.config import input_files

    validation.validate(task)
    assert name not in input_files(task, ["*.json"])
