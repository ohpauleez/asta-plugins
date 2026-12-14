"""One physical call in a disposable process; stdin is the registration gate.

The runner owns deadlines, lease renewal, durable records and cancellation. This
process owns no store and cannot publish a candidate or a score.
"""

import asyncio
import base64
import importlib.util
import os
import signal
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .. import headless_usage
from ..formats import dumps, loads, read_regular
from . import headless


def command(config, workspace):
    start = time.monotonic()
    argv = [arg.replace("{workspace}", str(workspace)) for arg in config["command"]]
    result = subprocess.run(argv, cwd=workspace, capture_output=True)
    usage = headless_usage.normalize(None)
    if config.get("usage_file"):
        path = Path(config["usage_file"].replace("{workspace}", str(workspace)))
        try:
            usage = loads(read_regular(path.parent, path.name, 1048576))
        except (OSError, ValueError):
            pass
    # Files mode can succeed with empty stdout. Message mode cannot.
    raw = None
    if config["mode"] == "message":
        try:
            message = result.stdout.decode("utf-8")
        except UnicodeDecodeError:
            # A successful call returned malformed response bytes, not a failed
            # call. Preserve them for tell; do not retry a parse failure.
            message = "invalid_utf8_response"
            raw = base64.b64encode(result.stdout).decode("ascii")
    else:
        message = "files produced"
    row = asdict(
        headless._classify(
            1,
            result.returncode,
            message,
            usage,
            time.monotonic() - start,
            result.stderr.decode("utf-8", errors="replace"),
        )
    )
    if raw is not None:
        row["raw_message_b64"] = raw
    return row


def main():
    def interrupted(*_):
        # asyncio.run cancels the SDK task and lets its process-tree cleanup run.
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    request = loads(sys.stdin.buffer.readline())
    workspace = Path(request["workspace"])
    if request["config"]["kind"] == "command":
        row = command(request["config"], workspace)
    else:
        invocation = headless.plan(
            request["config"], trust_local=request["trust_local"]
        )
        options = {"binary": request["binary"], "container_name": request["container"]}
        with headless.contained_environment(invocation, workspace) as env:
            # The SDK merges os.environ back into any env it is given; this
            # disposable process has no other use for its own environment.
            os.environ.clear()
            os.environ.update(env)
            if importlib.util.find_spec("headless_cli"):
                attempt = asyncio.run(
                    headless.run_sdk(invocation, workspace, env=env, **options)
                )
            else:
                attempt = headless.run_cli(invocation, workspace, env=env, **options)
        row = asdict(attempt)
    print(dumps(row))


if __name__ == "__main__":
    main()
