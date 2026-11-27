# pyright: reportAttributeAccessIssue=false
"""Keys and pointer events. Keys go to the target process itself; modifiers are never left down."""

import math
import time

import Quartz

from axtree_mcp.core import glide
from axtree_mcp.core.keys import parse

Point = tuple[float, float]
FLAGS = {
    "cmd": Quartz.kCGEventFlagMaskCommand,
    "shift": Quartz.kCGEventFlagMaskShift,
    "opt": Quartz.kCGEventFlagMaskAlternate,
    "ctrl": Quartz.kCGEventFlagMaskControl,
}
# Virtual key codes of a US layout: a name or character, then its code.
CODES = {
    k: int(v)
    for k, v in (
        pair.rsplit(":", 1)
        for pair in (
            "a:0 s:1 d:2 f:3 h:4 g:5 z:6 x:7 c:8 v:9 b:11 q:12 w:13 e:14 r:15 y:16 t:17 1:18 2:19 "
            "3:20 4:21 6:22 5:23 =:24 9:25 7:26 -:27 8:28 0:29 ]:30 o:31 u:32 [:33 i:34 p:35 "
            "return:36 l:37 j:38 ':39 k:40 ;:41 \\:42 ,:43 /:44 n:45 m:46 .:47 tab:48 space:49 "
            "`:50 delete:51 backspace:51 escape:53 enter:76 forwarddelete:117 home:115 end:119 "
            "pageup:116 pagedown:121 left:123 right:124 down:125 up:126"
        ).split()
    )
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


def click(at: Point, clicks: int = 1) -> None:
    glide_to(at)
    for n in range(1, clicks + 1):
        _mouse(Quartz.kCGEventLeftMouseDown, at, n)
        _mouse(Quartz.kCGEventLeftMouseUp, at, n)


def drag(a: Point, b: Point) -> None:
    glide_to(a)
    _mouse(Quartz.kCGEventLeftMouseDown, a)
    glide_to(b, Quartz.kCGEventLeftMouseDragged)
    _mouse(Quartz.kCGEventLeftMouseUp, b)
