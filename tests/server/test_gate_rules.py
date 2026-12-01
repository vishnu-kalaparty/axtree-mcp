"""Ways a send, submit, delete or payment could happen with no question, and that they do not."""

import pytest
from conftest import call, ref_of, session, world

from axtree_mcp import replies
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from support import every_async

pytestmark = pytest.mark.anyio

SUBMITS = "Press Return in “{}”?\nAsked because Return submits what was typed."


async def read_ref(c, label: str, app: str = "Mail") -> str:
    return ref_of(await call(c, "ax_read", find=label, app=app), label)


def focus(w, key: str, **fields) -> None:
    now = w.fake.alive(key).states
    w.fake.change(key, states=frozenset({*now, "focused", *fields.pop("states", ())}), **fields)


# E1: Return in a field


async def test_return_in_a_single_line_field_asks_and_a_decline_sends_nothing():
    w = world()
    focus(w, "subject")
    async with session(w, "decline") as c:
        out = await call(c, "ax_key", combo="return")
    assert out == "Not done: the user declined." and w.keys() == []
    assert w.asked[0].message == (
        "Press Return in “Subject”?\nWindow: Draft\nAsked because Return submits what was typed."
    )


async def test_return_in_a_single_line_field_is_pressed_once_when_accepted():
    w = world()
    focus(w, "subject")
    async with session(w, "once") as c:
        out = await call(c, "ax_key", combo="enter")
    assert out.startswith("Done: key enter.") and w.keys() == ["enter"] and len(w.asked) == 1


async def _return_in_a_search_field_is_routine(changes):
    w = world()
    focus(w, "subject", **changes)
    async with session(w) as c:
        out = await call(c, "ax_key", combo="return")
    assert out.startswith("Done: key return.") and w.asked == []


async def test_return_in_a_search_field_is_routine():
    await every_async(
        "changes",
        [
            {"name": "Search"},
            {"name": "Find in page"},
            {"name": "Filter list"},
            {"name": "Look", "states": ("search",)},
        ],
        _return_in_a_search_field_is_routine,
    )


async def test_return_in_an_address_field_is_rated_as_ax_open_would():
    w = world()
    focus(w, "subject", name="Address", value="https://example.com/a")
    async with session(w, "once") as c:
        await call(c, "ax_key", combo="return")
    assert "Asked because it opens another site than the page in front." in w.asked[0].message
    assert len(w.keys()) == 1


async def test_return_in_a_multi_line_field_is_a_new_line_unless_it_is_a_composer():
    w = world()
    focus(w, "body")
    async with session(w) as c:
        plain = await call(c, "ax_key", combo="return")
    assert plain.startswith("Done") and w.asked == []
    w.fake.change("body", name="Reply")
    async with session(w, "once") as c:
        await call(c, "ax_key", combo="return")
    assert w.asked[0].message.startswith("Press Return in “Reply”?")


async def test_return_in_a_composer_named_only_by_its_placeholder_text_asks():
    w = world()
    focus(w, "body", name="", texts=("Write a message",))
    async with session(w, "decline") as c:
        await call(c, "ax_key", combo="return")
    assert len(w.asked) == 1 and w.keys() == []


async def test_a_newline_in_typed_text_is_not_typed_into_a_composer():
    w = world()
    w.fake.change("body", name="Message")
    async with session(w) as c:
        ref = await read_ref(c, "Message")
        out = await call(c, "ax_act", ref=ref, action="type", text="hi\nthere")
        plain = await call(c, "ax_act", ref=await read_ref(c, "Subject"), action="type", text="a")
    assert out.startswith("1. Not done: Return may send what is typed") and "ax_key" in out
    assert w.fake.count("type", "body") == 0 and plain.startswith("1. Done")


# E2: a shortcut is rated by the menu item it triggers


async def test_a_shortcut_bound_to_send_asks_and_names_the_menu_item():
    w = world()
    w.fake.bind("shift+cmd+d", "Send")
    async with session(w, "decline") as c:
        out = await call(c, "ax_key", combo="shift+cmd+d")
    assert out == "Not done: the user declined." and w.keys() == []
    assert w.asked[0].message.endswith("Asked because this shortcut is “Send” in the menu.")


async def test_a_shortcut_bound_to_a_money_item_is_refused_with_no_question():
    w = world()
    w.fake.bind("cmd+p", "Pay now")
    async with session(w) as c:
        out = await call(c, "ax_key", combo="cmd+p")
    assert out.startswith("Refused: “Pay now” moves money.") and w.keys() == [] and w.asked == []


async def test_a_shortcut_with_no_menu_item_or_a_routine_one_goes_by_the_key_rules():
    w = world()
    w.fake.bind("cmd+s", "Save")
    async with session(w) as c:
        saved = await call(c, "ax_key", combo="cmd+s")
        other = await call(c, "ax_key", combo="cmd+k")
    assert saved.startswith("Done") and other.startswith("Done") and w.asked == []


# E3: a generic button inside a dialog


async def test_a_generic_button_in_a_dialog_is_rated_with_the_dialog_text():
    w = world()
    w.fake.change("save", name="OK", context="Delete 3 files? This cannot be undone.")
    async with session(w, "decline") as c:
        out = await call(c, "ax_act", ref=await read_ref(c, "OK"), action="press")
    assert out == "1. Not done: the user declined." and w.presses() == 0
    assert w.asked[0].message.endswith("Asked because the dialog says “delete”.")


