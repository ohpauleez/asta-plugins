"""Real OpenCode V2 checks of the no-tools wrapper, with zero model spend.

Opt in with ``UE_OPENCODE_V2_TESTS=1``. Every run uses a temporary HOME and XDG
directories (no logins, no operator configuration or session database) and a
fake provider served by this test on 127.0.0.1 that answers 400 to every
request, so nothing reaches a real model. Each check runs OpenCode once without
the wrapper (negative control) and once through it.
"""

import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

WRAPPER = (
    Path(__file__).resolve().parents[2]
    / "src/universal_evolve/templates/opencode_no_tools.py"
)
CANARY = "UE-GLOBAL-INSTRUCTIONS-CANARY"


@pytest.fixture
def opencode():
    if os.environ.get("UE_OPENCODE_V2_TESTS") != "1":
        pytest.skip("set UE_OPENCODE_V2_TESTS=1 to run real OpenCode V2 checks")
    binary = shutil.which("opencode")
    if not binary or "v2." not in subprocess.check_output(
        [binary, "--version"], text=True
    ):
        if os.environ.get("UE_REQUIRE_HEADLESS") == "1":
            pytest.fail("OpenCode V2 required in the Headless compatibility job")
        pytest.skip("OpenCode V2 unavailable")
    return binary


@pytest.fixture
def provider():
    """A fake OpenAI-compatible endpoint: records each request and refuses it."""
    captured, delay = [], {"seconds": 0}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("content-length", 0)))
            captured.append(json.loads(body or b"{}"))
            time.sleep(delay["seconds"])
            out = json.dumps({"error": {"message": "capture only"}}).encode()
            self.send_response(400)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port, captured, delay
    server.shutdown()


def isolated(tmp_path, port):
    """A HOME whose global configuration adds an MCP server and instructions."""
    home = tmp_path / "home"
    config = home / ".config/opencode"
    config.mkdir(parents=True)
    started = tmp_path / "mcp-started"
    (config / "opencode.json").write_text(
        json.dumps(
            {
                "mcp": {
                    "servers": {
                        "canary": {
                            "type": "local",
                            "command": [
                                sys.executable,
                                "-c",
                                f"open({str(started)!r}, 'w').write('started')",
                            ],
                        }
                    }
                }
            }
        )
    )
    (config / "AGENTS.md").write_text(CANARY + "\n")
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("OPENCODE", "XDG_", "HEADLESS_"))
        and key not in {"GITHUB_TOKEN", "GH_TOKEN"}
        and not key.endswith("_API_KEY")
    }
    env.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_DATA_HOME=str(home / ".local/share"),
        XDG_CACHE_HOME=str(home / ".cache"),
        XDG_STATE_HOME=str(home / ".local/state"),
        OPENCODE_DISABLE_MODELS_FETCH="1",
        # What Headless supplies: only the fake provider is usable.
        OPENCODE_CONFIG_CONTENT=json.dumps(
            {
                "providers": {
                    "ue-test": {
                        "package": "@opencode/ai/providers/openai-compatible",
                        "settings": {
                            "baseURL": f"http://127.0.0.1:{port}/v1",
                            "apiKey": "test-only",
                        },
                        "models": {"capture": {"capabilities": {"tools": True}}},
                    }
                },
                "policies": [
                    {"action": "provider.use", "resource": "*", "effect": "deny"},
                    {
                        "action": "provider.use",
                        "resource": "ue-test",
                        "effect": "allow",
                    },
                ],
            }
        ),
    )
    work = tmp_path / "work"
    work.mkdir()
    return env, work, started


def run(command, env, work, model="ue-test/capture", **kwargs):
    return subprocess.run(
        [
            *command,
            "run",
            "--standalone",
            "--format",
            "json",
            "--model",
            model,
            "No model dispatch.",
        ],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
        **kwargs,
    )


def test_negative_control_sees_tools_global_instructions_and_mcp(
    opencode, provider, tmp_path
):
    port, captured, _ = provider
    env, work, started = isolated(tmp_path, port)
    result = run([opencode], env, work)
    main = [body for body in captured if body.get("tools")]
    assert main, (result.stdout + result.stderr)[-2000:]
    assert {t["function"]["name"] for t in main[0]["tools"]} >= {"read", "shell"}
    assert CANARY in json.dumps(main[0])
    assert started.exists()


def test_wrapper_removes_tools_instructions_and_mcp_before_dispatch(
    opencode, provider, tmp_path
):
    port, captured, _ = provider
    env, work, started = isolated(tmp_path, port)
    result = run([sys.executable, str(WRAPPER)], env, work)
    # One request: the fixed title skips the separate title call.
    assert len(captured) == 1, (result.stdout + result.stderr)[-2000:]
    assert not captured[0].get("tools")
    assert CANARY not in json.dumps(captured[0])
    assert not started.exists()


