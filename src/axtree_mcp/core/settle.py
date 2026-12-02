"""When has an app finished changing? A pure decision over the times of its change notices."""

import math
import time
from collections.abc import Callable, Sequence
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")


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


def until(
    cond: Callable[[], bool],
    seconds: float,
    step: float = 0.02,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Wait for a condition, looking every step: True as soon as it holds, False once seconds have
    passed without it. The deadline is a safety net; the caller says what a False means."""
    end = clock() + seconds
    for _ in range(math.ceil(seconds / step)):  # a fake sleep ends the wait by count
        if cond():
            return True
        if clock() >= end:
            return False
        sleep(step)
    return cond()


def steady(
    look: Callable[[], T],
    seconds: float,
    step: float = 0.05,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[T, bool]:
    """Look until two looks in a row agree: for state that sends no notice when it changes.
    Returns the last look and whether it held still before seconds ran out."""
    end = clock() + seconds
    last = look()
    for _ in range(math.ceil(seconds / step)):
        if clock() >= end:
            break
        sleep(step)
        now = look()
        if now == last:
            return now, True
        last = now
    return last, False
