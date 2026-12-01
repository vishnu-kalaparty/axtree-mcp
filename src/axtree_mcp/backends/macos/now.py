# pyright: reportAttributeAccessIssue=false
"""Single things of an app as they are now: the menu bar, the selection, the focused element and
the words of the dialog around it."""

import time
from typing import Any

from axtree_mcp.backends.base import Unresponsive
from axtree_mcp.backends.macos import ax
from axtree_mcp.backends.macos.reader import (
    BUDGET,
    DEPTH,
    NAMES,
    Walk,
    in_web,
    is_dialog,
    make,
    read_tree,
)
from axtree_mcp.core import keycodes, keys
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import collect, is_secret
from axtree_mcp.core.roles import Role


def read_menu(pid: int, deep: bool) -> Element:
    """The menu bar: the titles, and with `deep` the items below them. Raises Unresponsive."""
    app = ax.app_element(pid)
    bar = ax.attr(app, "AXMenuBar")
    if isinstance(bar, ax.Failed) and bar.code == ax.CANNOT_COMPLETE:
        raise Unresponsive(str(pid))
    if isinstance(bar, ax.Failed | ax.Absent):
        return Element(Role.OTHER)
    walk = Walk(time.monotonic() + BUDGET, set(), set(), stop_at=DEPTH + 1 if deep else 1)
    return read_tree(bar, 0, walk) or Element(Role.OTHER)


def selected_text(pid: int) -> str:
    """The selected text of the focused element. A password field is never read."""
    el = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
    if isinstance(el, ax.Failed | ax.Absent):
        return ""
    now = element_now(el)  # a password, card or code field is never read
    if now is None or is_secret(now):
        return ""
    return ax.text(ax.attr(el, "AXSelectedText"))


DIALOG_TEXT = 500


def _inside(kids: list[Any], depth: int = 3) -> list[Element]:
    """The first children as elements, as far down as the outline looks for a control's text: only
    below a child with no text of its own."""
    found: list[Element] = []
    for kid in kids[:8]:
        try:
            slots = ax.batch(kid, NAMES)
        except ax.AXError:
            continue
        el, below, _failed = make(kid, slots)
        if depth > 1 and not (el.name or el.value):
            el.children = _inside(below, depth - 1)
        found.append(el)
    return found


def _dialog_text(dialog: Any) -> str:
    """The title and static text of a dialog, sheet or alert, at most 500 characters."""
    found, todo, seen = [ax.text(ax.attr(dialog, "AXTitle"))], [dialog], 0
    while todo and seen < 60:
        el = todo.pop(0)
        seen += 1
        role, value = ax.text(ax.attr(el, "AXRole")), ax.attr(el, "AXValue")
        if role == "AXStaticText" and isinstance(value, str):
            found.append(value)
        todo += ax.items(ax.attr(el, "AXChildren"))
    return " ".join(t for t in found if t)[:DIALOG_TEXT]


def context_of(el: Any) -> str:
    """The text of the dialog, sheet or alert that holds the element, or "" outside one."""
    cur = el
    for _ in range(40):
        cur = ax.attr(cur, "AXParent")
        if isinstance(cur, ax.Failed | ax.Absent):
            return ""
        if is_dialog(cur):
            return _dialog_text(cur)
    return ""


def shortcut_title(pid: int, combo: str) -> str | None:
    """The title of the menu item bound to the combo: its command character (or virtual key) and
    its modifiers, read from the menu bar. None when no item has it."""
    mods, key = keys.parse(combo)
    want = (
        (1 if "shift" in mods else 0) | (2 if "opt" in mods else 0) | (4 if "ctrl" in mods else 0)
    )
    want |= 0 if "cmd" in mods else 8  # bit 3 means the command key is not part of it
    names = ["AXRole", "AXTitle", "AXMenuItemCmdChar", "AXMenuItemCmdModifiers",
             "AXMenuItemCmdVirtualKey", "AXChildren"]  # fmt: skip
    bar = ax.attr(ax.app_element(pid), "AXMenuBar")
    todo, seen = [] if isinstance(bar, ax.Failed | ax.Absent) else [bar], 0
    while todo and seen < 800:
        el = todo.pop(0)
        seen += 1
        try:
            role, title, char, flags, code, kids = ax.batch(el, names)
        except ax.AXError:
            continue
        todo += ax.items(kids)
        if ax.text(role) != "AXMenuItem" or not ax.text(title):
            continue
        same = (ax.number(flags) or 0) == want
        by_char = ax.text(char).casefold() == key and len(key) == 1
        by_code = not ax.text(char) and ax.number(code) == keycodes.CODES.get(key)
        if same and (by_char or by_code):
            return ax.text(title)
    return None


def element_now(el: Any, context: bool = False) -> Element | None:
    """One element as it is now, without children; None when it is gone."""
    try:
        slots = ax.batch(el, NAMES)
    except ax.AXError:
        return None
    if isinstance(slots[0], ax.Failed | ax.Absent):
        return None
    web = in_web(el)
    element, kids, _failed = make(el, slots, web)
    names = ax.actions(el)
    element.actions = tuple(names) if isinstance(names, list) else ()
    if web:
        element.states = element.states | {"web"}
    if inner := collect(_inside(kids)):  # the text inside it counts, though its children are not
        element.name = element.name or inner  # the label the outline gave it
        element.texts = tuple(dict.fromkeys([*element.texts, inner]))
    if context:
        element.context = context_of(el)
    return element
