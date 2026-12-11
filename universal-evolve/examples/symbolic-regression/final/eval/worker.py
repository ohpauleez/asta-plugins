"""The untrusted child: imports the candidate and runs ``problem.call`` for each case.

The protocol uses private copies of stdin and stdout. The candidate's own
``print`` goes to stderr, and it reads end-of-file from stdin, so it cannot
corrupt the conversation with the harness.
"""

import importlib.util
import json
import os
import random
import signal
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
protocol_in = os.fdopen(os.dup(0), "r", buffering=1)
protocol_out = os.fdopen(os.dup(1), "w", buffering=1)
devnull = os.open(os.devnull, os.O_RDONLY)
os.dup2(devnull, 0)
os.dup2(2, 1)
sys.stdout = sys.stderr


class Stopped(BaseException):
    """The harness refused an oracle call (for example, the budget is spent)."""


class CaseTimeout(BaseException):
    """``problem.CASE_SECONDS`` ran out (a BaseException, so ``except Exception`` misses it)."""


def expire(signum, frame):
    raise CaseTimeout


signal.signal(signal.SIGALRM, expire)


def send(message):
    protocol_out.write(json.dumps(message, allow_nan=False) + "\n")
    protocol_out.flush()


def oracle(*args):
    send({"oracle": list(args)})
    reply = json.loads(protocol_in.readline() or "null") or {}
    if "stop" in reply:
        raise Stopped(reply["stop"])
    return reply["value"]


def describe(error):
    lines = traceback.format_exception(type(error), error, error.__traceback__)
    return "".join(line for line in lines if "/worker.py" not in line)[-4000:]


def load(path):
    spec = importlib.util.spec_from_file_location("problem", HERE / "problem.py")
    problem = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(problem)
    spec = importlib.util.spec_from_file_location("candidate", path)
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    return problem, candidate


def main():
    try:
        problem, candidate = load(sys.argv[1])
    except BaseException as error:  # the candidate failed to import
        message = describe(error)
        sys.stderr.write(message)
        for line in protocol_in:
            if json.loads(line).get("case") is not None:
                send({"error": "The candidate failed to load:\n" + message})
        return
    limit = getattr(problem, "CASE_SECONDS", None)
    for line in protocol_in:
        request = json.loads(line)
        rng = random.Random(f"{request['seed']}/{request['case']}")
        try:
            if limit:
                signal.setitimer(signal.ITIMER_REAL, limit)
            try:
                result = problem.call(candidate, request["input"], oracle, rng)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            try:
                send({"result": result})
            except (TypeError, ValueError):
                send({"error": "The result must be finite JSON data."})
        except Stopped as stop:
            send({"error": str(stop)})
        except CaseTimeout:
            send({"error": f"The case took longer than {limit} s."})
        except BaseException as error:
            message = describe(error)
            sys.stderr.write(message)
            send({"error": message})


if __name__ == "__main__":
    main()
