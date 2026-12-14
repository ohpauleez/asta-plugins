"""Candidate-running phase of the shared Python harness (trusted, untrusted company).

It runs the candidate in a child ``python -I`` process and talks to it over a
private pipe: one JSON message per line. For each case, the child calls the
candidate with ``case["input"]`` only; any oracle calls come back here, are
answered by ``problem.oracle`` and are counted, so the candidate cannot see the
oracle's hidden parameters or under-report its calls. The child gets no
``EVOLVE_*`` variables, and this process makes itself undumpable, so the child
cannot read the seed those parameters come from. Code in the same sandbox can
still read ``problem.py`` itself, so hidden parameters must come from the seed,
never from constants; ``evaluator-red-team`` is meant to probe what remains.

Writes ``{exec_out}/outputs.json``: one ``{id, result, calls, error}`` per case.
Candidate failures are recorded per case; only a harness failure exits non-zero.
Exit 3 means the environment lacks a module in ``problem.REQUIRES``.
"""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENVIRONMENT_FAILED = 3


def load_problem():
    spec = importlib.util.spec_from_file_location("problem", HERE / "problem.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def forward(stream):
    """Pass the child's stderr through, so it reaches stderr.log and {exec_log}."""
    for chunk in iter(lambda: stream.read(65536), b""):
        sys.stderr.buffer.write(chunk)
        sys.stderr.buffer.flush()


def undumpable():
    """Hide this process's environment and memory from same-user processes.

    With PR_SET_DUMPABLE cleared, ``/proc/<pid>/environ`` and ``mem`` fail the
    kernel's ptrace access check, so the child cannot read ``EVOLVE_SEED`` there.
    """
    try:
        import ctypes

        ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE
    except (OSError, AttributeError):
        pass


def main():
    undumpable()
    problem = load_problem()
    # Exit 3: the environment lacks what the task needs; not the candidate's fault.
    missing = [
        name
        for name in getattr(problem, "REQUIRES", ())
        if importlib.util.find_spec(name) is None
    ]
    if missing:
        sys.stderr.write(f"{sys.executable} lacks: {', '.join(missing)}\n")
        sys.exit(ENVIRONMENT_FAILED)
    regime = os.environ.get("UE_REGIME", "development")
    seed = int(os.environ["EVOLVE_SEED"])
    cases = problem.cases(seed, regime)
    # The candidate's own randomness: reproducible, but it does not reveal the seed.
    child_seed = hashlib.sha256(f"candidate-rng/{seed}".encode()).hexdigest()[:16]
    limit = getattr(problem, "MAX_CALLS", None)
    candidate = Path(os.environ["EVOLVE_CANDIDATE"]) / problem.CANDIDATE
    environment = {k: v for k, v in os.environ.items() if not k.startswith("EVOLVE_")}
    child = subprocess.Popen(
        [sys.executable, "-I", str(HERE / "worker.py"), str(candidate)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=environment,
    )
    forwarding = threading.Thread(target=forward, args=(child.stderr,), daemon=True)
    forwarding.start()
    outputs = []

    def send(message):
        child.stdin.write((json.dumps(message, allow_nan=False) + "\n").encode())
        child.stdin.flush()

    def receive():
        line = child.stdout.readline()
        return json.loads(line) if line else None

    for case in cases:
        record = {"id": case["id"], "result": None, "calls": 0, "error": None}
        outputs.append(record)
        try:
            send({"case": case["id"], "input": case["input"], "seed": child_seed})
        except (BrokenPipeError, OSError):
            record["error"] = "The candidate process exited before this case."
            continue
        while True:
            try:
                message = receive()
            except ValueError:
                message = {"error": "The candidate broke the harness protocol."}
            if message is None:
                record["error"] = record["error"] or "The candidate process exited."
                break
            if "oracle" in message:
                record["calls"] += 1
                if limit is not None and record["calls"] > limit:
                    record["error"] = f"More than {limit} oracle calls."
                    send({"stop": record["error"]})
                    continue
                try:
                    value = problem.oracle(case, message["oracle"])
                    send({"value": value})
                except Exception as exc:  # the candidate passed bad arguments
                    send({"stop": f"Invalid oracle call: {exc}"})
                continue
            if "result" in message:
                record["result"] = message["result"]
            else:
                record["error"] = record["error"] or message.get("error")
            break
    try:
        child.stdin.close()
    except OSError:
        pass
    child.wait()
    # Everything the child wrote reaches stderr.log before this phase ends.
    forwarding.join(timeout=5)
    (Path(os.environ["EVOLVE_EXEC_OUT"]) / "outputs.json").write_text(
        json.dumps(outputs, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
