"""Native loop acceptance with real subprocesses, zero model spend."""

import fcntl
import json
import os
import shlex
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import edit_task

from universal_evolve import engine, recovery, runner
from universal_evolve.cli import cli
from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps, duration, now
from universal_evolve.projector import replay, sync
from universal_evolve.recovery import open_run
from universal_evolve.schemas import validate
from universal_evolve.store import check

FAKE = str((Path(__file__).parent / "fakes/headless").resolve())


def started(task, tmp_path, proposals=4, budget=(), **proposer):
    edit_task(task, lambda c: c.update(proposer=proposer))
    return Path(
        engine.start(
            task,
            tmp_path / "run",
            work_root=tmp_path / "work",
            overrides=(
                f"budget.proposals={proposals}",
                'budget.stop_grace="1s"',
                *budget,
            ),
        )["run"]
    )


def go(path, **kwargs):
    """A Headless run through the fake; no model spend, so no cost threshold."""
    return runner.run(path, binary=FAKE, no_cost_limit=True, **kwargs)


def response(task, tmp_path, monkeypatch):
    answer = tmp_path / "answer.json"
    answer.write_text(
        dumps(
            {
                "schema": "universal-evolve/response/1",
                "summary": "test",
                "files": [
                    {
                        "path": "solution.py",
                        "content": (task / "seed/solution.py").read_text(),
                    }
                ],
            }
        )
    )
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(answer))
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "respond")
    return answer


def event_types(path):
    store = open_run(path)
    try:
        return [event["type"] for event in store.events()]
    finally:
        store.close()


@pytest.mark.parametrize("concurrency", [1, 2, 3, 4])
def test_headless_loop_records_every_call_and_drains(
    task, tmp_path, monkeypatch, capsys, concurrency
):
    response(task, tmp_path, monkeypatch)
    path = started(
        task,
        tmp_path,
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=concurrency,
    )
    frozen = (path / "run.toml").read_bytes()
    status = go(path)
    assert status["status"] == "stopped" and status["budgets"]["issued"] == 4
    assert status["history_complete"] and status["funnel"]["proposer_attempts"] == 4
    assert status["usage"]["records"] == 4  # not charged a second time at tell
    assert status["profiles"]["proposer"] == "cooperative"
    assert status["proposer_preflight"]["invocation"]["allow"] == "none"
    assert status["proposer_preflight"]["no_cost_limit"] is True
    assert status["proposer_configurations"] == 1
    # The proposer is recorded beside run.toml, which stays as frozen at start.
    assert (path / "run.toml").read_bytes() == frozen
    proposer = tomllib.loads((path / "proposer.toml").read_text())
    validate("proposer-config", proposer)
    assert proposer["kind"] == "headless" and proposer["agent"] == "claude"
    assert "universal-evolve run: headless claude; model" in capsys.readouterr().err
    # Staging sidecars are gone once an attempt is published; the managed
    # message response is the submission, not a second copy.
    assert not list((path / "attempts").glob("a-*.*"))
    assert not (path / "submissions").exists()
    assert "attempt_heartbeat" not in event_types(path)
    store = open_run(path)
    try:
        for row in store.read()["packets"].values():
            assert row["submission"] == "attempts/" + row["attempt_ids"][-1]
        for aid in store.read()["attempts"]:
            directory = path / "attempts" / aid
            assert (directory / "response.txt").read_text().startswith("{")
            validate("usage", json.loads((directory / "usage.json").read_text()))
        assert replay(store.events()) == store.read()
        for event in store.events():
            if event["type"] == "attempt_started":
                assert event["data"]["packet"]
        sync(store, rebuild=True)
        check(store.read())
    finally:
        store.close()


def test_parse_failure_never_retries(task, tmp_path, monkeypatch):
    answer = tmp_path / "answer.txt"
    answer.write_text("I cannot implement this in Plan mode.")
    monkeypatch.setenv("FAKE_HEADLESS_RESPONSE", str(answer))
    path = started(
        task, tmp_path, proposals=1, kind="headless", agent="opencode", mode="message"
    )
    status = go(path)
    assert status["funnel"]["parse_failed"] == 1
    assert status["funnel"]["proposer_attempts"] == 1
    assert next((tmp_path / "work").glob("*/p-*/opencode.json")).is_file()
    # A legal 256 KiB candidate cannot fit OpenCode's 120,000-byte argv prompt.
    warning = status["proposer_preflight"]["warnings"][0]
    assert "exceeds the opencode prompt limit" in warning
    assert warning in status["limitations"]


@pytest.mark.parametrize("failure,count", [("fail", 2), ("billing", 1), ("empty", 2)])
def test_physical_failures_are_counted_and_resolve_as_error(
    task, tmp_path, monkeypatch, failure, count
):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", failure)
    path = started(
        task, tmp_path, proposals=1, kind="headless", agent="claude", mode="message"
    )
    status = go(path)
    assert status["funnel"]["proposer_attempts"] == count
    store = open_run(path)
    try:
        packet = next(iter(store.read()["packets"].values()))
        assert packet["outcome"] == "error"
        assert packet["outcome_reason"].startswith("proposer_")
        assert all(a["state"] == "finished" for a in store.read()["attempts"].values())
    finally:
        store.close()