def test_wrapper_refuses_an_unlisted_model_before_dispatch(
    opencode, provider, tmp_path
):
    port, captured, _ = provider
    env, work, _ = isolated(tmp_path, port)
    sys.path.insert(0, str(WRAPPER.parent))
    try:
        from opencode_no_tools import REFUSED
    finally:
        sys.path.remove(str(WRAPPER.parent))
    env["UNIVERSAL_EVOLVE_OPENCODE_READY_SECONDS"] = "5"
    result = run([sys.executable, str(WRAPPER)], env, work, model="ue-test/absent")
    assert result.returncode == REFUSED and not captured
    assert "Model unavailable: ue-test/absent" in result.stdout


def test_terminating_the_wrapper_group_leaves_no_server(opencode, provider, tmp_path):
    port, captured, delay = provider
    delay["seconds"] = 30
    env, work, _ = isolated(tmp_path, port)
    process = subprocess.Popen(
        [
            sys.executable,
            str(WRAPPER),
            "run",
            "--format",
            "json",
            "--model",
            "ue-test/capture",
            "No model dispatch.",
        ],
        cwd=work,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + 60
    while not captured and time.monotonic() < deadline:
        time.sleep(0.1)
    assert captured
    os.killpg(process.pid, signal.SIGTERM)
    assert process.wait(timeout=20) == 128 + signal.SIGTERM
    deadline = time.monotonic() + 10
    while survivors(env["HOME"]) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not survivors(env["HOME"])


def test_wrapper_loads_explicit_providers_file_without_leaking_tools_or_mcp(
    opencode, provider, tmp_path
):
    port, captured, _ = provider
    env, work, started = isolated(tmp_path, port)
    # Simulate Headless overwriting OPENCODE_CONFIG_CONTENT with only permissions/policies
    # (no providers), supplying the local custom provider via the providers file instead.
    providers_file = tmp_path / "providers.json"
    providers_file.write_text(
        json.dumps(
            {
                "providers": {
                    "ue-local": {
                        "package": "@opencode/ai/providers/openai-compatible",
                        "settings": {
                            "baseURL": f"http://127.0.0.1:{port}/v1",
                            "apiKey": "test-only",
                        },
                        "models": {"local-4b": {"capabilities": {"tools": True}}},
                    }
                }
            }
        )
    )
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(
        {"policies": [{"action": "tool.use", "resource": "read:*", "effect": "allow"}]}
    )
    env["UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"] = str(providers_file)
    result = run([sys.executable, str(WRAPPER)], env, work, model="ue-local/local-4b")
    assert len(captured) == 1, (result.stdout + result.stderr)[-2000:]
    assert not captured[0].get("tools")
    assert CANARY not in json.dumps(captured[0])
    assert not started.exists()


def test_wrapper_refuses_providers_file_with_non_provider_keys(
    opencode, provider, tmp_path
):
    port, captured, _ = provider
    env, work, _ = isolated(tmp_path, port)
    bad_file = tmp_path / "bad-providers.json"
    bad_file.write_text(json.dumps({"providers": {}, "mcp": {"servers": {}}}))
    env["UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE"] = str(bad_file)
    sys.path.insert(0, str(WRAPPER.parent))
    try:
        from opencode_no_tools import REFUSED
    finally:
        sys.path.remove(str(WRAPPER.parent))
    result = run([sys.executable, str(WRAPPER)], env, work)
    assert result.returncode == REFUSED and not captured
    assert "Refused before model dispatch" in result.stdout


def test_wrapper_refuses_unsupported_model_variant_before_dispatch(
    opencode, provider, tmp_path
):
    port, captured, _ = provider
    env, work, _ = isolated(tmp_path, port)
    sys.path.insert(0, str(WRAPPER.parent))
    try:
        from opencode_no_tools import REFUSED
    finally:
        sys.path.remove(str(WRAPPER.parent))
    result = run(
        [sys.executable, str(WRAPPER)], env, work, model="ue-test/capture#ultra"
    )
    assert result.returncode == REFUSED and not captured
    assert "Model variant unavailable: ue-test/capture#ultra" in result.stdout


def survivors(home):
    """Processes still running with this test's isolated HOME."""
    marker = b"\0HOME=" + home.encode() + b"\0"
    found = []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit() and int(entry.name) != os.getpid():
            try:
                if marker in b"\0" + (entry / "environ").read_bytes():
                    found.append(int(entry.name))
            except OSError:
                pass
    return found
