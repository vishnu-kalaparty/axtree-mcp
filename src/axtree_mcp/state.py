"""What one run remembers: element names, the last read of each window, the grants the user gave,
and the question that brought the host app forward."""

import asyncio
import contextlib
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from axtree_mcp import replies
from axtree_mcp.backends.base import App, Backend, Snapshot, Unresponsive
from axtree_mcp.core import fold
from axtree_mcp.core.diff import Unchanged, after_action, compare
from axtree_mcp.core.menu import keep
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import has_page, outline
from axtree_mcp.core.refs import Ref, RefError, RefTable
from axtree_mcp.core.settle import until
from axtree_mcp.core.text import cap_lines, wrap
from axtree_mcp.policy import Policy

Mode = Literal["outline", "text"]
SELECTION_LIMIT = 4000
REPLY_LIMIT = 20_000  # characters of one text-mode reply
QUIET = 0.3  # seconds to look for a change an app announced with no notice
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
    notes: list[str] = field(default_factory=list)  # lines that end the reply
    outline: list[str] = field(default_factory=list)  # the same snapshot, rendered both ways
    text: list[str] = field(default_factory=list)  # the whole window, to see what changed
    page: list[str] = field(default_factory=list)  # text from the web page on, for mode text
    kind: str = "window"  # "menu" when an open menu was read in place of the window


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
        self.last: dict[tuple[int, Mode], list[str]] = {}  # what the model has been shown
        # the latest read of each app's window, and of its open menu, both ways
        self.rendered: dict[tuple[int, str], tuple[list[str], list[str]]] = {}
        self._granted: set[tuple[int, float]] = set()  # processes the user allowed for this run
        self._open: set[str] = set()  # questions asked and not yet answered
        self._cancel: dict[str, Callable[[], None]] = {}
        self._brought: set[str] = set()
        self._woken: set[int] = set()  # apps a wake was tried for
        self._owed: list[str] = []  # said once, in the next reply that is shown
        self._typed: dict[int, str] = {}  # pages typed into: the window title at the time

    # apps and reads

    def app(self, pid: int) -> App | None:
        return next((a for a in self.backend.apps() if a.pid == pid), None)

    def target(self, name: str) -> tuple[Ref, App] | str:
        """The element a name stands for and its app; or the reply that says why not. A name the
        server does not know (after a restart, a /clear) also forgets what the model was shown, so
        the next read is whole."""
        try:
            ref = self.refs.resolve(name)
        except RefError:
            self.last.clear()
            picked = self.pick(None)
            return replies.unknown(name, picked.name if isinstance(picked, App) else None)
        app = self.app(ref.pid)
        return (ref, app) if app else replies.not_running(name)

    def pick(self, name: str | None) -> App | str:
        """The named app, or the one the user used last before this server's host; or a reason."""
        if not self.backend.permission():
            host = self.backend.host_app()
            return replies.no_grant(host.name if host else None)
        apps = self.backend.apps()
        if name:
            found = [a for a in apps if name.lower() in (a.name.lower(), a.bundle_id.lower())]
            return found[0] if found else f"No running app is called {name}."
        front = self.backend.front_app()  # the app the user used last, other than the host
        return front or "No app is in front. Name one with app."

    def read(self, app: App, mode: Mode, find: str = "") -> Read:
        """Raises Unresponsive. A search looks at the whole tree, not only what is on screen."""
        snap = self.backend.read(app.pid, whole=bool(find))
        notes: list[str] = []
        alone = snap.menu or snap.dialog  # read alone: a menu or dialog holds no page
        if not alone and not has_page(snap.root) and self.backend.chromium_based(app.pid):
            snap, notes = self._wake(app, snap, bool(find))
        if find:  # the whole tree, as outline and as text; a line holds every word
            out = outline(snap.root, self.refs, None, False, app.pid)
            body = outline(snap.root, self.refs, None, True, app.pid, whole=True)
            words = find.casefold().split()
            hits = [
                x for x in dict.fromkeys(out.lines + body.lines)
                if all(w in x.casefold() for w in words)
            ]  # fmt: skip
            return Read(app, snap.title, hits, out.omitted, snap.skipped, snap.truncated, notes)
        # one snapshot, rendered both ways, so an action's reply can say what changed in either
        o = outline(snap.root, self.refs, snap.frame, False, app.pid)
        t = outline(snap.root, self.refs, snap.frame, True, app.pid, whole=True)
        page = outline(snap.root, self.refs, snap.frame, True, app.pid)
        top = []
        if snap.menu:
            top = [f"menu: {snap.menu} (the window behind it isn't read)"]
        elif snap.dialog:
            top = [f"dialog: {snap.dialog} (the window behind it is not read)"]
        kind = "menu" if snap.menu else "window"
        both = (top + fold.runs(o.lines), top + fold.runs(t.lines))
        self.rendered[(app.pid, kind)] = both
        shown = top + fold.runs(page.lines)
        lines = shown if mode == "text" else both[0]
        return Read(
            app,
            snap.title,
            lines,
            o.omitted,
            snap.skipped,
            snap.truncated,
            notes,
            *both,
            shown,
            kind,
        )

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
                return replies.unchanged(app.name, r.title)
            lines = diff.lines
        if mode == "text":
            lines = cap_lines(lines, REPLY_LIMIT)
        return self._wrap(r, lines, find=bool(find))

    def _wake(self, app: App, snap: Snapshot, whole: bool) -> tuple[Snapshot, list[str]]:
        """A Chromium-based app whose pages have built no tree: ask it to, once per app."""
        if self.policy.no_browser_wake or app.pid in self._woken:
            return snap, [replies.HINT]
        self._woken.add(app.pid)
        if self.backend.wake(app.pid):
            fresh = self.backend.read(app.pid, whole)
            if has_page(fresh.root):
                self._owed.append(replies.WOKE.format(app=app.name))
                return fresh, []
        return snap, [replies.HINT]

    def bring_front(self, app: App) -> tuple[bool, str]:
        """Bring the app forward and confirm it from the app itself. (True, "") when it was
        already in front; (True, "Brought X to the front.") or (False, why)."""
        if self.backend.frontmost(app.pid):
            return True, ""
        self.backend.activate(app.pid)
        if until(lambda: self.backend.frontmost(app.pid), 1.0, 0.1, sleep=self.sleep):
            return True, f"Brought {app.name} to the front."
        return False, f"{app.name} did not come to the front"

    def _wrap(
        self, r: Read, lines: list[str], find: bool = False, more: str = "", counts: bool = True
    ) -> str:
        notes = []
        if counts and r.omitted and not find:  # only a read says how much was left out
            notes.append(
                f"{r.omitted} elements outside the window were left out; find searches them"
            )
        if counts and r.skipped:
            why = "the read stopped at its limits; " if r.truncated else ""
            notes.append(f"{why}{r.skipped} elements were not read")
        tail = "".join(f"\n({n}.)" for n in notes)
        said = "".join(f"\n{n}" for n in [*self._owed, *r.notes])
        self._owed.clear()
        return wrap(lines, r.app.name, r.title) + (f"\n({more})" if more else "") + tail + said

    def title(self, app: App) -> str:
        return self.backend.title(app.pid)

    def mark_typed(self, app: App) -> None:
        """Text was typed or set in a page: the next press in this window may submit it."""
        self._typed[app.pid] = self.title(app)

    def typed_pending(self, app: App) -> bool:
        """Whether a page in this window was typed into. A new window (another title) clears it."""
        seen = self._typed.get(app.pid)
        if seen is not None and seen != self.title(app):
            del self._typed[app.pid]
            return False
        return seen is not None

    def clear_typed(self, app: App) -> None:
        self._typed.pop(app.pid, None)

    def ring(
        self, el: Element | None, app: App, bring: bool = False, seconds: float = 3.0
    ) -> Literal["ringed", "behind", "failed"]:
        """Ring an element, but only where the user can see it. When another window covers it,
        `bring` first brings its app forward and looks again; without it nothing moves and
        nothing is drawn. A helper that cannot start never fails the action."""
        if el is None or el.frame is None:
            return "failed"
        try:
            if not self.backend.visible(el.key, el.frame):
                shown = bring and self.bring_front(app)[0]
                if not (shown and self.backend.visible(el.key, el.frame)):
                    return "behind"
            return "ringed" if self.backend.highlight(el.frame, seconds, el.key) else "failed"
        except Exception:  # noqa: BLE001 - the ring is a courtesy
            return "failed"

    def ringed(self, el: Element | None, app: App) -> str:
        """The sentence that ends a reply which hands a step to the user: where the ring is, or
        that the element is behind other windows. Nothing is brought forward."""
        return {"ringed": f" {replies.RINGED}", "behind": f" {replies.RING_HIDDEN}", "failed": ""}[
            self.ring(el, app)
        ]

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
        """Remember the window as it is before an action, so the reply can show what changed.
        The model is not shown this read, so what it has seen stays as it was."""
        if (app.pid, "window") not in self.rendered:
            with contextlib.suppress(Unresponsive):
                self.read(app, "outline")

    def changes(self, app: App) -> str:
        """After an action: wait for the app to settle, read once, and say what changed: the
        outline lines, or when only text changed, the text lines (at most 12). Some apps send no
        change notices, so with none the window is read until it shows a change, for a moment."""
        prior = {k: v for k, v in self.rendered.items() if k[0] == app.pid}
        self.backend.settle(app.pid, 2.0)
        seen: dict = {}

        def changed() -> bool:
            r = seen["r"] = self.read(app, "outline")
            before_o, before_t = prior.get((app.pid, r.kind), (None, None))
            seen["after"] = after_action(before_o, r.outline, before_t, r.text)
            return bool(seen["after"])

        try:
            moved = until(changed, QUIET, 0.1, sleep=self.sleep)
        except Unresponsive:
            return replies.unresponsive(app.name)
        r, after = seen["r"], seen["after"]
        if not moved:
            if self.backend.frontmost(app.pid):
                return "No visible change."
            return replies.BEHIND.format(app=app.name)
        if not after.text:
            self.last[(app.pid, "outline")] = r.outline
        elif not after.more:
            self.last[(app.pid, "text")] = r.page
        more = f"{after.more} more changed lines; read with mode text" if after.more else ""
        return self._wrap(r, after.lines, more=more, counts=False)

    def result(self, app: App) -> str:
        """`changes`, after an action that went out: a failed read never hides that it did."""
        try:
            return self.changes(app)
        except Exception:  # noqa: BLE001
            return replies.READ_FAILED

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

    def drop(self, token: str) -> None:
        """A retry that carries an answer stops before it is used: close the question."""
        self.ask_answered(token, None, False)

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
