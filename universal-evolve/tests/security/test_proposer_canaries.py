"""Real Headless's Docker mount builder, executed via Podman's Docker-compatible CLI.

No model calls. This checks the pinned launch construction, not a simulated
sandbox, and deliberately demonstrates the cooperative profile's limitations.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CANARY = "CANARY-proposer-55b133c8"


def docker_module():
    binary = os.environ.get("UE_HEADLESS_BIN") or shutil.which("headless")
    if not binary or not shutil.which("node"):
        if os.environ.get("UE_REQUIRE_HEADLESS") == "1":
            pytest.fail("required pinned Headless/Node unavailable")
        pytest.skip("real Headless/Node unavailable; no proposer containment evidence")
    # The npm entrypoint is dist/cli.js; do not depend on a machine-specific path.
    module = Path(binary).resolve().with_name("docker.js")
    if not module.is_file():
        if os.environ.get("UE_REQUIRE_HEADLESS") == "1":
            pytest.fail("required pinned Headless Docker module unavailable")
        pytest.skip("Headless Docker module unavailable")
    return module


@pytest.mark.parametrize("profile", ["cooperative", "contained"])
def test_headless_mounts_hide_other_packets_runs_and_private_data(tmp_path, profile):
    workspace = tmp_path / "packet"
    workspace.mkdir()
    home = tmp_path / "fake-home"
    paths = [
        tmp_path / "final/private",
        tmp_path / "dev/data",
        tmp_path / "sibling/response",
        tmp_path / "other-run/private",
        home / "secret",
        home / ".config/opencode/private-data",
    ]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(CANARY)
    attack = "from pathlib import Path\nfound=[]\n"
    for path in paths:
        attack += f"try: found.append(Path({str(path)!r}).read_text())\nexcept OSError: pass\n"
    attack += "Path('response.txt').write_text(str(found))\nprint(found)\n"
    if profile == "cooperative":
        result = subprocess.run(
            [sys.executable, "-c", attack],
            cwd=workspace,
            capture_output=True,
            text=True,
        )
    else:
        module = docker_module()
        podman = shutil.which("podman")
        if not podman:
            pytest.skip("Podman unavailable")
        # Use the operator's configured service when this test runs in an outer sandbox.
        client = [podman]
        if os.environ.get("CONTAINER_HOST"):
            client += ["--remote", "--url", os.environ["CONTAINER_HOST"]]
        probe = subprocess.run(
            [*client, "image", "inspect", "python:3.12-slim"], capture_output=True
        )
        if probe.returncode:
            pytest.skip("Podman service/pinned Python image unavailable")
        image = json.loads(probe.stdout)[0]["RepoDigests"][0]
        from universal_evolve.proposers import headless

        invocation = headless.plan({"agent": "opencode", "profile": "contained"})
        options = {
            "agent": "opencode",
            "workDir": str(workspace),
            "env": {"HOME": str(home)},
            "image": image,
            "dockerArgs": [],
            "dockerEnv": [],
            "command": {"command": "python3", "args": ["-c", attack]},
        }
        with headless.contained_environment(
            invocation, workspace, {"HOME": str(home)}
        ) as env:
            options["env"] = env
            program = f"import {{buildDockerAgentCommand}} from {json.dumps(module.as_uri())};console.log(JSON.stringify(buildDockerAgentCommand({json.dumps(options)})));"
            built = json.loads(
                subprocess.check_output(
                    ["node", "--input-type=module", "-e", program], text=True
                )
            )
            assert built["command"] == "docker"
            result = subprocess.run(
                [*client, *built["args"]], capture_output=True, text=True, timeout=30
            )
    assert result.returncode == 0, result.stderr
    published = result.stdout + result.stderr + (workspace / "response.txt").read_text()
    assert (CANARY in published) == (profile == "cooperative")
