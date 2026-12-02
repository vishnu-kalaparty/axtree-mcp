# pyright: reportAttributeAccessIssue=false
"""Thin wrappers over the Accessibility API (public calls only).

Every attribute comes back as a value, ABSENT (the element has none) or Failed (the call for it
failed). A failure is never turned into an empty string."""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import ApplicationServices as AS
import CoreFoundation as CF
from CoreFoundation import CFEqual, CFGetTypeID, CFHash
from Foundation import NSNull

OK = AS.kAXErrorSuccess
ILLEGAL_ARGUMENT = AS.kAXErrorIllegalArgument
INVALID_ELEMENT = AS.kAXErrorInvalidUIElement
CANNOT_COMPLETE = AS.kAXErrorCannotComplete
ATTRIBUTE_UNSUPPORTED = AS.kAXErrorAttributeUnsupported
ACTION_UNSUPPORTED = AS.kAXErrorActionUnsupported
NOT_IMPLEMENTED = AS.kAXErrorNotImplemented
API_DISABLED = AS.kAXErrorAPIDisabled
NO_VALUE = AS.kAXErrorNoValue
# The calls that mean "nothing was done"; anything else may have been done.
NOT_DONE = {
    ILLEGAL_ARGUMENT, INVALID_ELEMENT, ATTRIBUTE_UNSUPPORTED, ACTION_UNSUPPORTED,
    NOT_IMPLEMENTED, API_DISABLED,
}  # fmt: skip

TIMEOUT = 1.0  # seconds one call may take


class Absent:
    def __repr__(self) -> str:
        return "ABSENT"


ABSENT = Absent()


@dataclass(frozen=True)
class Failed:
    code: int


Slot = Any  # a decoded value, ABSENT or Failed


class AXError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"Accessibility error {code}")
        self.code = code


class Key:
    """An element as the system sees it: equal when the system says so, however often fetched."""

    __slots__ = ("el",)

    def __init__(self, el: Any) -> None:
        self.el = el

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Key) and bool(CFEqual(self.el, other.el))

    def __hash__(self) -> int:
        return int(CFHash(self.el))


def _is_ax_value(raw: Any) -> bool:
    return CFGetTypeID(raw) == AS.AXValueGetTypeID()


def decode(raw: Any) -> Slot:
    """An error arrives as an AXValue of the error type, "no value" as NSNull."""
    if raw is None or isinstance(raw, NSNull):
        return ABSENT
    if _is_ax_value(raw) and AS.AXValueGetType(raw) == AS.kAXValueAXErrorType:
        return Failed(AS.AXValueGetValue(raw, AS.kAXValueAXErrorType, None)[1])
    return raw


def _unpack(raw: Any, kind: int) -> Any:
    if not _is_ax_value(raw) or AS.AXValueGetType(raw) != kind:
        return None
    ok, value = AS.AXValueGetValue(raw, kind, None)
    return value if ok else None


def point(slot: Slot) -> tuple[float, float] | None:
    p = _unpack(slot, AS.kAXValueCGPointType)
    return (p.x, p.y) if p is not None else None


def size(slot: Slot) -> tuple[float, float] | None:
    s = _unpack(slot, AS.kAXValueCGSizeType)
    return (s.width, s.height) if s is not None else None


def span(slot: Slot) -> tuple[int, int] | None:
    """A text range as (start, length), in UTF-16 units as the API counts them."""
    r = _unpack(slot, AS.kAXValueCFRangeType)
    return (int(r[0]), int(r[1])) if r is not None else None


def select(el: Any, start: int, length: int) -> int:
    rng = AS.AXValueCreate(AS.kAXValueCFRangeType, AS.CFRangeMake(start, length))
    return set_attr(el, "AXSelectedTextRange", rng)


def text(slot: Slot) -> str:
    """The string in a slot, or "" when it holds none. Check Failed before relying on this."""
    return str(slot) if isinstance(slot, str) else ""


def _is(slot: Slot, type_id: int) -> bool:
    return not isinstance(slot, Absent | Failed) and CFGetTypeID(slot) == type_id


def flag(slot: Slot) -> bool | None:
    return bool(slot) if _is(slot, CF.CFBooleanGetTypeID()) else None


def number(slot: Slot) -> float | None:
    return float(slot) if _is(slot, CF.CFNumberGetTypeID()) else None


def limit_calls(seconds: float = TIMEOUT) -> None:
    """A limit on how long any call may take, set once for the run. It is system-wide, because a
    limit on one app does not cover its elements."""
    AS.AXUIElementSetMessagingTimeout(AS.AXUIElementCreateSystemWide(), seconds)


def app_element(pid: int) -> Any:
    return AS.AXUIElementCreateApplication(pid)


def batch(el: Any, names: Sequence[str]) -> list[Slot]:
    """Several attributes in one call. Raises AXError when the call as a whole fails."""
    err, values = AS.AXUIElementCopyMultipleAttributeValues(el, list(names), 0, None)
    if err != OK or values is None:
        raise AXError(err)
    return [decode(v) for v in values]


def attr(el: Any, name: str) -> Slot:
    err, value = AS.AXUIElementCopyAttributeValue(el, name, None)
    if err == OK:
        return decode(value)
    return ABSENT if err == NO_VALUE else Failed(err)


def set_attr(el: Any, name: str, value: Any) -> int:
    return AS.AXUIElementSetAttributeValue(el, name, value)


def settable(el: Any, name: str) -> bool:
    err, ok = AS.AXUIElementIsAttributeSettable(el, name, None)
    return err == OK and bool(ok)


def actions(el: Any) -> list[str] | int:
    """The action names, or the error code."""
    err, names = AS.AXUIElementCopyActionNames(el, None)
    return [str(n) for n in names or ()] if err == OK else err


def perform(el: Any, action: str) -> int:
    return AS.AXUIElementPerformAction(el, action)


HIT_TRIES, HIT_GAP = 3, 0.15  # a browser's first hit-test answer is coarse, the next precise


def hit_is(at: tuple[float, float], el: Any) -> bool:
    """Whether the element at a point on the screen is `el` or something inside it. A miss inside
    the same app is asked again; another app at that point is a plain no."""
    want = pid_of(el)
    for attempt in range(HIT_TRIES):
        err, hit = AS.AXUIElementCopyElementAtPosition(
            AS.AXUIElementCreateSystemWide(), at[0], at[1], None
        )
        cur: Any = hit if err == OK else None
        if cur is None or pid_of(cur) != want:
            return False
        for _ in range(12):
            if cur is None or isinstance(cur, Failed | Absent):
                break
            if CFEqual(cur, el):
                return True
            cur = attr(cur, "AXParent")
        if attempt < HIT_TRIES - 1:
            time.sleep(HIT_GAP)
    return False


def window_frame(el: Any) -> tuple[float, float, float, float] | None:
    """The frame of the window that holds an element, or None when it cannot be read."""
    win = attr(el, "AXWindow")
    if win is None or isinstance(win, Failed | Absent):
        return None
    p, s = point(attr(win, "AXPosition")), size(attr(win, "AXSize"))
    return (p[0], p[1], s[0], s[1]) if p and s else None


def pid_of(el: Any) -> int | None:
    err, pid = AS.AXUIElementGetPid(el, None)
    return int(pid) if err == OK else None


def items(slot: Slot) -> list[Any]:
    """The elements in a list-valued slot, or [] when it holds none."""
    if isinstance(slot, Absent | Failed) or slot is None:
        return []
    return list(slot)
