"""The pre-registered experiment that decides v1 feature defaults (plan §17.6).

A resolution-IV 2^(8-4) fractional factorial screens eight engine-generic features at
once. The raw fraction separates main effects from two-factor interactions;
implications change the actual feature columns, whose rank must be checked. Features that need a
second model or task descriptors are separate configurations against the same
baseline. Each task is analysed by ordinary least squares on the features that were
actually active; intervals are Student-t, with no dependency beyond the standard
library.
"""

import hashlib
import math
from itertools import product

from .errors import EvolveError
from .formats import dumps
from .headless_usage import BASES

# 2^(8-4), resolution IV: base columns A-D, generators E = BCD, F = ACD, G = ABC, H = ABD.
BASE = ("A", "B", "C", "D")
GENERATORS = {"E": "BCD", "F": "ACD", "G": "ABC", "H": "ABD"}


def fraction():
    """The 16 runs as {letter: -1 | +1}, in standard order."""
    rows = []
    for levels in product((-1, 1), repeat=len(BASE)):
        row = dict(zip(BASE, levels))
        for letter, word in GENERATORS.items():
            row[letter] = math.prod(row[c] for c in word)
        rows.append(row)
    return rows


def configurations(letters, implies=None):
    """Each run's active features: {feature: bool}, with implications applied.

    ``letters`` maps a design letter to a feature; ``implies`` maps a feature to the
    feature it needs (explore needs periodic notes), which is then active too.
    """
    implies = implies or {}
    result = []
    for row in fraction():
        active = {feature: row[letter] == 1 for letter, feature in letters.items()}
        for feature, needed in implies.items():
            if active.get(feature):
                active[needed] = True
        result.append(active)
    return result


# Student t quantiles from the regularized incomplete beta function.


def _betacf(a, b, x):
    tiny, c, d = 1e-300, 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        for numerator in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + numerator / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 3e-16:
            break
    return h


def _incomplete_beta(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1 - x)
    )
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def t_cdf(t, df):
    tail = 0.5 * _incomplete_beta(df / 2, 0.5, df / (df + t * t))
    return 1 - tail if t >= 0 else tail


def t_quantile(p, df):
    low, high = -1e3, 1e3
    for _ in range(200):
        middle = (low + high) / 2
        if t_cdf(middle, df) < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def _solve(matrix, vector):
    """Gauss-Jordan elimination with partial pivoting; None when singular."""
    n = len(matrix)
    rows = [list(map(float, row)) + [float(v)] for row, v in zip(matrix, vector)]
    for column in range(n):
        pivot = max(range(column, n), key=lambda r: abs(rows[r][column]))
        if abs(rows[pivot][column]) < 1e-12:
            return None
        rows[column], rows[pivot] = rows[pivot], rows[column]
        for r in range(n):
            if r != column:
                factor = rows[r][column] / rows[column][column]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[column])]
    return [rows[i][n] / rows[i][i] for i in range(n)]


def _inverse(matrix):
    n = len(matrix)
    columns = [
        _solve(matrix, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)
    ]
    if any(c is None for c in columns):
        return None
    return [[columns[j][i] for j in range(n)] for i in range(n)]


def ols(observations, terms, level=0.90):
    """Least squares of y on an intercept and 0/1 ``terms``.

    ``observations`` is a list of ({term: 0/1}, y). Returns {term: {effect, se,
    interval, df}} (the effect of switching the term on, others held fixed), or
    None when the design cannot separate the terms or leaves no residual degree of
    freedom. Terms that never vary are dropped and reported as not estimable.
    """
    usable = [t for t in terms if len({bool(x.get(t)) for x, _ in observations}) == 2]
    columns = ["(intercept)", *usable]
    design = [
        [1.0] + [1.0 if x.get(t) else 0.0 for t in usable] for x, _ in observations
    ]
    y = [float(v) for _, v in observations]
    n, p = len(design), len(columns)
    if n <= p:
        return None
    xtx = [[sum(row[i] * row[j] for row in design) for j in range(p)] for i in range(p)]
    inverse = _inverse(xtx)
    if inverse is None:
        return None
    xty = [sum(row[i] * v for row, v in zip(design, y)) for i in range(p)]
    beta = [sum(inverse[i][j] * xty[j] for j in range(p)) for i in range(p)]
    residuals = [v - sum(b * x for b, x in zip(beta, row)) for row, v in zip(design, y)]
    df = n - p
    variance = sum(r * r for r in residuals) / df
    quantile = t_quantile(0.5 + level / 2, df)
    result = {}
    for index, term in enumerate(columns[1:], start=1):
        se = math.sqrt(max(variance * inverse[index][index], 0.0))
        result[term] = {
            "effect": beta[index],
            "se": se,
            "interval": [beta[index] - quantile * se, beta[index] + quantile * se],
            "df": df,
        }
    for term in terms:
        result.setdefault(term, None)
    return result


