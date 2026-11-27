"""Shared by the macOS tests: the fixture's handle and small tree helpers."""

from collections.abc import Iterator
from dataclasses import dataclass

from axtree_mcp.backends.base import App
from axtree_mcp.backends.macos import MacBackend
from axtree_mcp.core.model import Element


@dataclass
class Fixture:
    pid: int
    backend: MacBackend

    def counter(self) -> int:
        """The native counter label: text mode starts at the web page, so read the element."""
        return int(self.element("counter").value.split(": ")[1])

    def element(self, name: str) -> Element:
        found = find(self.backend.read(self.pid).root, name)
        assert found is not None, f"no {name!r} in the fixture"
        return found


class FixtureOnly(MacBackend):
    """The fixture is an accessory app, which the app list leaves out: add it, and nothing else."""

    def __init__(self, pid: int) -> None:
        super().__init__()
        self.app = App(pid, "Fixture", "test.fixture", 1.0)

    def apps(self) -> list[App]:
        return [self.app]

    def front_app(self) -> App | None:
        return self.app

    def host_app(self) -> App | None:
        return None


def find(el: Element, name: str) -> Element | None:
    if el.name == name:
        return el
    return next((f for c in el.children if (f := find(c, name))), None)


def walk(el: Element) -> Iterator[Element]:
    yield el
    for c in el.children:
        yield from walk(c)
