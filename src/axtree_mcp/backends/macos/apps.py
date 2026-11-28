# pyright: reportAttributeAccessIssue=false
"""Running apps, the one in front, the one that launched this process, and bringing one forward."""

import os
import plistlib
import subprocess
from pathlib import Path

import AppKit
import Quartz
from AppKit import NSApplicationActivationPolicyRegular, NSRunningApplication, NSWorkspace
from Foundation import NSURL

from axtree_mcp.backends.base import App
from axtree_mcp.backends.macos import ax


def _app(r: NSRunningApplication) -> App:
    launched = r.launchDate()
    return App(
        int(r.processIdentifier()),
        str(r.localizedName() or ""),
        str(r.bundleIdentifier() or ""),
        float(launched.timeIntervalSince1970()) if launched else 0.0,
    )


def running() -> list[App]:
    """Regular apps: the ones with a window and a Dock icon."""
    apps = NSWorkspace.sharedWorkspace().runningApplications()
    return [_app(r) for r in apps if r.activationPolicy() == NSApplicationActivationPolicyRegular]


def _parent(pid: int) -> int:
    out = subprocess.run(
        ["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, check=False
    ).stdout.strip()
    return int(out) if out.isdigit() else 0


def host() -> App | None:
    """The app that launched this process: the first regular app among its parents. It holds the
    Accessibility permission."""
    by_pid = {a.pid: a for a in running()}
    pid, hops = os.getpid(), 0
    while pid > 1 and hops < 30:
        if pid in by_pid:
            return by_pid[pid]
        pid, hops = _parent(pid), hops + 1
    return None


def parent_names() -> list[str]:
    """The names of this process's parents, nearest first, for saying what was looked at."""
    names, pid = [], _parent(os.getpid())
    while pid > 1 and len(names) < 12:
        out = subprocess.run(
            ["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True, check=False
        ).stdout.strip()
        names.append(Path(out).name or str(pid))
        pid = _parent(pid)
    return names


def _windows_front_to_back() -> list[int]:
    """Owner pids of the on-screen windows, front first. Only the owner and the layer are used,
    which need no Screen Recording permission."""
    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    info = Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []
    return [int(w["kCGWindowOwnerPID"]) for w in info if w.get("kCGWindowLayer") == 0]


def front() -> App | None:
    """The app the user used last, other than the host: the owner of the front-most window that
    is not the host's. The window order comes from the window server, which is always current;
    NSWorkspace's frontmost app is stale in a process that runs no run loop."""
    me = host()
    by_pid = {a.pid: a for a in running()}
    behind = (p for p in _windows_front_to_back() if p in by_pid and (me is None or p != me.pid))
    pid = next(behind, None)
    return by_pid[pid] if pid is not None else None


def is_frontmost(pid: int) -> bool:
    """Asked of the app itself: NSWorkspace's answer is stale in a process with no run loop."""
    return ax.flag(ax.attr(ax.app_element(pid), "AXFrontmost")) is True


APP_FOLDERS = (
    "/Applications",
    "/System/Applications",
    "/System/Applications/Utilities",
    "/Applications/Utilities",
    str(Path.home() / "Applications"),
)


def _installed(name: str) -> tuple[Path, str] | None:
    """The app's folder and bundle id, if its bare name matches an entry in an application folder.
    The match is against a listing, so no path the model wrote is ever built into a location."""
    if not name or "/" in name or "\\" in name or ".." in name:
        return None
    wanted = f"{name}.app".casefold()
    for folder in APP_FOLDERS:
        try:
            entries = os.listdir(folder)
        except OSError:
            continue
        for entry in entries:
            if entry.casefold() == wanted:
                path = Path(folder) / entry
                try:
                    info = plistlib.loads((path / "Contents" / "Info.plist").read_bytes())
                except (OSError, plistlib.InvalidFileException, ValueError):
                    info = {}
                return path, str(info.get("CFBundleIdentifier", ""))
    return None


def find_app(name: str) -> App | None:
    """A running or installed app by its bare name. Nothing is launched."""
    if not name or "/" in name or "\\" in name or ".." in name:
        return None
    running_now = next((a for a in running() if a.name.lower() == name.lower()), None)
    if running_now is not None:
        return running_now
    found = _installed(name)
    return App(0, name, found[1]) if found else None


def open_target(target: str) -> str | None:
    """Open an address or an app by name. None when it was sent, else the reason it was not."""
    workspace = NSWorkspace.sharedWorkspace()
    if "://" in target:
        url = NSURL.URLWithString_(target)
        return (
            None if url is not None and workspace.openURL_(url) else "the system would not open it"
        )
    running_now = next((a for a in running() if a.name.lower() == target.lower()), None)
    if running_now is not None:
        activate(running_now.pid)
        return None
    found = _installed(target)
    if found is None:
        return f"no app called {target} was found"
    path = found[0]
    config = AppKit.NSWorkspaceOpenConfiguration.configuration()
    workspace.openApplicationAtURL_configuration_completionHandler_(
        NSURL.fileURLWithPath_(str(path)), config, None
    )
    return None


def activate(pid: int) -> None:
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is not None:
        app.activateWithOptions_(AppKit.NSApplicationActivateAllWindows)
