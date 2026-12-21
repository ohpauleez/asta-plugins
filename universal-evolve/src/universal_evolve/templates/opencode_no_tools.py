#!/usr/bin/env python3
"""Headless upstream binary replacement: OpenCode V2 with no model-visible tools.

Headless runs this file as its OpenCode binary (``OPENCODE_CLI_BIN``). For
``run`` it starts a private ``opencode serve --stdio`` on a port the server
chooses, with a random password passed in the environment, and connects the
CLI to it only after checking that:

- the server process is still alive, before and after readiness;
- the server announced a loopback URL, refuses an unauthenticated request and
  reports this process's own child PID;
- its configuration sources are only this wrapper's empty configuration
  directory and inline document (no global, project, system or Claude Code
  configuration);
- the requested model is listed.

The private server gets an empty ``XDG_CONFIG_HOME`` (the data directory, where
V2 keeps logins, is unchanged), no project configuration, and deny policies for
tools, MCP servers, plugins, skills and web search. Any failed check exits with
``REFUSED`` before a prompt is sent; there is no fallback to another server.
"""

import base64
import json
import os
import secrets
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# Exit status for a refusal before any model dispatch. Headless passes the
# agent's status through; no other part of this path uses it.
REFUSED = 86
# OpenCode loads some provider inventories (Copilot's) after it starts.
READY_SECONDS = 120
DENY = [
    {"action": action, "resource": "*", "effect": "deny"}
    for action in ("tool.use", "mcp.use", "plugin.use", "skill.use", "websearch.use")
]
# Inherited inline settings that could add tools, context or processes.
DROPPED = (
    "agent",
    "agents",
    "command",
    "commands",
    "mcp",
    "mode",
    "plugin",
    "plugins",
    "tools",
    "experimental",
    "autoshare",
)
PROXYLESS = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Refused(Exception):
    pass


def load_providers(path):
    """Load an explicit provider-only JSON document (no MCP, tools or policies)."""
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError) as exc:
        raise Refused(f"unreadable providers file: {exc}") from exc
    if (
        not isinstance(data, dict)
        or set(data) != {"providers"}
        or not isinstance(data["providers"], dict)
        or not all(
            isinstance(key, str) and key and isinstance(val, dict)
            for key, val in data["providers"].items()
        )
    ):
        raise Refused(
            "providers file must be a JSON object with only a 'providers' map"
        )
    return data["providers"]


def policy(content, extra_providers=None):
    """The inline configuration: inherited providers and policies, then the denies."""
    try:
        config = json.loads(content or "{}")
    except ValueError:
        config = {}
    if not isinstance(config, dict):
        config = {}
    for key in DROPPED:
        config.pop(key, None)
    if extra_providers:
        providers = config.get("providers")
        merged = dict(extra_providers)
        if isinstance(providers, dict):
            merged.update(providers)
        config["providers"] = merged
    inherited = config.get("policies")
    config.update(
        default_agent="build",
        permissions=[{"action": "*", "resource": "*", "effect": "deny"}],
        # The last matching statement wins, so the denies come last.
        policies=[*(inherited if isinstance(inherited, list) else []), *DENY],
        share="disabled",
        automations=False,
        websearch=False,
        lsp=False,
        formatter=False,
        snapshots=False,
        skills=[],
        instructions=[],
        references={},
    )
    return config


def environment(base, config_home, config):
    env = {
        key: value
        for key, value in base.items()
        if key
        not in {
            "OPENCODE_CONFIG",
            "OPENCODE_CONFIG_DIR",
            "OPENCODE_PASSWORD",
            "OPENCODE_SERVER_PASSWORD",
            "UNIVERSAL_EVOLVE_OPENCODE_BIN",
            "UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE",
            "OPENCODE_CLI_BIN",
            "OPENCODE_BIN",
            "HEADLESS_EXEC_WRAPPER",
        }
    }
    env.update(
        XDG_CONFIG_HOME=config_home,
        OPENCODE_CONFIG_CONTENT=json.dumps(config),
        OPENCODE_DISABLE_PROJECT_CONFIG="1",
        OPENCODE_CONFIG_PROJECT_DISABLE="1",
        OPENCODE_DISABLE_CLAUDE_CODE="1",
        OPENCODE_DISABLE_AUTOUPDATE="1",
    )
    return env