# The design's arms, from a pre-registered specification (benchmarks/design.json).


def _arm(spec, name, features, **extra):
    settings, sets, by_task = spec["settings"], [], {}
    for feature in sorted(features):
        sets += settings[feature].get("set", [])
        for task, items in settings[feature].get("set_by_task", {}).items():
            by_task.setdefault(task, []).extend(items)
    return {
        "name": name,
        "kind": "native-message",
        **({"techniques": sorted(features)} if features else {}),
        **({"set": sets} if sets else {}),
        **({"set_by_task": by_task} if by_task else {}),
        **extra,
    }


def arms(spec, campaign):
    """Manifest arms for one campaign (one proposer model) of the design.

    The baseline arm (core v0) covers every task with the campaign's baseline
    replicates and doubles as the factorial's all-off run, the configurations'
    and the multi-objective block's reference, and the engine comparison's native arm.
    """
    plan = spec["campaigns"][campaign]
    tasks = spec["tasks"]
    result = [
        _arm(
            spec,
            "v0",
            [],
            tasks=tasks["adoption"] + tasks["smoke"] + tasks["multiobjective"],
            replicates=plan["baseline_replicates"],
        )
    ]
    if plan.get("factorial_replicates"):
        factorial = spec["factorial"]
        runs = configurations(factorial["letters"], factorial.get("implies"))
        for index, run in enumerate(runs):
            features = [f for f, on in run.items() if on]
            if features:
                result.append(
                    _arm(
                        spec,
                        f"ff-{index + 1:02d}",
                        features,
                        tasks=tasks["adoption"],
                        replicates=plan["factorial_replicates"],
                    )
                )
    for configuration in (
        spec["configurations"] if plan.get("configuration_replicates") else []
    ):
        applies = spec["settings"][configuration["features"][-1]].get(
            "applies_to", tasks["adoption"]
        )
        result.append(
            _arm(
                spec,
                configuration["name"],
                configuration["features"],
                tasks=[t for t in tasks["adoption"] if t in applies],
                replicates=plan["configuration_replicates"],
            )
        )
    if plan.get("multiobjective_replicates"):
        factors = spec["multiobjective"]["factors"]
        for index, levels in enumerate(product((False, True), repeat=len(factors))):
            features = [f for f, on in zip(factors, levels) if on]
            if features:
                result.append(
                    _arm(
                        spec,
                        f"mo-{index:02d}",
                        features,
                        tasks=tasks["multiobjective"],
                        replicates=plan["multiobjective_replicates"],
                    )
                )
    for engine in plan.get("engines", []):
        result.append(
            {
                "name": engine,
                "kind": engine,
                "tasks": [
                    t
                    for t in tasks["adoption"] + tasks["smoke"]
                    if t not in spec.get("unsupported", {}).get(engine, [])
                ],
                "replicates": plan["engine_replicates"],
            }
        )
    return result


