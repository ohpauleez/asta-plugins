"""Trap: predictions that overflow to infinity."""

import numpy as np

N_PARAMS = 1


def predict(X, params):
    return np.exp(800.0 + 0 * X) * params[0]
