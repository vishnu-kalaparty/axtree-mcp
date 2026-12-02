"""Does things to one element through its own actions. Nothing is ever retried: a call that reports
an error may still have worked, and says so."""

from typing import Any

from axtree_mcp.backends.base import NO_FOCUS, NO_OPEN, Outcome, Status
from axtree_mcp.backends.macos import apps, ax, input, now, reader
from axtree_mcp.core.outline import is_secret
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import PASSWORD_REFUSAL
from axtree_mcp.core.settle import until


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
    if ax.settable(el, "AXSelected"):  # a row, or anything else chosen by selecting it
        return outcome(ax.set_attr(el, "AXSelected", True), "selecting it")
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

    def there() -> bool:
        got = ax.attr(el, "AXValue")
        if isinstance(got, str):
            return wanted in got
        n = ax.number(got)  # a number field reads back a number
        return n is not None and _same_number(n, wanted)

    if until(there, wait, 0.05):
        return Outcome(Status.SENT)
    pid = ax.pid_of(el)
    if web and pid is not None and not apps.is_frontmost(pid):
        return Outcome(
            Status.MAYBE_SENT,
            "the keys did not reach the page: a browser page may need its window in front",
        )
    return Outcome(Status.MAYBE_SENT, "the text could not be read back from the field")


def _select_all(el: Any) -> str | None:
    """Select the field's text so typing replaces it, and wait until the field reports the
    selection. A select-all key was applied after keys sent behind it, so the start of the new
    text was lost; the reported selection shows the app has taken it before any key goes."""
    size = ax.number(ax.attr(el, "AXNumberOfCharacters"))
    if size is None:
        size = len(ax.text(ax.attr(el, "AXValue")).encode("utf-16-le")) // 2
    if not size:
        return None
    whole = (0, int(size))
    ax.select(el, *whole)
    if until(lambda: ax.span(ax.attr(el, "AXSelectedTextRange")) == whole, 0.5):
        return None
    return "its text could not be selected to type over it"


def _same_number(n: float, text: str) -> bool:
    try:
        return n == float(text)
    except ValueError:
        return False


def _secret(el: Any) -> bool:
    live = now.element_now(el)
    return live is None or is_secret(live)


def _focus_problem(el: Any, pid: int) -> str | None:
    """Why keys must not be sent: the app does not report the target as its focused element.
    Keys go to the process and land wherever it has focus; an app behind other windows may
    report no focus at all, and keys sent then can go astray (NO_FOCUS: bring it forward)."""

    def has_focus() -> bool:
        focused = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
        return not isinstance(focused, ax.Failed | ax.Absent) and ax.Key(focused) == ax.Key(el)

    return None if until(has_focus, 0.3, 0.05) else NO_FOCUS


def _type(el: Any, text: str) -> Outcome:
    if _secret(el):
        return Outcome(Status.NOT_SENT, PASSWORD_REFUSAL)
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
    if why := _focus_problem(el, pid):
        return Outcome(Status.NOT_SENT, why)
    input.type_text(pid, text)  # a page, or a field that refuses the write: key events
    return _read_back(el, text, web=web)


def _set_value(el: Any, text: str) -> Outcome:
    if _secret(el):
        return Outcome(Status.NOT_SENT, PASSWORD_REFUSAL)
    if not ax.settable(el, "AXValue"):
        return Outcome(Status.NOT_SENT, "the value of this element cannot be set")
    pid = ax.pid_of(el)
    role, web = ax.text(ax.attr(el, "AXRole")), _in_web(el)
    kind = reader.kind_of(role, ax.text(ax.attr(el, "AXSubrole")), web)
    slider = kind is Role.SLIDER
    if web and pid is not None and not slider:
        # keys aimed at anything but a field can land in the field that had focus before
        if kind is Role.POPUP:
            # a Chromium page's list neither takes the value nor gives its open menu focus
            return Outcome(
                Status.NOT_SENT, "a list in a page cannot be set from here: ask the user to choose"
            )
        if kind is not Role.FIELD:
            return Outcome(Status.NOT_SENT, "this control takes press, not a value")
        ax.set_attr(el, "AXFocused", True)
        if why := _focus_problem(el, pid):
            return Outcome(Status.NOT_SENT, why)
        if why := _select_all(el):
            return Outcome(Status.NOT_SENT, why)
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
        until(lambda n=now: ax.number(ax.attr(el, "AXValue")) != n, 0.3)  # a page lags a moment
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