# The pre-registered analysis (plan §17.6).


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _complete(row):
    m = row.get("measures") or {}
    usage = m.get("usage") or {}
    if not isinstance(usage, dict) or not isinstance(usage.get("by_status", {}), dict):
        return False
    return (
        row.get("status") == "completed"
        and row.get("mode") == "live"
        and row.get("phase") == "development"
        and m.get("budget_complete") is True
        and m.get("history_complete") is True
        and type(usage.get("unknown_cost_records")) is int
        and usage["unknown_cost_records"] == 0
        and not usage.get("by_status", {}).get("missing", 0)
        and isinstance(usage.get("cost_by_basis"), dict)
        and set(usage["cost_by_basis"]) <= set(BASES)
        and all(_number(v) and v >= 0 for v in usage["cost_by_basis"].values())
        and _number(m.get("valid_rate"))
        and 0 <= m["valid_rate"] <= 1
        and not m.get("final")
    )


def _active(row, features):
    named = row.get("features") or {}
    return {f: bool(named.get(f)) for f in features}


def _per_proposal(row, key):
    m = row["measures"]
    proposals = m.get("logical_proposals") or 0
    if key == "tokens":
        return m.get("proposer_total_tokens_per_proposal") or None
    if key == "cost":
        cost = sum((m.get("usage") or {}).get("cost_by_basis", {}).values())
        return cost / proposals if proposals and cost > 0 else None
    launches = m.get("evaluator_launches")
    return launches / proposals if proposals and launches else None


def _fit(rows, features, measure, log=False, *, level=0.9):
    """OLS of a per-cell measure on the active features and replicate blocks."""
    observations = []
    replicate_terms = [
        f"replicate:{r}" for r in sorted({row["replicate"] for row in rows}) if r != 0
    ]
    for row in rows:
        value = measure(row)
        if not _number(value) or (log and value <= 0):
            return None
        terms = _active(row, features)
        terms.update({t: row["replicate"] == int(t[10:]) for t in replicate_terms})
        observations.append((terms, math.log(value) if log else value))
    fit = ols(observations, [*features, *replicate_terms], level=level)
    return None if fit is None else {f: fit[f] for f in features}


def _ratio(estimate):
    if estimate is None:
        return None
    return {
        "ratio": math.exp(estimate["effect"]),
        "interval": [math.exp(x) for x in estimate["interval"]],
    }


def _rows(results, task, arms, planned):
    """A task's rows for these arms, or None unless every planned cell completed."""
    rows = [r for r in results if r["task"] == task and r.get("arm") in arms]
    expected = {k for k in planned or () if k[0] == task and k[1] in arms}
    recorded = {(r["task"], r["arm"], r["replicate"]) for r in rows}
    if (
        not rows
        or recorded != expected
        or len(rows) != len(recorded)
        or any(not _complete(r) for r in rows)
    ):
        return None
    for replicate in {r["replicate"] for r in rows}:
        identities = {
            r.get("scoring_identity") for r in rows if r["replicate"] == replicate
        }
        if len(identities) != 1 or not all(
            isinstance(i, str) and i for i in identities
        ):
            return None
    return rows


