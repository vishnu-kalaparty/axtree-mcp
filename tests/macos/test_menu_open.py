"""What macOS exposes for an open menu, with the fixture's pop-up and its table's context menu.

A pop-up's menu is an AXMenu child of the pop-up button, present only while open. A context menu
is an AXMenu that hangs below the table, as its last child, after the rows. Neither is the
focused element or a child of the app. Pressing a pop-up activates the app, so that test needs
AXTREE_FOCUS_TESTS=1."""

import os

import pytest
from mac_helpers import Fixture, walk

from axtree_mcp.backends.base import Status
from axtree_mcp.backends.macos import apps, input
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.core.roles import Role
from axtree_mcp.core.settle import until

FOCUS = pytest.mark.skipif(
    os.environ.get("AXTREE_FOCUS_TESTS") != "1",
    reason="opening a pop-up brings the fixture forward: set AXTREE_FOCUS_TESTS=1",
)


def closed(fx: Fixture, seconds: float = 3.0) -> bool:
    """The menu has gone: it closes a moment after an item is picked."""
    return until(lambda: fx.backend.read(fx.pid).menu == "", seconds)


def opened(fx: Fixture, seconds: float = 3.0) -> bool:
    return until(lambda: fx.backend.read(fx.pid).menu != "", seconds)


def items(fx: Fixture):
    snap = fx.backend.read(fx.pid)
    return snap, {i.name: i for i in snap.root.children}


def test_a_context_menu_opened_on_a_row_is_read_alone_and_an_item_picked(fixture: Fixture):
    row = next(e for e in walk(fixture.backend.read(fixture.pid).root) if e.role is Role.ROW)
    try:
        # a row offers no menu of its own: the table it is in does
        assert fixture.backend.perform(row.key, "right_click").status is Status.SENT
        assert opened(fixture)
        snap, by_name = items(fixture)
        assert snap.menu == "Rows" and snap.root.role is Role.MENU  # named by what holds it
        assert set(by_name) >= {"Rename row", "Delete row"}
        lines = outline(snap.root, RefTable(), snap.frame).lines
        assert lines == ["[item e1] Rename row", "[item e2] Delete row"]
        assert fixture.backend.perform(by_name["Rename row"].key, "press").status is Status.SENT
        assert closed(fixture)
        assert fixture.element("menu").value == "Menu: Rename row"
    finally:
        input.press(fixture.pid, "escape")  # closes a menu that is still open


@FOCUS
def test_a_pop_up_menu_is_read_and_picking_an_item_changes_the_pop_up(fixture: Fixture):
    before = apps._windows_front_to_back()[0]  # the user's app: put it back afterwards
    try:
        pop = fixture.element("Format")
        assert fixture.backend.perform(pop.key, "press").status is Status.SENT
        assert opened(fixture)
        snap, by_name = items(fixture)
        assert snap.menu == "Format" and list(by_name) == ["PDF", "PNG"]
        assert "on" in by_name["PDF"].states and "on" not in by_name["PNG"].states
        assert fixture.backend.perform(by_name["PNG"].key, "press").status is Status.SENT
        assert closed(fixture)
        assert fixture.element("Format").value == "PNG"
    finally:
        input.press(fixture.pid, "escape")
        apps.activate(before)
