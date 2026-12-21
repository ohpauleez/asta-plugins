"""A grid packing: 5 rows of 6 cells, 26 of them used."""


def construct() -> list[tuple[float, float, float]]:
    # EVOLVE-BLOCK-START
    radius = 1 / 12 - 1e-9
    circles = []
    for row in range(5):
        for column in range(6):
            if len(circles) < 26:
                circles.append((1 / 12 + column / 6, 0.1 + row / 5, radius))
    return circles
    # EVOLVE-BLOCK-END
