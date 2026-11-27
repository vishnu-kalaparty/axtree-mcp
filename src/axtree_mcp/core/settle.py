"""When has an app finished changing? A pure decision over the times of its change notices."""

from collections.abc import Sequence
from enum import StrEnum


class Settle(StrEnum):
    CHANGED = "changed"
    NO_CHANGE = "no_change"
    STILL_CHANGING = "still_changing"  # the timeout ended while the app kept changing


def decide(
    notices: Sequence[float], now: float, timeout: float, first: float = 0.15, quiet: float = 0.25
) -> Settle | None:
    """`notices` and `now` are seconds since the action. None means keep waiting.

    No notice within `first` seconds: nothing changed. Otherwise the app has settled once `quiet`
    seconds pass with no notice; at `timeout` an app still sending notices is still changing."""
    if not notices:
        return Settle.NO_CHANGE if now >= min(first, timeout) else None
    if now - max(notices) >= quiet:
        return Settle.CHANGED
    return Settle.STILL_CHANGING if now >= timeout else None
