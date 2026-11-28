"""What the server needs from an operating system. Each backend implements this one interface."""

from collections.abc import Hashable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.settle import Settle

__all__ = ["Settle"]

Point = tuple[float, float]


NO_OPEN = "it has no open action"  # a double click needs the pointer instead


class Status(StrEnum):
    SENT = "sent"
    NOT_SENT = "not_sent"
    MAYBE_SENT = "maybe_sent"  # the system reported an error, but the app may have acted


@dataclass(frozen=True)
class Outcome:
    status: Status
    detail: str = ""


class NotAvailable(Exception):
    """This backend cannot do that yet."""


class Unresponsive(Exception):
    """The app did not answer in time. A hung app must never read as an empty window."""


@dataclass(frozen=True)
class App:
    pid: int
    name: str
    bundle_id: str = ""
    started: float = 0.0  # process launch time: a reused pid is a different app


@dataclass
class Snapshot:
    """One window as read: the whole tree, never pruned by the backend."""

    app: str
    title: str
    root: Element
    frame: Frame | None  # the window's own frame, for pruning
    truncated: bool = False  # a cap on time or size ended the read early
    skipped: int = 0  # elements not read: past a cap, or the rows of a table that are off screen
    dialog: str = ""  # the label of a dialog or sheet read alone; the window behind it is not read
    menu: str = ""  # the title of an open menu read alone, in place of the window behind it


class Backend(Protocol):
    def permission(self) -> bool: ...
    def apps(self) -> list[App]: ...
    def front_app(self) -> App | None:
        """The app the user used last, other than the host."""
        ...

    def host_app(self) -> App | None:
        """The app that launched this process, the one that holds the permission."""
        ...

    def read(self, pid: int) -> Snapshot:
        """The whole window. Raises Unresponsive when the app does not answer."""
        ...

    def menu(self, pid: int, deep: bool) -> Element:
        """The menu bar: its titles, and with `deep` the items below them. Raises Unresponsive."""
        ...

    def selection(self, pid: int) -> str:
        """The selected text of the focused element. Never a password field's."""
        ...

    def frontmost(self, pid: int) -> bool:
        """Whether the app is in front, as the app itself says."""
        ...

    def chromium_based(self, pid: int) -> bool:
        """A Chromium browser or an Electron app: its pages build a tree only when asked."""
        ...

    def wake(self, pid: int) -> bool:
        """Ask a Chromium-based app to build its page tree. True when a page appeared. What was
        changed is put back when the backend is closed."""
        ...

    def shortcut_title(self, pid: int, combo: str) -> str | None:
        """The title of the menu item bound to the combo in the app's menu bar, if any."""
        ...

    def find_app(self, name: str) -> App | None:
        """A running or installed app by its bare name, without launching it; None when there is
        none, or when `name` is not a bare name (a path, "..")."""
        ...

    def highlight(self, frame: Frame, seconds: float) -> bool:
        """Draw a ring around a screen frame for a few seconds, with no input and no focus change.
        False when it could not be drawn."""
        ...

    def title(self, pid: int) -> str:
        """The window title, without walking the tree."""
        ...

    def focused(self, pid: int) -> Element | None:
        """The element with keyboard focus."""
        ...

    def alive(self, key: Hashable) -> Element | None:
        """The element as it is now, or None when it is gone."""
        ...

    def perform(self, key: Hashable, action: str, text: str | None = None) -> Outcome: ...
    def press_keys(self, pid: int, combo: str) -> Outcome: ...
    def pointer(self, pid: int, action: str, at: Point, target: Hashable | None = None) -> Outcome:
        """A pointer click, only as the fallback for a control with no action of its own. With
        `target`, what is at the point is checked before the button goes down."""
        ...

    def settle(self, pid: int, timeout: float) -> Settle: ...
    def capture(self, pid: int) -> bytes:
        """The window as PNG bytes. Raises NotAvailable where there is no capture yet."""
        ...

    def open(self, target: str) -> Outcome:
        """An app name or an address."""
        ...

    def activate(self, pid: int) -> None: ...