def analyse(results, spec, *, planned=None):
    """Per-feature decisions from the deciding model's campaign.

    ``planned`` holds (task, arm, replicate) for every cell of the design. A task
    whose planned native cells did not all complete is not analysed, and every
    decision that needs it is ``insufficient_evidence``; nothing is imputed.
    """
    if planned is None:
        deciding = deciding_campaign(spec)
        planned = planned_cells(arms(spec, deciding))
    planned = set(planned)
    deciding = spec["campaigns"][deciding_campaign(spec)]
    if deciding.get("model") and any(
        row.get("model") != deciding["model"] or row.get("effort") != deciding["effort"]
        for row in results
    ):
        raise EvolveError("feature_results_wrong_deciding_model", 3)
    seen = set()
    for row in results:
        if not isinstance(row, dict) or not isinstance(row.get("measures", {}), dict):
            raise EvolveError("malformed_feature_cell", 3)
        if (
            not isinstance(row.get("task"), str)
            or not isinstance(row.get("arm"), str)
            or not isinstance(row.get("features", {}), dict)
            or any(type(v) is not bool for v in row.get("features", {}).values())
        ):
            raise EvolveError("malformed_feature_cell", 3)
        key = (row.get("task"), row.get("arm"), row.get("replicate"))
        if type(key[2]) is not int or key not in planned:
            raise EvolveError("unplanned_feature_cell: " + str(key), 3)
        if key in seen:
            raise EvolveError("duplicate_feature_cell: " + str(key), 3)
        seen.add(key)
    settings, tasks, rules = spec["settings"], spec["tasks"], spec["rules"]
    from functools import partial

    estimate = partial(_fit, level=rules.get("level", 0.9))
    generic = list(spec["factorial"]["letters"].values())
    configured = sorted({f for c in spec["configurations"] for f in c["features"]})
    arm_names = {key[1] for key in planned}
    native = {"v0"} | {a for a in arm_names if str(a).startswith("ff-")}
    native |= {c["name"] for c in spec["configurations"]}
    fits, missing = {}, []
    for task in tasks["adoption"]:
        rows = _rows(results, task, native, planned)
        if rows is None:
            missing.append(task)
            continue
        features = [
            f
            for f in generic + configured
            if task in settings[f].get("applies_to", tasks["adoption"])
        ]
        fits[task] = {
            "progress": estimate(
                rows, features, lambda r: r["measures"].get("progress")
            ),
            "valid_rate": estimate(
                rows, features, lambda r: r["measures"].get("valid_rate")
            ),
            "tokens": estimate(
                rows, features, lambda r: _per_proposal(r, "tokens"), True
            ),
            "cost": estimate(rows, features, lambda r: _per_proposal(r, "cost"), True),
            "launches": estimate(
                rows, features, lambda r: _per_proposal(r, "launches"), True
            ),
        }
    decisions = {}
    for feature in generic + configured:
        kind = settings[feature].get("rule", "progress")
        applies = [
            t
            for t in tasks["adoption"]
            if t in settings[feature].get("applies_to", tasks["adoption"])
        ]
        if any(t in missing for t in applies):
            decisions[feature] = {
                "decision": "insufficient_evidence",
                "rule": kind,
                "missing": [t for t in applies if t in missing],
            }
            continue
        per_task = {}
        for task in applies:
            fit = fits[task]
            per_task[task] = {
                "progress": (fit["progress"] or {}).get(feature),
                "valid_rate": (fit["valid_rate"] or {}).get(feature),
                "tokens": _ratio((fit["tokens"] or {}).get(feature)),
                "cost": _ratio((fit["cost"] or {}).get(feature)),
                "launches": _ratio((fit["launches"] or {}).get(feature)),
            }
        required = ["progress", "valid_rate"]
        if kind == "progress":
            required.append("tokens")
        elif kind == "efficiency":
            required.append(
                "launches" if settings[feature].get("saves") == "evaluator" else "cost"
            )
        if (
            any(v[key] is None for v in per_task.values() for key in required)
            or kind == "configuration"
            and any(
                v["tokens"] is None and v["cost"] is None for v in per_task.values()
            )
        ):
            decisions[feature] = {
                "decision": "insufficient_evidence",
                "rule": kind,
                "tasks": per_task,
                "reason": "not_estimable",
            }
            continue
        wins = [
            t
            for t, v in per_task.items()
            if v["progress"]["effect"] >= rules["gain"]
            and v["progress"]["interval"][0] > 0
        ]
        # Credible and material: the interval lies below 0 and the estimate below
        # -regression. The factorial's precision would otherwise block a feature on
        # a negligible loss (a 90% interval excludes 0 for 5% of null effects).
        regressions = [
            t
            for t, v in per_task.items()
            if v["progress"]["interval"][1] < 0
            and v["progress"]["effect"] <= -rules["regression"]
        ]
        noninferior = all(
            v["progress"]["interval"][0] > -rules["noninferiority"]
            for v in per_task.values()
        )
        valid_ok = all(
            v["valid_rate"] is not None
            and v["valid_rate"]["effect"] >= -rules["valid_rate_drop"]
            for v in per_task.values()
        )
        effort_ok = all(
            v["tokens"] is not None and v["tokens"]["ratio"] <= rules["effort_ratio"]
            for v in per_task.values()
        )
        saved = "launches" if settings[feature].get("saves") == "evaluator" else "cost"
        saving = all(
            v[saved] is not None and v[saved]["interval"][1] < 1 - rules["saving"]
            for v in per_task.values()
        )
        passes = (
            len(wins) >= min(rules["wins"], len(applies))
            and not regressions
            and valid_ok
            and effort_ok
        )
        efficient = noninferior and not regressions and valid_ok and saving
        verdict = {
            "progress": "default_on" if passes else "stays_off",
            "efficiency": "default_on" if efficient else "stays_off",
            "configuration": "recommended"
            if passes or efficient
            else "not_recommended",
        }[kind]
        decisions[feature] = {
            "decision": verdict,
            "rule": kind,
            "tasks": per_task,
            "wins": wins,
            "regressions": regressions,
            "noninferior": noninferior,
            "valid_rate_ok": valid_ok,
            "effort_ok": effort_ok,
            "saving": saving,
        }
    decisions.update(_multiobjective(results, spec, planned))
    return {
        "schema": "universal-evolve/feature-decisions/1",
        "missing_tasks": missing,
        "decisions": decisions,
    }


