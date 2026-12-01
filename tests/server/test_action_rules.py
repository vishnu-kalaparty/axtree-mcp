"""What a press, a drag, type and set_value may and may not be used for."""

import itertools

import pytest
from conftest import call, ref_of, session, world

from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from support import every_async

pytestmark = pytest.mark.anyio


async def ref(c, label: str) -> str:
    return ref_of(await call(c, "ax_read", find=label), label)


def pointer_calls(w) -> list:
    return [x for x in w.fake.log if x.name == "pointer"]


def frames(w) -> None:
    for i, key in enumerate(("save", "send", "pay", "wrap")):
        w.fake.change(key, frame=(i * 50, 0, 10, 10))


# the pointer is only a last resort


async def test_dragging_and_hovering_are_not_actions():
    w = world()
    async with session(w) as c:
        for action in ("hover", "drag_to", "drag_by"):
            r = await c.call_tool("ax_act", {"ref": "e1", "action": action})
            assert r.is_error, action
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert tools["ax_act"].input_schema["properties"]["action"]["anyOf"][0]["enum"] == [
        "press", "type", "focus", "set_value", "scroll_to", "right_click", "double_click", "show",
    ]  # fmt: skip
    assert "left to the user" in (tools["ax_act"].description or "")


async def test_a_double_click_uses_the_elements_own_open_action_when_it_has_one():
    w = world()
    w.fake.change("save", actions=("press", "double_click"))
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="double_click")
    assert out.startswith("1. Done: double click Save.") and pointer_calls(w) == []
    assert w.fake.count("double_click", "save") == 1


async def test_a_double_click_with_no_open_action_clicks_at_the_centre_when_nothing_covers_it():
    w = world()
    frames(w)
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="double_click")
    assert out.startswith("1. Done: double click Save.") and len(pointer_calls(w)) == 1


async def test_a_double_click_is_not_sent_when_something_else_is_at_the_spot():
    w = world()
    frames(w)
    w.fake.covered.add("save")
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="double_click")
    assert out == "1. Not sent: something else is at that spot now." and pointer_calls(w) == []


async def test_a_double_click_on_a_money_control_is_refused_before_any_click():
    w = world()
    frames(w)
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Pay now"), action="double_click")
    assert out.startswith("1. Refused: “Pay now” moves money.") and pointer_calls(w) == []


# H2: type goes only into a field


async def _type_on_a_control_that_is_not_a_field_is_not_sent(label: str):
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, label), action="type", text=" ")
    assert out.startswith("1. Not sent: type goes only into a text field")
    assert w.fake.count("type") == 0 and w.presses() == 0 and w.asked == []


async def test_type_on_a_control_that_is_not_a_field_is_not_sent():
    await every_async(
        "label", ["Save", "Wrap", "Send"], _type_on_a_control_that_is_not_a_field_is_not_sent
    )


async def test_type_on_a_link_is_not_sent():
    w = world()
    w.root.children.append(Element(Role.LINK, "Docs", actions=("press", "type"), key="link"))
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Docs"), action="type", text="x")
    assert out.startswith("1. Not sent: type goes only") and w.fake.count("type") == 0


# H3: control characters


async def _control_characters_are_not_typed_or_set(action: str, bad: str):
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Subject"), action=action, text=bad)
    assert out.startswith("1. Not ") and w.fake.count(action) == 0


async def test_control_characters_are_not_typed_or_set():
    bad = ["\r", "\x00", "a\x07b", "\x1b[201~", "\x7f", "\u0085", " ", " ", "\t", "hi\nthere"]
    await every_async(
        "action, bad",
        itertools.product(["type", "set_value"], bad),
        _control_characters_are_not_typed_or_set,
    )


async def test_a_newline_goes_into_a_multi_line_field_that_is_not_a_composer_only_when_typed():
    w = world()
    async with session(w) as c:
        body = await ref(c, "Body")
        typed = await call(c, "ax_act", ref=body, action="type", text="a\nb")
        set_ = await call(c, "ax_act", ref=body, action="set_value", text="a\nb")
    assert typed.startswith("1. Done: type into Body.")
    assert set_.startswith("1. Not sent:") and w.fake.count("set_value") == 0


async def test_ordinary_text_with_accents_and_emoji_goes():
    w = world()
    async with session(w) as c:
        out = await call(
            c, "ax_act", ref=await ref(c, "Subject"), action="type", text="Café \U0001f600"
        )
    assert out.startswith("1. Done: type into Subject.")


# H12: the text argument is capped


async def _text_above_4000_characters_is_refused(action: str):
    w = world()
    async with session(w) as c:
        ok = await call(c, "ax_act", ref=await ref(c, "Subject"), action=action, text="x" * 4000)
        big = await call(c, "ax_act", ref=await ref(c, "Subject"), action=action, text="x" * 4001)
    assert (
        ok.startswith("1. Done") and big == "1. Not sent: the text is longer than 4,000 characters."
    )


async def test_text_above_4000_characters_is_refused():
    await every_async("action", ["type", "set_value"], _text_above_4000_characters_is_refused)
