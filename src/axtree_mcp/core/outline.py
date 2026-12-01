"""Writes a window's element tree as lines, one per element the model can act on or read.

The backend hands over the whole tree. Pruning happens here: a native element outside the window
is skipped and counted, web content is kept whole, so a later search can use the full tree."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from axtree_mcp.core.model import Element, Frame
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import is_sensitive
from axtree_mcp.core.text import clean_line

_PRESSABLE = {Role.BUTTON, Role.CHECKBOX, Role.RADIO, Role.TAB, Role.POPUP, Role.DISCLOSURE}
CAP = 200  # characters of a name or value in a line; a field keeps 80 or 600
TEXT_CAP = 1000  # characters of one line of page text, in mode text
_SHOWN = ("on", "off", "mixed", "selected", "expanded", "disabled", "submenu")
_SAID = {"submenu": "has submenu"}


@dataclass
class Outline:
    lines: list[str] = field(default_factory=list)
    omitted: int = 0  # elements left out because they are outside the window


def cut(s: str, n: int) -> str:
    """At most `n` characters; a cut ends with an ellipsis, so it is never taken for the whole."""
    return s if len(s) <= n else s[: n - 1].rstrip() + "\u2026"


def outline(
    root: Element,
    refs: RefTable,
    window: Frame | None = None,
    text: bool = False,
    pid: int = 0,
    whole: bool = False,
) -> Outline:
    """One read. `text` adds static text and cell values, and drops groups, images and rows; it
    starts at the web page when there is one, unless `whole` asks for the whole window."""
    out = Outline()
    if (
        text and not whole
    ):  # tabs and toolbars are not content: start at the web page when there is one
        root = next((e for e in _walk(root) if e.role is Role.WEB), root)

    def add(*parts: str, wide: bool = False, cap: int = CAP) -> None:
        shown = [p if wide else cut(p, cap) for p in parts if p]  # a name or value is cut
        line = clean_line(" ".join(shown))
        if line and (not out.lines or out.lines[-1] != line):
            out.lines.append(line)

    def head(el: Element, kind: str, label: str, show: bool = False) -> str:
        label = cut(label, CAP)
        ref = refs.name(el.key, kind, label, pid) if el.key is not None else ""
        return "[" + " ".join(p for p in (kind, ref, label if show else "") if p) + "]"

    def walk(el: Element, web: bool = False, in_list: bool = False) -> None:
        web = web or el.role is Role.WEB
        if not web and window and _outside(el.frame, window):
            out.omitted += _count(el)
            return
        if is_secret(el):  # never read, and nothing to press
            add("[secure field]", el.name, "(not read; the user types it)")
            return
        role, name, value = el.role, el.name, el.value
        shown = [_SAID.get(s, s) for s in _SHOWN if s in el.states]
        note = f"({', '.join(shown)})" if shown else ""
        label = name or collect(el.children)
        if role is Role.TEXT:
            if in_list and value and el.selectable:
                add(head(el, "option", value), cut(value, 80), note)
            elif text:
                add(plain(value or name), cap=TEXT_CAP)
            return
        if role is Role.MENU_ITEM:  # separators have no label and no line
            if label:
                add(head(el, "item", label), label, note)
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
            add(
                head(el, "field", name or "field", bool(name)),
                cut(value, 600 if text else 80),
                note,
                wide=True,
            )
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
                add(head(el, "item", row), cut(row, 80), note)
                if _says_it_all(el, row):
                    return
            elif text and value:
                add(plain(value), cap=TEXT_CAP)
        elif role is Role.GROUP and not text and name:
            add(head(el, "group", name), cut(name, 80))
        elif role is Role.CELL and text and value:
            add(plain(value), cap=TEXT_CAP)
        for child in el.children:
            walk(child, web, role is Role.LIST)

    walk(root)
    return out


_CONTROLS = {
    Role.BUTTON, Role.CHECKBOX, Role.RADIO, Role.TAB, Role.POPUP, Role.DISCLOSURE, Role.LINK,
    Role.SLIDER,
}  # fmt: skip


def _says_it_all(row: Element, line: str) -> bool:
    """A row whose only named descendant is a field or text with the very text of the row line:
    the cell would only say it again. Further controls or different text keep their lines."""
    below = [e for r in row.children for e in _walk(r)]
    if any(e.role in _CONTROLS for e in below):
        return False
    named = [e for e in below if e.name or e.value]
    return (
        len(named) == 1
        and named[0].role in (Role.FIELD, Role.TEXT)
        and line in (named[0].value, named[0].name)
    )


def is_secret(el: Element) -> bool:
    """A password field, or one whose texts say it takes a card, an identity number or a code."""
    return "secure" in el.states or (el.role is Role.FIELD and is_sensitive(texts_of(el)))


def plain(text: str) -> str:
    """A line of plain text that begins like one of ours gets a backslash, so text on a page can
    never pose as an element, a heading, a change or a note."""
    t = text.lstrip()
    return "\\" + t if t[:1] in "[#+-~(" and t else text


def has_page(root: Element) -> bool:
    """Whether the tree holds a web page that has been built: a web area with content."""
    return any(e.role is Role.WEB and e.children for e in _walk(root))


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


def collect(kids: list[Element], budget: int = 3) -> str:
    """The text inside an element, for a control whose own name is empty (web buttons)."""
    parts: list[str] = []
    for k in kids[:8]:
        if v := k.value or k.name:
            parts.append(v)
        elif budget and (inner := collect(k.children, budget - 1)):
            parts.append(inner)
    return " ".join(parts)


def texts_of(el: Element) -> list[str]:
    """Every text a control exposes, for rating: its name, the other texts the backend gave, the
    text inside it, and its value unless it is a field."""
    found = [el.name, *el.texts, collect(el.children), "" if el.role is Role.FIELD else el.value]
    return list(dict.fromkeys(t for t in found if t))


def label_of(el: Element) -> str:
    """What the control says: its own name, or the text inside it."""
    return el.name or collect(el.children)
