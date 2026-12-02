# pyright: reportAttributeAccessIssue=false
"""Listens for an app's change notices, so a wait ends when the app has stopped changing."""

import os
import threading
import time

import ApplicationServices as AS
import CoreFoundation as CF
import objc

from axtree_mcp.backends.base import Settle
from axtree_mcp.backends.macos import ax
from axtree_mcp.core.settle import decide

NOTICES = (
    "AXValueChanged", "AXFocusedUIElementChanged", "AXWindowCreated", "AXUIElementDestroyed",
    "AXSelectedChildrenChanged", "AXSelectedRowsChanged", "AXTitleChanged", "AXMenuOpened",
    "AXMenuClosed", "AXLayoutChanged", "AXCreated", "AXLoadComplete",
)  # fmt: skip


class Observer:
    """One app's notices, collected on a thread of their own with a run loop."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.times: list[float] = []
        self.ready = threading.Event()
        self.ok = False
        self._lock = threading.Lock()
        threading.Thread(target=self._run, name=f"ax-observer-{pid}", daemon=True).start()
        self.ready.wait(2.0)

    def _run(self) -> None:
        @objc.callbackFor(AS.AXObserverCreate)
        def notice(_observer, _element, _name, _refcon) -> None:
            with self._lock:
                self.times.append(time.monotonic())

        self._callback = notice  # kept alive for as long as the observer
        err, obs = AS.AXObserverCreate(self.pid, notice, None)
        if err != ax.OK or obs is None:
            self.ready.set()
            return
        app = ax.app_element(self.pid)
        added = [AS.AXObserverAddNotification(obs, app, n, None) == ax.OK for n in NOTICES]
        loop = CF.CFRunLoopGetCurrent()
        CF.CFRunLoopAddSource(loop, AS.AXObserverGetRunLoopSource(obs), CF.kCFRunLoopDefaultMode)
        self.ok = any(added)
        self.ready.set()
        while _alive(self.pid):  # the thread ends with its app
            CF.CFRunLoopRunInMode(CF.kCFRunLoopDefaultMode, 0.1, False)

    def since(self, t0: float) -> list[float]:
        with self._lock:
            return [t - t0 for t in self.times if t >= t0]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)  # signal 0 sends nothing, it only asks whether the process exists
    except ProcessLookupError:
        return False
    except PermissionError:  # it exists, owned by another user
        return True
    return True


def settle(observer: Observer, t0: float, timeout: float, first: float = 0.15) -> Settle:
    """Wait for the app to settle after an action that began at `t0` (time.monotonic). With no
    notice within `first` seconds, nothing changed."""
    if not observer.ok:  # no notices to go by: the caller reads until it sees the change
        return Settle.CHANGED
    while True:
        now = time.monotonic() - t0
        verdict = decide(observer.since(t0), now, timeout, first)
        if verdict is not None:
            return verdict
        time.sleep(0.02)
