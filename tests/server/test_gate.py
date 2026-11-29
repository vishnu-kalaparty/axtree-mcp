import pytest
from conftest import call, ref_of, session, world
from mcp.shared.exceptions import MCPError
from mcp.types import ElicitResult, InputRequiredResult, InputResponses

from axtree_mcp.policy import Policy

pytestmark = pytest.mark.anyio

NO_CHANNEL = (
    "1. Not done: “Send” needs the user's confirmation and this client cannot show "
    "the question. Ask them to press it."
)


async def press(c, label: str, **more) -> str:
    e = await call(c, "ax_read", find=label)  # a search is never "unchanged"
    return await call(c, "ax_act", ref=ref_of(e, label), action="press", **more)


async def test_a_risky_press_with_a_client_that_cannot_ask_does_nothing():
    w = world()
    async with session(w, None) as c:
        assert await press(c, "Send") == NO_CHANNEL
    assert w.presses() == 0 and w.activations() == []


async def test_a_decline_does_nothing():
    w = world()
    async with session(w, "decline") as c:
        assert await press(c, "Send") == "1. Not done: the user declined."
    assert w.presses() == 0 and len(w.asked) == 1


CLOSED = "Not done: the question was closed without an answer. Ask the user to do this step."


async def test_a_closed_question_is_not_a_decline_and_rings_the_control():
    w = world()
    w.fake.change("send", frame=(10.0, 20.0, 80.0, 24.0))
    async with session(w, "cancel") as c:
        out = await press(c, "Send")
    assert out == f"1. {CLOSED} It is ringed on screen."
    assert w.presses() == 0 and len(w.asked) == 1 and len(w.fake.highlights) == 1


async def test_a_closed_question_for_a_key_rings_the_focus_and_sends_nothing():
    w = world()
    async with session(w, "cancel") as c:
        out = await call(c, "ax_key", combo="cmd+return")
    assert out.startswith(CLOSED) and w.keys() == []


async def test_an_accept_presses_exactly_once():
    w = world()
    async with session(w, "once") as c:
        out = await press(c, "Send")
    assert out.startswith("1. Done: press Send.") and w.presses("send") == 1
    assert len(w.asked) == 1


async def test_the_question_is_built_from_the_live_label():
    w = world()
    async with session(w, "once") as c:
        await press(c, "Send")
    q = w.asked[0]
    assert q.message == (
        "Press “Send” in Mail?\nWindow: Draft\nAsked because the label says “send”."
    )
    scope = q.requested_schema["properties"]["scope"]["enum"]
    assert scope == ["once", "for Mail until the server stops (no more questions in this app)"]


async def test_a_label_swapped_after_the_accept_presses_nothing():
    w = world()

    def swap(world_, _params):
        world_.fake.change("send", name="Next")  # a page swaps the label while the user decides
        return "once"

    async with session(w, swap) as c:
        out = await press(c, "Send")
    assert out == "1. Not done: the control changed while the user was deciding. Read again."
    assert w.presses() == 0


async def test_a_control_that_vanished_after_the_accept_presses_nothing():
    w = world()

    def remove(world_, _params):
        world_.root.children = [x for x in world_.root.children if x.key != "send"]
        return "once"

    async with session(w, remove) as c:
        out = await press(c, "Send")
    assert "is gone" in out and w.presses() == 0


async def test_a_money_label_is_refused_with_no_question_and_nothing_pressed():
    w = world()
    async with session(w, "once") as c:
        out = await press(c, "Pay now")
    assert out == (
        "1. Refused: “Pay now” moves money. Payments and trades stay with the user. "
        "Tell them where the button is."
    )
    assert w.asked == [] and w.presses() == 0


async def test_a_label_that_turns_into_money_while_the_user_decides_is_refused():
    w = world()

    def swap(world_, _params):
        world_.fake.change("send", name="Pay")
        return "once"

    async with session(w, swap) as c:
        out = await press(c, "Send")
    assert out.startswith("1. Refused: \u201cPay\u201d moves money") and w.presses() == 0


async def test_a_session_grant_skips_later_asks_in_that_app_only():
    w = world()
    async with session(w, "grant") as c:
        await press(c, "Send")
        assert len(w.asked) == 1
        await press(c, "Send")
        assert len(w.asked) == 1 and w.presses("send") == 2
        out = await press(c, "Pay now")  # a refusal is never skipped
    assert out.startswith("1. Refused") and w.presses("pay") == 0


async def test_a_grant_is_for_one_app_and_keys_follow_it():
    w = world()
    async with session(w, "grant") as c:
        await press(c, "Send")
        await call(c, "ax_key", combo="cmd+return")
    assert len(w.asked) == 1 and w.keys() == ["cmd+return"]


