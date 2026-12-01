"""Shared by the macOS tests: the fixture's handle. The tree helpers live in tests/support.py and
the backend pinned to one app in evals/task/stdio_server.py, which the evals start as a server."""

from dataclasses import dataclass

from axtree_mcp.backends.macos import MacBackend
from axtree_mcp.core.model import Element
from evals.task.stdio_server import PinnedApp as FixtureOnly  # noqa: F401
from support import find, walk  # noqa: F401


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
