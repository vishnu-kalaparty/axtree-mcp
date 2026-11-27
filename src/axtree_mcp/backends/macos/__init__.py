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
)
from axtree_mcp.backends.macos import (
    actor,
    apps,
    ax,
    capture,
    input,
    observer,
    permission,
    reader,
)
from axtree_mcp.core.model import Element


class MacBackend:
    def __init__(self) -> None:
        self._observers: dict[int, observer.Observer] = {}
        self._mark = time.monotonic()  # when the last action began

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

    def title(self, pid: int) -> str:
        app = ax.app_element(pid)
        with ax.timeout():
            for name in ("AXFocusedWindow", "AXMainWindow"):
                win = ax.attr(app, name)
                if not isinstance(win, ax.Failed | ax.Absent):
                    return ax.text(ax.attr(win, "AXTitle"))
            first = ax.items(ax.attr(app, "AXWindows"))[:1]
            return ax.text(ax.attr(first[0], "AXTitle")) if first else ""

    def read(self, pid: int) -> Snapshot:
        self._watch(pid)  # notices from now on, so a later settle has something to go by
        name = next((a.name for a in apps.running() if a.pid == pid), "")
        return reader.read(pid, name)

    def focused(self, pid: int) -> Element | None:
        with ax.timeout():
            el = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
        return None if isinstance(el, ax.Failed | ax.Absent) else reader.element_now(el)

    def alive(self, key: Hashable) -> Element | None:
        return reader.element_now(key.el) if isinstance(key, ax.Key) else None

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

    def pointer(self, pid: int, action: str, at: Point, to: Point | None = None) -> Outcome:
        if not apps.is_frontmost(pid):
            return Outcome(Status.NOT_SENT, "pointer events need the app in front")
        self._mark = time.monotonic()
        if action == "hover":
            input.glide_to(at)
        elif action == "double_click":
            input.click(at, 2)
        elif action in ("drag_to", "drag_by"):
            input.drag(at, to or at)
        else:
            return Outcome(Status.NOT_SENT, f"{action} is not a pointer action")
        return Outcome(Status.SENT)

    def settle(self, pid: int, timeout: float) -> Settle:
        return observer.settle(self._watch(pid), self._mark, timeout)

    def menu(self, pid: int, deep: bool) -> Element:
        return reader.read_menu(pid, deep)

    def selection(self, pid: int) -> str:
        return reader.selected_text(pid)

    def capture(self, pid: int) -> bytes:
        return capture.png(pid)

    def open(self, target: str) -> Outcome:
        why = apps.open_target(target)
        return Outcome(Status.NOT_SENT, why) if why else Outcome(Status.SENT)

    def activate(self, pid: int) -> None:
        apps.activate(pid)
