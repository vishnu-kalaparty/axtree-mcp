"""A screen held in memory, for tests and the benchmark. Build apps from Elements, change them
later, script a failure, and read the log of every action that was performed."""

from collections.abc import Callable, Hashable, Iterator
from dataclasses import dataclass, replace
from typing import Any, Literal, NamedTuple

from axtree_mcp.backends.base import (
    NO_FOCUS,
    NO_OPEN,
    App,
    Outcome,
    Point,
    Settle,
    Snapshot,
    Status,
    Unresponsive,
)
from axtree_mcp.core.keys import parse
from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.outline import collect
from axtree_mcp.core.roles import Role
from axtree_mcp.core.settle import decide
from axtree_mcp.core.text import is_bare_name, squash

PNG = b"\x89PNG\r\n\x1a\n"


class Call(NamedTuple):
    name: str  # perform, press_keys, pointer, open, activate
    target: Hashable  # the element key, the pid, or the address
    action: str = ""
    text: str | None = None


@dataclass
class _Window:
    app: App
    title: str
    root: Element
    frame: Frame


class FakeScreen:
    def __init__(self) -> None:
        self.log: list[Call] = []
        self.granted = True
        self._used: list[int] = []  # apps in the order they came to the front
        self.host_pid: int | None = None
        self.still_changing = False
        self.dialog, self.skipped, self.truncated = "", 0, False  # for the next reads
        self._windows: dict[int, _Window] = {}
        self._fail: dict[Hashable, Literal["before", "after"]] = {}
        self.now = 0.0  # a clock of its own: waiting moves it, nothing really sleeps
        self.notices: list[float] = []  # when the apps changed; a test may add later times
        self._mark = 0.0  # when the last action began
        self._arriving: list[tuple[int, str, Element, dict[str, Any]]] = []
        self.browsers: set[str] = set()  # names of the apps that are web browsers
        self._hung: set[int] = set()
        self.reads = 0  # how many times a window was read
        self.chromium: set[int] = set()  # apps that are Chromium-based
        self.asleep: set[int] = set()  # their pages have built no tree yet
        self.cannot_wake: set[int] = set()
        self.stuck: set[int] = set()  # activate does nothing for these
        self.no_focus_behind: set[int] = set()  # report no focus while behind, as some apps do
        self.woken: list[int] = []
        self.highlights: list[tuple[Frame, float]] = []  # the rings drawn
        self.highlight_ok = True  # False: the helper cannot start
        self.installed: dict[str, App] = {}  # apps that are installed but not running
        self.behind: dict[Hashable, int] = {}  # elements under another window, by their app
        self.covered: set[Hashable] = set()  # elements with an overlay on top of them
        self.open_menus: dict[int, tuple[str, Element]] = {}  # a menu open in an app: title, items
        self.shortcuts: dict[tuple[frozenset[str], str], str] = {}  # a menu's key bindings
        self.effects: dict[Hashable, Callable[[], None]] = {}  # run after a successful perform
        self.menus: dict[int, Element] = {}  # the menu bar of each app, set by a test
        self.selected: dict[int, str] = {}  # the selected text of each app, set by a test

    def add_app(
        self,
        name: str,
        root: Element,
        title: str = "",
        frame: Frame = (0, 0, 800, 600),
        bundle_id: str = "",
    ) -> int:
        pid = 100 + len(self._windows)
        self._windows[pid] = _Window(
            App(pid, name, bundle_id, started=float(pid)), title, root, frame
        )
        return pid

    def launch_after(self, calls: int, name: str, root: Element, **kw: Any) -> None:
        """The app starts running after this many more calls of apps()."""
        self._arriving.append((calls, name, root, kw))

    def retitle(self, pid: int, title: str) -> None:
        """The window shows something else now: a new page, a new window."""
        self._windows[pid].title = title

    def quit(self, pid: int) -> None:
        """The app is gone."""
        self._windows.pop(pid, None)
        self._used = [p for p in self._used if p != pid]

    def hang(self, pid: int) -> None:
        """Reads of this app raise Unresponsive from now on."""
        self._hung.add(pid)

    def change(self, key: Hashable, **fields: Any) -> None:
        """Change a label, value or state later: change("save", name="Pay")."""
        el = self._find(key)
        assert el is not None, f"no element {key!r}"
        for k, v in fields.items():
            setattr(el, k, v)

    def fail(self, key: Hashable, when: Literal["before", "after"]) -> None:
        """The next perform on `key` fails before acting (NOT_SENT) or after acting (MAYBE_SENT)."""
        self._fail[key] = when

    def count(self, action: str, key: Hashable | None = None) -> int:
        """How many times `action` was performed, on `key` or on anything."""
        return sum(
            c.name == "perform" and c.action == action and key in (None, c.target) for c in self.log
        )

    # the Backend interface

    def permission(self) -> bool:
        return self.granted

    def apps(self) -> list[App]:
        due = [a for a in self._arriving if a[0] <= 1]
        self._arriving = [(n - 1, *rest) for n, *rest in self._arriving if n > 1]  # type: ignore[misc]
        for _, name, root, kw in due:
            self.add_app(name, root, **kw)
        return [w.app for w in self._windows.values()]

    @property
    def front_pid(self) -> int | None:
        return self._used[-1] if self._used else None

    @front_pid.setter
    def front_pid(self, pid: int) -> None:
        self._used.append(pid)

    def front_app(self) -> App | None:
        pid = next((p for p in reversed(self._used) if p != self.host_pid), None)
        return self._windows[pid].app if pid in self._windows else None

    def title(self, pid: int) -> str:
        return self._windows[pid].title

    def host_app(self) -> App | None:
        return self._windows[self.host_pid].app if self.host_pid in self._windows else None

    def read(self, pid: int, whole: bool = False) -> Snapshot:
        if pid in self._hung:
            raise Unresponsive(str(pid))
        self.reads += 1
        w = self._windows[pid]
        root = _asleep(w.root) if pid in self.asleep else w.root
        menu, items = self.open_menus.get(pid, ("", None))
        return Snapshot(
            w.app.name, w.title, items or root, w.frame, self.truncated, self.skipped,
            self.dialog, menu,
        )  # fmt: skip

    def menu(self, pid: int, deep: bool) -> Element:
        if pid in self._hung:
            raise Unresponsive(str(pid))
        return self.menus.get(pid, Element(Role.OTHER))

    def selection(self, pid: int) -> str:
        return self.selected.get(pid, "")

    def focused(self, pid: int) -> Element | None:
        found = next((e for e in _walk(self._windows[pid].root) if "focused" in e.states), None)
        return _now(found) if found else None

    def _find(self, key: Hashable) -> Element | None:
        roots = [w.root for w in self._windows.values()] + list(self.menus.values())
        roots += [items for _title, items in self.open_menus.values()]
        return next((el for r in roots for el in _walk(r) if el.key == key), None)

    def alive(self, key: Hashable) -> Element | None:
        """The element as the system gives it now: no children, but the text inside them."""
        found = self._find(key)
        return _now(found) if found else None

    def perform(self, key: Hashable, action: str, text: str | None = None) -> Outcome:
        el = self._find(key)
        if el is not None and action == "double_click" and action not in el.actions:
            return Outcome(Status.NOT_SENT, NO_OPEN)  # the caller may use the pointer instead
        if el is None or action not in el.actions:
            return Outcome(Status.NOT_SENT, f"{key!r} is gone or does not offer {action}")
        when = self._fail.pop(key, None)
        if when == "before":
            return Outcome(Status.NOT_SENT, "scripted failure before acting")
        if action in ("type", "set_value") and any(
            p in self.no_focus_behind and not self.frontmost(p) and _has(w.root, key)
            for p, w in self._windows.items()
        ):
            return Outcome(Status.NOT_SENT, NO_FOCUS)
        self._record(Call("perform", key, action, text))
        if action in ("type", "set_value"):
            el.value = text or ""
        elif action == "press" and el.states & {"on", "off"}:
            el.states ^= {"on", "off"}
        if key in self.effects:
            self.effects[key]()
        if when == "after":
            return Outcome(Status.MAYBE_SENT, "scripted failure after acting")
        return Outcome(Status.SENT)

    def press_keys(self, pid: int, combo: str) -> Outcome:
        self._record(Call("press_keys", pid, combo))
        return Outcome(Status.SENT)

    def pointer(self, pid: int, action: str, at: Point, target: Hashable | None = None) -> Outcome:
        if target in self.covered:  # something else is at the spot
            return Outcome(Status.NOT_SENT, "something else is at that spot now")
        self._record(Call("pointer", pid, action))
        return Outcome(Status.SENT)

    def settle(self, pid: int, timeout: float, wait: bool = False) -> Settle:
        """Like the real one, on the fake clock: from the last action, or from now with `wait`."""
        if self.still_changing:
            return Settle.STILL_CHANGING
        t0, first = (self.now, timeout) if wait else (self._mark, 0.15)
        while (
            verdict := decide(
                [t - t0 for t in self.notices if t >= t0], self.now - t0, timeout, first
            )
        ) is None:
            self.now += 0.05
        self._mark = self.now
        return verdict

    def capture(self, pid: int, title: str = "") -> bytes:
        self.log.append(Call("capture", pid, title))
        return PNG

    def is_browser(self, app: App) -> bool:
        return app.name in self.browsers

    def open(self, target: str, app: App | None = None) -> Outcome:
        self._record(Call("open", target, app.name if app else ""))
        named = next((a for a in self.apps() if a.name == (app.name if app else target)), None)
        if named:
            self.activate(named.pid)
        return Outcome(Status.SENT)

    def activate(self, pid: int) -> None:
        self.log.append(Call("activate", pid))
        if pid not in self.stuck:
            self.front_pid = pid
            self.behind = {k: p for k, p in self.behind.items() if p != pid}

    def bind(self, combo: str, title: str) -> None:
        """A menu item with this title is bound to the combo."""
        self.shortcuts[parse(combo)] = title

    def shortcut_title(self, pid: int, combo: str) -> str | None:
        return self.shortcuts.get(parse(combo))

    def find_app(self, name: str) -> App | None:
        if not is_bare_name(name):
            return None
        found = [*self.apps(), *self.installed.values()]
        return next((a for a in found if squash(a.name) == squash(name)), None)

    def highlight(self, frame: Frame, seconds: float, key: Hashable | None = None) -> bool:
        if self.highlight_ok:
            self.highlights.append((frame, seconds))
        return self.highlight_ok

    def visible(self, key: Hashable, frame: Frame) -> bool:
        """The centre of the frame is inside the window that holds the element, and nothing covers
        the element."""
        x, y, w, h = frame
        window = next((v for v in self._windows.values() if _holds(v.root, key)), None)
        if window is None or key in self.behind:
            return False
        wx, wy, ww, wh = window.frame
        return wx <= x + w / 2 <= wx + ww and wy <= y + h / 2 <= wy + wh

    def frontmost(self, pid: int) -> bool:
        return self.front_pid == pid

    def chromium_based(self, pid: int) -> bool:
        return pid in self.chromium

    def wake(self, pid: int) -> bool:
        self.woken.append(pid)
        if pid in self.cannot_wake:
            return False
        self.asleep.discard(pid)
        return True

    def _record(self, call: Call) -> None:
        self.log.append(call)
        self._mark = self.now
        self.notices.append(self.now)


def _asleep(el: Element) -> Element:
    """The tree as an app shows it before its pages have built theirs: web areas are empty."""
    kids = [] if el.role is Role.WEB else [_asleep(c) for c in el.children]
    return replace(el, children=kids)


def _walk(el: Element) -> Iterator[Element]:
    yield el
    for child in el.children:
        yield from _walk(child)


def _now(el: Element) -> Element:
    """What the system tells about one element: no children, but the text inside them."""
    inner = collect(el.children)
    texts = tuple(dict.fromkeys([*el.texts, *([inner] if inner else [])]))
    return replace(el, children=[], name=el.name or inner, texts=texts)


def _holds(root: Element, key: Hashable) -> bool:
    return any(e.key == key for e in _walk(root))


def _has(root: Element, key: Hashable) -> bool:
    return any(el.key == key for el in _walk(root))