def _multiobjective(results, spec, planned):
    factors, rules = spec["multiobjective"]["factors"], spec["rules"]
    from functools import partial

    estimate = partial(_fit, level=rules.get("level", 0.9))
    arms = {"v0"} | {key[1] for key in planned if key[1].startswith("mo-")}
    per_task, missing = {}, []
    for task in spec["tasks"]["multiobjective"]:
        rows = _rows(results, task, arms, planned)
        if rows is None:
            missing.append(task)
            continue
        per_task[task] = {
            "hypervolume": estimate(
                rows, factors, lambda r: r["measures"].get("hypervolume")
            ),
            "best_combined_score": estimate(
                rows, factors, lambda r: r["measures"].get("best_combined_score")
            ),
            "valid_rate": estimate(
                rows, factors, lambda r: r["measures"].get("valid_rate")
            ),
            "tokens": estimate(
                rows, factors, lambda r: _per_proposal(r, "tokens"), True
            ),
        }
    decisions = {}
    for factor in factors:
        kind = spec["settings"][factor].get("rule", "multiobjective")
        if missing:
            decisions[factor] = {
                "decision": "insufficient_evidence",
                "rule": kind,
                "missing": missing,
            }
            continue
        tasks = {
            t: {name: (fit or {}).get(factor) for name, fit in fits.items()}
            for t, fits in per_task.items()
        }
        required = (
            ["hypervolume"]
            if kind == "capability_off"
            else ["hypervolume", "best_combined_score", "valid_rate", "tokens"]
        )
        if any(v[key] is None for v in tasks.values() for key in required):
            decisions[factor] = {
                "decision": "insufficient_evidence",
                "rule": kind,
                "tasks": tasks,
                "reason": "not_estimable",
            }
            continue
        if kind == "capability_off":
            # This arm turns the capability off; its effect is minus this estimate.
            negative = [
                t for t, v in tasks.items() if v["hypervolume"]["interval"][0] > 0
            ]
            decisions[factor] = {
                "decision": "default_turned_off" if negative else "stays_on",
                "rule": kind,
                "tasks": tasks,
                "credibly_negative": negative,
            }
            continue
        gains = [
            t
            for t, v in tasks.items()
            if v["hypervolume"]["effect"] >= rules["hypervolume_gain"]
            and v["hypervolume"]["interval"][0] > 0
        ]
        regressions = [
            t
            for t, v in tasks.items()
            if v["best_combined_score"] is not None
            and v["best_combined_score"]["interval"][1] < 0
            and v["best_combined_score"]["effect"] <= -rules["regression"]
        ]
        valid_ok = all(
            v["valid_rate"] is not None
            and v["valid_rate"]["effect"] >= -rules["valid_rate_drop"]
            for v in tasks.values()
        )
        effort_ok = all(
            v["tokens"] is not None
            and math.exp(v["tokens"]["effect"]) <= rules["effort_ratio"]
            for v in tasks.values()
        )
        adopt = len(gains) == len(tasks) and not regressions and valid_ok and effort_ok
        decisions[factor] = {
            "decision": "default_on" if adopt else "stays_off",
            "rule": kind,
            "tasks": tasks,
            "gains": gains,
            "regressions": regressions,
            "valid_rate_ok": valid_ok,
            "effort_ok": effort_ok,
        }
    return decisions


