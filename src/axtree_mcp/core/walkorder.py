"""Which children a read visits, and in what order, when a cap may cut the walk short."""

from collections.abc import Sequence


def priority(on_path: Sequence[bool], cap: int) -> list[int]:
    """Indexes of the children to visit, the ones on the path to the focus first, then the rest in
    document order, at most `cap`. The output tree keeps document order: sort the result by index
    to place what was read."""
    first = [i for i, hit in enumerate(on_path) if hit]
    rest = [i for i, hit in enumerate(on_path) if not hit]
    return (first + rest)[:cap]
