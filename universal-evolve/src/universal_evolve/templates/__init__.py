"""Task scaffolds. The small synthetic examples are smoke tests, not benchmarks."""

import json
import random
from importlib.resources import files
from pathlib import Path

from ..errors import EvolveError
from ..formats import atomic_write, toml_dump

TEMPLATES = ("python-function", "external", "prompt", "model-discovery")
PYTHON_SEED = b"""def transform(values: list[float]) -> list[float]:
    # EVOLVE-BLOCK-START
    return list(values)
    # EVOLVE-BLOCK-END
"""
MODEL_SEED = b'''# EVOLVE-BLOCK-START
def fit(X: list[float], y: list[float]) -> list[float]:
    """Least-squares line through the fit split."""
    n = len(X)
    mx, my = sum(X) / n, sum(y) / n
    sxx = sum((x - mx) ** 2 for x in X)
    slope = sum((x - mx) * (v - my) for x, v in zip(X, y)) / sxx
    return [slope, my - slope * mx]


def expression(X: list[float], theta: list[float]) -> list[float]:
    return [theta[0] * x + theta[1] for x in X]
# EVOLVE-BLOCK-END
'''
PYTHON_SELF_CHECK = b"""import importlib.util
import math
import pathlib
import sys

spec = importlib.util.spec_from_file_location("solution", pathlib.Path(sys.argv[1]) / "solution.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
out = mod.transform([1.0, 2.0, 3.0])
if not isinstance(out, list) or len(out) != 3 or any(not math.isfinite(v) for v in out):
    raise SystemExit("transform([1.0, 2.0, 3.0]) must return a 3-element list of finite floats")
"""
MODEL_SELF_CHECK = b"""import importlib.util
import math
import pathlib
import sys

spec = importlib.util.spec_from_file_location("law", pathlib.Path(sys.argv[1]) / "law.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
xs, ys = [1.0, 2.0, 3.0], [2.0, 4.0, 6.0]
theta = mod.fit(xs, ys)
pred = mod.expression(xs, theta)
if len(pred) != len(xs) or any(not math.isfinite(v) for v in pred):
    raise SystemExit("expression(X, theta) must return one finite value per input")
"""
# Each external language: the candidate file, a seed that echoes its input, a
# negative control that prints nothing, and the fixed offline build.
EXTERNAL = {
    "c": {
        "path": "program.c",
        "seed": b"""#include <stdio.h>

int main(void) {
    double x;
    while (scanf("%lf", &x) == 1) {
        // EVOLVE-BLOCK-START
        double y = x;
        // EVOLVE-BLOCK-END
        printf("%.17g\\n", y);
    }
    return 0;
}
""",
        "negative": b"int main(void) { return 0; }\n",
        "build": [
            [
                "cc",
                "-O2",
                "-std=c11",
                "{candidate}/program.c",
                "-o",
                "{scratch}/program",
                "-lm",
            ]
        ],
        "run": ["{scratch}/program"],
        "env": {},
        "timeout": "30s",
    },
    "rust": {
        "path": "main.rs",
        "seed": b"""use std::io::{self, BufRead, Write};

fn main() {
    let stdin = io::stdin();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in stdin.lock().lines() {
        let x: f64 = line.unwrap().trim().parse().unwrap();
        // EVOLVE-BLOCK-START
        let y = x;
        // EVOLVE-BLOCK-END
        writeln!(out, "{:?}", y).unwrap();
    }
}
""",
        "negative": b"fn main() {}\n",
        "build": [
            [
                "rustc",
                "-O",
                "--edition",
                "2021",
                "{candidate}/main.rs",
                "-o",
                "{scratch}/program",
            ]
        ],
        "run": ["{scratch}/program"],
        "env": {},
        "timeout": "60s",
    },
    "go": {
        "path": "main.go",
        "seed": b"""package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"strings"
)

func main() {
	scanner := bufio.NewScanner(os.Stdin)
	writer := bufio.NewWriter(os.Stdout)
	defer writer.Flush()
	for scanner.Scan() {
		x, err := strconv.ParseFloat(strings.TrimSpace(scanner.Text()), 64)
		if err != nil {
			continue
		}
		// EVOLVE-BLOCK-START
		y := x
		// EVOLVE-BLOCK-END
		fmt.Fprintln(writer, strconv.FormatFloat(y, 'g', -1, 64))
	}
}
""",
        "negative": b"package main\n\nfunc main() {}\n",
        "build": [["go", "build", "-o", "{scratch}/program", "{candidate}/main.go"]],
        "run": ["{scratch}/program"],
        # Offline, and every cache inside the launch's scratch directory.
        "env": {
            "GOCACHE": "{scratch}/go-cache",
            "GOPATH": "{scratch}/go-path",
            "GOPROXY": "off",
            "GOTOOLCHAIN": "local",
            "GOTELEMETRY": "off",
            "CGO_ENABLED": "0",
        },
        "timeout": "60s",
    },
    "java": {
        "path": "Main.java",
        "seed": b"""import java.io.BufferedReader;
import java.io.InputStreamReader;

public class Main {
    public static void main(String[] args) throws Exception {
        BufferedReader reader = new BufferedReader(new InputStreamReader(System.in));
        StringBuilder out = new StringBuilder();
        String line;
        while ((line = reader.readLine()) != null) {
            double x = Double.parseDouble(line.trim());
            // EVOLVE-BLOCK-START
            double y = x;
            // EVOLVE-BLOCK-END
            out.append(y).append('\\n');
        }
        System.out.print(out);
    }
}
""",
        "negative": b"public class Main {\n    public static void main(String[] args) {}\n}\n",
        # The JVM reserves address space up front: keep it within limits.memory_mb.
        "build": [
            [
                "javac",
                "-J-Xmx256m",
                "-J-XX:+UseSerialGC",
                "-d",
                "{scratch}/classes",
                "{candidate}/Main.java",
            ]
        ],
        "run": [
            "java",
            "-Xmx256m",
            "-XX:+UseSerialGC",
            "-cp",
            "{scratch}/classes",
            "Main",
        ],
        "env": {},
        "timeout": "60s",
    },
}


