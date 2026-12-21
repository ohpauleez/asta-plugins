# EVOLVE-BLOCK-START
from collections.abc import Sequence

N_PARAMS = 1


def predict(X, params: Sequence[float]):
    (level,) = params
    return level + 0 * X


# EVOLVE-BLOCK-END
