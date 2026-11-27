"""Shared by the browser tests: the instance's handle and small helpers."""

import os
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass

import chromium
import pytest

from axtree_mcp.backends.base import App
from axtree_mcp.backends.macos import MacBackend, apps, ax, permission
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role


def find(el: Element, name: str) -> Element | None:
    if el.name == name:
        return el
    return next((f for c in el.children if (f := find(c, name))), None)


def web_area(el: Element) -> Element | None:
    if el.role is Role.WEB:
        return el
    return next((f for c in el.children if (f := web_area(c))), None)


def count(el: Element) -> int:
    return 1 + sum(count(c) for c in el.children)


@dataclass
class Browser:
    pid: int
    backend: MacBackend
    before: int  # the pid that was in front before the browser started

    def in_front(self) -> bool:
        return apps.is_frontmost(self.pid)

    def bring_forward(self) -> None:
        apps.activate(self.pid)
        wait(lambda: self.in_front())

    def send_behind(self) -> None:
        apps.activate(self.before)
        wait(lambda: not self.in_front())

    def root(self) -> Element:
        return self.backend.read(self.pid).root


class Only(MacBackend):
    """Lists the one instance, so the server can be pointed at it and nothing else."""

    def __init__(self, pid: int) -> None:
        super().__init__()
        self.app = App(pid, "Instance", "test.instance", 1.0)

    def apps(self) -> list[App]:
        return [self.app]

    def front_app(self) -> App | None:
        return self.app

    def host_app(self) -> App | None:
        return None


def wait(cond, seconds: float = 4.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def ready_or_skip() -> None:
    if os.environ.get("AXTREE_BROWSER_TESTS") != "1":
        pytest.skip("set AXTREE_BROWSER_TESTS=1 to start a separate browser instance")
    if sys.platform != "darwin" or not permission.granted():
        pytest.skip("Accessibility is not granted to this process")


def open_instance(flags: tuple[str, ...]) -> Iterator[Browser]:
    ready_or_skip()
    ahead = apps._windows_front_to_back()
    before = ahead[0] if ahead else 0
    with chromium.launch(flags) as inst:
        if inst is None:
            pytest.skip("neither Brave Browser nor Google Chrome could be started")
        backend = MacBackend()
        if not wait(lambda: ax.items(ax.attr(ax.app_element(inst.pid), "AXWindows")), 15):
            pytest.skip("the browser window cannot be seen: the screen is locked or has no display")
        yield Browser(inst.pid, backend, before)
