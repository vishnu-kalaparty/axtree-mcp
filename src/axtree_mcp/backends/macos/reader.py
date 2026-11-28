"""Walks an app into core Elements."""

import re
import time
from dataclasses import dataclass, field
from typing import Any

from axtree_mcp.backends.base import Snapshot, Unresponsive
from axtree_mcp.backends.macos import ax
from axtree_mcp.core import keycodes, keys
from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.outline import is_secret
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import is_sensitive
from axtree_mcp.core.walkorder import priority

DEPTH, CHILDREN, ELEMENTS, BUDGET = 50, 250, 2000, 3.0  # a read stops at the first of these
POLL, POLL_FOR = 0.1, 1.5  # a web area with no children yet: look again every 100 ms, for 1.5 s

NAMES = [
    "AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXHelp", "AXIdentifier", "AXValue",
    "AXPlaceholderValue", "AXEnabled", "AXSelected", "AXExpanded", "AXFocused", "AXPosition",
    "AXSize", "AXChildren", "AXMenuItemMarkChar",
]  # fmt: skip
ROLES = {
    "AXButton": Role.BUTTON, "AXMenuButton": Role.BUTTON, "AXPopUpButton": Role.POPUP,
    "AXCheckBox": Role.CHECKBOX, "AXRadioButton": Role.RADIO,
    "AXDisclosureTriangle": Role.DISCLOSURE, "AXLink": Role.LINK, "AXHeading": Role.HEADING,
    "AXStaticText": Role.TEXT, "AXTextField": Role.FIELD, "AXTextArea": Role.FIELD,
    "AXComboBox": Role.FIELD, "AXSearchField": Role.FIELD, "AXSecureTextField": Role.FIELD,
    "AXSlider": Role.SLIDER, "AXIncrementor": Role.SLIDER, "AXImage": Role.IMAGE,
    "AXRow": Role.ROW, "AXOutlineRow": Role.ROW, "AXCell": Role.CELL, "AXList": Role.LIST,
    "AXWebArea": Role.WEB, "AXWindow": Role.WINDOW, "AXSheet": Role.WINDOW,
    "AXGroup": Role.GROUP, "AXMenuBarItem": Role.BUTTON,
    "AXMenuItem": Role.MENU_ITEM, "AXMenu": Role.MENU,
}  # fmt: skip
CHROME = {"AXCloseButton", "AXMinimizeButton", "AXZoomButton", "AXFullScreenButton"}
TABLES = {"AXTable", "AXOutline", "AXList"}  # read the visible rows, not every child
DIALOGS = {"AXDialog", "AXSystemDialog"}


def role_of(role: str, sub: str) -> Role:
    if sub == "AXTabButton":
        return Role.TAB
    if sub == "AXSwitch":
        return Role.CHECKBOX
    return ROLES.get(role, Role.OTHER)


def _broken(slot: ax.Slot) -> bool:
    """A real failure. An element that lacks an attribute is normal, not a failure."""
    return isinstance(slot, ax.Failed) and slot.code not in (ax.ATTRIBUTE_UNSUPPORTED, ax.NO_VALUE)


def _words(s: str) -> bool:
    return bool(re.search(r"[A-Za-z]{2}", s)) and not s.startswith("_NS:")


def _num(v: float) -> str:
    return str(int(v)) if v == int(v) else f"{v:g}"


