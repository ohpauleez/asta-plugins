# EVOLVE-BLOCK-START
from collections.abc import Sequence

N_PARAMS = 3


def predict(X, params: Sequence[float]):
    a, b, c = params
    return a + b * X + c * X * X


# EVOLVE-BLOCK-END
