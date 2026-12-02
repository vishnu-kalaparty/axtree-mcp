"""Waking browser pages, bringing an app forward when an action needs it, and honest replies for
an app that is behind other windows."""

import pytest
from conftest import call, ref_of, session, world

from axtree_mcp import replies
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from axtree_mcp.policy import Policy

pytestmark = pytest.mark.anyio

HINT = replies.HINT
WOKE = replies.WOKE.format(app="Page")


def page_root() -> Element:
    page = Element(
        Role.WEB,
        "",
        children=[
            Element(Role.HEADING, "Guide"),
            Element(Role.BUTTON, "Go", actions=("press",), key="go"),
            Element(Role.FIELD, "Web name", actions=("set_value", "type"), key="web-name"),
        ],
    )
    return Element(Role.WINDOW, children=[page])


def browser_world(policy: Policy | None = None, asleep: bool = True):
    w = world(policy)
    w.fake.add_app("Page", page_root(), title="Tab", bundle_id="test.page")
    pid = w.fake.apps()[-1].pid
    w.fake.chromium.add(pid)
    if asleep:
        w.fake.asleep.add(pid)
    return w, pid


def activations(w, pid: int) -> int:
    return len([c for c in w.fake.log if c.name == "activate" and c.target == pid])


# D1: waking


async def test_a_sleeping_browser_page_is_woken_and_the_reply_says_so_once():
    w, pid = browser_world()
    async with session(w) as c:
        first = await call(c, "ax_read", mode="outline", app="Page")
        second = await call(c, "ax_read", mode="text", app="Page")
    assert "# Guide" in first and "[button e1] Go" in first
    assert first.endswith(WOKE) and "Turned on" not in second
    assert w.fake.woken == [pid]


async def test_the_switch_turns_waking_off_and_the_read_ends_with_the_hint():
    w, pid = browser_world(Policy(no_browser_wake=True))
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline", app="Page")
    assert out.endswith(HINT) and "Guide" not in out and w.fake.woken == []


async def test_when_waking_fails_the_read_ends_with_the_hint_and_is_not_tried_again():
    w, pid = browser_world()
    w.fake.cannot_wake.add(pid)
    async with session(w) as c:
        one = await call(c, "ax_read", mode="outline", app="Page")
        two = await call(c, "ax_read", mode="text", app="Page")
    assert one.endswith(HINT) and two.endswith(HINT) and w.fake.woken == [pid]


async def test_an_app_that_is_not_chromium_based_is_never_woken():
    w = world()
    w.fake.asleep.add(w.mail)  # no web area, but it is not a browser
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline")
    assert w.fake.woken == [] and HINT not in out and "Turned on" not in out


async def test_a_menu_open_in_a_browser_is_not_taken_for_a_page_with_no_tree():
    w, pid = browser_world(asleep=False)
    items = [Element(Role.BUTTON, "Green", key="m-green")]
    w.fake.open_menus[pid] = ("Color", Element(Role.MENU, children=items))
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline", app="Page")
    assert "menu: Color" in out and HINT not in out and w.fake.woken == []


async def test_a_browser_that_is_already_awake_is_left_alone():
    w, pid = browser_world(asleep=False)
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline", app="Page")
    assert w.fake.woken == [] and "Guide" in out and "Turned on" not in out


async def test_the_wake_notice_is_not_lost_when_an_action_does_the_first_read():
    w, pid = browser_world()
    async with session(w) as c:
        e = await call(c, "ax_read", find="Go", app="Page")  # a search wakes it too
        assert "Turned on accessibility in Page" in e


# D2: bringing the app forward


async def hover(c, w, label="Save"):
    """A double click on a control with no open action: the pointer is the last resort."""
    e = await call(c, "ax_read", find=label)
    return await call(c, "ax_act", ref=ref_of(e, label), action="double_click")


async def test_a_pointer_action_brings_a_background_app_forward_once_and_says_so():
    w = world()
    w.fake.change("save", frame=(10, 10, 20, 10))
    w.fake.activate(w.term)
    async with session(w) as c:
        out = await hover(c, w)
    assert out.startswith("1. Done: double click Save. Brought Mail to the front.")
    assert activations(w, w.mail) == 1


