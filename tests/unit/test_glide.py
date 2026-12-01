import math

import pytest

from axtree_mcp.core.glide import duration, ease, path
from support import every


def test_ease_is_s_shaped_and_exact_at_the_ends():
    assert ease(0) == 0 and ease(1) == 1 and ease(0.5) == 0.5 and ease(2) == 1 and ease(-1) == 0
    assert ease(0.1) < 0.1 and ease(0.9) > 0.9


def test_duration_runs_from_a_short_hop_to_1000_points():
    assert duration(0) == 0.15 and duration(-5) == 0.15
    assert duration(1000) == pytest.approx(0.45) and duration(9000) == pytest.approx(0.45)


def _the_path_moves_forward_and_ends_exactly_on_the_target(a, b):
    points = path(a, b)
    along = [math.dist(a, p) for p in points]
    assert points[-1] == b and all(x <= y + 1e-9 for x, y in zip(along, along[1:], strict=False))


def test_the_path_moves_forward_and_ends_exactly_on_the_target():
    every(
        ("a", "b"),
        [((0, 0), (3, 4)), ((100, 100), (1500, 900)), ((500, 500), (0, 20)), ((7, 7), (7, 7))],
        _the_path_moves_forward_and_ends_exactly_on_the_target,
    )


def test_the_number_of_points_follows_the_duration():
    assert len(path((0, 0), (1000, 0))) == 54 and len(path((0, 0), (0, 0))) == 18
