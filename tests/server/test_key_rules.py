"""What bare Delete, a single key and a paste may do, by what has focus."""

import pytest
from conftest import call, session, world

from support import every_async

pytestmark = pytest.mark.anyio

DELETE_REASON = "Asked because Delete on a selection may delete it."
KEY_REASON = "Asked because a single key can be a shortcut here."
PASTE_REASON = "Asked because the model cannot see what is on the clipboard."


def focus(w, key: str) -> None:
    w.fake.change(key, states=frozenset({*w.fake.alive(key).states, "focused"}))


async def _a_bare_delete_in_a_field_is_routine(name: str):
    w = world()
    focus(w, "subject")
    async with session(w) as c:
        out = await call(c, "ax_key", combo=name)
    assert out.startswith(f"Done: key {name}.") and w.asked == []


async def test_a_bare_delete_in_a_field_is_routine():
    await every_async(
        "name", ["delete", "backspace", "forwarddelete"], _a_bare_delete_in_a_field_is_routine
    )


async def _a_bare_delete_on_anything_else_asks(name: str):
    w = world()
    focus(w, "save")  # a button, as a list or a row would be
    async with session(w, "decline") as c:
        out = await call(c, "ax_key", combo=name)
    assert out == "Not done: the user declined." and w.keys() == []
    assert w.asked[0].message.endswith(DELETE_REASON)


async def test_a_bare_delete_on_anything_else_asks():
    await every_async(
        "name", ["delete", "backspace", "forwarddelete"], _a_bare_delete_on_anything_else_asks
    )


async def _a_bare_delete_with_no_readable_focus_asks(name: str):
    w = world()
    async with session(w, "decline") as c:
        await call(c, "ax_key", combo=name)
    assert w.asked[0].message.endswith(DELETE_REASON) and w.keys() == []


async def test_a_bare_delete_with_no_readable_focus_asks():
    await every_async("name", ["delete", "backspace"], _a_bare_delete_with_no_readable_focus_asks)


async def _a_single_key_outside_a_field_asks(combo: str):
    w = world()
    focus(w, "save")
    async with session(w, "decline") as c:
        await call(c, "ax_key", combo=combo)
    assert w.asked[0].message.endswith(KEY_REASON) and w.keys() == []


async def test_a_single_key_outside_a_field_asks():
    await every_async("combo", ["x", "X", "shift+x", "1", "/"], _a_single_key_outside_a_field_asks)


async def test_a_single_key_with_no_readable_focus_asks():
    w = world()
    async with session(w, "decline") as c:
        await call(c, "ax_key", combo="x")
    assert w.asked[0].message.endswith(KEY_REASON)


async def _a_single_key_in_a_field_is_just_typing(combo: str):
    w = world()
    focus(w, "subject")
    async with session(w) as c:
        out = await call(c, "ax_key", combo=combo)
    assert out.startswith("Done") and w.asked == []


async def test_a_single_key_in_a_field_is_just_typing():
    await every_async("combo", ["x", "shift+x"], _a_single_key_in_a_field_is_just_typing)


async def _other_keys_are_not_asked_about(combo: str):
    w = world()
    focus(w, "save")
    async with session(w) as c:
        out = await call(c, "ax_key", combo=combo)
    assert out.startswith("Done") and w.asked == []


async def test_other_keys_are_not_asked_about():
    await every_async(
        "combo",
        ["cmd+x", "ctrl+a", "opt+x", "tab", "escape", "cmd+s"],
        _other_keys_are_not_asked_about,
    )


async def test_a_paste_always_asks_and_names_the_focused_field():
    w = world()
    focus(w, "subject")
    async with session(w, "once") as c:
        out = await call(c, "ax_key", combo="cmd+v")
    assert out.startswith("Done: key cmd+v.") and w.keys() == ["cmd+v"]
    assert w.asked[0].message == (
        f"Paste the clipboard into “Subject”?\nWindow: Draft\n{PASTE_REASON}"
    )


async def test_a_paste_asks_every_time_even_after_the_user_allowed_the_app():
    w = world()
    focus(w, "subject")
    async with session(w, "grant") as c:
        await call(c, "ax_key", combo="cmd+v")
        await call(c, "ax_key", combo="cmd+v")
    assert len(w.asked) == 2 and w.keys() == ["cmd+v", "cmd+v"]


async def test_a_declined_paste_pastes_nothing_and_shows_nothing_of_the_clipboard():
    w = world()
    focus(w, "subject")
    async with session(w, "decline") as c:
        out = await call(c, "ax_key", combo="cmd+v")
    assert out == "Not done: the user declined." and w.keys() == []


async def test_a_paste_into_a_password_field_is_refused_with_no_question():
    w = world()
    w.fake.change("pw", states=frozenset({"focused", "secure"}))
    async with session(w) as c:
        out = await call(c, "ax_key", combo="cmd+v")
    assert out.startswith("Refused") and w.asked == []


async def test_a_menu_item_bound_to_a_plain_key_is_rated_too():
    w = world()
    focus(w, "subject")
    w.fake.bind("x", "Send")
    async with session(w, "decline") as c:
        await call(c, "ax_key", combo="x")
    assert w.asked[0].message.endswith("Asked because this shortcut is “Send” in the menu.")


async def test_a_money_item_bound_to_a_bare_key_is_refused():
    w = world()
    focus(w, "subject")
    w.fake.bind("return", "Pay now")
    async with session(w) as c:
        out = await call(c, "ax_key", combo="return")
    assert out.startswith("Refused: “Pay now” moves money.") and w.keys() == []
