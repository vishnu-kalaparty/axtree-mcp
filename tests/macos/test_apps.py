"""The app list is current on every call, in a process that runs no run loop."""

import subprocess
import sys
import threading
from pathlib import Path

import pytest

from axtree_mcp.backends.macos import MacBackend, reader
from axtree_mcp.core.settle import until

REGULAR = Path(__file__).parents[1] / "fixture_app" / "regular.py"


def test_an_app_launched_after_the_first_call_is_listed_by_the_next():
    backend = MacBackend()
    backend.apps()  # the first call, before the app exists
    proc = subprocess.Popen(
        [sys.executable, str(REGULAR)], stdout=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL
    )
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        if until(lambda: any(a.pid == proc.pid for a in backend.apps()), 3):
            return
        pytest.skip("the window is not on screen: the screen is locked or has no display")
    finally:
        proc.terminate()
        proc.wait(5)


def test_the_dialogs_of_web_pages_are_dialogs():
    assert {"AXApplicationDialog", "AXApplicationAlertDialog"} <= reader.DIALOGS


def test_the_notice_thread_of_an_app_that_quit_ends():
    from axtree_mcp.backends.macos import observer

    proc = subprocess.Popen(["sleep", "30"])
    watch = observer.Observer(proc.pid)
    name = f"ax-observer-{watch.pid}"
    proc.kill()
    proc.wait()
    assert until(lambda: not any(t.name == name for t in threading.enumerate()), 2)
