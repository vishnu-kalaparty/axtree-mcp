# pyright: reportAttributeAccessIssue=false
"""One window as a PNG, through the system's own `screencapture` tool. It needs the Screen
Recording permission, which belongs to the app that launched this process."""

import struct
import subprocess
import tempfile
from pathlib import Path

import Quartz

from axtree_mcp.backends.base import NotAvailable
from axtree_mcp.backends.macos import apps

LONGEST_SIDE = 1568  # larger images are scaled down by the model's side anyway


def granted() -> bool:
    """Whether Screen Recording is allowed. Asking never shows a prompt."""
    return bool(Quartz.CGPreflightScreenCaptureAccess())


def window_id(pid: int, title: str = "") -> int | None:
    """The on-screen window of the app that has this title; the largest when there is no title.
    Window titles need the Screen Recording permission, which a capture has by then."""
    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    best, area = None, 0.0
    for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:
        if w.get("kCGWindowOwnerPID") != pid or w.get("kCGWindowLayer") != 0:
            continue
        if title and w.get("kCGWindowName") != title:
            continue
        b = w["kCGWindowBounds"]
        if b["Width"] * b["Height"] > area:
            best, area = int(w["kCGWindowNumber"]), b["Width"] * b["Height"]
    return best


def png(pid: int, title: str = "") -> bytes:
    if not granted():
        host = apps.host()
        who = host.name if host else "the app that launched this server"
        raise NotAvailable(
            f"Capture needs the Screen Recording permission, which belongs to {who}: turn it on "
            "in System Settings, Privacy & Security, Screen Recording."
        )
    wid = window_id(pid, title)
    if wid is None:
        raise NotAvailable(
            "The window the question named is not on screen, so nothing was captured."
            if title
            else "The app has no window on screen to capture."
        )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "window.png"
        done = subprocess.run(
            ["screencapture", "-x", "-o", "-t", "png", f"-l{wid}", str(path)],
            capture_output=True,
            check=False,
        )
        if done.returncode != 0 or not path.exists():
            raise NotAvailable("The window could not be captured.")
        data = path.read_bytes()
        width, height = struct.unpack(">II", data[16:24])  # the PNG header
        if max(width, height) > LONGEST_SIDE:
            subprocess.run(
                ["sips", "-Z", str(LONGEST_SIDE), str(path)], capture_output=True, check=False
            )
            data = path.read_bytes()
        return data
