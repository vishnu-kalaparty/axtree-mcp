"""What one run remembers: element names, the last read of each window, the grants the user gave,
and the question that brought the host app forward."""

import asyncio
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from axtree_mcp import replies
from axtree_mcp.backends.base import App, Backend, Unresponsive
from axtree_mcp.core import fold
from axtree_mcp.core.diff import Unchanged, compare
from axtree_mcp.core.menu import keep
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.text import wrap
from axtree_mcp.policy import Policy

Mode = Literal["outline", "text"]
SELECTION_LIMIT = 4000
LATE = 20.0  # seconds the user has before the host app comes forward, when it is held back


class Timer(Protocol):
    def after(self, delay: float, fn: Callable[[], None]) -> Callable[[], None]:
        """Run `fn` after `delay` seconds. Returns a function that cancels it."""
        ...


class LoopTimer:
    def after(self, delay: float, fn: Callable[[], None]) -> Callable[[], None]:
        return asyncio.get_running_loop().call_later(delay, fn).cancel


@dataclass
class Read:
    app: App
    title: str
    lines: list[str]
    omitted: int
    skipped: int = 0  # not read at all: past a cap, or off-screen rows of a table
    truncated: bool = False


class State:
    def __init__(
        self,
        backend: Backend,
        policy: Policy,
        timer: Timer | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.backend, self.policy, self.sleep = backend, policy, sleep
        self.timer: Timer = timer or LoopTimer()
        self.refs = RefTable()
        self.last: dict[tuple[int, Mode], list[str]] = {}
        self._granted: set[tuple[int, float]] = set()  # processes the user allowed for this run
        self._open: set[str] = set()  # questions asked and not yet answered
        self._cancel: dict[str, Callable[[], None]] = {}
        self._brought: set[str] = set()

    # apps and reads

    def app(self, pid: int) -> App | None:
        return next((a for a in self.backend.apps() if a.pid == pid), None)

    def pick(self, name: str | None) -> App | str:
        """The named app, or the one the user used last before this server's host; or a reason."""
        apps = self.backend.apps()
        if name:
            found = [a for a in apps if name.lower() in (a.name.lower(), a.bundle_id.lower())]
            return found[0] if found else f"No running app is called {name}."
        front = self.backend.front_app()  # the app the user used last, other than the host
        return front or "No app is in front. Name one with app."

    def read(self, app: App, mode: Mode, find: str = "") -> Read:
        """Raises Unresponsive. A search looks at the whole tree, not only what is on screen."""
        snap = self.backend.read(app.pid)
        out = outline(snap.root, self.refs, None if find else snap.frame, mode == "text", app.pid)
        lines = out.lines
        if find:
            lines = [x for x in lines if find.casefold() in x.casefold()]
        lines = lines if find else fold.runs(lines)
        if snap.dialog and not find:
            lines = [f"dialog: {snap.dialog} (the window behind it is not read)", *lines]
        return Read(app, snap.title, lines, out.omitted, snap.skipped, snap.truncated)

    def view(self, app: App, mode: Mode, find: str = "") -> str:
        """A read as the model sees it: wrapped, and only what changed since the last read of the
        same window and mode. A search is never compared."""
        try:
            r = self.read(app, mode, find)
        except Unresponsive:
            return replies.unresponsive(app.name)
        if find:
            lines = r.lines or ["(nothing found)"]
        else:
            diff = compare(self.last.get((app.pid, mode)), r.lines)
            self.last[(app.pid, mode)] = r.lines
            if isinstance(diff, Unchanged):
                return replies.UNCHANGED
            lines = diff.lines
        notes = []
        if r.omitted and not find:
            notes.append(
                f"{r.omitted} elements outside the window were left out; find searches them"
            )
        if r.skipped:
            why = "the read stopped at its limits; " if r.truncated else ""
            notes.append(f"{why}{r.skipped} elements were not read")
        return wrap(lines, app.name, r.title) + "".join(f"\n({n}.)" for n in notes)

    def title(self, app: App) -> str:
        return self.backend.title(app.pid)

    def grant(self, app: App) -> None:
        """The user allowed asks in this process. A new process of the same app is not allowed."""
        self._granted.add((app.pid, app.started))

    def is_granted(self, app: App) -> bool:
        return (app.pid, app.started) in self._granted

    def menu(self, app: App, find: str) -> str:
        """The menu bar titles; with `find`, the items of the menus that match, named for ax_act."""
        try:
            bar = self.backend.menu(app.pid, bool(find))
        except Unresponsive:
            return replies.unresponsive(app.name)
        if find:
            bar = keep(bar, find)
        lines = outline(bar, self.refs, None, False, app.pid).lines
        return wrap(lines or ["(no menu)"], app.name, "menu")

    def selection(self, app: App) -> str:
        """The selected text, wrapped as untrusted and cut at 4,000 characters."""
        try:
            chosen = self.backend.selection(app.pid)
        except Unresponsive:
            return replies.unresponsive(app.name)
        if not chosen:
            return "Nothing is selected."
        cut = " (cut)" if len(chosen) > SELECTION_LIMIT else ""
        return wrap(chosen[:SELECTION_LIMIT].splitlines(), app.name, f"selection{cut}")

    def baseline(self, app: App) -> None:
        """Remember the window as it is before an action, so the reply can show what changed."""
        if (app.pid, "outline") not in self.last:
            self.view(app, "outline")

    def changes(self, app: App) -> str:
        """After an action: wait for the app to settle, read again, give only the changed lines."""
        self.backend.settle(app.pid, 2.0)
        out = self.view(app, "outline")
        if out == replies.UNCHANGED:  # some apps send no change notices: look once more, later
            self.sleep(0.25)
            out = self.view(app, "outline")
        return "No visible change." if out == replies.UNCHANGED else out

    # the question and the host app

    def ask_started(self) -> str:
        """A question is on its way: bring the host app forward now, or late if a quiet app runs."""
        token, host = secrets.token_hex(16), self.backend.host_app()
        self._open.add(token)
        if host is None:
            return token
        quiet = self.policy.quiet_when_running.lower()
        if quiet and any(a.bundle_id.lower() == quiet for a in self.backend.apps()):
            self._cancel[token] = self.timer.after(LATE, lambda: self._bring(token, host))
        else:
            self._bring(token, host)
        return token

    def ask_answered(self, token: str, target: App | None, accepted: bool) -> bool:
        """The answer came: stop the timer, and send the user back to the app if we left it.
        A question is answered once: False when it is not open (answered, or an earlier run's)."""
        if token not in self._open:
            return False
        self._open.discard(token)
        if cancel := self._cancel.pop(token, None):
            cancel()
        if token in self._brought:
            self._brought.discard(token)
            if accepted and target:
                self.backend.activate(target.pid)
        return True

    def _bring(self, token: str, host: App) -> None:
        self._cancel.pop(token, None)
        self._brought.add(token)
        self.backend.activate(host.pid)
