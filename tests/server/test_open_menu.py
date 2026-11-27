"""An open menu (a pop-up's, a context menu's) is read alone, and its items can be picked."""

import pytest
from conftest import call, ref_of, session, world

from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role

pytestmark = pytest.mark.anyio


def item(name: str, key: str = "", *states: str) -> Element:
    return Element(
        Role.MENU_ITEM, name, states=frozenset(states), actions=("press",), key=key or None
    )


def menu() -> Element:
    return Element(
        Role.MENU,
        children=[
            item("PDF", "m-pdf", "on"),
            item("PNG", "m-png"),
            item("", "m-sep"),  # a separator
            item("More", "m-more", "submenu"),
            item("Delete", "m-del"),
            item("Pay now", "m-pay", "disabled"),
        ],
    )


def with_a_popup(w):
    """A pop-up that opens its menu when pressed; picking PNG closes it and shows the choice."""
    w.root.children.append(Element(Role.POPUP, "Format", "PDF", actions=("press",), key="fmt"))
    w.fake.effects["fmt"] = lambda: w.fake.open_menus.__setitem__(w.mail, ("Format", menu()))

    def choose() -> None:
        del w.fake.open_menus[w.mail]
        w.fake.change("fmt", value="PNG")

    w.fake.effects["m-png"] = choose


async def test_pressing_a_pop_up_replies_with_its_menu_read_alone():
    w = world()
    with_a_popup(w)
    async with session(w) as c:
        e = await call(c, "ax_read", find="Format")
        out = await call(c, "ax_act", ref=ref_of(e, "Format"), action="press")
    lines = out.splitlines()
    assert lines[0] == "1. Done: press Format."
    assert lines[2] == "menu: Format (the window behind it isn't read)"
    body = "\n".join(lines[3:])
    assert "] PDF (on)" in body and "] PNG" in body and "] More (has submenu)" in body
    assert "] Pay now (disabled)" in body and body.count("[item") == 5  # the separator has no line
    assert "Save" not in out  # the window behind it is not read


async def test_a_read_while_a_menu_is_open_starts_with_the_menu_line():
    w = world()
    w.fake.open_menus[w.mail] = ("Format", menu())
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline")
    assert out.splitlines()[1] == "menu: Format (the window behind it isn't read)"
    assert "[button" not in out


async def test_picking_an_item_shows_what_changed_in_the_window():
    w = world()
    with_a_popup(w)
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        opened = await call(c, "ax_act", ref=ref_of(e, "Format"), action="press")
        out = await call(c, "ax_act", ref=ref_of(opened, "PNG"), action="press")
    assert out.startswith("1. Done: press PNG.\n<window") and "Format: PNG" in out
    assert w.presses("m-png") == 1 and w.mail not in w.fake.open_menus


async def test_a_delete_item_asks_and_a_decline_picks_nothing():
    w = world()
    w.fake.open_menus[w.mail] = ("Row", menu())
    async with session(w, "decline") as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Delete"), action="press")
    assert out == "1. Not done: the user declined." and w.presses("m-del") == 0
    assert w.asked[0].message.startswith("Press “Delete” in Mail?")


async def test_a_money_item_is_refused():
    w = world()
    w.fake.open_menus[w.mail] = ("Row", menu())
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Pay now"), action="press")
    assert out.startswith("1. Refused: “Pay now” moves money.") and w.asked == []


async def test_an_item_that_is_routine_is_picked_without_a_question():
    w = world()
    w.fake.open_menus[w.mail] = ("Row", menu())
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "PNG"), action="press")
    assert out.startswith("1. Done: press PNG.") and w.asked == []