async def test_confirm_none_never_asks_but_still_refuses_money():
    w = world(Policy(confirm="none"))
    async with session(w, None) as c:
        sent = await press(c, "Send")
        paid = await press(c, "Pay now")
        keyed = await call(c, "ax_key", combo="cmd+return")
        shot = await c.call_tool("ax_capture", {})
    assert sent.startswith("1. Done") and w.presses("send") == 1
    assert paid.startswith("1. Refused") and w.presses("pay") == 0
    assert keyed.startswith("Done") and shot.content[0].type == "image"  # type: ignore[union-attr]
    assert w.asked == []


async def test_confirm_all_asks_before_every_action():
    w = world(Policy(confirm="all"))
    async with session(w, "once") as c:
        out = await press(c, "Save")
        key = await call(c, "ax_key", combo="cmd+s")
    assert out.startswith("1. Done: press Save.") and key.startswith("Done")
    assert len(w.asked) == 2 and "every action is confirmed" in w.asked[0].message


async def test_a_step_that_needs_an_answer_resumes_without_repeating_earlier_steps():
    w = world()
    async with session(w, "once") as c:
        e = await call(c, "ax_read", mode="outline")
        steps = [
            {"ref": ref_of(e, "Wrap"), "action": "press"},
            {"ref": ref_of(e, "Send"), "action": "press"},
            {"ref": ref_of(e, "Save"), "action": "press"},
        ]
        out = await call(c, "ax_act", steps=steps)
    assert [ln[:3] for ln in out.splitlines() if ln[:1].isdigit()] == ["1. ", "2. ", "3. "]
    assert w.presses("wrap") == 1 and w.presses("send") == 1 and w.presses("save") == 1


async def test_a_decline_in_the_middle_stops_the_steps():
    w = world()
    async with session(w, "decline") as c:
        e = await call(c, "ax_read", mode="outline")
        steps = [{"ref": ref_of(e, n), "action": "press"} for n in ("Wrap", "Send", "Save")]
        out = await call(c, "ax_act", steps=steps)
    assert "2. Not done: the user declined." in out and "3." not in out
    assert w.presses("wrap") == 1 and w.presses("send") == 0 and w.presses("save") == 0


async def test_an_older_client_is_asked_directly_and_the_rules_are_the_same():
    w = world()
    async with session(w, "once", mode="legacy") as c:
        assert (await press(c, "Send")).startswith("1. Done: press Send.")
    assert w.presses("send") == 1 and len(w.asked) == 1
    w2 = world()

    def swap(world_, _params):
        world_.fake.change("send", name="Next")
        return "once"

    async with session(w2, swap, mode="legacy") as c:
        assert "changed while the user was deciding" in await press(c, "Send")
    assert w2.presses() == 0


async def test_the_host_comes_forward_at_once_and_the_target_after_an_accept():
    w = world()
    async with session(w, "once") as c:
        await press(c, "Send")
    assert w.activations() == [w.term, w.mail]


async def test_a_decline_brings_the_host_but_does_not_send_the_user_back():
    w = world()
    async with session(w, "decline") as c:
        await press(c, "Send")
    assert w.activations() == [w.term]


async def test_the_host_is_held_back_while_the_quiet_app_runs_and_the_answer_cancels_the_timer():
    w = world(Policy(quiet_when_running="test.player"), with_player=True)
    seen = []

    def answer(world_, _params):
        seen.append(world_.activations())  # nothing was brought forward yet
        return "once"

    async with session(w, answer) as c:
        await press(c, "Send")
    w.timer.fire()  # too late: the answer cancelled it
    assert seen == [[]] and w.activations() == [] and w.presses("send") == 1


async def test_the_host_comes_forward_when_the_wait_ends_unanswered():
    w = world(Policy(quiet_when_running="test.player"), with_player=True)
    seen = []

    def answer(world_, _params):
        world_.timer.fire()  # twenty seconds pass with no answer
        seen.append(world_.activations())
        return "once"

    async with session(w, answer) as c:
        await press(c, "Send")
    assert seen == [[w.term]] and w.activations() == [w.term, w.mail]


async def test_the_quiet_app_not_running_means_the_host_comes_forward_at_once():
    w = world(Policy(quiet_when_running="test.player"))
    async with session(w, "once") as c:
        await press(c, "Send")
    assert w.activations() == [w.term, w.mail]


ACCEPT: InputResponses = {"ask": ElicitResult(action="accept", content={"scope": "once"})}


async def first_leg(c, **args):
    """The question, without the client's own retry loop, so a test can retry by hand."""
    r = await c.session.call_tool("ax_act", args, allow_input_required=True)
    assert isinstance(r, InputRequiredResult)
    return r


def text(result) -> str:
    return "\n".join(b.text for b in result.content if hasattr(b, "text"))


