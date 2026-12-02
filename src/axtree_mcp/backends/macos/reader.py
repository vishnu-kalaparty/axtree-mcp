"""Walks an app into core Elements."""

import re
import time
from dataclasses import dataclass, field
from typing import Any

from axtree_mcp.backends.base import Snapshot, Unresponsive
from axtree_mcp.backends.macos import ax
from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import is_sensitive
from axtree_mcp.core.settle import until
from axtree_mcp.core.walkorder import priority

DEPTH, CHILDREN, ELEMENTS, BUDGET = 50, 250, 2000, 3.0  # a read stops at the first of these
WHOLE = 20_000  # a search's limit in place of CHILDREN and ELEMENTS; BUDGET still holds
POLL, POLL_FOR = 0.1, 1.5  # a web area with no children yet: look again every 100 ms, for 1.5 s

NAMES = [
    "AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXHelp", "AXIdentifier", "AXValue",
    "AXPlaceholderValue", "AXEnabled", "AXSelected", "AXExpanded", "AXFocused", "AXPosition",
    "AXSize", "AXChildren", "AXMenuItemMarkChar", "AXVisibleRows",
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
DIALOGS = {"AXDialog", "AXSystemDialog", "AXApplicationDialog", "AXApplicationAlertDialog"}


def kind_of(role: str, sub: str, web: bool) -> Role:
    """What a control is, from the one role map. In a page a stepper is a number field or a date
    part, typed into like a field; in an app it is stepped like a slider."""
    if web and role == "AXIncrementor":
        return Role.FIELD
    return role_of(role, sub)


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


def make(el: Any, slots: list[ax.Slot], web: bool = False) -> tuple[Element, list[Any], bool]:
    """The Element for one batch of attributes, its raw children, and whether a slot failed.
    web: the element is inside a page."""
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
        _rows,
    ) = slots
    failed = any(_broken(s) for s in (role, value, kids))
    kind = kind_of(ax.text(role), ax.text(sub), web)
    stepper = ax.text(role) == "AXIncrementor"  # its value is a number, in an app or a page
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
    if (kind is Role.SLIDER or stepper) and num is not None:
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
class Walk:
    deadline: float
    path: set[ax.Key]  # the elements being walked: a cycle guard
    focus: set[ax.Key]  # the elements from the focused one up to the root
    count: int = 0
    skipped: int = 0
    truncated: bool = False  # something was not read: a limit, or a failed read
    halted: bool = False  # a limit was reached: stop walking
    stop_at: int = DEPTH + 1  # do not read the children of elements this deep
    children: int = CHILDREN  # of one element
    elements: int = ELEMENTS
    notes: list[str] = field(default_factory=list)

    def stop(self) -> bool:
        if self.count >= self.elements or time.monotonic() > self.deadline:
            self.halted = self.truncated = True
        return self.halted


def _children(raw: list[Any], visible: ax.Slot) -> tuple[list[Any], int]:
    """What to walk, and how many are not read. An element that reports visible rows (a table,
    an outline, a list) reads those only."""
    if rows := ax.items(visible):
        menu = [raw[-1]] if raw and ax.text(ax.attr(raw[-1], "AXRole")) == "AXMenu" else []
        return [*rows, *menu], max(0, len(raw) - len(rows) - len(menu))
    return raw, 0


def read_tree(el: Any, depth: int, w: Walk, web: bool = False) -> Element | None:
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
    element, raw, failed = make(el, slots, web)
    if web:  # inside web content: the page, not the app, is what a press may submit
        element.states = element.states | {"web"}
    if failed:
        w.truncated = True
    role = ax.text(slots[0])
    if depth >= w.stop_at:
        return element
    if role == "AXWebArea" and not raw:
        raw = _wait_for_web(el)
    kids, off = _children(raw, slots[-1])
    w.skipped += off
    chosen = priority([ax.Key(k) in w.focus for k in kids], w.children)
    if len(chosen) < len(kids):
        w.skipped += len(kids) - len(chosen)
        w.truncated = True
    w.path.add(key)
    try:
        read: dict[int, Element | None] = {}
        for i in chosen:  # the focused branch first, so a cap never cuts it
            read[i] = read_tree(kids[i], depth + 1, w, web or role == "AXWebArea")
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
    kids: list[Any] = []

    def built() -> bool:
        kids[:] = ax.items(ax.attr(el, "AXChildren"))
        return bool(kids)

    until(built, POLL_FOR, POLL)
    return kids


def _focus_path(app: Any) -> list[Any]:
    """The focused element and its ancestors, nearest first."""
    chain: list[Any] = []
    cur = ax.attr(app, "AXFocusedUIElement")
    while not isinstance(cur, ax.Failed | ax.Absent) and len(chain) < 80:
        chain.append(cur)
        cur = ax.attr(cur, "AXParent")
    return chain


def is_dialog(el: Any) -> bool:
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
    held = next((e for e in chain if is_dialog(e)), None)
    if held is not None:
        return held
    return next((k for k in ax.items(ax.attr(window, "AXChildren")) if is_dialog(k)), None)


def read(pid: int, name: str = "", whole: bool = False) -> Snapshot:
    """The whole tree of the app's window, or of the dialog in front of it. Raises Unresponsive.
    whole: a search, which reads past the count limits until the time limit."""
    app = ax.app_element(pid)
    windows = ax.attr(app, "AXWindows")
    hung = isinstance(windows, ax.Failed) and windows.code == ax.CANNOT_COMPLETE
    if hung and isinstance(ax.attr(app, "AXRole"), ax.Failed):  # probe once
        raise Unresponsive(name or str(pid))
    chain = _focus_path(app)
    window = _window(app)
    if window is None:
        if isinstance(windows, ax.Failed):  # a busy app is not an app with no window
            raise Unresponsive(name or str(pid))
        return Snapshot(name, "", Element(Role.WINDOW), None)
    title = ax.text(ax.attr(window, "AXTitle"))
    dialog = _dialog(app, window, chain)
    root = dialog or window
    walk = Walk(time.monotonic() + BUDGET, set(), {ax.Key(e) for e in chain})
    if whole:
        walk.children = walk.elements = WHOLE
    tree = read_tree(root, 0, walk)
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


def _bar_menu(app: Any, walk: "Walk") -> tuple[Element, str] | None:
    """A menu of the menu bar that is open: the bar says which of its items is selected."""
    bar = ax.attr(app, "AXMenuBar")
    if isinstance(bar, ax.Failed | ax.Absent):
        return None
    for item in ax.items(ax.attr(bar, "AXSelectedChildren"))[:1]:
        title = ax.text(ax.attr(item, "AXTitle"))
        for menu in ax.items(ax.attr(item, "AXChildren"))[:1]:
            opened = read_tree(menu, 0, walk)
            return (_flat(opened), title or "menu") if opened is not None else None
    return None