def request(url, path, password=None):
    headers = (
        {
            "Authorization": "Basic "
            + base64.b64encode(("opencode:" + password).encode()).decode()
        }
        if password
        else {}
    )
    try:
        with PROXYLESS.open(
            urllib.request.Request(url + path, headers=headers), timeout=5
        ) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, None


def announced(server, deadline):
    """The URL from the server's first stdout line (``serve --stdio``)."""
    line = b""
    while not line.endswith(b"\n"):
        if server.poll() is not None or time.monotonic() > deadline:
            raise Refused("private server exited or did not announce its URL")
        ready, _, _ = select.select([server.stdout], [], [], 0.2)
        if ready:
            chunk = os.read(server.stdout.fileno(), 4096)
            if not chunk:
                raise Refused("private server closed its output")
            line += chunk
    url = json.loads(line.split(b"\n", 1)[0]).get("url", "")
    parsed = urllib.parse.urlsplit(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or not parsed.port
        or parsed.username
        or parsed.password
    ):
        raise Refused("private server announced an unexpected URL")
    # Keep the pipe drained: a blocked writer would stall the server.
    threading.Thread(
        target=lambda: [None for _ in iter(lambda: server.stdout.read(65536), b"")],
        daemon=True,
    ).start()
    return f"http://127.0.0.1:{parsed.port}"


def verify(server, url, password, config_home, config, model, deadline):
    if request(url, "/api/model")[0] != 401:
        raise Refused("private server accepted an unauthenticated request")
    status, info = request(url, "/api/info", password)
    if status != 200 or not isinstance(info, dict) or info.get("pid") != server.pid:
        raise Refused("the responding server is not this wrapper's child")
    status, sources = request(url, "/api/config", password)
    root = os.path.realpath(config_home)
    if status != 200 or not isinstance(sources, list):
        raise Refused("private server configuration is unreadable")
    documents = 0
    for source in sources:
        if not isinstance(source, dict):
            raise Refused("unexpected configuration source")
        if source.get("type") == "directory" and (
            os.path.realpath(str(source.get("path"))) + os.sep
        ).startswith(root + os.sep):
            continue
        info = source.get("info")
        # The server normalizes some fields (such as "model"); the enforced
        # ones must come back exactly as written.
        if (
            source.get("type") == "document"
            and isinstance(info, dict)
            and isinstance(info.get("policies"), list)
            and info["policies"][-len(DENY) :] == DENY
            and info.get("permissions") == config["permissions"]
            and info.get("share") == "disabled"
        ):
            documents += 1
            continue
        raise Refused("unexpected configuration source: " + str(source.get("type")))
    if documents != 1:
        raise Refused("private server did not load the wrapper's policy")
    while True:
        if server.poll() is not None:
            raise Refused("private server exited")
        status, listed = request(url, "/api/model", password)
        data = listed.get("data", []) if isinstance(listed, dict) else []
        base_model, variant = (
            model.split("#", 1) if model and "#" in model else (model, None)
        )
        matched = next(
            (
                c
                for c in data
                if isinstance(c, dict)
                and (
                    c.get("providerID", "") + "/" + c.get("id", "") == base_model
                    if base_model
                    else True
                )
            ),
            None,
        )
        if matched is not None:
            if variant and isinstance(matched.get("variants"), list):
                available = [
                    v.get("id")
                    for v in matched["variants"]
                    if isinstance(v, dict) and v.get("id")
                ]
                if variant not in available:
                    shown = ", ".join(available) or "none"
                    raise Refused(
                        f"Model variant unavailable: {base_model}#{variant} "
                        f"(available: {shown}; pass --effort '' to omit)"
                    )
            break
        if time.monotonic() > deadline:
            raise Refused(
                f"Model unavailable: {base_model} "
                "(for custom local providers, pass --opencode-providers or set "
                "UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE)"
            )
        time.sleep(0.2)
    if server.poll() is not None:
        raise Refused("private server exited")