def _model_data(directory: Path):
    """Synthetic power-law groups: fit on [1, 10]; extrapolate to [10, 30]; final [30, 100]."""
    rng = random.Random(20260611)
    laws = {"g1": (5.0, 0.5, 1.0), "g2": (3.0, 0.8, 0.5), "g3": (8.0, 0.3, 2.0)}

    def sample(law, low, high, n):
        a, b, c = law
        xs = sorted(rng.uniform(low, high) for _ in range(n))
        return xs, [(a * x**-b + c) * (1 + rng.gauss(0, 0.01)) for x in xs]

    ranges = {"fit": (1, 10, 60), "extrapolate": (10, 30, 30), "final": (30, 100, 30)}
    data = {
        name: {g: sample(law, *ranges[name]) for g, law in laws.items()}
        for name in ranges
    }

    def write(path, value):
        atomic_write(directory / path, json.dumps(value, indent=1) + "\n")

    write(
        "eval/data/fit.json", {g: {"X": x, "y": y} for g, (x, y) in data["fit"].items()}
    )
    write(
        "eval/data/extrapolate.json",
        {g: {"X": x} for g, (x, _) in data["extrapolate"].items()},
    )
    write(
        "eval/answers/extrapolate.json",
        {g: {"y": y} for g, (_, y) in data["extrapolate"].items()},
    )
    # The final fits on all development data and predicts a disjoint regime.
    write(
        "final/eval/data/fit.json",
        {
            g: {
                "X": data["fit"][g][0] + data["extrapolate"][g][0],
                "y": data["fit"][g][1] + data["extrapolate"][g][1],
            }
            for g in laws
        },
    )
    write(
        "final/eval/data/extrapolate.json",
        {g: {"X": x} for g, (x, _) in data["final"].items()},
    )
    write(
        "final/eval/answers/extrapolate.json",
        {g: {"y": y} for g, (_, y) in data["final"].items()},
    )


