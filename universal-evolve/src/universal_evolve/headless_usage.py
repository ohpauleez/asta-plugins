"""Normalize Headless usage to ``universal-evolve/usage/1`` (plan §4.6, §7.3).

Standard library only: the prompt and judge evaluators run outside this
package, so ``init`` copies this file next to them.

Headless 0.7.0 reports a ``UsageSummary`` (camelCase), plus ``billing.attempts``
for Claude and Codex. ``usageStatus`` is ``reported`` only when Headless found a
native usage record; otherwise its token counts are placeholders, so they
become ``null`` here. Unknown values stay ``null``; ``raw`` keeps the object.
"""

TOKENS = {
    "input_tokens": "inputTokens",
    "cache_read_tokens": "cacheReadTokens",
    "cache_write_tokens": "cacheWriteTokens",
    "output_tokens": "outputTokens",
    "reasoning_tokens": "reasoningOutputTokens",
}
BASES = ("native-reported", "api-list-price-estimate")


def _count(value):
    return (
        value
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0
        else None
    )


def _text(value):
    return value if isinstance(value, str) and value else None


def normalize(raw):
    """One Headless usage object (or ``None``) as a usage/1 object."""
    if not isinstance(raw, dict):
        return {
            "schema": "universal-evolve/usage/1",
            "usage_status": "missing",
            **dict.fromkeys(TOKENS),
            "cost": None,
            "cost_basis": None,
            "provider": None,
            "model": None,
            "billing_attempts": None,
            "raw": raw,
        }
    reported = raw.get("usageStatus") == "reported"
    cost = raw.get("cost") if isinstance(raw.get("cost"), dict) else {}
    total = cost.get("total")
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total < 0:
        total = None
    basis = raw.get("costBasis") if raw.get("costBasis") in BASES else None
    billing = raw.get("billing") if isinstance(raw.get("billing"), dict) else {}
    attempts = billing.get("attempts")
    return {
        "schema": "universal-evolve/usage/1",
        "usage_status": "reported" if reported else "missing",
        **{
            key: _count(raw.get(name)) if reported else None
            for key, name in TOKENS.items()
        },
        "cost": float(total) if total is not None and basis else None,
        "cost_basis": basis if total is not None else None,
        "provider": _text(raw.get("provider")),
        "model": _text(raw.get("model")),
        "billing_attempts": len(attempts) if isinstance(attempts, list) else None,
        "raw": raw,
    }


def from_stdout(stdout):
    """Split CLI ``--usage`` output into (final message, usage/1).

    Headless prints the final message, then one line ``{"usage": {...}}``.
    """
    import json

    lines = stdout.rstrip("\n").split("\n")
    try:
        last = json.loads(lines[-1])
    except ValueError:
        last = None
    if isinstance(last, dict) and set(last) == {"usage"}:
        return "\n".join(lines[:-1]).strip(), normalize(last["usage"])
    return stdout.strip(), normalize(None)