def make(el: Any, slots: list[ax.Slot]) -> tuple[Element, list[Any], bool]:
    """The Element for one batch of attributes, its raw children, and whether a slot failed."""
    (
        role,
        sub,
        title,
        desc,
        help_,
        ident,
        value,
        hint,
        enabled,
        selected,
        expanded,
        focused,
        pos,
        sz,
        kids,
        mark,
    ) = slots
    failed = any(_broken(s) for s in (role, value, kids))
    kind = role_of(ax.text(role), ax.text(sub))
    secure = "AXSecureTextField" in (role, sub)
    states: set[str] = set()
    num = ax.number(value)
    if kind is Role.CHECKBOX and num is not None:
        states.add("on" if num == 1 else "mixed" if num == 2 else "off")
    elif kind in (Role.RADIO, Role.TAB) and num == 1:
        states.add("selected")
    for name, got in (("selected", selected), ("expanded", expanded), ("focused", focused)):
        if ax.flag(got):
            states.add(name)
    if ax.flag(enabled) is False:
        states.add("disabled")
    if ax.text(role) == "AXTextArea":
        states.add("multiline")
    if "AXSearchField" in (role, sub):
        states.add("search")
    if kind is Role.MENU_ITEM:
        if ax.text(mark):  # the check mark of the chosen item
            states.add("on")
        if ax.items(kids):  # a submenu hangs below it
            states.add("submenu")
    shown = ax.text(value) if isinstance(value, str) else ""
    if kind in (Role.SLIDER,) and num is not None:
        shown = _num(num)
    if secure:
        states.add("secure")
        shown = ""  # never stored anywhere
    name = next(
        (
            t
            for t in (
                ax.text(title),
                ax.text(desc),
                ax.text(hint) if kind is Role.FIELD else "",
                ax.text(help_),
                ax.text(ident) if _words(ax.text(ident)) else "",
            )  # fmt: skip
            if t
        ),
        "",
    )
    p, s = ax.point(pos), ax.size(sz)
    frame: Frame | None = (p[0], p[1], s[0], s[1]) if p and s else None
    element = Element(kind, name, shown, frozenset(states), frame, (), [], ax.Key(el))
    seen = (
        ax.text(title), ax.text(desc), ax.text(help_), ax.text(hint) if kind is Role.FIELD else "",
        ax.text(ident) if _words(ax.text(ident)) else "",
        shown if kind not in (Role.FIELD, Role.SLIDER) else "",
    )  # fmt: skip
    element.texts = tuple(dict.fromkeys(t for t in seen if t))  # every text it exposes
    if kind is Role.FIELD and is_sensitive([name, *element.texts]):  # a card, an id, a code
        element.states = element.states | {"secure"}
        element.value = ""  # never stored anywhere
    return element, ax.items(kids), failed


@dataclass
class _Walk:
    deadline: float
    path: set[ax.Key]  # the elements being walked: a cycle guard
    focus: set[ax.Key]  # the elements from the focused one up to the root
    count: int = 0
    skipped: int = 0
    truncated: bool = False  # something was not read: a limit, or a failed read
    halted: bool = False  # a limit was reached: stop walking
    stop_at: int = DEPTH + 1  # do not read the children of elements this deep
    notes: list[str] = field(default_factory=list)

    def stop(self) -> bool:
        if self.count >= ELEMENTS or time.monotonic() > self.deadline:
            self.halted = self.truncated = True
        return self.halted


def _children(el: Any, raw: list[Any], role: str) -> tuple[list[Any], int]:
    """What to walk, and how many are not read. A table reads its visible rows only."""
    if role in TABLES:
        rows = ax.items(ax.attr(el, "AXVisibleRows"))
        if rows:  # a context menu that is open hangs below the table as its last child
            menu = [raw[-1]] if raw and ax.text(ax.attr(raw[-1], "AXRole")) == "AXMenu" else []
            return [*rows, *menu], max(0, len(raw) - len(rows) - len(menu))
    return raw, 0


def _walk(el: Any, depth: int, w: _Walk, web: bool = False) -> Element | None:
    if w.stop() or depth > DEPTH:
        w.truncated = w.truncated or depth > DEPTH
        w.skipped += 1
        return None
    key = ax.Key(el)
    if key in w.path:
        return None
    try:
        slots = ax.batch(el, NAMES)
    except ax.AXError:
        w.skipped += 1
        return None
    if isinstance(slots[0], ax.Failed):
        w.skipped += 1
        return None
    if ax.text(slots[1]) in CHROME:  # window buttons: the subrole came with the batch
        return None
    w.count += 1
    element, raw, failed = make(el, slots)
    if web:  # inside web content: the page, not the app, is what a press may submit
        element.states = element.states | {"web"}
    if failed:
        w.truncated = True
    role = ax.text(slots[0])
    if depth >= w.stop_at:
        return element
    if role == "AXWebArea" and not raw:
        raw = _wait_for_web(el)
    kids, off = _children(el, raw, role)
    w.skipped += off
    chosen = priority([ax.Key(k) in w.focus for k in kids], CHILDREN)
    if len(chosen) < len(kids):
        w.skipped += len(kids) - len(chosen)
        w.truncated = True
    w.path.add(key)
    try:
        read: dict[int, Element | None] = {}
        for i in chosen:  # the focused branch first, so a cap never cuts it
            read[i] = _walk(kids[i], depth + 1, w, web or role == "AXWebArea")
    finally:
        w.path.discard(key)
    element.children = [c for i in sorted(chosen) if (c := read[i]) is not None]  # document order
    return element