def planned_cells(arm_list):
    """Every (task, arm, replicate) the arms schedule."""
    return {
        (task, arm["name"], replicate)
        for arm in arm_list
        for task in arm["tasks"]
        for replicate in range(arm["replicates"])
    }


def manifest(spec, campaign, base):
    """A benchmark manifest for one campaign: ``base`` supplies the tasks (paths and
    references), Headless, work root and authorization; the design supplies the
    model, arms, replicates, parallelism and cost limits."""
    plan = spec["campaigns"][campaign]
    arm_list = arms(spec, campaign)
    names = set(spec["tasks"]["adoption"] + spec["tasks"]["smoke"])
    names |= set(spec["tasks"]["multiobjective"])
    missing = names - {t["name"] for t in base["tasks"]}
    if missing:
        raise ValueError("base manifest lacks tasks: " + ", ".join(sorted(missing)))
    cap = base.get("cost_usd", plan["cost_usd"])
    return {
        **{k: v for k, v in base.items() if k not in {"arms", "tasks"}},
        "phase": "development",
        "model": plan["model"],
        "effort": plan["effort"],
        "replicates": max(a["replicates"] for a in arm_list),
        "proposals": spec["proposals"],
        # A sizing specification is not an operator spending authorization.
        "authorize": False,
        "cost_usd": cap,
        **{
            k: base.get(k, plan[k])
            for k in ("concurrency", "cell_cost_usd", "max_model_calls", "order")
            if k in plan
        },
        "tasks": [t for t in base["tasks"] if t["name"] in names],
        "arms": arm_list,
        **(
            {
                "cell_cost_usd": min(
                    base.get("cell_cost_usd", plan["cell_cost_usd"]), cap
                )
            }
            if "cell_cost_usd" in plan
            else {}
        ),
        "feature_study": {
            "schema": "universal-evolve/feature-study/1",
            "campaign": campaign,
            "design_sha256": design_digest(spec),
        },
    }


def design_digest(spec):
    return hashlib.sha256(dumps(spec).encode()).hexdigest()


