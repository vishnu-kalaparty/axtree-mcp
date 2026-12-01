"""How a question is built and closed, and what a key or a step does when something goes wrong."""

import pytest
from conftest import btn, call, field_, ref_of, session, world

from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from axtree_mcp.policy import Policy

pytestmark = pytest.mark.anyio

ONCE = ["once"]


async def press(c, label: str) -> str:
    e = await call(c, "ax_read", find=label)
    return await call(c, "ax_act", ref=ref_of(e, label), action="press")


async def test_a_grant_is_never_offered_for_web_content():
    w = world()
    w.root.children.append(btn("Web send", "wsend", states=frozenset({"web"})))
    async with session(w) as c:
        await press(c, "Web send")
        await press(c, "Send")
    web, native = (q.requested_schema["properties"]["scope"]["enum"] for q in w.asked)
    assert web == ONCE and len(native) == 2


async def test_a_grant_is_not_offered_for_a_key_in_a_page_either():
    w = world()
    w.fake.change("subject", states=frozenset({"focused", "web"}))
    async with session(w) as c:
        await call(c, "ax_key", combo="return")
    assert w.asked[0].requested_schema["properties"]["scope"]["enum"] == ONCE


async def test_an_address_is_asked_about_whole_on_a_line_of_its_own():
    w = world()
    target = "https://example.com/?q=" + "a" * 300
    async with session(w) as c:
        await call(c, "ax_open", target=target)
    assert f"Address: {target}" in w.asked[0].message.splitlines()


async def test_a_question_that_ends_early_on_the_answer_leg_is_closed():
    w = world(Policy(quiet_when_running="test.player"), with_player=True)

    def remove(world_, _params):
        world_.root.children = [x for x in world_.root.children if x.key != "send"]
        return "once"

    async with session(w, remove) as c:
        assert "is gone" in await press(c, "Send")
    w.timer.fire()  # the late timer must not bring the host forward for a closed question
    assert w.activations() == []


async def test_a_key_question_that_ends_early_is_closed_too():
    w = world(Policy(quiet_when_running="test.player"), with_player=True)

    def quit_app(world_, _params):
        world_.fake.quit(world_.mail)
        return "once"

    async with session(w, quit_app) as c:
        assert "is gone" in await call(c, "ax_key", combo="cmd+return")
    w.timer.fire()
    assert w.activations() == []


async def test_a_press_that_errors_after_it_may_have_gone_out_is_not_a_tool_error():
    w = world()
    real = w.fake.perform

    def boom(key, action, text=None):
        if key == "save":
            raise RuntimeError("the app broke")
        return real(key, action, text)

    w.fake.perform = boom  # type: ignore[method-assign]
    async with session(w) as c:
        e = await call(c, "ax_read", find="Wrap")
        s = await call(c, "ax_read", find="Save")
        out = await call(
            c,
            "ax_act",
            steps=[
                {"ref": ref_of(e, "Wrap"), "action": "press"},
                {"ref": ref_of(s, "Save"), "action": "press"},
            ],
        )
    lines = out.splitlines()
    assert lines[0].startswith("1. Done: press")
    assert lines[1].startswith("2. May have been sent: press") and "Read again" in lines[1]


async def test_the_label_comes_from_the_text_inside_a_control_with_no_name_of_its_own():
    w = world()
    inner = Element(Role.TEXT, "", value="Send message")
    w.root.children.append(Element(Role.BUTTON, "", children=[inner], actions=("press",), key="k"))
    async with session(w) as c:
        await press(c, "Send message")
    assert w.asked[0].message.startswith("Press “Send message” in Mail?")


async def test_a_paste_is_not_used_when_the_window_changed_while_the_user_decided():
    w = world()
    w.fake.change("subject", states=frozenset({"focused"}))

    def retitle(world_, _params):
        world_.fake.retitle(world_.mail, "Another draft")
        return "once"

    async with session(w, retitle) as c:
        out = await call(c, "ax_key", combo="cmd+v")
    assert out == "Not done: the control changed while the user was deciding. Read again."
    assert w.keys() == []


async def test_return_in_an_address_bar_that_holds_another_scheme_is_not_sent():
    w = world()
    w.root.children.append(field_("Address", "bar", value="file:///etc/passwd"))
    w.fake.change("bar", states=frozenset({"focused", "search"}))
    async with session(w) as c:
        out = await call(c, "ax_key", combo="return")
    assert out == "Not sent: only http and https addresses can be opened." and w.keys() == []
    assert w.asked == []


async def test_inside_a_dialog_space_is_rated_by_the_dialog_words():
    w = world()
    w.fake.change("subject", states=frozenset({"focused"}), context="Delete every draft?")
    async with session(w) as c:
        await call(c, "ax_key", combo="space")
        assert len(w.asked) == 1 and "dialog" in w.asked[0].message
        w.fake.change("subject", context="")
        await call(c, "ax_key", combo="space")
    assert len(w.asked) == 1  # outside a dialog, a field's Space is routine


async def test_a_key_goes_to_the_app_named():
    w = world()
    async with session(w) as c:
        await call(c, "ax_key", combo="cmd+s", app="Shell")
    assert [c.target for c in w.fake.log if c.name == "press_keys"] == [w.term]


async def test_a_capture_takes_the_window_the_question_named():
    w = world()
    async with session(w) as c:
        await c.call_tool("ax_capture", {})
    assert [(c.target, c.action) for c in w.fake.log if c.name == "capture"] == [(w.mail, "Draft")]
