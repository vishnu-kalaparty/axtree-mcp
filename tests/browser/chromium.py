"""A separate Chromium browser instance with a throwaway profile, and nothing else.

The instance is found only by its own --user-data-dir, and only its process tree is ever stopped,
because the user's own browser may be running under the same app name."""

import contextlib
import os
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

PAGE = """<!doctype html><html><head><title>Guide page</title></head><body>
<h1>Guide</h1>
<p>The first paragraph of the article.</p>
<a href="#more">Read more</a>
<input id="who" type="text" aria-label="Web name" placeholder="Web name">
<button onclick="bump()">Send</button>
<button>Pay now</button>
<button>Continue</button>
<p id="c">Sent: 0</p>
<table>__ROWS__</table>
<script>
var n = 0;
function bump() { n += 1; document.getElementById('c').textContent = 'Sent: ' + n; }
</script>
</body></html>""".replace("__ROWS__", "".join(f"<tr><td>Cell {i}</td></tr>" for i in range(40)))
APPS = ("Brave Browser", "Google Chrome")
BUNDLES = {"Brave Browser": "com.brave.Browser", "Google Chrome": "com.google.Chrome"}


@dataclass
class Instance:
    pid: int
    app: str
    profile: Path
    flags: tuple[str, ...]
    started: float  # time.monotonic() at launch
    port: int | None = None  # the DevTools port, when one was asked for

    @property
    def bundle(self) -> str:
        return BUNDLES[self.app]


def _processes() -> list[tuple[int, int, str]]:
    out = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,args="], capture_output=True, text=True, check=False
    ).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    return rows


def find_main(profile: Path) -> int | None:
    """The browser process of the instance that was started with this profile directory."""
    mark = f"--user-data-dir={profile}"
    for pid, _ppid, args in _processes():
        if mark in args and "--type=" not in args:
            return pid
    return None


def tree(pid: int) -> list[int]:
    """The process and every descendant."""
    rows = _processes()
    found, todo = [pid], [pid]
    while todo:
        parent = todo.pop()
        for p, pp, _ in rows:
            if pp == parent and p not in found:
                found.append(p)
                todo.append(p)
    return found


def stop(pid: int) -> None:
    """Stop this process tree and nothing else."""
    pids = tree(pid)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in reversed(pids):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(p, sig)
        end = time.monotonic() + 5
        while time.monotonic() < end and any(_alive(p) for p in pids):
            time.sleep(0.1)
        if not any(_alive(p) for p in pids):
            return


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return subprocess.run(
        ["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True
    ).stdout.strip() not in ("", "Z")


@contextlib.contextmanager
def launch(
    flags: tuple[str, ...] = (),
    app: str | None = None,
    page: str = PAGE,
    url: str | None = None,
    port: int | None = None,
) -> Iterator[Instance | None]:
    """Start the instance in the background (`open -g -n`), yield it, and clean up in any case.
    Yields None when it did not start. It opens url, or the page written to a file; port opens
    DevTools on that local port, for the evals that read the page's own state."""
    root = Path(tempfile.mkdtemp(prefix="axtree-browser-"))
    pid: int | None = None
    try:
        file = root / "page.html"
        file.write_text(page, encoding="utf-8")
        profile = root / "profile"
        profile.mkdir()
        extra = (f"--remote-debugging-port={port}",) if port else ()
        for name in [app] if app else APPS:
            started = time.monotonic()
            subprocess.run(
                ["open", "-g", "-n", "-a", name, "--args", f"--user-data-dir={profile}",
                 "--no-first-run", "--no-default-browser-check", *flags, *extra,
                 url or f"file://{file}"],
                check=False, capture_output=True,
            )  # fmt: skip
            for _ in range(100):
                pid = find_main(profile)
                if pid:
                    break
                time.sleep(0.1)
            if pid:
                yield Instance(pid, name, profile, flags, started, port)
                return
        yield None
    finally:
        if pid:
            stop(pid)
        shutil.rmtree(root, ignore_errors=True)