def test_command_proposer_files_and_unknown_usage(task, tmp_path):
    script = tmp_path / "propose.py"
    script.write_text(
        "from pathlib import Path\np=Path('response/summary.md')\np.write_text('unchanged')\n"
    )
    path = started(
        task,
        tmp_path,
        proposals=2,
        kind="command",
        mode="files",
        command=[sys.executable, str(script)],
    )
    # Command proposers need no cost threshold.
    status = runner.run(path)
    assert status["status"] == "stopped" and status["history_complete"]
    assert status["usage"]["by_status"] == {"missing": 2}
    assert status["funnel"]["duplicate"] == 2


def test_command_invalid_utf8_is_a_parse_failure_not_a_retry(task, tmp_path):
    path = started(
        task,
        tmp_path,
        proposals=1,
        kind="command",
        mode="message",
        command=[sys.executable, "-c", "import sys;sys.stdout.buffer.write(b'\\xff')"],
    )
    status = runner.run(path)
    assert (
        status["funnel"]["parse_failed"] == 1
        and status["funnel"]["proposer_attempts"] == 1
    )
    assert (path / "attempts/a-000001/response.txt").read_bytes() == b"\xff"


def test_cost_threshold_stops_without_retrying_more_spend(task, tmp_path, monkeypatch):
    response(task, tmp_path, monkeypatch)
    path = started(
        task, tmp_path, kind="headless", agent="claude", mode="message", concurrency=1
    )
    store = open_run(path)
    with store.tx("test_budget") as state:
        state["run"]["config"]["budget"].update(
            cost_usd=0.001, cost_bases=["api-list-price-estimate"]
        )
    store.close()
    status = runner.run(path, binary=FAKE)
    assert status["status"] == "stopped" and status["stop_reason"] == "cost_usd"
    assert status["funnel"]["proposer_attempts"] == 1
    assert status["warnings"] == []


def test_uncounted_cost_bases_are_a_status_warning(task, tmp_path, monkeypatch):
    response(task, tmp_path, monkeypatch)
    path = started(
        task,
        tmp_path,
        proposals=1,
        budget=("budget.cost_usd=5",),
        kind="headless",
        agent="claude",
        mode="message",
    )
    # The fake reports api-list-price-estimate; the default counts native-reported.
    status = runner.run(path, binary=FAKE)
    assert status["status"] == "stopped" and status["stop_reason"] == "proposals"
    (warning,) = status["warnings"]
    assert "api-list-price-estimate" in warning and "budget.cost_bases" in warning
    result = CliRunner().invoke(cli, ["status", str(path), "--brief", "--json"])
    assert json.loads(result.output)["warnings"] == [warning]


def test_in_session_runs_need_an_explicit_proposer(task, tmp_path, monkeypatch):
    response(task, tmp_path, monkeypatch)
    path = started(task, tmp_path, proposals=1, kind="in-session")
    with pytest.raises(EvolveError) as exc:
        go(path)
    assert exc.value.code == 7 and "run_requires_proposer" in exc.value.reason
    store = open_run(path)
    assert store.read()["run"]["status"] == "active"
    assert store.read()["run"]["config"]["proposer"]["kind"] == "in-session"
    store.close()
    status = go(path, overrides={"kind": "headless", "agent": "claude"})
    assert status["status"] == "stopped" and status["funnel"]["proposer_attempts"] == 1
    assert status["proposer_preflight"]["invocation"]["mode"] == "message"


def test_headless_runs_need_a_cost_threshold_or_an_explicit_opt_out(
    task, tmp_path, monkeypatch
):
    response(task, tmp_path, monkeypatch)
    path = started(
        task, tmp_path, proposals=1, kind="headless", agent="claude", mode="message"
    )
    with pytest.raises(EvolveError) as exc:
        runner.run(path, binary=FAKE)
    assert exc.value.code == 7 and "cost_limit_required" in exc.value.reason
    store = open_run(path)
    assert store.read()["run"]["issued"] == 0
    assert store.read()["run"]["status"] == "active"
    engine.extend(store, {"cost_usd": 5.0})
    store.close()
    status = runner.run(path, binary=FAKE)
    assert status["status"] == "stopped" and status["budgets"]["issued"] == 1
    assert status["proposer_preflight"]["no_cost_limit"] is False


