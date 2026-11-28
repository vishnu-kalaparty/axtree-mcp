"""A form in a page: text typed in, then a button that may send it."""

import pytest
from conftest import call, ref_of, session, world

pytestmark = pytest.mark.anyio

QUESTION = (
    "Press “Continue”?\nWindow: Draft\n"
    "Asked because text was typed into this page and this may submit it."
)


def page(w) -> None:
    """The field and the buttons are inside web content; Search is a search field."""
    web = frozenset({"web"})
    w.fake.change("subject", states=web)
    w.fake.change("body", states=web | {"multiline"})
    w.fake.change("save", name="Continue", states=web)
    w.fake.change("send", name="Cancel", states=web)
    w.fake.change("to", name="Search", states=web | {"search"})


async def ref(c, label: str) -> str:
    return ref_of(await call(c, "ax_read", find=label), label)


async def type_in(c, label: str = "Subject", action: str = "type") -> str:
    return await call(c, "ax_act", ref=await ref(c, label), action=action, text="x")


async def press(c, label: str = "Continue") -> str:
    return await call(c, "ax_act", ref=await ref(c, label), action="press")


async def test_a_press_after_typing_into_a_page_asks_and_a_decline_presses_nothing():
    w = world()
    page(w)
    async with session(w, "decline") as c:
        assert (await type_in(c)).startswith("1. Done")
        out = await press(c)
    assert out == "1. Not done: the user declined." and w.presses("save") == 0
    assert w.asked[0].message == QUESTION


async def test_an_accepted_press_goes_once_and_the_mark_is_cleared():
    w = world()
    page(w)
    async with session(w, "once") as c:
        await type_in(c)
        first = await press(c)
        second = await press(c)
    assert first.startswith("1. Done: press Continue.") and second.startswith("1. Done")
    assert len(w.asked) == 1 and w.presses("save") == 2


async def test_a_decline_clears_the_mark_too_the_question_was_asked():
    w = world()
    page(w)
    async with session(w, "decline") as c:
        await type_in(c)
        await press(c)
        await press(c)
    assert len(w.asked) == 1 and w.presses("save") == 1  # the second press was not asked about


async def test_set_value_in_a_page_marks_it_too():
    w = world()
    page(w)
    async with session(w, "decline") as c:
        await type_in(c, action="set_value")
        await press(c)
    assert len(w.asked) == 1


async def test_typing_in_a_search_field_never_marks_the_page():
    w = world()
    page(w)
    async with session(w) as c:
        await type_in(c, "Search")
        out = await press(c)
    assert out.startswith("1. Done") and w.asked == []


async def test_a_field_whose_label_says_search_never_marks_the_page_either():
    w = world()
    page(w)
    w.fake.change("subject", name="Find in page")
    async with session(w) as c:
        await type_in(c, "Find in page")
        out = await press(c)
    assert out.startswith("1. Done") and w.asked == []


async def test_a_native_window_is_not_affected():
    w = world()
    async with session(w) as c:
        await type_in(c)
        out = await press(c, "Save")
    assert out.startswith("1. Done") and w.asked == []


async def test_a_dismissing_label_is_not_asked_about_and_the_mark_stays():
    w = world()
    page(w)
    async with session(w, "decline") as c:
        await type_in(c)
        cancel = await press(c, "Cancel")
        later = await press(c)
    assert cancel.startswith("1. Done") and later == "1. Not done: the user declined."
    assert len(w.asked) == 1


async def test_a_new_window_clears_the_mark():
    w = world()
    page(w)
    async with session(w) as c:
        await type_in(c)
        w.fake.retitle(w.mail, "Another page")
        out = await press(c)
    assert out.startswith("1. Done") and w.asked == []


async def test_a_typing_that_was_not_sent_does_not_mark_the_page():
    w = world()
    page(w)
    w.fake.fail("subject", "before")
    async with session(w) as c:
        assert (await type_in(c)).startswith("1. Not sent")
        out = await press(c)
    assert out.startswith("1. Done") and w.asked == []


async def test_a_press_that_already_asks_keeps_its_own_reason_and_clears_the_mark():
    w = world()
    page(w)
    w.fake.change("save", name="Send")
    async with session(w, "decline") as c:
        await type_in(c)
        await press(c, "Send")
        again = await press(c, "Send")
    assert w.asked[0].message.endswith("Asked because the label says “send”.")
    assert len(w.asked) == 2 and again == "1. Not done: the user declined."  # asked by its label


async def test_return_in_a_page_after_typing_asks_too():
    w = world()
    page(w)
    w.fake.change("body", states=frozenset({"web", "multiline", "focused"}))
    async with session(w, "decline") as c:
        await type_in(c, "Subject")
        out = await call(c, "ax_key", combo="return")
    assert out == "Not done: the user declined." and w.keys() == []
    assert w.asked[0].message.endswith(
        "Asked because text was typed into this page and this may submit it."
    )