def stop(server):
    if server.poll() is None:
        try:
            server.stdin.close()
        except OSError:
            pass
        try:
            os.killpg(server.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    try:
        os.killpg(server.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    server.wait()


def interrupted(signum, frame):
    raise SystemExit(128 + signum)


def main():
    executable = os.environ.get("UNIVERSAL_EVOLVE_OPENCODE_BIN") or shutil.which(
        "opencode"
    )
    if not executable:
        raise SystemExit("OpenCode is unavailable")
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, interrupted)
    args = sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix="ue-opencode-config-") as config_home:
        if "run" not in args:
            config = policy(os.environ.get("OPENCODE_CONFIG_CONTENT"))
            env = environment(os.environ, config_home, config)
            result = subprocess.run([executable, *args], env=env)
            raise SystemExit(result.returncode if result.returncode >= 0 else 1)
        try:
            extra_providers = load_providers(
                os.environ.get("UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE")
            )
        except Exception as exc:
            print(
                json.dumps(
                    {
                        "type": "error",
                        "error": {
                            "type": "provider.no-route",
                            "message": "Refused before model dispatch: " + str(exc),
                        },
                    }
                ),
                flush=True,
            )
            raise SystemExit(REFUSED)
        config = policy(os.environ.get("OPENCODE_CONFIG_CONTENT"), extra_providers)
        env = environment(os.environ, config_home, config)
        model = None
        for i, arg in enumerate(args[:-1]):
            if arg in {"--model", "-m"}:
                model = args[i + 1]
        password = secrets.token_urlsafe(32)
        with tempfile.TemporaryFile() as logs:
            server = subprocess.Popen(
                [
                    executable,
                    "serve",
                    "--stdio",
                    "--hostname",
                    "127.0.0.1",
                    "--port",
                    "0",
                ],
                # The server stops when this pipe closes, even if the wrapper is killed.
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=logs,
                env={**env, "OPENCODE_PASSWORD": password},
                start_new_session=True,
            )
            try:
                deadline = time.monotonic() + float(
                    os.environ.get("UNIVERSAL_EVOLVE_OPENCODE_READY_SECONDS")
                    or READY_SECONDS
                )
                try:
                    url = announced(server, deadline)
                    verify(server, url, password, config_home, config, model, deadline)
                except Exception as exc:
                    # Whatever failed here failed before any prompt was sent.
                    print(
                        json.dumps(
                            {
                                "type": "error",
                                "error": {
                                    "type": "provider.no-route",
                                    "message": str(exc)
                                    if str(exc).startswith(
                                        (
                                            "Model unavailable",
                                            "Model variant unavailable",
                                        )
                                    )
                                    else "Refused before model dispatch: " + str(exc),
                                },
                            }
                        ),
                        flush=True,
                    )
                    raise SystemExit(REFUSED)
                args = [arg for arg in args if arg != "--standalone"]
                if "--title" not in args:
                    # A fixed title skips OpenCode's separate title-generation call.
                    args[args.index("run") + 1 : args.index("run") + 1] = [
                        "--title",
                        "universal-evolve",
                    ]
                result = subprocess.run(
                    [executable, *args, "--server", url],
                    env={**env, "OPENCODE_PASSWORD": password},
                )
                code = result.returncode
                # REFUSED is reserved for refusals before dispatch.
                raise SystemExit(
                    1 if code == REFUSED else code if code >= 0 else 128 - code
                )
            finally:
                stop(server)


if __name__ == "__main__":
    main()
