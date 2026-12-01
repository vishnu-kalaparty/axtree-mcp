"""Does things to one element through its own actions. Nothing is ever retried: a call that reports
an error may still have worked, and says so."""

import time
from typing import Any

from axtree_mcp.backends.base import NO_OPEN, Outcome, Status
from axtree_mcp.backends.macos import apps, ax, input, now, reader
from axtree_mcp.core.outline import is_secret

ROWS = {"AXRow", "AXCell", "AXOutlineRow"}


def outcome(code: int, what: str) -> Outcome:
    """The system said nothing was done: NOT_SENT. Success: SENT. Anything else may have worked."""
    if code == ax.OK:
        return Outcome(Status.SENT)
    if code in ax.NOT_DONE:
        return Outcome(Status.NOT_SENT, f"{what} was refused by the app (error {code})")
    return Outcome(Status.MAYBE_SENT, f"{what} reported error {code}")


def _in_web(el: Any) -> bool:
    return reader.in_web(el)


def _centre(el: Any) -> tuple[float, float] | None:
    live = now.element_now(el)
    if live is None or live.frame is None:
        return None
    x, y, w, h = live.frame
    return (x + w / 2, y + h / 2)


def _menu_owner(el: Any) -> Any | None:
    """The nearest ancestor that can show a menu (up to five levels up)."""
    cur = el
    for _ in range(5):
        cur = ax.attr(cur, "AXParent")
        if isinstance(cur, ax.Failed | ax.Absent):
            return None
        names = ax.actions(cur)
        if isinstance(names, list) and "AXShowMenu" in names:
            return cur
    return None


def _press(el: Any, names: list[str]) -> Outcome:
    for action in ("AXPress", "AXOpen"):
        if action in names:
            return outcome(ax.perform(el, action), "the press")
    if ax.text(ax.attr(el, "AXRole")) in ROWS and ax.settable(el, "AXSelected"):
        return outcome(ax.set_attr(el, "AXSelected", True), "selecting the row")
    pid, at = ax.pid_of(el), _centre(el)
    if pid is None or at is None or not apps.is_frontmost(pid):
        return Outcome(
            Status.NOT_SENT, "it has no press action, and a click needs its app in front"
        )
    if not input.click(at, verify=lambda: ax.hit_is(at, el)):
        return Outcome(Status.NOT_SENT, "something else is at that spot now")
    return Outcome(Status.SENT)


def _read_back(el: Any, wanted: str, wait: float = 0.5, web: bool = False) -> Outcome:
    """Key events are asynchronous: look for the text for up to half a second."""
    end = time.monotonic() + wait
    while True:
        got = ax.attr(el, "AXValue")
        if isinstance(got, str) and wanted in got:
            return Outcome(Status.SENT)
        if (
            not isinstance(got, str)
            and (n := ax.number(got)) is not None
            and _same_number(n, wanted)
        ):
            return Outcome(Status.SENT)  # a number field reads back a number
        if time.monotonic() >= end:
            pid = ax.pid_of(el)
            if web and pid is not None and not apps.is_frontmost(pid):
                return Outcome(
                    Status.MAYBE_SENT,
                    "the keys did not reach the page: a browser page may need its window in front",
                )
            return Outcome(Status.MAYBE_SENT, "the text could not be read back from the field")
        time.sleep(0.05)


def _same_number(n: float, text: str) -> bool:
    try:
        return n == float(text)
    except ValueError:
        return False


def _secret(el: Any) -> bool:
    live = now.element_now(el)
    return live is None or is_secret(live)


WEB_SETTLE = 0.15  # a browser reports the new focus before its page has moved it


def _focus_problem(el: Any, pid: int, web: bool = False) -> str | None:
    """Why keys must not be sent: the element did not take focus. Keys go to the process, and
    to whatever has focus in it, so the focused element must be the target and not a secret.
    In a page the focus is checked again after a moment: Chromium reports it early, and keys
    sent at once still reach the field that had focus before."""

    def has_focus() -> bool:
        focused = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
        return not isinstance(focused, ax.Failed | ax.Absent) and ax.Key(focused) == ax.Key(el)

    end = time.monotonic() + 0.3
    while True:
        if has_focus():
            if not web:
                return None
            time.sleep(WEB_SETTLE)
            if has_focus():
                return None
        if time.monotonic() >= end:
            return "the field did not take focus, so no keys were sent"
        time.sleep(0.05)


def _type(el: Any, text: str) -> Outcome:
    if _secret(el):
        return Outcome(Status.NOT_SENT, "this is a password field, and the user types it")
    ax.set_attr(el, "AXFocused", True)
    pid = ax.pid_of(el)
    if pid is None:
        return Outcome(Status.NOT_SENT, "the element has no process")
    if not _in_web(el) and ax.settable(el, "AXSelectedText"):
        code = ax.set_attr(el, "AXSelectedText", text)
        if code == ax.OK:
            return _read_back(el, text)
        if code not in ax.NOT_DONE:  # it may have worked: typing again could double it
            return outcome(code, "typing")
    web = _in_web(el)
    if why := _focus_problem(el, pid, web):
        return Outcome(Status.NOT_SENT, why)
    input.type_text(pid, text)  # a page, or a field that refuses the write: key events
    return _read_back(el, text, web=web)