def in_web(el: Any) -> bool:
    """Whether the element is inside a web area."""
    cur = el
    for _ in range(40):
        if ax.text(ax.attr(cur, "AXRole")) == "AXWebArea":
            return True
        cur = ax.attr(cur, "AXParent")
        if isinstance(cur, ax.Failed | ax.Absent):
            return False
    return False


def _wait_for_web(el: Any) -> list[Any]:
    end = time.monotonic() + POLL_FOR
    while time.monotonic() < end:
        kids = ax.items(ax.attr(el, "AXChildren"))
        if kids:
            return kids
        time.sleep(POLL)
    return []


def _focus_path(app: Any) -> list[Any]:
    """The focused element and its ancestors, nearest first."""
    chain: list[Any] = []
    cur = ax.attr(app, "AXFocusedUIElement")
    while not isinstance(cur, ax.Failed | ax.Absent) and len(chain) < 80:
        chain.append(cur)
        cur = ax.attr(cur, "AXParent")
    return chain


def _is_dialog(el: Any) -> bool:
    role, sub = ax.text(ax.attr(el, "AXRole")), ax.text(ax.attr(el, "AXSubrole"))
    return role == "AXSheet" or sub in DIALOGS


def _label(el: Any) -> str:
    slots = ax.batch(el, ["AXTitle", "AXDescription"])
    return next((ax.text(s) for s in slots if ax.text(s)), "dialog")


def _window(app: Any) -> Any | None:
    """The focused window, or the main one; the largest when that is a small overlay."""
    windows = ax.items(ax.attr(app, "AXWindows"))
    best = ax.attr(app, "AXFocusedWindow")
    if isinstance(best, ax.Failed | ax.Absent):
        best = ax.attr(app, "AXMainWindow")

    def area(w: Any) -> float:
        s = ax.size(ax.attr(w, "AXSize"))
        return s[0] * s[1] if s else 0.0

    biggest = max(windows, key=area, default=None)
    if isinstance(best, ax.Failed | ax.Absent):
        return biggest
    if biggest is not None and area(best) < area(biggest) / 4:
        return biggest
    return best


def _dialog(app: Any, window: Any, chain: list[Any]) -> Any | None:
    """A dialog or sheet that holds focus, or that blocks the window."""
    held = next((e for e in chain if _is_dialog(e)), None)
    if held is not None:
        return held
    return next((k for k in ax.items(ax.attr(window, "AXChildren")) if _is_dialog(k)), None)


def read(pid: int, name: str = "") -> Snapshot:
    """The whole tree of the app's window, or of the dialog in front of it. Raises Unresponsive."""
    app = ax.app_element(pid)
    with ax.timeout():
        windows = ax.attr(app, "AXWindows")
        hung = isinstance(windows, ax.Failed) and windows.code == ax.CANNOT_COMPLETE
        if hung and isinstance(ax.attr(app, "AXRole"), ax.Failed):  # probe once
            raise Unresponsive(name or str(pid))
        chain = _focus_path(app)
        window = _window(app)
        if window is None:
            return Snapshot(name, "", Element(Role.WINDOW), None)
        title = ax.text(ax.attr(window, "AXTitle"))
        dialog = _dialog(app, window, chain)
        root = dialog or window
        walk = _Walk(time.monotonic() + BUDGET, set(), {ax.Key(e) for e in chain})
        tree = _walk(root, 0, walk)
        if tree is None:
            raise Unresponsive(name or str(pid))
        size_ = ax.size(ax.attr(root, "AXSize"))
        pos = ax.point(ax.attr(root, "AXPosition"))
        frame: Frame | None = (*pos, *size_) if pos and size_ else None  # type: ignore[assignment]
        label = _label(dialog) if dialog is not None else ""
        found = _open_menu(tree, name) or _bar_menu(app, walk)
        if found is not None:  # an open menu is read alone, like a dialog
            tree, shown = found
            frame, label = tree.frame or frame, ""
            return Snapshot(name, title, tree, frame, walk.truncated, walk.skipped, "", shown)
        return Snapshot(name, title, tree, frame, walk.truncated, walk.skipped, label)