async def test_a_pointer_action_in_an_app_already_in_front_activates_nothing():
    w = world()
    w.fake.change("save", frame=(10, 10, 20, 10))
    async with session(w) as c:
        out = await hover(c, w)
    assert out.startswith("1. Done: double click Save.") and "Brought" not in out
    assert activations(w, w.mail) == 0


async def test_an_app_that_does_not_come_forward_gets_nothing_sent():
    w = world()
    w.fake.change("save", frame=(10, 10, 20, 10))
    w.fake.activate(w.term)
    w.fake.stuck.add(w.mail)
    async with session(w) as c:
        out = await hover(c, w)
    assert (
        out == "1. Not sent: Mail did not come to the front." and w.fake.log[-1].name == "activate"
    )
    assert not [x for x in w.fake.log if x.name == "pointer"]


async def test_a_press_never_changes_which_app_is_in_front():
    w = world()
    w.fake.activate(w.term)
    async with session(w) as c:
        e = await call(c, "ax_read", find="Save")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out.startswith("1. Done: press Save.") and activations(w, w.mail) == 0


async def test_typing_into_a_browser_brings_it_forward_but_into_a_native_app_does_not():
    w, pid = browser_world(asleep=False)
    w.fake.activate(w.term)
    async with session(w) as c:
        e = await call(c, "ax_read", find="Web name", app="Page")
        web = await call(c, "ax_act", ref=ref_of(e, "Web name"), action="type", text="hi")
        n = await call(c, "ax_read", find="Subject", app="Mail")
        native = await call(c, "ax_act", ref=ref_of(n, "Subject"), action="type", text="hi")
    assert "Brought Page to the front." in web and activations(w, pid) == 1
    assert "Brought" not in native and activations(w, w.mail) == 0


async def test_typing_into_an_app_that_reports_no_focus_behind_brings_it_forward_first():
    w, _pid = browser_world(asleep=False)
    w.fake.activate(w.term)
    w.fake.no_focus_behind.add(w.mail)  # an app behind may report no focused element at all
    async with session(w) as c:
        n = await call(c, "ax_read", find="Subject", app="Mail")
        typed = await call(c, "ax_act", ref=ref_of(n, "Subject"), action="type", text="hi")
    assert typed.startswith("1. Done: type into Subject. Brought Mail to the front."), typed
    assert activations(w, w.mail) == 1 and w.fake.count("type") == 1


async def test_a_key_in_a_browser_brings_it_forward_but_not_in_a_native_app():
    w, pid = browser_world(asleep=False)
    w.fake.chromium.add(w.mail)
    w.fake.activate(w.term)
    async with session(w) as c:
        out = await call(c, "ax_key", combo="cmd+s")
    assert out.startswith("Done: key cmd+s. Brought Mail to the front.")
    assert activations(w, w.mail) == 1
    w2 = world()
    w2.fake.activate(w2.term)
    async with session(w2) as c:
        out2 = await call(c, "ax_key", combo="cmd+s")
    assert out2.startswith("Done: key cmd+s.") and "Brought" not in out2
    assert activations(w2, w2.mail) == 0


# D3: honest no-change replies


async def test_no_change_in_an_app_behind_other_windows_says_so():
    w = world()
    w.fake.activate(w.term)
    async with session(w) as c:
        e = await call(c, "ax_read", find="Save")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out == (
        "1. Done: press Save.\nNo change seen. Mail is behind other windows, so a page there may "
        "not have updated yet. Read again, or bring it forward with ax_open."
    )


async def test_no_change_in_the_front_app_still_says_no_visible_change():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", find="Save")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out.endswith("No visible change.")


# D4: ax_open on a running app


async def test_opening_a_running_app_by_name_brings_it_forward_and_reads_it():
    w = world()
    w.fake.activate(w.term)
    async with session(w) as c:
        out = await call(c, "ax_open", target="Mail")
    assert out.startswith('Done: opened Mail.\n<window app="Mail"')
    assert w.fake.front_pid == w.mail and activations(w, w.mail) == 1
