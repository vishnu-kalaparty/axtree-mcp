# pyright: reportAttributeAccessIssue=false
"""Starts the ring helper on demand. It draws one ring, then exits on its own."""

import select
import subprocess
import sys

from axtree_mcp.core.model import Frame

READY = 4.0  # seconds to wait for the helper to say it is drawn
_running: list[subprocess.Popen[str]] = []


def start(
    frame: Frame, seconds: float, window: Frame | None = None
) -> subprocess.Popen[str] | None:
    """Start the helper; None when it did not come up (it is stopped, nothing is left behind)."""
    for old in [p for p in _running if p.poll() is not None]:  # reap what has finished
        _running.remove(old)
    x, y, w, h = frame
    try:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "axtree_mcp.backends.macos.ring",
                *map(str, (x, y, w, h, seconds, *(window or ()))),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except OSError:
        return None
    assert proc.stdout is not None
    ready, _, _ = select.select([proc.stdout], [], [], READY)
    if ready and proc.stdout.readline().strip() == "ready":
        _running.append(proc)
        return proc
    proc.kill()
    proc.wait()
    return None
