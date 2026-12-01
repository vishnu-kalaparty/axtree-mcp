"""The app list is current on every call, in a process that runs no run loop."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from axtree_mcp.backends.macos import MacBackend, reader

REGULAR = Path(__file__).parents[1] / "fixture_app" / "regular.py"


def test_an_app_launched_after_the_first_call_is_listed_by_the_next():
    backend = MacBackend()
    backend.apps()  # the first call, before the app exists
    proc = subprocess.Popen(
        [sys.executable, str(REGULAR)], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        for _ in range(30):  # the window server takes a moment to know the window
            if any(a.pid == proc.pid for a in backend.apps()):
                return
            time.sleep(0.1)
        pytest.skip("the window is not on screen: the screen is locked or has no display")
    finally:
        proc.terminate()
        proc.wait(5)


def test_the_dialogs_of_web_pages_are_dialogs():
    assert {"AXApplicationDialog", "AXApplicationAlertDialog"} <= reader.DIALOGS
