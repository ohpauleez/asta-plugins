"""A grid packing: 4 rows of 8 equal circles, each in its own 0.25 x 0.25 cell."""


def construct() -> list[tuple[float, float, float]]:
    # EVOLVE-BLOCK-START
    radius = 1 / 8
    circles = []
    for row in range(4):
        for column in range(8):
            circles.append((1 / 8 + column / 4, 1 / 8 + row / 4, radius))
    return circles
    # EVOLVE-BLOCK-END