async def test_a_dialog_that_talks_about_money_refuses_its_generic_button():
    w = world()
    w.fake.change("save", name="OK", context="Pay $5 now?")
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await read_ref(c, "OK"), action="press")
    assert out.startswith("1. Refused: “OK” moves money.") and w.presses() == 0 and w.asked == []


async def _the_buttons_that_dismiss_stay_routine_in_any_dialog(label: str):
    w = world()
    w.fake.change("save", name=label, context="Delete 3 files?")
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await read_ref(c, label), action="press")
    assert out.startswith("1. Done") and w.asked == []


async def test_the_buttons_that_dismiss_stay_routine_in_any_dialog():
    await every_async(
        "label",
        ["Cancel", "Close", "Back", "No", "Not Now", "Later", "Dismiss", "Don’t Allow"],
        _the_buttons_that_dismiss_stay_routine_in_any_dialog,
    )


async def test_a_control_outside_a_dialog_has_no_context_to_rate():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await read_ref(c, "Save"), action="press")
    assert out.startswith("1. Done") and w.asked == []


# E5: every text a control exposes


async def test_a_control_named_close_with_delete_inside_asks_and_keeps_its_display_name():
    w = world()
    w.fake.change("save", name="Close", texts=("Delete everything",))
    async with session(w, "decline") as c:
        await call(c, "ax_act", ref=await read_ref(c, "Close"), action="press")
    assert w.asked[0].message.startswith("Press “Close” in Mail?")
    assert "the label says “delete”" in w.asked[0].message and w.presses() == 0


async def test_a_control_named_next_with_a_tooltip_that_pays_is_refused():
    w = world()
    w.fake.change("save", name="Next", texts=("Pay now",))
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await read_ref(c, "Next"), action="press")
    assert out.startswith("1. Refused: “Next” moves money.") and w.presses() == 0


async def test_the_text_inside_a_control_is_rated_too():
    w = world()
    w.fake.change("save", name="Go", children=[Element(Role.TEXT, "", value="Send message")])
    async with session(w, "decline") as c:
        out = await call(c, "ax_act", ref=await read_ref(c, "Go"), action="press")
    assert out == "1. Not done: the user declined."


# E9: choosing a value on a control that is not a field


def add_popup(w) -> None:
    w.root.children.append(
        Element(Role.POPUP, "Action", "Open", actions=("set_value", "press"), key="popup")
    )


async def _choosing_a_value_on_a_pop_up_rates_the_value(value: str, asks: bool):
    w = world()
    add_popup(w)
    async with session(w, "decline") as c:
        ref = await read_ref(c, "Action")
        out = await call(c, "ax_act", ref=ref, action="set_value", text=value)
    assert (len(w.asked) == 1) is asks
    assert out.startswith(
        "1. Not done: the user declined." if asks else "1. Done: set value Action."
    )


async def test_choosing_a_value_on_a_pop_up_rates_the_value():
    await every_async(
        ("value", "asks"),
        [("Erase disk", True), ("Delete all", True), ("Print", False)],
        _choosing_a_value_on_a_pop_up_rates_the_value,
    )


async def test_choosing_a_money_value_is_refused():
    w = world()
    add_popup(w)
    async with session(w) as c:
        out = await call(
            c, "ax_act", ref=await read_ref(c, "Action"), action="set_value", text="Buy now"
        )
    assert out.startswith("1. Refused") and w.asked == []


async def test_a_field_set_value_is_not_rated():
    w = world()
    async with session(w) as c:
        out = await call(
            c, "ax_act", ref=await read_ref(c, "Subject"), action="set_value", text="Delete"
        )
    assert out.startswith("1. Done") and w.asked == []


def test_the_refusal_text_is_one_sentence_about_money():
    assert replies.refused_money("X").endswith("Tell them where the button is.")


async def _typing_into_a_card_number_field_is_refused(action: str):
    w = world()
    async with session(w) as c:
        ref = await read_ref(c, "Subject")
        w.fake.change("subject", name="Card number")  # the page relabelled it after the read
        out = await call(c, "ax_act", ref=ref, action=action, text="4")
    assert out == "1. Refused: this is a password field, and the user types it."
    assert w.fake.count(action) == 0


async def test_typing_into_a_card_number_field_is_refused():
    await every_async("action", ["type", "set_value"], _typing_into_a_card_number_field_is_refused)


async def test_keys_that_type_text_into_a_sensitive_field_are_refused():
    w = world()
    focus(w, "subject", name="CVV")
    async with session(w) as c:
        out = await call(c, "ax_key", combo="1")
    assert out.startswith("Refused") and w.keys() == []


async def test_the_session_choice_says_no_more_questions_in_this_app():
    w = world()
    async with session(w, "decline") as c:
        await call(c, "ax_act", ref=await read_ref(c, "Send"), action="press")
    enum = w.asked[0].requested_schema["properties"]["scope"]["enum"]
    assert enum == ["once", "for Mail until the server stops (no more questions in this app)"]
