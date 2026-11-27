"""Tests of the real backend, against a small window this suite starts itself. They never read or
touch any other app. Skipped off macOS, without the Accessibility permission, and when the
fixture's window cannot be seen (a locked screen, no display)."""

import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("ApplicationServices")

from mac_helpers import Fixture, find  # noqa: E402

from axtree_mcp.backends.macos import MacBackend, ax, permission  # noqa: E402

FIXTURE = Path(__file__).parents[1] / "fixture_app" / "app.py"


@pytest.fixture(scope="module")
def fixture() -> Iterator[Fixture]:
    if not permission.granted():
        pytest.skip("Accessibility is not granted to this process")
    proc = subprocess.Popen(
        [sys.executable, str(FIXTURE)], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        app = ax.app_element(proc.pid)
        for _ in range(50):
            if ax.items(ax.attr(app, "AXWindows")):
                break
            time.sleep(0.1)
        else:
            pytest.skip("the fixture window cannot be seen: the screen is locked or has no display")
        fx = Fixture(proc.pid, MacBackend())
        for _ in range(100):  # the web page loads after the window
            if find(fx.backend.read(proc.pid).root, "Web send"):
                break
            time.sleep(0.1)
        else:
            pytest.fail("the web page of the fixture did not load")
        yield fx
    finally:
        proc.terminate()
        proc.wait(5)