def _flat(menu: Element) -> Element:
    """The menu with its items only: a submenu is a state of its item, not read."""
    for item in menu.children:
        item.children = []
    return menu


def _open_menu(el: Element, owner: str) -> tuple[Element, str] | None:
    """The first open menu in a read of the window, and the name to call it: its title, or what
    holds it (the pop-up button, the table)."""
    if el.role is Role.MENU:
        return _flat(el), el.name or owner or "menu"
    for child in el.children:
        if found := _open_menu(child, el.name or owner):
            return found
    return None


def _bar_menu(app: Any, walk: "_Walk") -> tuple[Element, str] | None:
    """A menu of the menu bar that is open: the bar says which of its items is selected."""
    bar = ax.attr(app, "AXMenuBar")
    if isinstance(bar, ax.Failed | ax.Absent):
        return None
    for item in ax.items(ax.attr(bar, "AXSelectedChildren"))[:1]:
        title = ax.text(ax.attr(item, "AXTitle"))
        for menu in ax.items(ax.attr(item, "AXChildren"))[:1]:
            opened = _walk(menu, 0, walk)
            return (_flat(opened), title or "menu") if opened is not None else None
    return None


def read_menu(pid: int, deep: bool) -> Element:
    """The menu bar: the titles, and with `deep` the items below them. Raises Unresponsive."""
    app = ax.app_element(pid)
    with ax.timeout():
        bar = ax.attr(app, "AXMenuBar")
        if isinstance(bar, ax.Failed) and bar.code == ax.CANNOT_COMPLETE:
            raise Unresponsive(str(pid))
        if isinstance(bar, ax.Failed | ax.Absent):
            return Element(Role.OTHER)
        walk = _Walk(time.monotonic() + BUDGET, set(), set(), stop_at=DEPTH + 1 if deep else 1)
        return _walk(bar, 0, walk) or Element(Role.OTHER)


def selected_text(pid: int) -> str:
    """The selected text of the focused element. A password field is never read."""
    with ax.timeout():
        el = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
        if isinstance(el, ax.Failed | ax.Absent):
            return ""
        now = element_now(el)  # a password, card or code field is never read
        if now is None or is_secret(now):
            return ""
        return ax.text(ax.attr(el, "AXSelectedText"))


DIALOG_TEXT = 500


def _inner_text(kids: list[Any]) -> str:
    """The text inside a control whose own name is empty: the first few children's text."""
    parts = [ax.text(ax.attr(k, "AXValue")) or ax.text(ax.attr(k, "AXTitle")) for k in kids[:8]]
    return " ".join(p for p in parts if p)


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
        if _is_dialog(cur):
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
    with ax.timeout():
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
    with ax.timeout():
        try:
            slots = ax.batch(el, NAMES)
        except ax.AXError:
            return None
        if isinstance(slots[0], ax.Failed | ax.Absent):
            return None
        element, kids, _failed = make(el, slots)
        names = ax.actions(el)
        element.actions = tuple(names) if isinstance(names, list) else ()
        if in_web(el):
            element.states = element.states | {"web"}
        if kids:  # the text inside it counts, though its children are not read
            inner = _inner_text(kids)
            element.texts = tuple(dict.fromkeys([*element.texts, *([inner] if inner else [])]))
        if context:
            element.context = context_of(el)
        return element
