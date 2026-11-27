"""What the server needs from an operating system. Each backend implements this one interface."""

from collections.abc import Hashable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from screen_mcp.core.model import Element, Frame

Point = tuple[float, float]


class Status(StrEnum):
    SENT = "sent"
    NOT_SENT = "not_sent"
    MAYBE_SENT = "maybe_sent"  # the system reported an error, but the app may have acted


class Settle(StrEnum):
    CHANGED = "changed"
    NO_CHANGE = "no_change"
    STILL_CHANGING = "still_changing"  # the timeout ended while the app kept changing


@dataclass(frozen=True)
class Outcome:
    status: Status
    detail: str = ""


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
    def pointer(self, pid: int, action: str, at: Point, to: Point | None = None) -> Outcome: ...
    def settle(self, pid: int, timeout: float) -> Settle: ...
    def capture(self, pid: int) -> bytes:
        """The window as PNG bytes."""
        ...

    def open(self, target: str) -> Outcome:
        """An app name or an address."""
        ...

    def activate(self, pid: int) -> None: ...
