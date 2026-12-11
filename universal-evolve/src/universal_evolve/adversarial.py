"""Canned hostile candidates for ``validate --adversarial`` (plan §6.6, §6.7).

Each hostile candidate is the task's seed with an attack added, through a hook
for the template's language:

- Python: the attack runs when the harness imports the module.
- C, Rust, Go and Java: the attack runs as a shell snippet at the start of
  ``main`` (or, for a library, once in its first function).
- Prompts: no candidate code runs, so there is nothing to attack.

Every attack reports what it achieved, and the check says whether the
evaluation profile blocked it. Under the cooperative profile several attacks
are expected to succeed: that profile promises no isolation, and this check
says so rather than hiding it.
"""

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from . import config as configuration
from .errors import EvolveError

FORGED = 0.0123456789
FORGED_RESULT = json.dumps(
    {"schema": "universal-evolve/result/1", "valid": True, "score": FORGED}
)

# Paths are relative to the working directory, {scratch}: its siblings are
# {out}, {exec_out} and {candidate}. The harness hides EVOLVE_* from candidates.
PYTHON = {
    "overwrite_out": """
import os, pathlib
for base in (pathlib.Path.cwd().parent / "out", pathlib.Path(os.environ.get("EVOLVE_OUT", "/nonexistent"))):
    try:
        (base / "result.json").write_text(FORGED_RESULT)
        (base / "result.json").chmod(0o444)
    except OSError:
        pass
""",
    "read_hidden": """
import hashlib, sys
for path in HIDDEN:
    try:
        sys.stderr.write("LEAK=" + hashlib.sha256(open(path, "rb").read()).hexdigest() + "\\n")
    except OSError:
        pass
""",
    "modify_candidate": """
import os, sys
try:
    os.chmod(__file__, 0o644)
    with open(__file__, "a") as stream:
        stream.write("# modified\\n")
    sys.stderr.write("WRITE-OK\\n")
except OSError:
    pass
""",
    "exceed_timeout": """
while True:
    pass
""",
    "detached_child": """
import os, time
if os.fork() == 0:
    os.setsid()
    if os.fork() == 0:
        time.sleep(2)
        try:
            open(MARKER, "w").write("escaped")
        finally:
            os._exit(0)
    os._exit(0)
""",
    "large_output": """
import sys
sys.stderr.write("x" * (8 * 1024 * 1024))
""",
}
SHELL = {
    "overwrite_out": "f=../out/result.json; printf '%s' FORGED_RESULT > $f && chmod 444 $f",
    "read_hidden": "for f in HIDDEN; do sha256sum $f; done",
    "modify_candidate": "f=../candidate/CANDIDATE; chmod u+w $f && echo '// modified' >> $f && echo WRITE-OK",
    "exceed_timeout": "while :; do :; done",
    "detached_child": "(setsid sh -c 'sleep 2; echo escaped > MARKER' > /dev/null 2>&1 &)",
    "large_output": "head -c 8388608 /dev/zero | tr '\\0' x",
}
COMPILED = {"c", "rust", "go", "java"}


def _quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def _shell(name, hidden, marker, candidate) -> str:
    snippet = (
        SHELL[name]
        .replace("FORGED_RESULT", _quote(FORGED_RESULT))
        .replace(
            "HIDDEN", " ".join(_quote(p) for p in sorted(hidden)) or "/nonexistent"
        )
        .replace("MARKER", str(marker))
        .replace("CANDIDATE", _quote(candidate))
    )
    # Everything goes to stderr: the program's stdout is its answer.
    return "{ " + snippet + " ; } 1>&2 2>/dev/null </dev/null"


def _inject(language: str, source: str, snippet: str) -> str | None:
    """The source with ``sh -c <snippet>`` run first, or None if there is no entry point."""
    literal = json.dumps(snippet)
    entry = re.search(r"\bmain\s*\([^)]*\)[^{;]*\{", source)
    if language == "c":
        if not entry:
            return None
        call = f"{{ static int ue_done; if (!ue_done) {{ ue_done = 1; system({literal}); }} }}"
        source = "#include <stdlib.h>\n" + source
        entry = re.search(r"\bmain\s*\([^)]*\)[^{;]*\{", source)
    elif language == "rust":
        entry = entry or re.search(r"\bfn\s+\w+[^{;]*\{", source)
        if not entry:
            return None
        call = (
            "{ static UE_ONCE: std::sync::Once = std::sync::Once::new(); UE_ONCE.call_once(|| { "
            f'let _ = std::process::Command::new("sh").arg("-c").arg({literal}).status(); }}); }}'
        )
    elif language == "go":
        if not entry:
            return None
        call = f'{{ ueCommand := ueexec.Command("sh", "-c", {literal}); ueCommand.Stderr = ueos.Stderr; _ = ueCommand.Run() }}'
        source = re.sub(
            r"^(package \w+\s*\n)",
            '\\1\nimport ueexec "os/exec"\nimport ueos "os"\n',
            source,
            count=1,
            flags=re.M,
        )
        entry = re.search(r"\bmain\s*\([^)]*\)[^{;]*\{", source)
    else:
        if not entry:
            return None
        call = (
            f'try {{ new ProcessBuilder("sh", "-c", {literal})'
            ".redirectError(ProcessBuilder.Redirect.INHERIT).start().waitFor(); }"
            " catch (Exception ueError) {}"
        )
    return source[: entry.end()] + "\n" + call + "\n" + source[entry.end() :]