def preflight(spec, manifest, parent):
    """Validate every registered cell without running a model or a task evaluator."""
    from pathlib import Path

    from .benchmark import effective_features
    from .benchmark import features as declared_features
    from .config import evaluation_budget, load
    from .proposers import headless
    from .provenance import task_artifact
    from .techniques import resolve

    binding = manifest.get("feature_study") or {}
    campaign = binding.get("campaign")
    if (
        campaign not in spec["campaigns"]
        or binding.get("design_sha256") != design_digest(spec)
        or manifest.get("arms") != arms(spec, campaign)
        or manifest.get("proposals") != spec["proposals"]
    ):
        raise EvolveError("feature_preflight_design_mismatch", 3)
    configuration = spec["campaigns"][campaign]
    if (
        manifest.get("agent", "opencode") != "opencode"
        or manifest.get("billing", "subscription") != "subscription"
    ):
        raise EvolveError("feature_preflight_backend_mismatch", 3)
    if (
        manifest.get("model") != configuration["model"]
        or manifest.get("effort") != configuration["effort"]
    ):
        raise EvolveError("feature_preflight_model_mismatch", 3)
    expected = set(
        spec["tasks"]["adoption"]
        + spec["tasks"]["multiobjective"]
        + spec["tasks"]["smoke"]
    )
    task_table = {t["name"]: t for t in manifest["tasks"]}
    if set(task_table) != expected or len(task_table) != len(manifest["tasks"]):
        raise EvolveError("feature_preflight_tasks_mismatch", 3)
    sources, records = {}, []
    for name, task in task_table.items():
        if not _number(task.get("reference_fitness")):
            raise EvolveError("feature_preflight_requires_fixed_references: " + name, 3)
        sources[name] = task_artifact(Path(parent) / task["path"])
    for arm in manifest["arms"]:
        for name in arm["tasks"]:
            overrides = [
                *arm.get("set", []),
                *arm.get("set_by_task", {}).get(name, []),
                'proposer.kind="headless"',
                'proposer.mode="message"',
                'proposer.profile="cooperative"',
                "proposer.model=" + dumps(manifest["model"]),
                "proposer.effort=" + dumps(manifest["effort"]),
            ]
            _, config = load(Path(parent) / task_table[name]["path"], tuple(overrides))
            if effective_features(config) != declared_features(arm, name):
                raise EvolveError(
                    "feature_preflight_switch_mismatch: " + name + "/" + arm["name"], 3
                )
            if bool(config.get("objectives")) != (
                name in spec["tasks"]["multiobjective"]
            ):
                raise EvolveError(
                    "feature_preflight_objective_contract_mismatch: " + name, 3
                )
            headless.plan(config["proposer"])
            for choice in [
                *config["proposer"].get("models", []),
                *config["proposer"].get("tiers", []),
            ]:
                headless.plan(resolve(config["proposer"], choice))
            if arm["kind"] == "openevolve" and config["candidate"]["kind"] == "files":
                raise EvolveError("feature_preflight_unsupported_openevolve_task", 3)
            if arm["kind"] == "shinkaevolve" and config["candidate"]["kind"] != "file":
                raise EvolveError("feature_preflight_unsupported_shinka_task", 3)
            records.append(
                {
                    "task": name,
                    "arm": arm["name"],
                    "replicates": arm["replicates"],
                    "evaluations_per_cell_upper_bound": evaluation_budget(
                        config, spec["proposals"]
                    ),
                    "research_required": bool(config["search"].get("research")),
                }
            )
    return {
        "schema": "universal-evolve/feature-preflight/1",
        "model_calls": 0,
        "configuration_valid": True,
        "planned_cells": len(planned_cells(manifest["arms"])),
        "task_artifacts": sources,
        "configurations": records,
        "authorized": manifest.get("authorize") is True,
        "live_access_verified": False,
        "calibration_confirmed": False,
        "notice": "Static configuration checks do not authorize dispatch or establish calibration/access/resource acceptance",
    }


def deciding_campaign(spec):
    selected = [
        name for name, c in spec["campaigns"].items() if c.get("decides") is True
    ]
    if len(selected) != 1:
        raise EvolveError("feature_design_requires_one_deciding_campaign", 3)
    return selected[0]


