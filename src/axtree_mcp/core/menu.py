"""A menu bar as elements: the titles, and with a search the items of the menus that match."""

from dataclasses import replace

from axtree_mcp.core.model import Element


def _items(el: Element) -> list[Element]:
    """Every menu item below an element, submenus included, in order."""
    out: list[Element] = []
    for child in el.children:
        if child.name:
            out.append(child)
        out += _items(child)
    return out


def keep(bar: Element, find: str) -> Element:
    """The titles of all menus. A menu whose title matches `find` shows every item; another menu
    shows only the items that match, if any. Items are flat copies, so each can be named."""
    words = find.casefold()
    shown: list[Element] = []
    for menu in bar.children:
        shown.append(replace(menu, children=[]))
        items = _items(menu)
        if words not in menu.name.casefold():
            items = [i for i in items if words in i.name.casefold()]
        shown += [replace(i, children=[]) for i in items]
    return replace(bar, children=shown)
