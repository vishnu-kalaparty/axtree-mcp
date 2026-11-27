"""A screen held in memory, for tests and the benchmark. Build apps from Elements, change them
later, script a failure, and read the log of every action that was performed."""

from collections.abc import Hashable, Iterator
from dataclasses import dataclass
from typing import Any, Literal, NamedTuple

from axtree_mcp.backends.base import App, Outcome, Point, Settle, Snapshot, Status, Unresponsive
from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.roles import Role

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
        self._dirty = False
        self._hung: set[int] = set()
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

    def hang(self, pid: int) -> None:
        """Reads of this app raise Unresponsive from now on."""
        self._hung.add(pid)

    def change(self, key: Hashable, **fields: Any) -> None:
        """Change a label, value or state later: change("save", name="Pay")."""
        el = self.alive(key)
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

    def read(self, pid: int) -> Snapshot:
        if pid in self._hung:
            raise Unresponsive(str(pid))
        w = self._windows[pid]
        return Snapshot(
            w.app.name, w.title, w.root, w.frame, self.truncated, self.skipped, self.dialog
        )

    def menu(self, pid: int, deep: bool) -> Element:
        if pid in self._hung:
            raise Unresponsive(str(pid))
        return self.menus.get(pid, Element(Role.OTHER))

    def selection(self, pid: int) -> str:
        return self.selected.get(pid, "")

    def focused(self, pid: int) -> Element | None:
        return next((e for e in _walk(self._windows[pid].root) if "focused" in e.states), None)

    def alive(self, key: Hashable) -> Element | None:
        roots = [w.root for w in self._windows.values()] + list(self.menus.values())
        return next((el for r in roots for el in _walk(r) if el.key == key), None)

    def perform(self, key: Hashable, action: str, text: str | None = None) -> Outcome:
        el = self.alive(key)
        if el is None or action not in el.actions:
            return Outcome(Status.NOT_SENT, f"{key!r} is gone or does not offer {action}")
        when = self._fail.pop(key, None)
        if when == "before":
            return Outcome(Status.NOT_SENT, "scripted failure before acting")
        self._record(Call("perform", key, action, text))
        if action in ("type", "set_value"):
            el.value = text or ""
        elif action == "press" and el.states & {"on", "off"}:
            el.states ^= {"on", "off"}
        if when == "after":
            return Outcome(Status.MAYBE_SENT, "scripted failure after acting")
        return Outcome(Status.SENT)

    def press_keys(self, pid: int, combo: str) -> Outcome:
        self._record(Call("press_keys", pid, combo))
        return Outcome(Status.SENT)

    def pointer(self, pid: int, action: str, at: Point, to: Point | None = None) -> Outcome:
        self._record(Call("pointer", pid, action))
        return Outcome(Status.SENT)

    def settle(self, pid: int, timeout: float) -> Settle:
        if self.still_changing:
            return Settle.STILL_CHANGING
        changed, self._dirty = self._dirty, False
        return Settle.CHANGED if changed else Settle.NO_CHANGE

    def capture(self, pid: int) -> bytes:
        return PNG

    def open(self, target: str) -> Outcome:
        self._record(Call("open", target))
        return Outcome(Status.SENT)

    def activate(self, pid: int) -> None:
        self.log.append(Call("activate", pid))
        self.front_pid = pid

    def _record(self, call: Call) -> None:
        self.log.append(call)
        self._dirty = True


def _walk(el: Element) -> Iterator[Element]:
    yield el
    for child in el.children:
        yield from _walk(child)
