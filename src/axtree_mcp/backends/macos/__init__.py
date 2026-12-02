"""The macOS backend: the Accessibility API through pyobjc. Imported only on macOS."""

import time
from collections.abc import Hashable

from axtree_mcp.backends.base import (
    App,
    Outcome,
    Point,
    Settle,
    Snapshot,
    Status,
    Unresponsive,
)
from axtree_mcp.backends.macos import (
    actor,
    apps,
    ax,
    capture,
    highlight,
    input,
    now,
    observer,
    permission,
    reader,
)
from axtree_mcp.backends.macos.wake import Waker
from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.outline import has_page


class MacBackend:
    def __init__(self, wake: bool = True) -> None:
        self._wake_allowed = wake  # False: --no-browser-wake, no browser is ever touched
        self._observers: dict[int, observer.Observer] = {}
        self._mark = time.monotonic()  # when the last action began
        self._waker = Waker()
        ax.limit_calls()

    def _watch(self, pid: int) -> observer.Observer:
        if pid not in self._observers:
            self._observers[pid] = observer.Observer(pid)
        return self._observers[pid]

    def permission(self) -> bool:
        return permission.granted()

    def apps(self) -> list[App]:
        return apps.running()

    def front_app(self) -> App | None:
        return apps.front()

    def host_app(self) -> App | None:
        return apps.host()

    def parents(self) -> list[str]:
        return apps.parent_names()

    def shortcut_title(self, pid: int, combo: str) -> str | None:
        return now.shortcut_title(pid, combo)

    def find_app(self, name: str) -> App | None:
        """A running app, else an installed one; nothing launches."""
        return apps.find_app(name)

    def is_browser(self, app: App) -> bool:
        return apps.is_browser(app)

    def highlight(self, frame: Frame, seconds: float, key: Hashable | None = None) -> bool:
        window = ax.window_frame(key.el) if isinstance(key, ax.Key) else None
        return highlight.start(frame, seconds, window) is not None

    def visible(self, key: Hashable, frame: Frame) -> bool:
        x, y, w, h = frame
        return isinstance(key, ax.Key) and ax.hit_is((x + w / 2, y + h / 2), key.el)

    def frontmost(self, pid: int) -> bool:
        return apps.is_frontmost(pid)

    def chromium_based(self, pid: int) -> bool:
        return self._waker.chromium_based(pid)

    def wake(self, pid: int) -> bool:
        def page_built() -> bool:
            try:
                return has_page(reader.read(pid).root)
            except Unresponsive:
                return False

        return self._waker.wake(pid, page_built)

    def close(self) -> None:
        """Put back whatever waking an app changed. Also done at exit and on SIGTERM/SIGINT."""
        self._waker.close()

    def title(self, pid: int) -> str:
        app = ax.app_element(pid)
        for name in ("AXFocusedWindow", "AXMainWindow"):
            win = ax.attr(app, name)
            if not isinstance(win, ax.Failed | ax.Absent):
                return ax.text(ax.attr(win, "AXTitle"))
        first = ax.items(ax.attr(app, "AXWindows"))[:1]
        return ax.text(ax.attr(first[0], "AXTitle")) if first else ""

    def read(self, pid: int, whole: bool = False) -> Snapshot:
        self._watch(pid)  # notices from now on, so a later settle has something to go by
        if self._wake_allowed and self._waker.chromium_based(pid):
            self._waker.manual(pid)
        name = next((a.name for a in apps.running() if a.pid == pid), "")
        return reader.read(pid, name, whole)

    def focused(self, pid: int) -> Element | None:
        el = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
        return None if isinstance(el, ax.Failed | ax.Absent) else now.element_now(el, True)

    def alive(self, key: Hashable) -> Element | None:
        return now.element_now(key.el, context=True) if isinstance(key, ax.Key) else None

    def perform(self, key: Hashable, action: str, text: str | None = None) -> Outcome:
        if not isinstance(key, ax.Key):
            return Outcome(Status.NOT_SENT, "not an element of this backend")
        self._mark = time.monotonic()
        return actor.perform(key.el, action, text)

    def press_keys(self, pid: int, combo: str) -> Outcome:
        self._mark = time.monotonic()
        if not input.press(pid, combo):
            return Outcome(Status.NOT_SENT, f"{combo} has a key this backend does not know")
        return Outcome(Status.SENT)

    def pointer(self, pid: int, action: str, at: Point, target: Hashable | None = None) -> Outcome:
        if action != "double_click":
            return Outcome(Status.NOT_SENT, f"{action} is not a pointer action")
        if not apps.is_frontmost(pid):
            return Outcome(Status.NOT_SENT, "pointer events need the app in front")
        self._mark = time.monotonic()
        el = target.el if isinstance(target, ax.Key) else None
        verify = (lambda: ax.hit_is(at, el)) if el is not None else None
        if not input.click(at, 2, verify):
            return Outcome(Status.NOT_SENT, "something else is at that spot now")
        return Outcome(Status.SENT)

    def settle(self, pid: int, timeout: float, wait: bool = False) -> Settle:
        watch = self._watch(pid)
        if wait:  # counted from now, and the first change may take the whole time
            return observer.settle(watch, time.monotonic(), timeout, timeout)
        return observer.settle(watch, self._mark, timeout)

    def menu(self, pid: int, deep: bool) -> Element:
        return now.read_menu(pid, deep)

    def selection(self, pid: int) -> str:
        return now.selected_text(pid)

    def capture(self, pid: int, title: str = "") -> bytes:
        return capture.png(pid, title)

    def open(self, target: str, app: App | None = None) -> Outcome:
        why = apps.open_target(target, app)
        return Outcome(Status.NOT_SENT, why) if why else Outcome(Status.SENT)

    def activate(self, pid: int) -> None:
        apps.activate(pid)
