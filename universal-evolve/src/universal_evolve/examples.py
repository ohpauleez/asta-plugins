"""Task transformations with explicit, evaluator-owned objective measurements."""

import re
import shutil
import tomllib
from pathlib import Path

from . import templates
from .errors import EvolveError
from .formats import toml_dump

# Scaffold objectives per template: distinct measurements, with bounds that hold
# the template's own seed (python-function: MSE 1.29, worst instance 3.67;
# model-discovery: NMSE 442, worst group 708) without clipping it.
SCAFFOLDS = {
    "python-function": {
        "mean_error": 4,
        "code_bytes": 4096,
        "worst_instance": 16,
        "median_instance": 4,
    },
    "model-discovery": {
        "mean_error": 2000,
        "code_bytes": 8192,
        "worst_instance": 4000,
        "median_instance": 2000,
    },
}
SCAFFOLD_JUDGE = """
_original_score = score
def score(cases, records):
    import os, statistics
    from pathlib import Path as _Path
    result = _original_score(cases, records)
    error = result.pop('score', None)
    if result.get('valid'):
        instances = [i['score'] for i in result.get('instances') or []] or [error]
        root = _Path(os.environ['EVOLVE_CANDIDATE'])
        measured = {
            'mean_error': error,
            'code_bytes': sum(p.stat().st_size for p in root.rglob('*') if p.is_file()),
            'worst_instance': max(instances),
            'median_instance': statistics.median(instances),
        }
        result['objectives'] = {name: measured[name] for name in NAMES}
    return result
"""
# Exactly one top-level ``N_PARAMS = <int>``; any other binding is invalid. The
# fit then uses that literal, passed from the trusted parent, not the runtime value.
PARAMETERS = '''

def declared_params():
    """(N_PARAMS as declared, None) or (None, why not), from the candidate's source."""
    import ast
    import os

    rule = (
        "Declare N_PARAMS exactly once, at the top level, as an integer literal from 1 to "
        f"{MAX_PARAMS} (for example N_PARAMS = 4), and never bind it any other way."
    )
    try:
        tree = ast.parse(
            (Path(os.environ.get("EVOLVE_CANDIDATE", "")) / CANDIDATE).read_bytes()
        )
    except (OSError, SyntaxError, ValueError):
        return None, CANDIDATE + " does not parse as Python."
    dynamic = {"globals", "locals", "vars", "setattr", "delattr", "exec", "eval", "compile"}
    declarations, bindings = [], 0
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "N_PARAMS"
        ):
            declarations.append(node.value)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name in dynamic or name.startswith("__"):
                return None, f"{CANDIDATE} may not use {name}. " + rule
            bindings += name == "N_PARAMS" and not isinstance(node.ctx, ast.Load)
        names = []
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            names = node.names
        elif isinstance(node, ast.alias):
            names = [node.asname or node.name.partition(".")[0], node.name]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, ast.arg):
            names = [node.arg]
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            names = [node.name]
        elif isinstance(node, ast.MatchMapping):
            names = [node.rest]
        if "N_PARAMS" in names or "*" in names:
            return None, rule
    value = declarations[0] if len(declarations) == 1 else None
    if (
        bindings != 1
        or not isinstance(value, ast.Constant)
        or type(value.value) is not int
        or not 1 <= value.value <= MAX_PARAMS
    ):
        return None, rule
    return value.value, None


_original_cases, _original_call = cases, call


def cases(seed, regime):
    declared, reason = declared_params()
    result = _original_cases(seed, regime)
    for case in result:
        case["input"].update(n_params=declared, n_params_error=reason)
    return result


def call(candidate, data, oracle, rng):
    import types

    if not data.get("n_params"):
        raise ValueError(data.get("n_params_error") or "N_PARAMS is not declared as required.")
    fitted = types.SimpleNamespace(N_PARAMS=data["n_params"], predict=candidate.predict)
    return _original_call(fitted, data, oracle, rng)
'''
PARSIMONIOUS_JUDGE = """
_original_score = score
def score(cases, records):
    import importlib.util
    spec = importlib.util.spec_from_file_location("problem", HERE / "problem.py")
    problem = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(problem)
    declared, reason = problem.declared_params()
    if reason:
        return {'valid': False, 'gates': {'declared_parameters': False}, 'feedback': reason}
    result = _original_score(cases, records)
    nmse = result.pop('score', None)
    if result.get('valid'):
        result['objectives'] = {'nmse': nmse, 'n_params': declared}
    return result
"""
# The extrapolation task scores log10 of the NMSE, and so does its objective: on a
# linear scale every reasonable fit normalizes to almost 1 (plan §17.1).
PARSIMONIOUS_LOG_JUDGE = PARSIMONIOUS_JUDGE.replace(
    "{'nmse': nmse, 'n_params': declared}", "{'log_nmse': nmse, 'n_params': declared}"
)
CHEBYSHEV = (
    "Objectives, both minimized; the engine combines them by Chebyshev scalarization with equal "
    "weights, so the worse of the two normalized values decides the combined score:\n\n"
)
WEIGHTED = (
    "Objectives, both minimized; the engine combines them as a weighted mean of the normalized "
    "values:\n\n"
)
CALLS = (
    "whole budget\n  normalizes to 0, so a search that stops once it has converged is "
    "rewarded.\n\n"
    "Each evaluation repeats this three times with new transforms; each objective is the mean "
    "over the repeats."
)
N_PARAMS_RULE = (
    "`N_PARAMS` must be declared exactly once, at the top level, as an integer literal (for "
    "example `N_PARAMS = 4`),\nand never bound any other way (no `+=`, second assignment, "
    "`global`, `globals()`, `setattr` or `exec`);\notherwise the candidate is invalid. The fit "
    "uses exactly that many parameters."
)
N_PARAMS_TERMS = (
    "- `n_params` (weight 1): `N_PARAMS`. Bounds [1, 12]. One parameter fewer is worth as much "
    "as about 0.03 less\n  `nmse`.\n\n" + N_PARAMS_RULE
)
N_PARAMS_LOG_TERMS = (
    "- `n_params` (weight 1): `N_PARAMS`. Bounds [1, 12]. One parameter fewer is worth as much "
    "as about 0.12 less\n  `log_nmse` (an NMSE about 1.3 times smaller).\n\n"
    + N_PARAMS_RULE
)
DESCRIPTIONS = {
    "budgeted-minimization": (
        CHEBYSHEV
        + "- `regret`: the mean normalized regret `(f(x) - f*) / (f_max - f*)` over five functions, "
        "where `f_max` is the\n  largest value on the box. Bounds [0, 1]; 0 is optimal.\n"
        "- `calls`: the mean number of calls of `f` per function. Bounds [10, 5,000]. Spending the "
        + CALLS
    ),
    "budgeted-minimization-10d": (
        CHEBYSHEV
        + "- `regret`: the mean normalized regret `(f(x) - f*) / (f_max - f*)` over five functions, "
        "where `f_max` is the\n  largest value at 2,048 fixed points of the box (its 1,024 corners "
        "and 1,024 uniform points), each\n  regret clipped to [0, 1]. Bounds [0, 1]; 0 is optimal.\n"
        "- `calls`: the mean number of calls of `f` per function. Bounds [10, 1,000]. Spending the "
        + CALLS
    ),
    "parsimonious-regression": (
        WEIGHTED
        + "- `nmse` (weight 3): the mean over the two laws of the normalized MSE (MSE divided by the "
        "variance of y).\n  Bounds [0, 1].\n" + N_PARAMS_TERMS
    ),
    "parsimonious-regression-extrapolation": (
        WEIGHTED
        + "- `log_nmse` (weight 3): log10 of the mean over the two laws of the normalized MSE (the "
        "MSE divided by the\n  variance of y over the law's whole development range). Bounds "
        "[-4, 0]; the noise alone gives about -3.6.\n" + N_PARAMS_LOG_TERMS
    ),
}
# Budgeted derivations: kind -> (the source task's call cap, the derived cap).
BUDGETED = {
    "budgeted-minimization": (1000, 5000),
    "budgeted-minimization-10d": (200, 1000),
}
PARSIMONIOUS = ("parsimonious-regression", "parsimonious-regression-extrapolation")


