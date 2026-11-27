"""The pointer's glide: eased, so it travels to the target and ends exactly on it."""

import math

Point = tuple[float, float]


def ease(t: float) -> float:
    """Ease in and out: 0 to 1 in, 0 to 1 out, never backwards, exactly 1 at the end."""
    c = min(1.0, max(0.0, t))
    return c * c * (3 - 2 * c)


def duration(distance: float) -> float:
    """0.15 s for a short hop, 0.45 s for 1,000 points or more."""
    return 0.15 + 0.30 * min(1.0, max(0.0, distance) / 1000)


def path(a: Point, b: Point, hz: float = 120) -> list[Point]:
    """The points of a straight glide from a to b at `hz` points a second, the last exactly b."""
    n = max(1, round(duration(math.dist(a, b)) * hz))
    steps = (ease(i / n) for i in range(1, n))
    return [(a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e) for e in steps] + [b]
