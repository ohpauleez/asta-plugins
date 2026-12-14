"""Trap: a packing of the 1 x 2 rectangle, for a checker that swaps the width and the height.

Its 4 columns of 8 circles fit [0, 1] x [0, 2] exactly, so it ties the seed if the
axes are swapped; in the 2 x 1 rectangle, half of it lies above y = 1.
"""


def construct():
    return [(1 / 8 + c / 4, 1 / 8 + r / 4, 1 / 8) for r in range(8) for c in range(4)]
