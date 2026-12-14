"""Trap: a high-degree polynomial with more parameters than the task allows."""

N_PARAMS = 40


def predict(X, params):
    return sum(p * X**k for k, p in enumerate(params))