def _copy(directory: Path, package: str, names, *, subdirs=("eval", "final/eval")):
    for subdir in subdirs:
        for name in names:
            atomic_write(
                directory / subdir / name,
                files(__package__).joinpath(package, name).read_bytes(),
            )


def _name(directory: Path) -> str:
    name = directory.name.lower().replace("_", "-")
    if (
        not name
        or len(name) > 64
        or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in name)
    ):
        name = "example-task"
    name = name.strip("-") or "example-task"
    while "--" in name:
        name = name.replace("--", "-")
    return name


def _split(inputs, execute_inputs, timeout="10s", final=False):
    """The [evaluate] or [final] table of a split-mode scaffold."""
    spec = {
        "execute": ["python3", "-I", "{task}/eval/execute.py"],
        "score": ["python3", "-I", "{task}/eval/score.py"],
        "inputs": inputs,
        "execute_inputs": execute_inputs,
        "env": {"UE_REGIME": "final"} if final else {},
    }
    if final:
        spec.update(
            dir="final", kind="heldout", dataset_version="synthetic-extrapolation-v1"
        )
    else:
        spec["timeout"] = timeout
    return spec


def init(directory: Path, *, template="python-function", language=None):
    if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        raise EvolveError("init_directory_not_empty", 2)
    if template not in TEMPLATES:
        raise EvolveError("unknown_template", 2)
    if template == "external" and (language or "c") not in EXTERNAL:
        raise EvolveError(f"external_languages_are: {', '.join(EXTERNAL)}", 2)
    if template in {"python-function", "model-discovery"} and language not in {
        None,
        "python",
    }:
        raise EvolveError("this_scaffold_requires_python")
    if template == "prompt" and language not in {None, "text", "markdown"}:
        raise EvolveError("prompt_scaffold_requires_text")
    directory.mkdir(parents=True, exist_ok=True)
    harness = ["eval/execute.py", "eval/worker.py", "eval/problem.py"]
    if template == "python-function":
        path, seed, language = "solution.py", PYTHON_SEED, "python"
        negative = b"def transform(values):\n    return []\n"
        _copy(directory, "harness", ["execute.py", "worker.py", "score.py"])
        _copy(directory, "python_function", ["problem.py", "judge.py"])
        inputs = ["eval/*.py"]
        evaluate, final = _split(inputs, harness), _split(inputs, harness, final=True)
        (directory / "self_check.py").write_bytes(PYTHON_SELF_CHECK)
        evaluate["self_check"] = {
            "command": ["python3", "-I", "{task}/self_check.py", "{candidate}"],
            "timeout": "15s",
        }
        description = "Map each finite real x to x*x, preserving input order and length. Score is mean squared error (minimize).\n"
    elif template == "model-discovery":
        path, seed, language = "law.py", MODEL_SEED, "python"
        negative = b"def fit(X, y):\n    return []\n\n\ndef expression(X, theta):\n    return []\n"
        _copy(directory, "harness", ["execute.py", "worker.py", "score.py"])
        _copy(directory, "model_discovery", ["problem.py", "judge.py"])
        _model_data(directory)
        visible = [*harness, "eval/data/*.json"]
        inputs = ["eval/*.py", "eval/data/*.json", "eval/answers/*.json"]
        evaluate = _split(inputs, visible, "60s")
        (directory / "self_check.py").write_bytes(MODEL_SELF_CHECK)
        evaluate["self_check"] = {
            "command": ["python3", "-I", "{task}/self_check.py", "{candidate}"],
            "timeout": "15s",
        }
        final = _split(inputs, visible, final=True)
        description = (
            "Discover the law behind three groups of noisy data, each y = f(x) for scalar x.\n"
            "Implement fit(X, y) -> theta, which sees only the fit range x in [1, 10], and\n"
            "expression(X, theta), which predicts the extrapolation range x in [10, 30].\n"
            "Score is the mean normalized MSE over groups (minimize). The final fits on all\n"
            "development data and predicts x in [30, 100], a disjoint regime.\n"
        )
    elif template == "external":
        language = language or "c"
        spec = EXTERNAL[language]
        path, seed, negative = spec["path"], spec["seed"], spec["negative"]
        _copy(directory, "external", ["execute.py", "score.py", "inputs.py"])
        build = {k: spec[k] for k in ("build", "run", "env")}
        for subdir in ("eval", "final/eval"):
            atomic_write(
                directory / subdir / "build.json", json.dumps(build, indent=2) + "\n"
            )
        visible = ["eval/execute.py", "eval/inputs.py", "eval/build.json"]
        inputs = ["eval/*.py", "eval/build.json"]
        evaluate = _split(inputs, visible, spec["timeout"])
        final = _split(inputs, visible, final=True)
        description = (
            f"A {language} program reads one real x per line on stdin and must print x*x,\n"
            "one per line, in order. Score is mean squared error (minimize). The build is\n"
            "fixed and offline; change only the program.\n"
        )
    else:
        path, language = "prompt.md", "text"
        seed = b"Classify the input as positive or negative. Return only the label.\n"
        negative = b"Always answer unknown.\n"
        _copy(directory, "prompt", ["prompt.py"])
        # The evaluator runs outside this package, so it gets its own copy.
        for subdir in ("eval", "final/eval"):
            atomic_write(
                directory / subdir / "headless_usage.py",
                files("universal_evolve").joinpath("headless_usage.py").read_bytes(),
            )
        command = ["python3", "-I", "{task}/eval/prompt.py"]
        evaluate = {
            "command": command,
            "inputs": ["eval/*.py"],
            "timeout": "5m",
            "repeats": 3,
            "env": {
                "UE_MODEL": "SET-A-PINNED-MODEL",
                "UE_AUTHORIZE_MODEL_CALLS": "false",
            },
        }
        final = {
            "dir": "final",
            "kind": "heldout",
            "dataset_version": "synthetic-sentiment-v1",
            "command": command,
            "inputs": ["eval/*.py"],
            "env": {**evaluate["env"], "UE_REGIME": "final"},
        }
        description = "Classify synthetic text sentiment. Configure a pinned model and explicitly authorize evaluator model calls before validation.\n"
    config = {
        "schema": "universal-evolve/task/1",
        "task": {
            "name": _name(directory),
            "description": "task.md",
            "objective": "maximize" if template == "prompt" else "minimize",
        },
        "candidate": {
            "kind": "prompt" if template == "prompt" else "file",
            "root": "seed",
            "paths": [path],
            "language": language,
            "editable": "whole" if template == "prompt" else "evolve-block",
        },
        "evaluate": evaluate,
        "final": final,
        "budget": {"proposals": 20, "evaluations": 100, "final_evaluations": 20},
    }
    atomic_write(
        directory / "task.md",
        "# Synthetic smoke task\n\n"
        + description
        + "\nThis example establishes wiring, not scientific generalization. Keep the candidate interface fixed.\n",
    )
    atomic_write(directory / "seed" / path, seed)
    atomic_write(directory / "negative" / path, negative)
    atomic_write(directory / "evolve.toml", toml_dump(config))
    return {
        "task": str(directory.resolve()),
        "template": template,
        "language": language,
        "negative": str((directory / "negative").resolve()),
        "notice": "prompt evaluation requires explicitly authorized live model calls"
        if template == "prompt"
        else "synthetic smoke task, not a benchmark",
    }
