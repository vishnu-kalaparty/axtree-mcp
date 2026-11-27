"""Writes a window's element tree as lines, one per element the model can act on or read.

The backend hands over the whole tree. Pruning happens here: a native element outside the window
is skipped and counted, web content is kept whole, so a later search can use the full tree."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role
from axtree_mcp.core.text import clean_line

_PRESSABLE = {Role.BUTTON, Role.CHECKBOX, Role.RADIO, Role.TAB, Role.POPUP, Role.DISCLOSURE}
_SHOWN = ("on", "off", "mixed", "selected", "expanded", "disabled")


@dataclass
class Outline:
    lines: list[str] = field(default_factory=list)
    omitted: int = 0  # elements left out because they are outside the window
    has_secure_field: bool = False


def outline(
    root: Element, refs: RefTable, window: Frame | None = None, text: bool = False, pid: int = 0
) -> Outline:
    """One read. `text` adds static text and cell values, and drops groups, images and rows."""
    refs.begin(pid)
    out = Outline()
    if text:  # tabs and toolbars are not content: start at the web page when there is one
        root = next((e for e in _walk(root) if e.role is Role.WEB), root)

    def add(*parts: str) -> None:
        line = clean_line(" ".join(p for p in parts if p))
        if line and (not out.lines or out.lines[-1] != line):
            out.lines.append(line)

    def head(el: Element, kind: str, label: str, show: bool = False) -> str:
        ref = refs.name(el.key, kind, label) if el.key is not None else ""
        return "[" + " ".join(p for p in (kind, ref, label if show else "") if p) + "]"

    def walk(el: Element, web: bool = False, in_list: bool = False) -> None:
        web = web or el.role is Role.WEB
        if not web and window and _outside(el.frame, window):
            out.omitted += _count(el)
            return
        if "secure" in el.states:  # never read, and nothing to press
            out.has_secure_field = True
            add("[secure field]", el.name, "(not read; the user types it)")
            return
        role, name, value = el.role, el.name, el.value
        shown = [s for s in _SHOWN if s in el.states]
        note = f"({', '.join(shown)})" if shown else ""
        label = name or _collect(el.children)
        if role is Role.TEXT:
            if in_list and value and el.selectable:
                add(head(el, "option", value), value[:80], note)
            elif text:
                add(value or name)
            return
        if role is Role.HEADING:
            if label:
                add("#", label)
            return
        if role is Role.LINK:
            if label:
                add(head(el, "link", label), label, note)
            return
        if role in _PRESSABLE:
            chosen = f": {value}" if role is Role.POPUP and value and value != label else ""
            if label:
                add(head(el, "button", label), label + chosen, note)
            return
        if role is Role.FIELD:
            add(head(el, "field", name or "field", bool(name)), value[: 600 if text else 80], note)
            return
        if role is Role.SLIDER:
            add(head(el, "slider", name or "slider", bool(name)), value, note)
            return
        if role is Role.IMAGE:
            if not text and name:
                add(head(el, "image", name), name)
            return
        if role is Role.ROW:
            row = value or label
            if not text and row:
                add(head(el, "item", row), row[:80], note)
            elif text and value:
                add(value)
        elif role is Role.GROUP and not text and name:
            add(head(el, "group", name), name[:80])
        elif role is Role.CELL and text and value:
            add(value)
        for child in el.children:
            walk(child, web, role is Role.LIST)

    walk(root)
    return out


def _walk(el: Element) -> Iterator[Element]:
    yield el
    for child in el.children:
        yield from _walk(child)


def _outside(frame: Frame | None, window: Frame) -> bool:
    if frame is None or frame[2] <= 0 or frame[3] <= 0:
        return False
    x, y, w, h = frame
    wx, wy, ww, wh = window
    return not (x < wx + ww and wx < x + w and y < wy + wh and wy < y + h)


def _count(el: Element) -> int:
    return 1 + sum(_count(c) for c in el.children)


def _collect(kids: list[Element], budget: int = 3) -> str:
    """The text inside an element, for a control whose own name is empty (web buttons)."""
    parts: list[str] = []
    for k in kids[:8]:
        if v := k.value or k.name:
            parts.append(v)
        elif budget and (inner := _collect(k.children, budget - 1)):
            parts.append(inner)
    return " ".join(parts)


def label_of(el: Element) -> str:
    """What the control says: its own name, or the text inside it."""
    return el.name or _collect(el.children)
