"""The Headless shim Shinka calls (plan §10.5): pinning, permissions, limits, kills.

Nothing here needs Shinka: the shim is driven with Shinka's fixed argument shape
and the fake Headless binary. No model runs and nothing is billed.
"""

import json
import os
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from universal_evolve import shim
from universal_evolve.compat import shinkaevolve as adapter
from universal_evolve.errors import EvolveError
from universal_evolve.formats import toml_dump
from universal_evolve.proposers import headless

FAKE = Path(__file__).resolve().parents[1] / "fakes/headless"


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    """The shim's workspaces go under the test's own cache, never the user's."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("SHINKA_HEADLESS_TIMEOUT", raising=False)
    monkeypatch.setenv("FAKE_HEADLESS_LOG", str(tmp_path / "headless.log"))
    return tmp_path / "cache"


def export(task, tmp_path, *, overrides=("budget.cost_usd=5",), **options):
    out = tmp_path / "export"
    adapter.export(
        task,
        out,
        headless=str(FAKE),
        model=options.pop("model", "test-model"),
        overrides=overrides,
        **options,
    )
    return out


def shinka_argv(tmp_path, agent="opencode", *, model="test-model", effort=None):
    """The argument list Shinka builds (shinka/llm/providers/headless.py)."""
    prompt = tmp_path / "headless_prompts" / "prompt_0123.md"
    prompt.parent.mkdir(exist_ok=True)
    if not prompt.exists():
        prompt.write_text("# System Instructions\n\nImprove it.\n")
    argv = [
        agent,
        "--prompt-file",
        str(prompt),
        "--work-dir",
        str(tmp_path),
        "--allow",
        "read-only",
        "--usage",
    ]
    if model:
        argv += ["--model", model]
    if effort:
        argv += ["--reasoning-effort", effort]
    return argv


def calls(tmp_path):
    log = tmp_path / "headless.log"
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text().splitlines()]


def sidecar(out):
    rows = []
    for line in (out / "usage-sidecar.jsonl").read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue  # a corrupt line a test wrote
    return rows


@pytest.mark.parametrize(
    "agent,profile,expected,absent",
    [
        ("claude", None, ["--allow", "none"], ["--output-schema", "--docker"]),
        ("codex", None, ["--allow", "none"], ["--output-schema", "--docker"]),
        ("opencode", None, ["--allow", "read-only"], ["--output-schema", "--docker"]),
        ("opencode", "contained", ["--allow", "read-only", "--docker"], []),
    ],
)
def test_shim_argv_per_agent_answers_in_plain_text(
    task, tmp_path, monkeypatch, agent, profile, expected, absent
):
    # A contained call gets only a filtered environment, so log from a wrapper.
    monkeypatch.delenv("FAKE_HEADLESS_LOG")
    wrapper = tmp_path / "headless"
    wrapper.write_text(
        f"#!{sys.executable}\nimport json, os, sys\n"
        "if sys.argv[1:2] and sys.argv[1] in "
        f"{['claude', 'codex', 'opencode']!r} and '--print-command' not in sys.argv:\n"
        f"    open({str(tmp_path / 'headless.log')!r}, 'a').write("
        "json.dumps({'argv': sys.argv[1:]}) + '\\n')\n"
        f"os.execv({sys.executable!r}, [{sys.executable!r}, {str(FAKE)!r}, *sys.argv[1:]])\n"
    )
    wrapper.chmod(0o755)
    out = tmp_path / "export"
    adapter.export(
        task,
        out,
        headless=str(wrapper),
        model="test-model",
        overrides=("budget.cost_usd=5",),
        agent=agent,
        profile=profile,
    )
    stdout, code = shim.run(out / "shim.toml", shinka_argv(tmp_path, agent))
    assert code == 0
    # Shinka needs the plain answer, then the usage line, as Headless prints them.
    message, usage = stdout.rstrip("\n").rsplit("\n", 1)
    assert message == "fake answer"
    assert "usage" in json.loads(usage)
    [call] = calls(tmp_path)
    argv = call["argv"]
    assert argv[0] == agent
    assert argv[argv.index("--model") + 1] == "test-model"
    joined = " ".join(argv)
    assert " ".join(expected[:2]) in joined and set(expected) <= set(argv)
    for flag in absent:
        assert flag not in argv
    # A fresh workspace outside Shinka's results directory.
    work = Path(argv[argv.index("--work-dir") + 1])
    assert work != tmp_path and str(work).startswith(str(tmp_path / "cache"))
    assert not work.exists()
    if agent in {"claude", "codex"}:
        assert argv[argv.index("--billing") + 1] == "subscription"
    if profile == "contained":
        name = argv[argv.index("--docker-arg") + 1]
        assert name.startswith("--name=ue-shim-")
        assert sidecar(out)[0]["container"] == name.removeprefix("--name=")
    [row] = sidecar(out)
    assert row["outcome"] == "ok" and row["exit_code"] == 0
    assert row["usage"]["usage_status"] == "reported"


def test_shim_rejects_any_route_but_the_pinned_one(task, tmp_path):
    out = export(task, tmp_path, effort="high")
    for argv in (
        shinka_argv(tmp_path, model=None, effort="high"),
        shinka_argv(tmp_path, model="expensive-model", effort="high"),
        shinka_argv(tmp_path, effort="xhigh"),
        shinka_argv(tmp_path, effort=None),
        shinka_argv(tmp_path, "claude", effort="high"),
    ):
        with pytest.raises(EvolveError) as error:
            shim.run(out / "shim.toml", argv)
        assert error.value.code == 7
        assert "pinned_policy" in error.value.reason
    assert calls(tmp_path) == []
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path, effort="high"))[1] == 0


def test_export_requires_a_pinned_model_and_a_cost_limit(task, tmp_path):
    with pytest.raises(EvolveError) as error:
        export(task, tmp_path, model="")
    assert error.value.code == 2 and "pinned_model" in error.value.reason
    with pytest.raises(EvolveError) as error:
        export(task, tmp_path, overrides=())
    assert error.value.code == 7 and "cost_limit_required" in error.value.reason
    out = export(task, tmp_path, overrides=(), no_cost_limit=True)
    manifest = json.loads((out / "export.json").read_text())
    policy = tomllib.loads((out / "shim.toml").read_text())
    assert manifest["no_cost_limit"] is True and policy["no_cost_limit"] is True
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path))[1] == 0
    # A policy edited to drop both is refused, as native run refuses it.
    policy["no_cost_limit"] = False
    (out / "shim.toml").write_text(toml_dump(policy))
    with pytest.raises(EvolveError) as error:
        shim.run(out / "shim.toml", shinka_argv(tmp_path))
    assert error.value.code == 7


def test_shim_refusals_have_distinct_exits_and_sidecar_rows(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=0.01",))
    big = tmp_path / "big.md"
    big.write_bytes(b"x" * (headless.ARGV_PROMPT_BYTES + 1))
    argv = shinka_argv(tmp_path)
    argv[argv.index("--prompt-file") + 1] = str(big)
    assert shim.run(out / "shim.toml", argv) == ("", shim.PROMPT_TOO_LARGE)
    (out / "evaluation-usage.jsonl").write_text(
        json.dumps(
            {
                "usage": [
                    {
                        "schema": "universal-evolve/usage/1",
                        "usage_status": "reported",
                        "cost": 0.02,
                        "cost_basis": "native-reported",
                    }
                ]
            }
        )
        + "\n"
    )
    # Exit 4 (a limit), never Headless's 78 (billing unavailable).
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path)) == ("", 4)
    rows = sidecar(out)
    assert [r["outcome"] for r in rows] == ["prompt_too_large", "cost_limit"]
    assert [r["exit_code"] for r in rows] == [12, 4]
    assert all(r["usage"]["usage_status"] == "not_applicable" for r in rows)
    assert calls(tmp_path) == []


def test_corrupt_records_count_as_unknown_usage(task, tmp_path):
    out = export(task, tmp_path)
    (out / "usage-sidecar.jsonl").write_text('{"cut short\n')
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path)) == ("", 4)
    assert sidecar(out)[-1]["outcome"] == "unknown_cost"
    (out / "usage-sidecar.jsonl").unlink()
    (out / "evaluation-usage.jsonl").write_text("not json\n")
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path)) == ("", 4)
    assert calls(tmp_path) == []


def test_prompt_key_matches_shinkas_read_text_copy(task, tmp_path):
    out = export(task, tmp_path)
    argv = shinka_argv(tmp_path)
    prompt = Path(argv[argv.index("--prompt-file") + 1])
    prompt.write_bytes(b"line one\r\nline two\rline three\n")
    assert shim.run(out / "shim.toml", argv)[1] == 0
    # Shinka copies the prompt into its attempt folder with read_text/write_text.
    copy = tmp_path / "headless_prompt.md"
    copy.write_text(prompt.read_text(encoding="utf-8"), encoding="utf-8")
    assert copy.read_bytes() != prompt.read_bytes()
    assert sidecar(out)[0]["prompt_key"] == shim.prompt_key(copy.read_bytes())


def alive(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def test_shim_times_out_kills_headless_and_then_stops_on_unknown_cost(
    task, tmp_path, monkeypatch
):
    monkeypatch.setattr(headless, "KILL_MARGIN", 0)
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "hang")
    out = export(
        task, tmp_path, overrides=("budget.cost_usd=5", "proposer.timeout='1s'")
    )
    started = time.monotonic()
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path)) == ("", shim.TIMED_OUT)
    assert time.monotonic() - started < 15
    [call] = calls(tmp_path)
    assert not alive(call["pid"])
    [row] = sidecar(out)
    # A cancelled call may have spent: its usage is missing, never zero.
    assert row["outcome"] == "timeout" and row["exit_code"] is None
    assert row["usage"]["usage_status"] == "missing"
    monkeypatch.setenv("FAKE_HEADLESS_MODE", "respond")
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path)) == ("", 4)
    assert sidecar(out)[-1]["outcome"] == "unknown_cost"
    assert len(calls(tmp_path)) == 1


def test_sigterm_cancels_the_call_and_ends_headless(task, tmp_path):
    out = export(task, tmp_path, overrides=("budget.cost_usd=5",))
    env = {**os.environ, "FAKE_HEADLESS_MODE": "hang"}
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "universal_evolve.cli",
            "shim",
            "headless",
            "--policy",
            str(out / "shim.toml"),
            "--",
            *shinka_argv(tmp_path),
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 60
        while not calls(tmp_path) and time.monotonic() < deadline:
            time.sleep(0.1)
        [call] = calls(tmp_path)
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
    assert process.returncode == 128 + signal.SIGTERM
    assert not alive(call["pid"])
    [row] = sidecar(out)
    assert row["outcome"] == "cancelled"
    assert row["usage"]["usage_status"] == "missing"


def test_shinka_timeout_always_covers_the_shim(task, tmp_path, monkeypatch):
    out = export(
        task, tmp_path, overrides=("budget.cost_usd=5", "proposer.timeout='60s'")
    )
    expected = (
        60
        + headless.KILL_MARGIN
        + shim.PREFLIGHT_SECONDS
        + shim.GRACEFUL_SECONDS
        + shim.CLEANUP_SECONDS
    )
    assert (
        f"export SHINKA_HEADLESS_TIMEOUT={expected}\n" in (out / "run.sh").read_text()
    )
    assert tomllib.loads((out / "shim.toml").read_text())["shinka_timeout"] == expected
    assert json.loads((out / "export.json").read_text())["shinka_timeout_seconds"] == (
        expected
    )
    # Too short a Shinka timeout would kill the shim mid-call: refused, nothing runs.
    monkeypatch.setenv("SHINKA_HEADLESS_TIMEOUT", "60")
    assert shim.run(out / "shim.toml", shinka_argv(tmp_path)) == (
        "",
        shim.DEADLINE_REFUSED,
    )
    assert sidecar(out)[0]["outcome"] == "deadline"
    assert calls(tmp_path) == []


def test_check_runs_the_preflight_only(task, tmp_path):
    out = export(task, tmp_path)
    assert shim.run(out / "shim.toml", ["--check"]) == ("available\n", 0)
    assert calls(tmp_path) == []
    assert not (out / "usage-sidecar.jsonl").exists()