async def test_the_same_accepted_retry_sent_twice_presses_once():
    w = world()
    async with session(w) as c:
        ref = ref_of(await call(c, "ax_read", find="Send"), "Send")
        args = {"ref": ref, "action": "press"}
        asked = await first_leg(c, **args)
        replies = [
            text(
                await c.session.call_tool(
                    "ax_act", args, input_responses=ACCEPT, request_state=asked.request_state
                )
            )
            for _ in range(2)
        ]
    assert replies[0].startswith("1. Done: press Send.")
    assert "already answered" in replies[1] and w.presses("send") == 1


async def test_a_retry_for_a_question_this_run_never_asked_does_nothing():
    w = world()
    async with session(w) as c:
        ref = ref_of(await call(c, "ax_read", find="Send"), "Send")
        args = {"ref": ref, "action": "press"}
        asked = await first_leg(c, **args)
    w2 = world()  # a new run: its open questions are empty
    async with session(w2) as c:
        await call(c, "ax_read", find="Send")
        try:
            r = await c.session.call_tool(
                "ax_act", args, input_responses=ACCEPT, request_state=asked.request_state
            )
        except MCPError:
            r = None  # the sealed state does not verify under another run's key
    assert w2.presses() == 0 and (r is None or "Not done" in text(r))


async def test_a_retry_for_another_ref_with_the_same_label_presses_nothing():
    w = world()
    async with session(w) as c:
        lines = (await call(c, "ax_read", find="Send")).splitlines()
        first, second = (ref_of(ln, "Send") for ln in lines if "Send" in ln and "[" in ln)
        asked = await first_leg(c, ref=first, action="press")
        try:
            r = await c.session.call_tool(
                "ax_act",
                {"ref": second, "action": "press"},
                input_responses=ACCEPT,
                request_state=asked.request_state,
            )
        except MCPError:
            r = None  # the SDK binds the state to the arguments as well
    assert w.presses() == 0 and (r is None or "request changed" in text(r))


async def test_a_grant_belongs_to_the_process_not_the_name():
    from axtree_mcp.backends.base import App
    from axtree_mcp.state import State

    st = State(world().fake, Policy())
    old, again, other = (
        App(1, "Mail", "x", 10.0),
        App(1, "Mail", "x", 99.0),
        App(2, "Mail", "x", 10.0),
    )
    st.grant(old)
    assert st.is_granted(old) and not st.is_granted(again) and not st.is_granted(other)


async def test_a_question_is_answered_once_and_tokens_are_random():
    w = world()
    async with session(w) as c:
        ref = ref_of(await call(c, "ax_read", find="Send"), "Send")
        tokens = []
        for _ in range(2):
            asked = await first_leg(c, ref=ref, action="press")
            tokens.append(asked.request_state)
    assert tokens[0] != tokens[1] and w.presses() == 0


async def test_the_host_in_front_does_not_stop_a_read_of_the_app_used_last():
    w = world()
    w.fake.activate(w.term)
    async with session(w) as c:
        assert (await call(c, "ax_read", mode="outline")).startswith('<window app="Mail"')


async def test_an_app_that_quit_while_the_user_decided_gets_nothing_and_nothing_goes_elsewhere():
    w = world()

    def quit_app(world_, _params):
        world_.fake.quit(world_.mail)
        return "once"

    async with session(w, quit_app) as c:
        out = await call(c, "ax_key", combo="cmd+return")
    assert out == "Not done: the app asked about is gone. Read again."
    assert w.keys() == []  # not into the host app either


async def test_a_press_for_an_app_that_quit_is_not_sent():
    w = world()

    def quit_app(world_, _params):
        world_.fake.quit(world_.mail)
        return "once"

    async with session(w, quit_app) as c:
        out = await press(c, "Send")
    assert "no longer running" in out and w.presses() == 0


async def test_a_capture_for_an_app_that_quit_while_the_user_decided_takes_nothing():
    w = world()

    def quit_app(world_, _params):
        world_.fake.quit(world_.mail)
        return "once"

    async with session(w, quit_app) as c:
        r = await c.call_tool("ax_capture", {})
    assert r.content[0].type == "text"  # type: ignore[union-attr]
    assert "gone" in r.content[0].text  # type: ignore[union-attr]


async def test_an_answer_about_one_dialog_cannot_be_used_on_another_with_the_same_button():
    w = world()
    w.fake.change("save", name="OK", context="Delete 3 files?")

    def other_dialog(world_, _params):
        world_.fake.change("save", context="Delete every file on this disk?")  # same button
        return "once"

    async with session(w, other_dialog) as c:
        out = await press(c, "OK")
    assert out == "1. Not done: the control changed while the user was deciding. Read again."
    assert w.presses() == 0