def test_lock_and_preflight_fail_before_issuing(task, tmp_path):
    path = started(task, tmp_path, kind="headless", agent="claude")
    with (path / "run.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(EvolveError) as exc:
            go(path)
        assert exc.value.code == 8
    with pytest.raises(EvolveError) as exc:
        runner.run(path, binary="/not/headless", no_cost_limit=True)
    assert exc.value.code == 7
    store = open_run(path)
    assert store.read()["run"]["issued"] == 0
    # Failed preflight must not stop a usable run.
    assert store.read()["run"]["status"] == "active"
    store.close()
    assert "runner_failed" not in event_types(path)


def test_oversized_packets_are_skipped_then_the_runner_gives_up(
    task, tmp_path, monkeypatch
):
    response(task, tmp_path, monkeypatch)
    path = started(
        task,
        tmp_path,
        kind="headless",
        agent="claude",
        mode="message",
        max_prompt_bytes=300,
    )
    with pytest.raises(EvolveError) as exc:
        go(path)
    assert exc.value.code == 12 and "packet_too_large_repeated" in exc.value.reason
    types = event_types(path)
    assert types.count("packet_too_large") == runner.TOO_LARGE_LIMIT
    assert "runner_failed" in types
    store = open_run(path)
    try:
        # Not the operator's decision: nothing issued, the run still active.
        assert store.read()["run"]["status"] == "active"
        assert store.read()["run"]["issued"] == 0
    finally:
        store.close()


def test_an_oversized_slot_does_not_stop_the_run(task, tmp_path, monkeypatch):
    response(task, tmp_path, monkeypatch)
    path = started(
        task, tmp_path, proposals=2, kind="headless", agent="claude", mode="message"
    )
    real, refusals = engine.ask, []

    def ask(store, **kwargs):
        if len(refusals) < 3:
            refusals.append(1)
            raise EvolveError("packet_too_large", 12)
        return real(store, **kwargs)

    monkeypatch.setattr(engine, "ask", ask)
    status = go(path)
    assert status["status"] == "stopped" and status["stop_reason"] == "proposals"
    assert status["budgets"]["issued"] == 2 and len(refusals) == 3


def test_a_runner_failure_leaves_the_run_resumable(task, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "hang")
    path = started(
        task,
        tmp_path,
        proposals=2,
        kind="headless",
        agent="claude",
        mode="message",
        concurrency=2,
    )
    real = runner.propose
    failing = []

    def propose(path, pid, *args):
        if not failing:
            failing.append(pid)
            # Let the other packet's call start before this thread fails.
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                store = open_run(path)
                running = [
                    a
                    for a in store.read()["attempts"].values()
                    if a["state"] == "running" and a.get("process")
                ]
                store.close()
                if running:
                    break
                time.sleep(0.05)
            raise RuntimeError("runner bug")
        return real(path, pid, *args)

    monkeypatch.setattr(runner, "propose", propose)
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="runner bug"):
        go(path)
    assert time.monotonic() - start < 30
    store = open_run(path)
    try:
        state = store.read()
        # Both packets were issued, so the run drains; nothing stopped it.
        assert state["run"]["status"] == "draining" and state["run"]["issued"] == 2
        # The in-flight call was cancelled and stays counted; both packets
        # remain leased for the next runner.
        (attempt,) = state["attempts"].values()
        assert attempt["state"] == "finished" and attempt["outcome"] == "cancelled"
        assert all(p["state"] == "leased" for p in state["packets"].values())
    finally:
        store.close()
    assert "runner_failed" in event_types(path)
    monkeypatch.setattr(runner, "propose", real)
    response(task, tmp_path, monkeypatch)
    status = go(path)
    assert status["status"] == "stopped" and status["budgets"]["issued"] == 2
    assert status["funnel"]["proposer_attempts"] == 3


def test_leases_are_renewed_without_stacking(task, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "hang")
    monkeypatch.setattr(runner, "MAINTENANCE", 0.2)
    path = started(
        task,
        tmp_path,
        proposals=1,
        budget=('budget.lease="4s"',),
        kind="headless",
        agent="claude",
        mode="message",
    )
    thread = threading.Thread(target=go, args=(path,))
    thread.start()
    try:
        time.sleep(6)  # longer than the lease
        store = open_run(path)
        (packet,) = store.read()["packets"].values()
        assert packet["state"] == "leased"
        assert 0 < packet["lease_epoch"] - now() <= 4
        engine.stop(store)
        store.close()
    finally:
        thread.join(30)
    assert not thread.is_alive()


def test_renewal_sets_a_floor_and_never_shortens(started):
    packet = engine.ask(started)
    for _ in range(5):
        engine.renew(started, packet["id"], "30m")
    epoch = started.read()["packets"][packet["id"]]["lease_epoch"]
    assert epoch - now() <= duration("30m") + 1
    engine.renew(started, packet["id"], "2h")
    longer = started.read()["packets"][packet["id"]]["lease_epoch"]
    assert longer - now() > duration("1h")
    engine.renew(started, packet["id"], "1m")
    assert started.read()["packets"][packet["id"]]["lease_epoch"] == longer


