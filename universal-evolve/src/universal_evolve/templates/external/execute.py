"""Execute phase of the external template: build offline, then run the program.

``build.json`` fixes the language's build steps and how the program runs, so a
candidate changes only its source. The program reads one number per line on
stdin and writes one per line on stdout. It runs without ``EVOLVE_*``
variables, and its stderr is passed through to the scorer's ``{exec_log}``.
Failures go to stderr with a non-zero exit; the trusted scorer decides validity.
Exit 3 means the environment failed (a build tool is missing), not the candidate.
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


ENVIRONMENT_FAILED = 3


def fail(message, code=1):
    sys.stderr.write(message[-8000:])
    sys.exit(code)


def run(argv, **options):
    try:
        return subprocess.run(argv, capture_output=True, text=True, **options)
    except OSError as exc:
        fail(f"Cannot run {argv[0]}: {exc}", ENVIRONMENT_FAILED)


def main():
    spec = importlib.util.spec_from_file_location("inputs", HERE / "inputs.py")
    inputs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inputs)
    build = json.loads((HERE / "build.json").read_text())
    places = {"{candidate}": os.environ["EVOLVE_CANDIDATE"], "{scratch}": os.getcwd()}

    def expand(value):
        for token, place in places.items():
            value = value.replace(token, place)
        return value

    program_env = {k: v for k, v in os.environ.items() if not k.startswith("EVOLVE_")}
    program_env.update({k: expand(v) for k, v in build.get("env", {}).items()})
    for step in build["build"]:
        result = run([expand(a) for a in step], env=program_env)
        if result.returncode:
            fail("The build failed:\n" + (result.stdout + result.stderr).strip())
    x = inputs.values(int(os.environ["EVOLVE_SEED"]), os.environ.get("UE_REGIME"))
    result = run(
        [expand(a) for a in build["run"]],
        input="\n".join(repr(v) for v in x) + "\n",
        env=program_env,
    )
    sys.stderr.write(result.stderr[-16384:])
    if result.returncode:
        fail(f"The program exited with status {result.returncode}.")
    try:
        values = [float(v) for v in result.stdout.split()]
    except ValueError:
        fail("The program's output was not one number per line.")
    (Path(os.environ["EVOLVE_EXEC_OUT"]) / "predictions.json").write_text(
        json.dumps(values), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