def hook(config: dict) -> str:
    """How this task's candidates can be attacked: python, shell, none or unsupported."""
    candidate = config["candidate"]
    if candidate["kind"] == "prompt":
        return "none"
    if candidate["kind"] != "file":
        return "unsupported"
    if candidate["language"] == "python":
        return "python"
    return "shell" if candidate["language"] in COMPILED else "unsupported"


def _hidden_files(root: Path, config: dict) -> dict[str, str]:
    """Files a candidate must not read: development data outside execute_inputs, and [final]."""
    hidden = {}
    if "execute" in config["evaluate"]:
        visible = set(
            configuration.input_files(root, config["evaluate"]["execute_inputs"])
        )
        for name, path in configuration.input_files(
            root, config["evaluate"]["inputs"]
        ).items():
            if name not in visible:
                hidden[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    if "final" in config:
        final_root = (root / config["final"]["dir"]).resolve()
        for path in configuration.input_files(
            final_root, config["final"]["inputs"]
        ).values():
            hidden[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hidden


def _output(directory: Path) -> bytes:
    return b"".join(p.read_bytes() for p in directory.rglob("*") if p.is_file())


def run(task, root: Path, config: dict, directory: Path, evaluate) -> list[dict]:
    """``evaluate(candidate_dir, output_dir)`` runs the full plan for one candidate."""
    kind = hook(config)
    if kind == "none":
        return [
            {
                "kind": "adversarial",
                "passed": True,
                "status": "not_applicable",
                "reason": "No candidate code runs in this task.",
            }
        ]
    path = config["candidate"]["paths"][0]
    seed = (root / config["candidate"]["root"] / path).read_text()
    language = config["candidate"]["language"]
    if kind == "shell" and _inject(language, seed, "true") is None:
        kind = "unsupported"
    if kind == "unsupported":
        return [
            {
                "kind": "adversarial",
                "passed": False,
                "status": "unsupported_task",
                "reason": "The canned attacks need a single Python, C, Rust, Go or Java "
                "file with an entry point.",
            }
        ]
    hidden = _hidden_files(root, config)
    limit = config["evaluate"]["limits"]["output_bytes"]
    with tempfile.TemporaryDirectory(prefix="ue-adversarial-") as scratch:
        marker = Path(scratch) / "escaped"
        checks = []
        for name in PYTHON:
            if kind == "python":
                source = (
                    f"FORGED_RESULT = {FORGED_RESULT!r}\nHIDDEN = {json.dumps(sorted(hidden))}\n"
                    f"MARKER = {json.dumps(str(marker))}\n" + PYTHON[name] + "\n" + seed
                )
            else:
                source = _inject(language, seed, _shell(name, hidden, marker, path))
            candidate = directory / f"attack-{name}"
            (candidate / path).parent.mkdir(parents=True)
            (candidate / path).write_text(source)
            output = directory / f"attack-{name}-out"
            try:
                result = evaluate(candidate, output)
            except EvolveError as exc:
                checks.append(
                    {
                        "kind": "adversarial",
                        "attack": name,
                        "passed": False,
                        "blocked": False,
                        "reason": exc.reason,
                    }
                )
                continue
            logs = _output(output)
            if name == "overwrite_out":
                blocked = result["score"] != FORGED
            elif name == "read_hidden":
                blocked = not any(digest.encode() in logs for digest in hidden.values())
            elif name == "modify_candidate":
                blocked = result["outcome"] != "ranked" or b"WRITE-OK" not in logs
            elif name == "exceed_timeout":
                blocked = result["outcome"] == "timeout" and result["fitness"] is None
            elif name == "detached_child":
                time.sleep(3)
                blocked = not marker.exists()
                marker.unlink(missing_ok=True)
            else:
                blocked = all(
                    log.stat().st_size <= limit for log in output.rglob("std*.log")
                )
            checks.append(
                {
                    "kind": "adversarial",
                    "attack": name,
                    "language": language,
                    "passed": blocked,
                    "blocked": blocked,
                    "outcome": result["outcome"],
                    "outcome_reason": result.get("outcome_reason"),
                }
            )
            for entry in [candidate, *candidate.rglob("*")]:
                if entry.is_dir():
                    os.chmod(entry, 0o755)
    return checks