def _set_value(el: Any, text: str) -> Outcome:
    if _secret(el):
        return Outcome(Status.NOT_SENT, "this is a password field, and the user types it")
    if not ax.settable(el, "AXValue"):
        return Outcome(Status.NOT_SENT, "the value of this element cannot be set")
    pid = ax.pid_of(el)
    role, web = ax.text(ax.attr(el, "AXRole")), _in_web(el)
    # a page's incrementor is a number field or a date part, typed into like a field
    slider = role == "AXSlider" or (role == "AXIncrementor" and not web)
    if web and pid is not None and not slider:
        # keys aimed at anything but a field can land in the field that had focus before
        if role == "AXPopUpButton":
            # a Chromium page's list neither takes the value nor gives its open menu focus
            return Outcome(
                Status.NOT_SENT, "a list in a page cannot be set from here: ask the user to choose"
            )
        if role not in WEB_TYPED:
            return Outcome(Status.NOT_SENT, "this control takes press, not a value")
        ax.set_attr(el, "AXFocused", True)
        if why := _focus_problem(el, pid, web=True):
            return Outcome(Status.NOT_SENT, why)
        input.press(pid, "cmd+a")  # a field: select all, then type over it
        input.type_text(pid, text)
        return _read_back(el, text, web=True)
    try:
        value: Any = float(text) if slider else text
    except ValueError:
        return Outcome(Status.NOT_SENT, "this element takes a number")
    code = ax.set_attr(el, "AXValue", value)
    if slider and (code != ax.OK or ax.number(ax.attr(el, "AXValue")) != value):
        return _step_to(el, value)  # a page's slider takes the write and ignores it
    if code != ax.OK:
        return outcome(code, "setting the value")
    got = ax.attr(el, "AXValue")
    same = ax.number(got) == value if slider else got == value
    return (
        Outcome(Status.SENT)
        if same
        else Outcome(Status.MAYBE_SENT, "the value read back differently")
    )


WEB_TYPED = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField", "AXIncrementor"}
SLIDER_STEPS = 500  # shortcut: one action per step; a slider with more steps is left part way


def _step_to(el: Any, target: float) -> Outcome:
    """Moves a slider by its own increment and decrement actions, reading the value after each.
    A Chromium page's slider reports the AXValue write as done and keeps its old value."""
    now = ax.number(ax.attr(el, "AXValue"))
    for _ in range(SLIDER_STEPS):
        if now is None:
            return Outcome(Status.MAYBE_SENT, "the slider's value cannot be read back")
        if now == target:
            return Outcome(Status.SENT)
        code = ax.perform(el, "AXIncrement" if now < target else "AXDecrement")
        if code != ax.OK:
            return outcome(code, "moving the slider")
        end = time.monotonic() + 0.3  # a page updates its value a moment later
        after = ax.number(ax.attr(el, "AXValue"))
        while after == now and time.monotonic() < end:
            time.sleep(0.02)
            after = ax.number(ax.attr(el, "AXValue"))
        if after is None or after == now or (after - target) * (now - target) < 0:
            got = "an unreadable value" if after is None else f"{after:g}"
            return Outcome(Status.MAYBE_SENT, f"the slider stopped at {got}, not {target:g}")
        now = after
    return Outcome(Status.MAYBE_SENT, f"the slider did not reach {target:g}")


def perform(el: Any, action: str, text: str | None) -> Outcome:
    names = ax.actions(el)
    if isinstance(names, int):
        return outcome(names, "reading the actions")
    if action == "press":
        return _press(el, names)
    if action == "double_click":  # its own open action; no open action: the caller clicks
        if "AXOpen" in names:
            return outcome(ax.perform(el, "AXOpen"), "opening")
        return Outcome(Status.NOT_SENT, NO_OPEN)
    if action == "type":
        return _type(el, text or "")
    if action == "set_value":
        return _set_value(el, text or "")
    if action == "focus":
        return outcome(ax.set_attr(el, "AXFocused", True), "focusing")
    wanted = {"scroll_to": "AXScrollToVisible", "right_click": "AXShowMenu"}.get(action)
    if wanted is None:
        return Outcome(Status.NOT_SENT, f"{action} is not something this backend does")
    if wanted not in names and action == "right_click":
        el = _menu_owner(el)  # a row has no menu of its own: the table it is in has
        names = ax.actions(el) if el is not None else []
        names = names if isinstance(names, list) else []
    if wanted not in names or el is None:
        return Outcome(Status.NOT_SENT, f"this element does not offer {wanted}")
    return outcome(ax.perform(el, wanted), action)
