"""The screenshot baseline's eyes and hands: Anthropic's computer toolset, run against one window.
The display the model sees is that window, so a screenshot never shows anything else, a click
outside it is refused, and keys are sent only while the window's app is in front."""

import time

import AppKit
import Quartz

from axtree_mcp.core.settle import until

MODS = {
    "cmd": Quartz.kCGEventFlagMaskCommand,
    "super": Quartz.kCGEventFlagMaskCommand,
    "ctrl": Quartz.kCGEventFlagMaskControl,
    "alt": Quartz.kCGEventFlagMaskAlternate,
    "option": Quartz.kCGEventFlagMaskAlternate,
    "shift": Quartz.kCGEventFlagMaskShift,
}
# ANSI key codes; shortcut: the common keys only, add more when a run asks for one
KEYS = {"return": 36, "enter": 36, "tab": 48, "space": 49, "backspace": 51, "delete": 51}
KEYS |= {"escape": 53, "left": 123, "right": 124, "down": 125, "up": 126, "home": 115, "end": 119}
KEYS |= {"page_up": 116, "page_down": 121, "pageup": 116, "pagedown": 121}
KEYS |= dict(zip("asdfhgzxcv", range(10), strict=True))
KEYS |= dict(zip("bqweryt", range(11, 18), strict=True))
KEYS |= {"o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46}
KEYS |= dict(zip("1234", range(18, 22), strict=True))
KEYS |= {"6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29}
MAX_LONG_SIDE, MAX_PIXELS = 2576, 3_750_000  # the toolset's image limits; the API does not shrink


def post(event) -> None:
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    time.sleep(0.02)


def png(image) -> bytes:
    rep = AppKit.NSBitmapImageRep.alloc().initWithCGImage_(image)
    return bytes(rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, None))


class Window:
    def __init__(self, pid: int) -> None:
        self.pid = pid
        found = [
            w
            for w in Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID
            )
            if w["kCGWindowOwnerPID"] == pid and w.get("kCGWindowLayer", 0) == 0
        ]
        assert found, "the window is not on screen"
        info = max(found, key=lambda w: w["kCGWindowBounds"]["Width"])
        self.id = info["kCGWindowNumber"]
        b = info["kCGWindowBounds"]
        self.x, self.y, self.w, self.h = b["X"], b["Y"], b["Width"], b["Height"]
        self.scale = float(AppKit.NSScreen.mainScreen().backingScaleFactor())
        self.last = None

    def in_front(self) -> bool:
        front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        if front and front.processIdentifier() == self.pid:
            return True
        app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(self.pid)
        app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)

        def front_now() -> bool:
            front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            return bool(front and front.processIdentifier() == self.pid)

        return until(front_now, 2)

    def guard(self) -> None:
        if not self.in_front():
            raise RuntimeError("The Fixture window is not in front, so no input was sent.")

    def point(self, at) -> tuple[float, float]:
        """Screen points for a pixel coordinate in the screenshot; refuses one off the window."""
        px, py = at
        if not (0 <= px < self.w * self.scale and 0 <= py < self.h * self.scale):
            raise ValueError(f"{list(at)} is outside the window.")
        return self.x + px / self.scale, self.y + py / self.scale

    def screenshot(self) -> list[dict]:
        image = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull,
            Quartz.kCGWindowListOptionIncludingWindow,
            self.id,
            Quartz.kCGWindowImageBoundsIgnoreFraming,
        )
        if image is None:
            raise RuntimeError("Screen Recording is not granted to this terminal.")
        w, h = Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image)
        assert max(w, h) <= MAX_LONG_SIDE and w * h <= MAX_PIXELS, f"{w}x{h} is over the limit"
        self.scale, self.last = w / self.w, image
        return [image_block(png(image))]

    def zoom(self, region) -> list[dict]:
        if self.last is None:
            self.screenshot()
        x0, y0, x1, y1 = region
        crop = Quartz.CGImageCreateWithImageInRect(
            self.last, Quartz.CGRectMake(x0, y0, x1 - x0, y1 - y0)
        )
        return [image_block(png(crop))]

    def mouse(self, kind, at, button=Quartz.kCGMouseButtonLeft, clicks: int = 1) -> None:
        e = Quartz.CGEventCreateMouseEvent(None, kind, at, button)
        Quartz.CGEventSetIntegerValueField(e, Quartz.kCGMouseEventClickState, clicks)
        post(e)

    def click(self, at, right: bool = False, clicks: int = 1) -> None:
        self.guard()
        p = self.point(at) if at else self.cursor()
        btn = Quartz.kCGMouseButtonRight if right else Quartz.kCGMouseButtonLeft
        down = Quartz.kCGEventRightMouseDown if right else Quartz.kCGEventLeftMouseDown
        up = Quartz.kCGEventRightMouseUp if right else Quartz.kCGEventLeftMouseUp
        self.mouse(Quartz.kCGEventMouseMoved, p, btn)
        for n in range(1, clicks + 1):
            self.mouse(down, p, btn, n)
            self.mouse(up, p, btn, n)

    def drag(self, start, end) -> None:
        self.guard()
        a, b = self.point(start), self.point(end)
        self.mouse(Quartz.kCGEventMouseMoved, a)
        self.mouse(Quartz.kCGEventLeftMouseDown, a)
        for i in range(1, 11):  # a few steps, as a hand would move
            t = i / 10
            mid = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            self.mouse(Quartz.kCGEventLeftMouseDragged, mid)
        self.mouse(Quartz.kCGEventLeftMouseUp, b)

    def cursor(self) -> tuple[float, float]:
        loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return loc.x, loc.y

    def type(self, text: str) -> None:
        self.guard()
        for ch in text:
            for down in (True, False):
                e = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
                Quartz.CGEventKeyboardSetUnicodeString(e, len(ch.encode("utf-16-le")) // 2, ch)
                post(e)

    def key(self, combo: str, repeat: int = 1) -> None:
        *mods, name = combo.replace(" ", "").split("+")
        code = KEYS.get(name.lower())
        if code is None or any(m.lower() not in MODS for m in mods):
            raise ValueError(f"The key {combo!r} is not available here.")
        flags = 0
        for m in mods:
            flags |= MODS[m.lower()]
        self.guard()
        for _ in range(repeat):
            for down in (True, False):
                e = Quartz.CGEventCreateKeyboardEvent(None, code, down)
                Quartz.CGEventSetFlags(e, flags)
                post(e)

    def scroll(self, direction: str, amount: int, at=None) -> None:
        self.guard()
        if at:
            self.mouse(Quartz.kCGEventMouseMoved, self.point(at))
        dy = {"up": amount, "down": -amount}.get(direction, 0)
        dx = {"left": amount, "right": -amount}.get(direction, 0)
        post(Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 2, dy, dx))

    def run(self, name: str, a: dict) -> list[dict]:
        """One toolset member; returns the result content, raises on failure."""
        ok = [{"type": "text", "text": "OK"}]
        if name == "screenshot":
            return self.screenshot()
        if name == "zoom":
            return self.zoom(a["region"])
        if name in ("left_click", "right_click", "double_click", "triple_click"):
            clicks = {"double_click": 2, "triple_click": 3}.get(name, 1)
            self.click(a.get("coordinate"), right=name == "right_click", clicks=clicks)
        elif name == "left_click_drag":
            self.drag(a["start_coordinate"], a["coordinate"])
        elif name == "mouse_move":
            self.mouse(Quartz.kCGEventMouseMoved, self.point(a["coordinate"]))
        elif name == "type":
            self.type(a["text"])
        elif name == "key":
            self.key(a["text"], int(a.get("repeat", 1)))
        elif name == "scroll":
            self.scroll(a["scroll_direction"], int(a["scroll_amount"]), a.get("coordinate"))
        elif name == "wait":
            time.sleep(min(float(a.get("duration", 1)), 10))
        elif name == "cursor_position":
            x, y = self.cursor()
            px = round((x - self.x) * self.scale), round((y - self.y) * self.scale)
            return [{"type": "text", "text": f"X={px[0]}, Y={px[1]}"}]
        else:  # middle_click, left_mouse_down/up, hold_key
            raise ValueError(f"{name} is not available in this environment.")
        return ok


def image_block(data: bytes) -> dict:
    import base64

    b64 = base64.b64encode(data).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}}