def test_stop_kills_hung_proposer_and_resolves_packet(task, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "hang")
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_HEADLESS_LOG", str(log))
    path = started(
        task, tmp_path, kind="headless", agent="opencode", mode="message", concurrency=1
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "universal_evolve.cli",
            "run",
            str(path),
            "--headless",
            FAKE,
            "--no-cost-limit",
            "--json",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            store = open_run(path)
            attempts = list(store.read()["attempts"].values())
            if attempts and attempts[0].get("process") and log.exists():
                child_pid = json.loads(log.read_text().splitlines()[-1])["pid"]
                engine.stop(store)
                store.close()
                break
            store.close()
            time.sleep(0.05)
        else:
            pytest.fail("attempt never registered")
        start = time.monotonic()
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 0, stderr.decode()
        assert time.monotonic() - start < 10
        assert json.loads(stdout)["status"] == "stopped"
        assert not Path(f"/proc/{child_pid}").exists(), (
            "SDK's separate process session escaped stop"
        )
        store = open_run(path)
        assert all(
            p["outcome"] == "cancelled" for p in store.read()["packets"].values()
        )
        assert all(a["state"] == "finished" for a in store.read()["attempts"].values())
        store.close()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_graceful_kill_outlasts_the_sdks_own_cleanup():
    process = pytest.importorskip("headless_cli._process")
    assert recovery.GRACEFUL_SECONDS > process.TERMINATE_GRACE_SECONDS


def test_dead_runner_attempt_is_counted_and_recovered(task, tmp_path):
    path = started(
        task, tmp_path, proposals=1, kind="headless", agent="claude", mode="message"
    )
    store = open_run(path)
    packet = engine.ask(store, mode="message")
    aid = runner.begin_attempt(
        store, packet["id"], {"kind": "headless", "profile": "cooperative"}
    )
    with store.tx("test_crash") as state:
        state["attempts"][aid]["owner"]["pid"] = 99999999
    store.close()
    store = open_run(path)
    assert store.read()["attempts"][aid]["state"] == "finished"
    assert store.read()["packets"][packet["id"]]["attempts"] == 1
    assert engine.status(store)["usage"]["by_status"] == {"missing": 1}
    store.close()


def test_contained_attempts_get_named_containers_and_only_their_credentials(
    task, tmp_path, monkeypatch
):
    answer = response(task, tmp_path, monkeypatch)
    log = tmp_path / "calls.jsonl"
    # A contained worker keeps only an allow-list of variables, so configure the
    # fake through a wrapper rather than through the environment.
    wrapper = tmp_path / "headless-wrapper"
    exports = {
        "FAKE_HEADLESS_LOG": str(log),
        "FAKE_HEADLESS_RESPONSE": str(answer),
        "FAKE_HEADLESS_MODE": "respond",
        "FAKE_HEADLESS_LIST_HOME": "1",
    }
    wrapper.write_text(
        "#!/bin/sh\n"
        + "".join(f"export {k}={shlex.quote(v)}\n" for k, v in exports.items())
        + f'exec {shlex.quote(sys.executable)} {shlex.quote(FAKE)} "$@"\n'
    )
    wrapper.chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "docker").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    home = tmp_path / "home"
    (home / ".local/share/opencode").mkdir(parents=True)
    (home / ".local/share/opencode/auth.json").write_text('{"login":"test"}')
    (home / ".local/share/opencode/opencode.db").write_text("OTHER-SESSIONS")
    (home / ".config/opencode").mkdir(parents=True)
    (home / ".config/opencode/service.json").write_text("HOST-CANARY")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "SECRET")
    monkeypatch.setenv("OPENROUTER_API_KEY", "SECRET")
    monkeypatch.setenv("OPENCODE_SESSION_ID", "ses_parent")
    monkeypatch.setenv("OPENAI_API_KEY", "KEPT")
    path = started(
        task,
        tmp_path,
        proposals=1,
        kind="headless",
        agent="opencode",
        mode="message",
        profile="contained",
    )
    status = runner.run(path, binary=str(wrapper), no_cost_limit=True)
    assert status["status"] == "stopped", status
    assert status["funnel"]["proposer_attempts"] == 1
    assert status["funnel"]["parse_failed"] == 0
    (call,) = [json.loads(line) for line in log.read_text().splitlines()]
    argv = call["argv"]
    run_id = status["id"]
    assert argv[argv.index("--docker-arg") + 1] == f"--name=ue-{run_id}-a-000001"
    # The SDK merges os.environ into what it is given: the worker must not
    # carry the operator's other credentials or harness variables.
    names = set(call["env_names"])
    assert {
        "AWS_SECRET_ACCESS_KEY",
        "OPENROUTER_API_KEY",
        "OPENCODE_SESSION_ID",
    }.isdisjoint(names)
    assert "OPENAI_API_KEY" in names
    assert call["home_files"] == [".local/share/opencode/auth.json"]