def scaffold(directory, *, template="python-function", language=None, count=2):
    """``init --objectives``: refused before anything is written for templates
    without a split judge."""
    if template not in SCAFFOLDS:
        raise EvolveError("multiobjective_scaffold_requires_split_template", 3)
    result = templates.init(directory, template=template, language=language)
    add_objectives(directory, count, template=template)
    return result


def add_objectives(task, count=2, *, template="python-function"):
    """Distinct objectives measured by the template's judge: a wiring example, not a benchmark."""
    task = Path(task)
    judges = list(task.glob("**/judge.py"))
    if template not in SCAFFOLDS or not judges:
        raise EvolveError("multiobjective_scaffold_requires_split_template", 3)
    config = tomllib.loads((task / "evolve.toml").read_text())
    config["task"].pop("objective")
    config["task"]["combine"] = "weighted"
    bounds = list(SCAFFOLDS[template].items())[:count]
    config["objectives"] = [
        {"name": name, "direction": "minimize", "lower": 0, "upper": upper}
        for name, upper in bounds
    ]
    for judge in judges:
        names = repr([name for name, _ in bounds])
        judge.write_text(judge.read_text() + f"\nNAMES = {names}\n" + SCAFFOLD_JUDGE)
    (task / "evolve.toml").write_text(toml_dump(config))


