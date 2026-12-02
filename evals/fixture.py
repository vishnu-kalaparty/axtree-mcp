"""The test fixture app, started the one way every test tier and eval starts it: wait for its
window, then for its web page, by reading them, never by a fixed pause."""

import subprocess
import sys
from pathlib import Path

from axtree_mcp.backends.macos import MacBackend, ax
from axtree_mcp.core.model import Element
from axtree_mcp.core.settle import steady, until

APP = Path(__file__).parents[1] / "tests" / "fixture_app" / "app.py"


class NotShown(RuntimeError):
    """The fixture's window never showed: the screen is locked or has no display."""


def has(el: Element, name: str) -> bool:
    return el.name == name or any(has(c, name) for c in el.children)


def start_fixture() -> subprocess.Popen[str]:
    """The fixture with its window up and its web page loaded. Raises NotShown when the window
    never appears and RuntimeError when the page never loads; either way nothing is left running."""
    proc = subprocess.Popen(
        [sys.executable, str(APP)], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        if not (proc.stdout and proc.stdout.readline().strip() == "ready"):
            raise RuntimeError("the fixture did not start")
        app = ax.app_element(proc.pid)
        if not until(lambda: bool(ax.items(ax.attr(app, "AXWindows"))), 5):
            raise NotShown("the fixture window cannot be seen: a locked screen or no display")
        backend = MacBackend()
        if not until(lambda: has(backend.read(proc.pid).root, "Web send"), 10):
            raise RuntimeError("the web page of the fixture did not load")
    except BaseException:
        proc.terminate()
        proc.wait(5)
        raise
    return proc


def settled_root(pid: int, seconds: float = 3.0) -> Element:
    """The window once two reads in a row agree: what a grader should judge after a run."""

    backend = MacBackend()
    latest: dict[str, Element] = {}

    def look() -> list[tuple]:  # what a read shows, without the element handles
        latest["root"] = backend.read(pid).root
        return [(e.role, e.name, e.value, sorted(e.states)) for e in _walk(latest["root"])]

    steady(look, seconds, 0.1)
    return latest["root"]


def _walk(el: Element):
    yield el
    for c in el.children:
        yield from _walk(c)
