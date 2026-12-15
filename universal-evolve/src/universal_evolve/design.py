"""The pre-registered experiment that decides v1 feature defaults (plan §17.6).

A resolution-IV 2^(8-4) fractional factorial screens eight engine-generic features at
once: each of 16 configurations turns on a fixed subset, and every main effect is
estimated from all cells, clear of two-factor interactions. Features that need a
second model or task descriptors are separate configurations against the same
baseline. Each task is analysed by ordinary least squares on the features that were
actually active; intervals are Student-t, with no dependency beyond the standard
library.
"""

import math
from itertools import product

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

REPLICATE_TERMS = [f"replicate:{r}" for r in range(1, 10)]


def _complete(row):
    m = row.get("measures") or {}
    return (
        row.get("status") == "completed"
        and m.get("budget_complete") is True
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


def _fit(rows, features, measure, log=False):
    """OLS of a per-cell measure on the active features and replicate blocks."""
    observations = []
    for row in rows:
        value = measure(row)
        if value is None or (log and value <= 0):
            return None
        terms = _active(row, features)
        terms.update({t: row["replicate"] == int(t[10:]) for t in REPLICATE_TERMS})
        observations.append((terms, math.log(value) if log else value))
    fit = ols(observations, [*features, *REPLICATE_TERMS])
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
    if not rows or expected - recorded or any(not _complete(r) for r in rows):
        return None
    return rows


def analyse(results, spec, *, planned=None):
    """Per-feature decisions from the deciding model's campaign.

    ``planned`` holds (task, arm, replicate) for every cell of the design. A task
    whose planned native cells did not all complete is not analysed, and every
    decision that needs it is ``insufficient_evidence``; nothing is imputed.
    """
    settings, tasks, rules = spec["settings"], spec["tasks"], spec["rules"]
    generic = list(spec["factorial"]["letters"].values())
    configured = sorted({f for c in spec["configurations"] for f in c["features"]})
    arm_names = {r.get("arm") for r in results}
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
            "progress": _fit(rows, features, lambda r: r["measures"].get("progress")),
            "valid_rate": _fit(
                rows, features, lambda r: r["measures"].get("valid_rate")
            ),
            "tokens": _fit(rows, features, lambda r: _per_proposal(r, "tokens"), True),
            "cost": _fit(rows, features, lambda r: _per_proposal(r, "cost"), True),
            "launches": _fit(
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
        if any(v["progress"] is None for v in per_task.values()):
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
    arms = {"v0"} | {
        r.get("arm") for r in results if str(r.get("arm")).startswith("mo-")
    }
    per_task, missing = {}, []
    for task in spec["tasks"]["multiobjective"]:
        rows = _rows(results, task, arms, planned)
        if rows is None:
            missing.append(task)
            continue
        per_task[task] = {
            "hypervolume": _fit(
                rows, factors, lambda r: r["measures"].get("hypervolume")
            ),
            "best_combined_score": _fit(
                rows, factors, lambda r: r["measures"].get("best_combined_score")
            ),
            "valid_rate": _fit(
                rows, factors, lambda r: r["measures"].get("valid_rate")
            ),
            "tokens": _fit(rows, factors, lambda r: _per_proposal(r, "tokens"), True),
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
        if any(v["hypervolume"] is None for v in tasks.values()):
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
    return {
        **{k: v for k, v in base.items() if k not in {"arms", "tasks"}},
        "phase": "development",
        "model": plan["model"],
        "effort": plan["effort"],
        "replicates": max(a["replicates"] for a in arm_list),
        "proposals": spec["proposals"],
        "cost_usd": plan["cost_usd"],
        **{
            k: plan[k]
            for k in ("concurrency", "cell_cost_usd", "max_model_calls", "order")
            if k in plan
        },
        "tasks": [t for t in base["tasks"] if t["name"] in names],
        "arms": arm_list,
    }