def _replace(text, old, new, *, pattern=False):
    result, count = (
        re.subn(old, lambda _: new, text, flags=re.S)
        if pattern
        else (text.replace(old, new), text.count(old))
    )
    if count != 1:
        raise EvolveError(f"multiobjective_source_changed: {old[:40]}")
    return result


def multiobjective(source, destination, kind):
    """Create a normative multi-objective development contract (plan §17.1).

    ``budgeted-*`` kinds derive from a function-minimization task, raising its
    call cap; ``parsimonious-*`` kinds derive from a symbolic-regression task.
    """
    if kind not in BUDGETED and kind not in PARSIMONIOUS:
        raise EvolveError(f"unknown_multiobjective_kind: {kind}", 2)
    source, destination = Path(source), Path(destination)
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns("__pycache__", "validation.json"),
    )
    config = tomllib.loads((destination / "evolve.toml").read_text())
    config["task"].update(name=kind)
    config["task"].pop("objective")
    description = (destination / config["task"]["description"]).read_text()
    description = _replace(
        description, r"Score: .*?(?=\n\n)", DESCRIPTIONS[kind], pattern=True
    )
    if kind in BUDGETED:
        cap, derived = BUDGETED[kind]
        config["task"]["combine"] = "chebyshev"
        config["objectives"] = [
            {"name": "regret", "direction": "minimize", "lower": 0, "upper": 1},
            {"name": "calls", "direction": "minimize", "lower": 10, "upper": derived},
        ]
        for problem in destination.glob("**/problem.py"):
            problem.write_text(
                _replace(
                    problem.read_text(), f"MAX_CALLS = {cap}", f"MAX_CALLS = {derived}"
                )
            )
        description = _replace(
            description, f"is {cap:,} calls", f"is {derived:,} calls"
        )
        extension = "\n_original_score = score\ndef score(cases, records):\n    result = _original_score(cases, records)\n    regret = result.pop('score', None)\n    if result.get('valid'):\n        result['objectives'] = {'regret': regret, 'calls': result['metrics']['mean_calls']}\n    return result\n"
    else:
        config["task"]["combine"] = "weighted"
        logarithmic = kind == "parsimonious-regression-extrapolation"
        config["objectives"] = [
            {
                "name": "log_nmse" if logarithmic else "nmse",
                "direction": "minimize",
                "lower": -4 if logarithmic else 0,
                "upper": 0 if logarithmic else 1,
                "weight": 3,
            },
            {"name": "n_params", "direction": "minimize", "lower": 1, "upper": 12},
        ]
        for problem in destination.glob("**/problem.py"):
            problem.write_text(problem.read_text() + PARAMETERS)
        description = _replace(
            description,
            "- `N_PARAMS`: the number of parameters (1 to 12);",
            "- `N_PARAMS`: the number of parameters (1 to 12), an integer literal declared once;",
        )
        extension = (
            PARSIMONIOUS_LOG_JUDGE
            if kind == "parsimonious-regression-extrapolation"
            else PARSIMONIOUS_JUDGE
        )
    for judge in destination.glob("**/judge.py"):
        judge.write_text(judge.read_text() + extension)
    (destination / config["task"]["description"]).write_text(description)
    (destination / "evolve.toml").write_text(toml_dump(config))
