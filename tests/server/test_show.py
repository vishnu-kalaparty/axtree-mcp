"""The highlight: show rings an element and sends nothing; refusals ring it on their own."""

import pytest
from conftest import call, ref_of, session, world

from axtree_mcp.policy import Policy
from support import every_async

pytestmark = pytest.mark.anyio

FRAME = (10.0, 20.0, 80.0, 24.0)


def framed(w) -> None:
    for key in ("save", "send", "pay", "wrap", "pw", "subject"):
        w.fake.change(key, frame=FRAME)


async def ref(c, label: str) -> str:
    return ref_of(await call(c, "ax_read", find=label), label)


async def test_show_rings_the_element_and_sends_no_input_at_all():
    w = world()
    framed(w)
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="show")
    assert out == "1. Done: show Save. It is ringed on screen."
    assert w.fake.highlights == [(FRAME, 3.0)]
    assert [x for x in w.fake.log if x.name in ("perform", "press_keys", "pointer")] == []
    assert w.asked == [] and w.fake.reads == 1  # nothing to read again: nothing changed


async def _show_is_never_rated_and_never_asks(label: str):
    w = world()
    framed(w)
    async with session(w, "decline") as c:
        out = await call(c, "ax_act", ref=await ref(c, label), action="show")
    assert out == f"1. Done: show {label}. It is ringed on screen."
    assert w.asked == [] and len(w.fake.highlights) == 1


async def test_show_is_never_rated_and_never_asks():
    await every_async("label", ["Pay now", "Send"], _show_is_never_rated_and_never_asks)


async def test_a_ring_that_could_not_be_drawn_is_said_and_nothing_else_fails():
    w = world()
    framed(w)
    w.fake.highlight_ok = False
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="show")
    assert out == "1. Done: show Save. The ring could not be drawn."


async def test_an_element_with_no_position_cannot_be_ringed():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="show")
    assert out == "1. Not sent: the element has no position to ring." and w.fake.highlights == []


async def test_show_in_steps_and_a_press_after_it():
    w = world()
    framed(w)
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        steps = [
            {"ref": ref_of(e, "Save"), "action": "show"},
            {"ref": ref_of(e, "Wrap"), "action": "press"},
        ]
        out = await call(c, "ax_act", steps=steps)
    assert out.startswith("1. Done: show Save. It is ringed on screen.\n2. Done: press Wrap.")
    assert w.presses("wrap") == 1


# the server rings by itself when it hands a step to the user


async def test_a_money_refusal_rings_the_control_once():
    w = world()
    framed(w)
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Pay now"), action="press")
    assert out.startswith("1. Refused: “Pay now” moves money.")
    assert out.endswith(" It is ringed on screen.") and w.fake.highlights == [(FRAME, 3.0)]


async def test_a_password_field_refusal_rings_it():
    w = world()
    framed(w)
    async with session(w) as c:
        ref_ = await ref(c, "Password")
        w.fake.change("pw", states=frozenset({"secure"}))
        out = await call(c, "ax_act", ref=ref_, action="type", text="x")
    assert out == (
        "1. Refused: this is a password field, and the user types it. It is ringed on screen."
    )
    assert len(w.fake.highlights) == 1


async def test_a_press_that_could_not_be_asked_rings_the_control():
    w = world()
    framed(w)
    async with session(w, None) as c:  # a client that cannot show the question
        out = await call(c, "ax_act", ref=await ref(c, "Send"), action="press")
    assert "cannot show the question" in out and out.endswith(" It is ringed on screen.")
    assert len(w.fake.highlights) == 1 and w.presses() == 0


async def test_a_refusal_with_a_helper_that_fails_is_still_a_refusal():
    w = world()
    framed(w)
    w.fake.highlight_ok = False
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Pay now"), action="press")
    assert out.startswith("1. Refused: “Pay now” moves money.") and "ringed" not in out


async def test_an_ordinary_question_does_not_ring_anything():
    w = world()
    framed(w)
    async with session(w, "decline") as c:
        await call(c, "ax_act", ref=await ref(c, "Send"), action="press")
    assert w.fake.highlights == []


async def test_a_key_refused_for_a_money_control_in_focus_rings_it():
    w = world()
    framed(w)
    w.fake.change("pay", states=frozenset({"focused"}))
    async with session(w) as c:
        out = await call(c, "ax_key", combo="return")
    assert out.startswith("Refused: “Pay now” moves money.") and "It is ringed on screen." in out
    assert len(w.fake.highlights) == 1


# read-only mode: ax_act is absent, so show is a tool of its own


async def test_read_only_mode_registers_a_small_show_tool_and_nothing_else_that_acts():
    w = world(Policy(read_only=True))
    framed(w)
    async with session(w) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        assert set(tools) == {"ax_read", "ax_capture", "ax_show"}
        assert tools["ax_show"].annotations.read_only_hint is True  # type: ignore[union-attr]
        out = await call(c, "ax_show", ref=await ref(c, "Save"))
    assert out == "Done: show Save. It is ringed on screen." and len(w.fake.highlights) == 1


async def test_ax_show_is_not_registered_when_ax_act_is():
    w = world()
    async with session(w) as c:
        assert "ax_show" not in {t.name for t in (await c.list_tools()).tools}


async def test_a_ring_is_one_highlight_call_and_changes_nothing_else():
    w = world()
    framed(w)
    async with session(w, "once") as c:
        before = w.fake.highlights[:]
        out = await call(c, "ax_act", ref=await ref(c, "Send"), action="show")
    assert before == [] and len(w.fake.highlights) == 1 and w.presses() == 0
    assert w.activations() == [] and out.endswith(" It is ringed on screen.")


# ring only what the user can see


async def test_a_visible_element_is_rung_at_once_and_nothing_comes_forward():
    w = world()
    framed(w)
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="show")
    assert out.endswith(" It is ringed on screen.") and len(w.fake.highlights) == 1
    assert w.activations() == []


async def test_a_covered_element_is_shown_after_its_app_is_brought_forward():
    w = world()
    framed(w)
    w.fake.activate(w.term)
    w.fake.behind["save"] = w.mail
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="show")
    assert out.endswith(" It is ringed on screen.") and len(w.fake.highlights) == 1
    assert w.fake.front_pid == w.mail


async def test_a_covered_element_that_stays_covered_is_not_rung_and_says_so():
    w = world()
    framed(w)
    w.fake.activate(w.term)
    w.fake.stuck.add(w.mail)
    w.fake.behind["save"] = w.mail
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Save"), action="show")
    assert out == "1. Not shown: Save is not visible on screen." and w.fake.highlights == []


async def test_a_refusal_for_a_covered_control_does_not_bring_anything_forward_or_ring():
    w = world()
    framed(w)
    w.fake.activate(w.term)
    w.fake.behind["pay"] = w.mail
    before = len(w.activations())
    async with session(w) as c:
        out = await call(c, "ax_act", ref=await ref(c, "Pay now"), action="press")
    assert out.startswith("1. Refused: “Pay now” moves money.")
    assert out.endswith(" It is behind other windows.") and w.fake.highlights == []
    assert len(w.activations()) == before and w.fake.front_pid == w.term
