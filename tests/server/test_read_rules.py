"""What a read says: find, wait, caps, names, permission, and apps that start later."""

import asyncio

import pytest
from conftest import btn, call, ref_of, session, world

from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role

pytestmark = pytest.mark.anyio


async def test_find_needs_every_word_and_looks_in_the_page_text_too():
    w = world()
    w.root.children.append(Element(Role.TEXT, "", value="The quarterly report is ready"))
    async with session(w) as c:
        assert "quarterly report" in await call(c, "ax_read", find="report QUARTERLY")
        assert "(nothing found)" in await call(c, "ax_read", find="report missing")
        assert "[button" in await call(c, "ax_read", find="send")  # a control keeps its name


async def test_a_text_reply_is_capped_and_says_how_many_lines_are_left():
    w = world()
    w.root.children += [Element(Role.TEXT, "", value=f"row {i} " + "x" * 900) for i in range(40)]
    async with session(w) as c:
        out = await call(c, "ax_read", mode="text")
    assert len(out) < 21_000 and "more lines; use find)" in out
    assert "row 0 " in out and "row 39 " not in out


async def test_an_unchanged_reply_names_the_window():
    w = world()
    async with session(w) as c:
        await call(c, "ax_read")
        assert await call(c, "ax_read") == "unchanged: Mail, Draft"


async def test_a_name_the_server_does_not_know_makes_the_next_read_whole():
    w = world()
    async with session(w) as c:
        first = await call(c, "ax_read")
        assert await call(c, "ax_read") == "unchanged: Mail, Draft"
        out = await call(c, "ax_act", ref="e999", action="press")
        assert out.startswith("1. No element e999") and "Call ax_read first" in out
        assert await call(c, "ax_read") == first


async def test_wait_ends_when_the_window_changes_and_is_quiet():
    w = world()
    w.fake.notices.append(w.fake.now + 1.0)  # the window changes a second from now
    async with session(w) as c:
        await call(c, "ax_read", wait=5)
    assert 1.2 < w.fake.now < 2.0


async def test_wait_with_no_change_lasts_the_whole_time():
    w = world()
    async with session(w) as c:
        await call(c, "ax_read", wait=2)
    assert 2.0 <= w.fake.now < 2.2


async def test_reads_at_once_keep_each_name_with_its_own_app():
    w = world(shell="com.apple.terminal")
    async with session(w) as c:
        _mail, shell = await asyncio.gather(
            call(c, "ax_read", app="Mail", find="Send"), call(c, "ax_read", app="Shell", find="Run")
        )
        out = await call(c, "ax_act", ref=ref_of(shell, "Run"), action="press")
    assert "Shell runs code" in out and w.presses("run") == 0


async def test_an_app_that_starts_after_the_server_is_found_by_the_next_call():
    w = world()
    w.fake.launch_after(2, "Later", Element(Role.WINDOW, children=[btn("Go", "go")]))
    async with session(w) as c:
        assert await call(c, "ax_read", app="Later") == "No running app is called Later."
        assert (await call(c, "ax_read", app="Later")).startswith('<window app="Later"')


async def test_without_the_permission_a_read_says_what_it_is_for_and_where_to_turn_it_on():
    w = world()
    w.fake.granted = False
    async with session(w) as c:
        out = await call(c, "ax_read")
    assert out.startswith("Accessibility is off for Shell.") and "Privacy & Security" in out
