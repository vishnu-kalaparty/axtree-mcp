# pyright: reportAttributeAccessIssue=false
"""Keys and pointer events. Keys go to the target process itself; modifiers are never left down."""

import math
import time
from collections.abc import Callable

import Quartz

from axtree_mcp.core import glide
from axtree_mcp.core.keycodes import CODES
from axtree_mcp.core.keys import parse

Point = tuple[float, float]
FLAGS = {
    "cmd": Quartz.kCGEventFlagMaskCommand,
    "shift": Quartz.kCGEventFlagMaskShift,
    "opt": Quartz.kCGEventFlagMaskAlternate,
    "ctrl": Quartz.kCGEventFlagMaskControl,
}


def _key(pid: int, code: int, down: bool, flags: int) -> None:
    ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
    Quartz.CGEventSetFlags(ev, flags if down else 0)  # the key-up clears every modifier
    Quartz.CGEventPostToPid(pid, ev)


def press(pid: int, combo: str) -> bool:
    """Press a combo in the process. False when the key is not one this table knows."""
    mods, key = parse(combo)
    code = CODES.get(key)
    if code is None:
        return False
    flags = 0
    for m in mods:
        flags |= FLAGS[m]
    _key(pid, code, True, flags)
    _key(pid, code, False, flags)
    return True


def type_text(pid: int, text: str) -> None:
    """Unicode key events, a few characters at a time. No clipboard."""
    for i in range(0, len(text), 16):
        chunk = text[i : i + 16]
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(ev, len(chunk), chunk)
            Quartz.CGEventPostToPid(pid, ev)
        time.sleep(0.005)


def _mouse(kind: int, at: Point, clicks: int = 1) -> None:
    ev = Quartz.CGEventCreateMouseEvent(None, kind, at, Quartz.kCGMouseButtonLeft)
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, clicks)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def position() -> Point:
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return (p.x, p.y)


def glide_to(target: Point, kind: int = Quartz.kCGEventMouseMoved) -> None:
    """Move the pointer to the target along an eased path, and leave it there."""
    start = position()
    points = glide.path(start, target)
    pause = glide.duration(math.dist(start, target)) / len(points)
    for p in points:
        _mouse(kind, p)
        time.sleep(pause)


def click(at: Point, clicks: int = 1, verify: Callable[[], bool] | None = None) -> bool:
    """Glide to the point, check it with `verify` once the pointer is there, and only then press.
    False when the check failed: nothing was sent."""
    glide_to(at)
    if verify is not None and not verify():
        return False
    for n in range(1, clicks + 1):
        _mouse(Quartz.kCGEventLeftMouseDown, at, n)
        _mouse(Quartz.kCGEventLeftMouseUp, at, n)
    return True