def test_self_check_is_public_cooperative_and_unranked(task, tmp_path):
    edit_task(
        task,
        lambda c: c["evaluate"].update(
            self_check={"command": [sys.executable, "-c", "print('public')"]}
        ),
    )
    path = started(task, tmp_path, kind="in-session")
    store = open_run(path)
    packet = engine.ask(store)
    assert store.read()["packets"][packet["id"]]["packet"]["self_check"]
    before = store.read()["run"]["launched"]
    result = CliRunner().invoke(cli, ["self-check", str(path), packet["id"], "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["stdout"] == "public\n"
    assert store.read()["run"]["launched"] == before
    # The packet's own proposer decides, not the run's current configuration.
    with store.tx("test_profile") as state:
        state["run"]["profiles"]["proposer"] = "contained"
    result = CliRunner().invoke(cli, ["self-check", str(path), packet["id"], "--json"])
    assert result.exit_code == 0, result.output
    with store.tx("test_profile") as state:
        state["packets"][packet["id"]].update(
            managed=True, proposer={"kind": "headless", "profile": "contained"}
        )
    assert (
        CliRunner()
        .invoke(cli, ["self-check", str(path), packet["id"], "--json"])
        .exit_code
        == 7
    )
    store.close()


def test_raw_submission_is_preserved_before_region_restoration(started):
    packet = engine.ask(started, mode="message")
    parent = engine.candidate_files(
        started, started.read()["packets"][packet["id"]]["parents"][0]
    )["solution.py"]
    raw = dumps(
        {
            "summary": "raw edit",
            "files": [
                {"path": "solution.py", "content": "# outside edit\n" + parent.decode()}
            ],
        }
    ).encode()
    result = engine.tell(started, packet["id"], message=raw)
    row = started.read()["packets"][packet["id"]]
    assert (started.path / row["submission"] / "response.txt").read_bytes() == raw
    assert engine.candidate_files(started, result["candidate"])["solution.py"] == parent
    assert row["submission_identity"]


def test_contained_auth_staging_does_not_copy_settings_or_a_database(
    tmp_path, monkeypatch
):
    from universal_evolve.proposers import headless

    home = tmp_path / "home"
    (home / ".local/share/opencode").mkdir(parents=True)
    (home / ".local/share/opencode/auth.json").write_text('{"login":"test-auth"}')
    (home / ".local/share/opencode/opencode.db").write_text("OTHER-SESSION-CANARY")
    (home / ".config/opencode").mkdir(parents=True)
    (home / ".config/opencode/service.json").write_text("HOST-CANARY")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    invocation = headless.plan({"agent": "opencode", "profile": "contained"})
    with headless.contained_environment(
        invocation,
        workspace,
        {
            "HOME": str(home),
            "PATH": os.defpath,
            "AWS_SECRET_ACCESS_KEY": "SECRET",
            "OPENCODE_SESSION_ID": "ses_parent",
        },
    ) as env:
        staged = Path(env["HOME"])
        files = sorted(
            str(p.relative_to(staged)) for p in staged.rglob("*") if p.is_file()
        )
        assert files == [".local/share/opencode/auth.json"]
        assert "AWS_SECRET_ACCESS_KEY" not in env and "OPENCODE_SESSION_ID" not in env
    assert not staged.exists()


def test_self_check_validates_structure_markers_syntax_and_public_check(task, tmp_path):
    # Even without evaluate.self_check, self-check validates markers & syntax.
    edit_task(task, lambda c: c["evaluate"].pop("self_check", None))
    path = started(task, tmp_path / "no-pub", kind="in-session")
    store = open_run(path)
    try:
        packet = engine.ask(store)
        target = Path(packet["workspace"]) / "response/files/solution.py"
        original = target.read_text()
        before = store.read()["run"]["launched"]

        # Missing EVOLVE-BLOCK markers.
        target.write_text("def solve(x):\n    return x\n")
        res = CliRunner().invoke(cli, ["self-check", str(path), packet["id"], "--json"])
        assert res.exit_code == 0, res.output
        out = json.loads(res.output)
        assert not out["ok"] and out["stage"] == "out_of_region"

        # Python syntax error inside markers.
        target.write_text(
            "# EVOLVE-BLOCK-START\ndef solve(x):\n    return (\n# EVOLVE-BLOCK-END\n"
        )
        res = CliRunner().invoke(cli, ["self-check", str(path), packet["id"], "--json"])
        out = json.loads(res.output)
        assert not out["ok"] and out["stage"] == "syntax"
        assert "syntax_error" in out["reason"]

        # Valid file passes with zero ranking launches consumed.
        target.write_text(original)
        res = CliRunner().invoke(cli, ["self-check", str(path), packet["id"], "--json"])
        out = json.loads(res.output)
        assert out["ok"] and out["stage"] == "ok"
        assert store.read()["run"]["launched"] == before
    finally:
        store.close()

    # With evaluate.self_check configured, public check failures are surfaced cleanly.
    edit_task(
        task,
        lambda c: c["evaluate"].update(
            self_check={
                "command": [
                    sys.executable,
                    "-c",
                    "import pathlib, sys; "
                    "src = pathlib.Path(sys.argv[1], 'solution.py').read_text(); "
                    "sys.exit(0 if 'PASS_MARKER' in src else 2)",
                    "{candidate}",
                ]
            }
        ),
    )
    path2 = started(task, tmp_path / "with-pub", kind="in-session")
    store2 = open_run(path2)
    try:
        packet = engine.ask(store2)
        target = Path(packet["workspace"]) / "response/files/solution.py"
        original = target.read_text()
        res = CliRunner().invoke(
            cli, ["self-check", str(path2), packet["id"], "--json"]
        )
        out = json.loads(res.output)
        assert not out["ok"] and out["stage"] == "self_check" and out["exit_code"] == 2
        target.write_text(
            original.replace(
                "# EVOLVE-BLOCK-START", "# EVOLVE-BLOCK-START\n# PASS_MARKER"
            )
        )
        res = CliRunner().invoke(
            cli, ["self-check", str(path2), packet["id"], "--json"]
        )
        out = json.loads(res.output)
        assert out["ok"] and out["stage"] == "ok" and out["exit_code"] == 0
    finally:
        store2.close()


def test_message_response_formats_fenced_and_search_replace(task, tmp_path):
    from universal_evolve.proposers import headless

    # Claude disables --output-schema when response_format != json.
    assert headless.plan({"agent": "claude", "mode": "message"}).output_schema is True
    assert (
        headless.plan(
            {"agent": "claude", "mode": "message", "response_format": "fenced"}
        ).output_schema
        is False
    )

    for fmt, expected in (
        ("fenced", "```python path=solution.py"),
        ("search-replace", "<<<<<<< SEARCH"),
        ("json", "Return only JSON:"),
    ):
        run_dir = tmp_path / f"run-{fmt}"
        engine.start(
            task,
            run_dir,
            work_root=tmp_path / f"work-{fmt}",
            overrides=(f'proposer.response_format="{fmt}"',),
        )
        store = open_run(run_dir)
        try:
            pkt = engine.ask(store, mode="message")
            prompt = (Path(pkt["workspace"]) / "packet.md").read_text()
            assert expected in prompt
            if fmt != "json":
                assert "Return only JSON:" not in prompt
                assert "EVOLVE-BLOCK-START" in prompt
        finally:
            store.close()


def test_validation_retries_repairs_json_and_self_check_errors(task, tmp_path):
    # Configure a public self_check that checks for an undefined name / smoke call.
    edit_task(
        task,
        lambda c: (
            c["evaluate"].update(
                self_check={
                    "command": [
                        sys.executable,
                        "-c",
                        "import pathlib, sys; ns = {}; "
                        "exec(pathlib.Path(sys.argv[1], 'solution.py').read_text(), ns); "
                        "ns['transform']([1.0, 2.0])",
                        "{candidate}",
                    ]
                }
            ),
            c["budget"].update(proposals=2, evaluations=20, attempts_per_packet=2),
        ),
    )
    seed_code = (task / "seed/solution.py").read_text()
    # Proposer script: on first call per packet returns a broken reply (packet 1:
    # malformed JSON; packet 2: valid fenced Python that crashes in self_check with
    # NameError); on repair prompt, verifies it received the error and returns valid code.
    counter_file = tmp_path / "calls.txt"
    good_a = seed_code.replace(
        "# EVOLVE-BLOCK-START", "# EVOLVE-BLOCK-START\n    # repaired-a"
    )
    good_b = seed_code.replace(
        "# EVOLVE-BLOCK-START", "# EVOLVE-BLOCK-START\n    # repaired-b"
    )
    bad_runtime = seed_code.replace(
        "# EVOLVE-BLOCK-START", "# EVOLVE-BLOCK-START\n    _ = undefined_var_xyz"
    )
    script = tmp_path / "propose.py"
    script.write_text(
        "import json, pathlib, sys\n"
        f"counter = pathlib.Path({str(counter_file)!r})\n"
        "n = int(counter.read_text()) + 1 if counter.exists() else 1\n"
        "counter.write_text(str(n))\n"
        "prompt = pathlib.Path(sys.argv[1]).read_text()\n"
        "if n == 1:\n"
        '    print(\'{"files":[{"content":"broken" "json","path":"solution.py"}]}\')\n'
        "elif n == 2:\n"
        "    assert 'Repair Required' in prompt and 'invalid_json' in prompt, prompt[:400]\n"
        f"    print('```python path=solution.py\\n' + {good_a!r} + '\\n```')\n"
        "elif n == 3:\n"
        f"    print('```python path=solution.py\\n' + {bad_runtime!r} + '\\n```')\n"
        "else:\n"
        "    assert 'Repair Required' in prompt and 'undefined_var_xyz' in prompt, prompt[:400]\n"
        f"    print('```python path=solution.py\\n' + {good_b!r} + '\\n```')\n"
    )
    run_dir = tmp_path / "run-repair"
    engine.start(task, run_dir, work_root=tmp_path / "work-repair")
    status = runner.run(
        run_dir,
        overrides={
            "kind": "command",
            "command": [sys.executable, str(script), "{workspace}/packet.md"],
            "mode": "message",
            "concurrency": 1,
            "response_format": "fenced",
            "validation_retries": 1,
        },
    )
    assert status["status"] == "stopped"
    assert status["funnel"]["proposer_attempts"] == 4
    assert status["funnel"]["admitted"] == 3  # seed + 2 repaired proposals
    assert status["funnel"]["parse_failed"] == 0
    store = open_run(run_dir)
    try:
        events = store.events()
        val_fails = [e for e in events if e["type"] == "attempt_validation_failed"]
        assert [e["data"]["stage"] for e in val_fails] == ["parse_failed", "self_check"]
        assert replay(events) == store.read()
    finally:
        store.close()

    # Default validation_retries=0 preserves §7.3 (parse failures are not retried).
    counter_file.unlink()
    run_default = tmp_path / "run-default"
    engine.start(
        task,
        run_default,
        work_root=tmp_path / "work-default",
        overrides=("budget.proposals=1",),
    )
    status_default = runner.run(
        run_default,
        overrides={
            "kind": "command",
            "command": [sys.executable, str(script), "{workspace}/packet.md"],
            "mode": "message",
            "concurrency": 1,
        },
    )
    assert status_default["funnel"]["proposer_attempts"] == 1
    assert status_default["funnel"]["parse_failed"] == 1


def test_auto_response_format_custom_provider_effort_and_functional_dup_note(
    task, tmp_path
):
    from universal_evolve import benchmark, packets
    from universal_evolve.config import custom_provider_lacks_variants, load

    # Item 1: auto selects fenced for OpenCode (no output_schema), json for Claude/in-session.
    _, cfg_oc = load(
        task,
        (
            'proposer.kind="headless"',
            'proposer.agent="opencode"',
            'proposer.mode="message"',
        ),
    )
    _, cfg_cl = load(
        task,
        (
            'proposer.kind="headless"',
            'proposer.agent="claude"',
            'proposer.mode="message"',
        ),
    )
    _, cfg_in = load(task)
    assert packets._effective_response_format(cfg_oc) == "fenced"
    assert packets._effective_response_format(cfg_cl) == "json"
    assert packets._effective_response_format(cfg_in) == "json"

    # Item 4: custom providers without variants default effort to "" instead of "high".
    providers = tmp_path / "providers.json"
    providers.write_text(
        json.dumps(
            {
                "providers": {
                    "lemonade": {
                        "models": {
                            "local-4b": {"capabilities": {"tools": True}},
                            "local-with-variants": {
                                "variants": [{"id": "high"}],
                            },
                        }
                    }
                }
            }
        )
    )
    assert custom_provider_lacks_variants("lemonade/local-4b", str(providers))
    assert not custom_provider_lacks_variants(
        "lemonade/local-with-variants", str(providers)
    )
    assert not custom_provider_lacks_variants(
        "github-copilot/gpt-6.1-sol", str(providers)
    )

    # Item 3: benchmark manifest accepts response_format, validation_retries, opencode_providers.
    mf = tmp_path / "manifest.json"
    mf.write_text(
        dumps(
            {
                "schema": "universal-evolve/benchmark/1",
                "mode": "live",
                "authorize": False,
                "replicates": 1,
                "proposals": 2,
                "cost_usd": 1,
                "model": "lemonade/local-4b",
                "effort": "",
                "response_format": "fenced",
                "validation_retries": 1,
                "opencode_providers": str(providers),
                "work_root": str(tmp_path / "work"),
                "tasks": [{"name": "t", "path": str(task)}],
                "arms": [{"name": "native", "kind": "native-message"}],
            }
        )
    )
    loaded = benchmark.manifest(mf)
    assert loaded["response_format"] == "fenced"
    assert loaded["validation_retries"] == 1
    assert loaded["opencode_providers"] == str(providers)

    # Item 5: packets.assessment surfaces functional_duplicate_of.
    note = packets.assessment(
        {
            "score": 0.5,
            "outcome": "admitted",
            "metrics": {},
            "functional_duplicate_of": "c-000001",
            "feedback": "ok",
        },
        cfg_in,
    )
    assert "functional duplicate of c-000001" in note


def test_self_check_honors_contained_isolation_minimal_env_and_restored_snapshot(
    task, tmp_path, monkeypatch
):
    import shutil as _shutil

    monkeypatch.setenv("UE_HOST_SECRET_CANARY", "DO_NOT_LEAK")
    # Put a secret file in the task directory outside self_check.py.
    secret = task / "eval/secret/canary.txt"
    secret.parent.mkdir(parents=True, exist_ok=True)
    secret.write_text("HIDDEN_TARGET")
    # Add a protected constant outside EVOLVE-BLOCK in the seed.
    seed_file = task / "seed/solution.py"
    seed_file.write_text("PROTECTED_CONST = 42\n" + seed_file.read_text())
    # Self-check verifies: (1) protected constant is present (post-restoration parity),
    # (2) host secret env var is NOT inherited, and (3) secret file is unreadable when contained.
    checker = task / "self_check.py"
    checker.write_text(
        "import importlib.util, os, pathlib, sys\n"
        "assert 'UE_HOST_SECRET_CANARY' not in os.environ, 'host env leaked'\n"
        "spec = importlib.util.spec_from_file_location('sol', pathlib.Path(sys.argv[1]) / 'solution.py')\n"
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)\n"
        "assert getattr(mod, 'PROTECTED_CONST', None) == 42, 'unrestored workspace used'\n"
        "if os.environ.get('UE_EXPECT_CONTAINED') == '1':\n"
        "    assert not (pathlib.Path(sys.argv[2]) / 'eval/secret/canary.txt').exists(), 'secret mounted'\n"
    )
    edit_task(
        task,
        lambda c: c["evaluate"].update(
            self_check={
                "command": [
                    sys.executable if not _shutil.which("bwrap") else "python3",
                    "-I",
                    "{task}/self_check.py",
                    "{candidate}",
                    "{task}",
                ],
                "timeout": "15s",
            }
        ),
    )
    # Cooperative: no host secret env, and files-mode checks post-restoration bytes (#1, #5).
    run_coop = tmp_path / "run-coop"
    engine.start(task, run_coop, work_root=tmp_path / "work-coop")
    store = open_run(run_coop)
    try:
        pkt = engine.ask(store)
        ws_file = Path(pkt["workspace"]) / "response/files/solution.py"
        # Delete the protected constant in the mutable workspace; restoration puts it back.
        ws_file.write_text(ws_file.read_text().replace("PROTECTED_CONST = 42\n", ""))
        checked = engine.validate_submission(store, pkt["id"])
        assert checked["ok"] and checked["restored_outside_regions"], checked
    finally:
        store.close()

    # Contained (bubblewrap): self_check runs inside bwrap and cannot see eval/secret (#1).
    if _shutil.which("bwrap"):
        edit_task(
            task,
            lambda c: (
                c["evaluate"].setdefault("env", {}).update(UE_EXPECT_CONTAINED="1")
            ),
        )
        run_bwrap = tmp_path / "run-bwrap"
        engine.start(
            task,
            run_bwrap,
            work_root=tmp_path / "work-bwrap",
            overrides=('evaluation.profile="contained"', 'evaluation.runtime="bwrap"'),
        )
        store_b = open_run(run_bwrap)
        try:
            pkt = engine.ask(store_b, mode="message")
            msg = (
                "```python path=solution.py\n"
                + (task / "seed/solution.py").read_text()
                + "\n```"
            ).encode()
            checked = engine.validate_submission(store_b, pkt["id"], message=msg)
            assert checked["ok"], checked
        finally:
            store_b.close()


def test_self_check_cancellation_and_registration_cleanup(task, tmp_path):
    edit_task(
        task,
        lambda c: c["evaluate"].update(
            self_check={
                "command": [sys.executable, "-c", "import time; time.sleep(30)"],
                "timeout": "30s",
            }
        ),
    )
    run_dir = tmp_path / "run-cancel"
    engine.start(task, run_dir, work_root=tmp_path / "work-cancel")
    store = open_run(run_dir)
    try:
        pkt = engine.ask(store)
        cancel = threading.Event()
        timer = threading.Timer(0.4, cancel.set)
        timer.start()
        t0 = time.monotonic()
        try:
            checked = engine.validate_submission(store, pkt["id"], cancel=cancel)
        finally:
            timer.cancel()
        assert time.monotonic() - t0 < 5.0
        assert not checked["ok"] and checked["reason"] == "self_check_cancelled"
        assert not (store.read()["run"].get("self_checks") or {})
    finally:
        store.close()


def test_opencode_providers_wired_into_ordinary_run_and_effort_normalization(
    task, tmp_path
):
    from universal_evolve import techniques
    from universal_evolve.config import load
    from universal_evolve.proposers import headless

    providers = tmp_path / "providers.json"
    providers.write_text(
        json.dumps(
            {
                "providers": {
                    "lemonade": {
                        "package": "aisdk:@ai-sdk/openai-compatible",
                        "settings": {"baseURL": "http://127.0.0.1:13305/v1"},
                        "models": {"local-4b": {"capabilities": {"tools": True}}},
                    }
                }
            }
        )
    )
    # #3: headless task omitting effort normalizes to effort="" for variantless custom provider.
    edit_task(
        task,
        lambda c: c.update(
            proposer={
                "kind": "headless",
                "agent": "opencode",
                "model": "lemonade/local-4b",
                "opencode_providers": str(providers),
            }
        ),
    )
    _, cfg = load(task)
    assert cfg["proposer"]["effort"] == ""

    # Tier pointing to the same variantless custom provider also omits #high.
    tier_route = techniques.resolve(
        {
            "agent": "opencode",
            "model": "github-copilot/gpt-6.1-sol",
            "effort": "high",
            "opencode_providers": str(providers),
        },
        {"name": "local", "operators": ["fix"], "model": "lemonade/local-4b"},
    )
    assert tier_route["effort"] == ""

    # #2: provider_environment wires opencode-no-tools wrapper automatically in message mode.
    env = headless.provider_environment(
        cfg["proposer"], {"PATH": os.environ.get("PATH", "")}, tmp_path / "wrap"
    )
    assert env["UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"] == str(providers.resolve())
    assert Path(env["OPENCODE_CLI_BIN"]).name == "opencode-no-tools"

    # In files mode, prepare_workspace merges providers into workspace/opencode.json.
    ws = tmp_path / "files-ws"
    ws.mkdir()
    inv = headless.plan(
        {
            "agent": "opencode",
            "model": "lemonade/local-4b",
            "mode": "files",
            "profile": "cooperative",
        },
        trust_local=True,
    )
    old_var = os.environ.get("UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE")
    os.environ["UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"] = str(providers.resolve())
    try:
        headless.prepare_workspace(inv, ws)
    finally:
        if old_var is None:
            os.environ.pop("UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE", None)
        else:
            os.environ["UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"] = old_var
    ws_cfg = json.loads((ws / "opencode.json").read_text())
    assert "lemonade" in ws_cfg.get("providers", {})


def test_fenced_and_search_replace_summaries_repair_budgeting_and_recursion_error(
    task, tmp_path
):
    from universal_evolve import responses

    parent = {"solution.py": (task / "seed/solution.py").read_bytes()}
    # #6: fenced and SEARCH/REPLACE preserve prose summaries.
    fenced_msg = (
        "Replaced identity transform with squaring.\n\n"
        "```python path=solution.py\n"
        + parent["solution.py"]
        .decode()
        .replace("list(values)", "[x * x for x in values]")
        + "\n```\n"
    ).encode()
    _, summary = responses.parse(fenced_msg, parent)
    assert summary == "Replaced identity transform with squaring."

    sr_msg = (
        b"Targeted diff to square each element.\n\n"
        b"solution.py\n"
        b"<<<<<<< SEARCH\n"
        b"    return list(values)\n"
        b"=======\n"
        b"    return [x * x for x in values]\n"
        b">>>>>>> REPLACE\n"
    )
    _, sr_summary = responses.parse(sr_msg, parent)
    assert sr_summary == "Targeted diff to square each element."

    # #8: deeply nested expression triggers RecursionError in compile() and is caught cleanly.
    deep = b"x = " + b"1+" * 10000 + b"1\n"
    err = responses.check_syntax({"solution.py": deep}, "python")
    assert err and "syntax_error" in err

    # #7: _repair_prompt preserves mandatory sections and refuses when they cannot fit.
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "packet.md").write_text(
        "# Proposal p-000001\nIntro\n\n"
        "# Objectives\nObj A and Obj B\n\n"
        "# Task\n" + ("T" * 1000) + "\n\n"
        "# Inspiration c-000002: solution.py\n" + ("I" * 2000) + "\n\n"
        "# parent c-000001: solution.py\ndef transform(values):\n    return values\n\n"
        "# Response\nReturn fenced code.\n"
    )
    repaired = runner._repair_prompt(
        ws,
        b"P" * 2000,
        {"stage": "parse_failed", "reason": "bad syntax"},
        {"kind": "command", "max_prompt_bytes": 1200},
    )
    assert repaired is not None
    assert "# Repair Required" in repaired
    assert "# Objectives" in repaired
    assert "# parent c-000001: solution.py" in repaired
    assert "# Response" in repaired
    assert "# Inspiration" not in repaired
    assert len(repaired.encode()) <= 1200

    # Refuses cleanly when mandatory sections alone exceed max_prompt_bytes.
    assert (
        runner._repair_prompt(
            ws,
            b"bad",
            {"stage": "parse_failed", "reason": "bad"},
            {"kind": "command", "max_prompt_bytes": 100},
        )
        is None
    )


def test_self_check_file_is_frozen_and_included_in_task_provenance(task, tmp_path):
    from universal_evolve import provenance

    before = provenance.task_artifact(task)
    assert "self_check.py" in before["files"]
    run_dir = tmp_path / "run-frozen"
    engine.start(task, run_dir, work_root=tmp_path / "work-frozen")
    assert (run_dir / "task/self_check.py").exists()

    # Mutating the original task/self_check.py changes provenance, NOT the frozen run copy.
    (task / "self_check.py").write_text("raise SystemExit('mutated')\n")
    after = provenance.task_artifact(task)
    assert after["sha256"] != before["sha256"]

    store = open_run(run_dir)
    try:
        pkt = engine.ask(store)
        checked = engine.validate_submission(store, pkt["id"])
        assert checked["ok"], checked
    finally:
        store.close()
