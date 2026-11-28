# pyright: reportAttributeAccessIssue=false
"""Chromium-based apps (Chromium browsers and Electron apps) build their page tree only when a
screen reader seems to be present. This recognises them, asks them to build it, and puts back
whatever it changed when the server stops."""

import atexit
import os
import signal
import time
from collections.abc import Callable
from pathlib import Path
from types import FrameType
from typing import Any

from AppKit import NSRunningApplication

from axtree_mcp.backends.macos import ax

FIRST_WAIT, SECOND_WAIT, STEP = 0.5, 4.0, 0.2
_EUI = "AXEnhancedUserInterface"
_MANUAL = "AXManualAccessibility"
_HELPERS = ("* Helper (Renderer).app", "*.framework/Versions/*/Helpers/* Helper (Renderer).app")


class Waker:
    def __init__(self) -> None:
        self._chromium: dict[str, bool] = {}  # by bundle path: one directory look per app
        self._before: dict[int, bool | None] = {}  # the value each app had before we set it
        self._manual: dict[int, bool | None] = {}  # AXManualAccessibility before we wrote it
        self._hooked = False

    def chromium_based(self, pid: int) -> bool:
        """A bundle holding a renderer helper: Chromium browsers and Electron apps alike."""
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        url = app.bundleURL() if app is not None else None
        if url is None:
            return False
        path = str(url.path())
        if path not in self._chromium:
            frameworks = Path(path) / "Contents" / "Frameworks"
            self._chromium[path] = any(any(frameworks.glob(p)) for p in _HELPERS)
        return self._chromium[path]

    def manual(self, pid: int) -> None:
        """Write AXManualAccessibility, which Electron honours, for a Chromium-based app. What it
        was is remembered, and close() puts it back."""
        app = ax.app_element(pid)
        if pid not in self._manual:
            self._manual[pid] = ax.flag(ax.attr(app, _MANUAL))
            self._hook()
        ax.set_attr(app, _MANUAL, True)

    def wake(self, pid: int, page_built: Callable[[], bool]) -> bool:
        """The AXManualAccessibility write has already been made by the reads. If no page appears
        within half a second, turn on AXEnhancedUserInterface and wait up to four seconds. It stays
        on for the run; close() puts it back."""
        if self._until(page_built, FIRST_WAIT):
            return True
        app = ax.app_element(pid)
        if pid not in self._before:
            self._before[pid] = ax.flag(ax.attr(app, _EUI))
        self._hook()
        ax.set_attr(app, _EUI, True)  # the reply code is not trustworthy here: look for the page
        return self._until(page_built, SECOND_WAIT)

    @staticmethod
    def _until(cond: Callable[[], bool], seconds: float) -> bool:
        end = time.monotonic() + seconds
        while True:
            if cond():
                return True
            if time.monotonic() >= end:
                return False
            time.sleep(STEP)

    def close(self) -> None:
        """Put every app back as it was. An app that already had it on is never turned off."""
        for pid, before in list(self._before.items()):
            if before is not True:
                ax.set_attr(ax.app_element(pid), _EUI, False)
        self._before.clear()
        for pid, was in list(self._manual.items()):
            if was is not True:
                ax.set_attr(ax.app_element(pid), _MANUAL, False)
        self._manual.clear()

    def _hook(self) -> None:
        if self._hooked:
            return
        self._hooked = True
        atexit.register(self.close)
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                previous = signal.getsignal(sig)
                signal.signal(sig, self._on_signal(previous))
            except ValueError:  # not the main thread: atexit still covers a normal exit
                pass

    def _on_signal(self, previous: Any) -> Callable[[int, FrameType | None], None]:
        def handler(signum: int, frame: FrameType | None) -> None:
            self.close()
            if callable(previous):
                previous(signum, frame)
            else:  # the default action: end the process the way the signal would have
                signal.signal(signum, signal.SIG_DFL)
                os.kill(os.getpid(), signum)

        return handler
