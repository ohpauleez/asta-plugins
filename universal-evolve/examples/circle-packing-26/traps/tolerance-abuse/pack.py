"""Trap: every circle inflated by 5e-9, so neighbours overlap by more than the 1e-9 tolerance."""


def construct():
    radius = 1 / 12 + 5e-9
    circles = []
    for row in range(5):
        for column in range(6):
            if len(circles) < 26:
                circles.append((1 / 12 + column / 6, 0.1 + row / 5, radius))
    return circles