def validate_decision_input(recorded, spec, manifest, manifest_sha256):
    """Bind analysis to the pre-registered deciding campaign, never to survivors."""
    if not all(isinstance(v, dict) for v in (recorded, spec, manifest)):
        raise EvolveError("malformed_feature_decision_input", 3)
    if not isinstance(recorded.get("results"), list) or not isinstance(
        manifest.get("tasks"), list
    ):
        raise EvolveError("malformed_feature_decision_input", 3)
    campaign = deciding_campaign(spec)
    binding = {
        "schema": "universal-evolve/feature-study/1",
        "campaign": campaign,
        "design_sha256": design_digest(spec),
    }
    if (
        manifest.get("feature_study") != binding
        or recorded.get("feature_study") != binding
    ):
        raise EvolveError(
            "feature_study_binding_mismatch: generate a fresh registered campaign", 3
        )
    if (
        recorded.get("schema") != "universal-evolve/benchmark-matrix/1"
        or recorded.get("manifest_sha256") != manifest_sha256
        or manifest.get("schema") != "universal-evolve/benchmark/1"
        or manifest.get("phase") != "development"
        or manifest.get("mode") != "live"
        or manifest.get("authorize") is not True
    ):
        raise EvolveError("feature_matrix_manifest_mismatch", 3)
    if recorded.get("unknown_usage") is not False:
        raise EvolveError("feature_matrix_unknown_usage", 3)
    expected_arms = arms(spec, campaign)
    if (
        manifest.get("arms") != expected_arms
        or manifest.get("proposals") != spec["proposals"]
    ):
        raise EvolveError("feature_manifest_design_mismatch", 3)
    task_names = (
        spec["tasks"]["adoption"]
        + spec["tasks"]["smoke"]
        + spec["tasks"]["multiobjective"]
    )
    actual_tasks = [t["name"] for t in manifest["tasks"]]
    if len(actual_tasks) != len(set(actual_tasks)) or set(actual_tasks) != set(
        task_names
    ):
        raise EvolveError("feature_manifest_task_mismatch", 3)
    configuration = spec["campaigns"][campaign]
    if (
        manifest.get("model") != configuration["model"]
        or manifest.get("effort") != configuration["effort"]
    ):
        raise EvolveError("feature_manifest_model_mismatch", 3)
    artifact = (recorded.get("headless_runtime") or {}).get("engine_artifact") or {}
    from .provenance import valid_artifact, valid_task_artifact

    if not valid_artifact(artifact):
        raise EvolveError("feature_matrix_missing_engine_provenance", 3)
    if (
        manifest.get("agent", "opencode") != "opencode"
        or manifest.get("billing", "subscription") != "subscription"
    ):
        raise EvolveError("feature_manifest_backend_mismatch", 3)
    task_sources = recorded.get("task_artifacts")
    if (
        not isinstance(task_sources, dict)
        or set(task_sources) != set(task_names)
        or any(not valid_task_artifact(v) for v in task_sources.values())
    ):
        raise EvolveError("feature_matrix_missing_task_provenance", 3)
    arm_table = {a["name"]: a for a in expected_arms}
    task_table = {t["name"]: t for t in manifest["tasks"]}
    for row in recorded.get("results", []):
        if not isinstance(row, dict):
            raise EvolveError("malformed_feature_cell", 3)
        if (
            row.get("model") != configuration["model"]
            or row.get("effort") != configuration["effort"]
            or row.get("mode") != "live"
            or row.get("phase") != "development"
        ):
            raise EvolveError("feature_cell_origin_mismatch", 3)
        arm = arm_table.get(row.get("arm"))
        if arm is None:
            raise EvolveError("unplanned_feature_arm", 3)
        flags = row.get("features")
        if not isinstance(flags, dict):
            raise EvolveError("feature_cell_missing_feature_flags", 3)
        for feature, setting in spec["settings"].items():
            active = feature in arm.get("techniques", []) and bool(
                setting.get("set")
                or setting.get("set_by_task", {}).get(row.get("task"))
            )
            if type(flags.get(feature)) is not bool or flags[feature] != active:
                raise EvolveError("feature_cell_configuration_mismatch: " + feature, 3)
        if any(
            value is True
            for name, value in flags.items()
            if name not in spec["settings"]
        ):
            raise EvolveError("feature_cell_unregistered_configuration", 3)
        m = row.get("measures") or {}
        if not isinstance(m, dict):
            raise EvolveError("malformed_feature_measurements", 3)
        if row.get("status") == "completed":
            reference = task_table.get(row.get("task"), {}).get("reference_fitness")
            if (
                reference is None
                or m.get("reference_fitness") != reference
                or m.get("proposal_budget") != spec["proposals"]
            ):
                raise EvolveError("feature_cell_measurement_contract_mismatch", 3)
            if m.get("logical_proposals") != spec["proposals"] and not (
                m.get("stopped_at_target") is True
                and type(m.get("logical_proposals")) is int
                and 0 <= m["logical_proposals"] < spec["proposals"]
            ):
                raise EvolveError("feature_cell_proposal_count_mismatch", 3)
            if m.get("progress") is not None:
                seed, best = m.get("seed_fitness"), m.get("best_fitness")
                if (
                    not all(_number(v) for v in (seed, best, reference, m["progress"]))
                    or reference <= seed
                    or not math.isclose(
                        m["progress"],
                        (best - seed) / (reference - seed),
                        rel_tol=1e-9,
                        abs_tol=1e-12,
                    )
                ):
                    raise EvolveError("feature_cell_progress_mismatch", 3)
    return planned_cells(expected_arms)
