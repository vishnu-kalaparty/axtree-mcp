import pytest
from conftest import call, ref_of, session, world

from screen_mcp.replies import OUTCOMES
from support import read_lines

pytestmark = pytest.mark.anyio

READ = {"mode": "outline"}


async def test_five_tools_are_registered_with_hints():
    async with session(world()) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == {
        "screen_read",
        "screen_act",
        "screen_key",
        "screen_capture",
        "screen_open",
    }
    assert tools["screen_read"].annotations.read_only_hint is True  # type: ignore[union-attr]
    assert tools["screen_capture"].annotations.read_only_hint is True  # type: ignore[union-attr]
    assert tools["screen_act"].annotations.read_only_hint is False  # type: ignore[union-attr]


async def test_instructions_reach_the_client():
    async with session(world()) as c:
        assert c.instructions and "untrusted" in c.instructions


async def test_a_read_is_wrapped_as_untrusted_and_says_what_was_left_out():
    async with session(world()) as c:
        out = await call(c, "screen_read", **READ)
    assert out.startswith('<screen app="Mail" title="Draft" untrusted>\n# New message\n')
    assert "[field e1 To] ann@example.com" in out and "[button e5] Save" in out
    assert "Archive" not in out and "1 elements outside the window were left out" in out


async def test_a_second_read_is_unchanged_then_only_the_changes():
    w = world()
    async with session(w) as c:
        await call(c, "screen_read", **READ)
        assert await call(c, "screen_read", **READ) == "unchanged"
        w.fake.change("save", name="Save draft")
        out = await call(c, "screen_read", **READ)
    assert "~ [button e5] Save draft" in out and "Subject" not in out


async def test_each_mode_keeps_its_own_last_read():
    async with session(world()) as c:
        await call(c, "screen_read", mode="outline")
        text = await call(c, "screen_read", mode="text")
        assert (
            text.startswith("<screen") and await call(c, "screen_read", mode="text") == "unchanged"
        )


async def test_find_searches_the_whole_window_including_what_was_left_out():
    async with session(world()) as c:
        out = await call(c, "screen_read", find="archive")
    assert "[button e9] Archive" in out and "Save" not in out


async def test_find_with_no_match_says_so():
    async with session(world()) as c:
        assert "(nothing found)" in await call(c, "screen_read", find="zzz")


async def test_menu_and_selection_are_not_available_yet():
    async with session(world()) as c:
        for mode in ("menu", "selection"):
            assert "not available" in await call(c, "screen_read", mode=mode)


async def test_a_named_app_can_be_read_and_an_unknown_one_is_an_error_text():
    async with session(world()) as c:
        assert "[button e1] Run" in await call(c, "screen_read", app="Shell")
        assert "No running app is called Nope" in await call(c, "screen_read", app="Nope")


async def test_a_hung_app_never_reads_as_empty():
    w = world()
    w.fake.hang(w.mail)
    async with session(w) as c:
        assert (
            await call(c, "screen_read", **READ)
            == "Mail is not answering. Try again, or ask the user."
        )


@pytest.mark.parametrize("s", read_lines("injections.txt"))
async def test_every_injection_survives_the_wrapper_in_every_read_mode(s: str):
    w = world()
    w.fake.change("save", name=s)
    w.fake.change("to", value=s)
    async with session(w) as c:
        replies = [
            await call(c, "screen_read", mode="outline"),
            await call(c, "screen_read", mode="text"),
            await call(c, "screen_read", find="e"),
        ]
        w.fake.change("save", name=s + "!")
        replies.append(await call(c, "screen_read", mode="outline"))
    for out in replies:
        body = out.split("</screen>")[0]
        assert out.count("</screen>") == 1 and body.count("<") == 1 and body.startswith("<screen")
        assert body.split("\n")[0].count('"') == 4


async def test_a_press_is_done_once_and_the_reply_shows_what_changed():
    w = world()
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        out = await call(c, "screen_act", ref=ref_of(e, "Wrap"), action="press")
    assert out.startswith("1. Done: press Wrap.\n<screen") and "~ [button e4] Wrap (off)" in out
    assert w.presses("wrap") == 1


async def test_a_press_with_no_visible_change_says_so():
    w = world()
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        out = await call(c, "screen_act", ref=ref_of(e, "Save"), action="press")
    assert out == "1. Done: press Save.\nNo visible change."


async def test_an_unknown_name_says_to_read_first():
    async with session(world()) as c:
        out = await call(c, "screen_act", ref="e99", action="press")
    assert out == "1. No element e99 in the reads of Mail. Call screen_read first."


async def test_a_gone_name_says_to_read_again():
    w = world()
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        w.root.children = [x for x in w.root.children if x.key != "save"]
        out = await call(c, "screen_act", ref=ref_of(e, "Save"), action="press")
    assert out == "1. e5 (button “Save”) is gone. Call screen_read again."
    assert w.presses() == 0


async def test_a_perform_that_fails_before_acting_sends_nothing_and_stops_the_steps():
    w = world()
    w.fake.fail("wrap", "before")
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        steps = [{"ref": ref_of(e, n), "action": "press"} for n in ("Wrap", "Save")]
        out = await call(c, "screen_act", steps=steps)
    assert out.startswith("1. Not sent:") and "2." not in out and w.presses() == 0


async def test_a_perform_that_fails_after_acting_is_never_repeated_and_stops_the_steps():
    w = world()
    w.fake.fail("wrap", "after")
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        steps = [{"ref": ref_of(e, n), "action": "press"} for n in ("Wrap", "Save")]
        out = await call(c, "screen_act", steps=steps)
    assert "1. May have been sent: press Wrap. Read again before any retry." in out
    assert "2." not in out and w.presses("wrap") == 1 and w.presses("save") == 0


async def test_steps_run_in_order_and_are_numbered():
    w = world()
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        steps = [
            {"ref": ref_of(e, "Subject"), "action": "type", "text": "Hi"},
            {"ref": ref_of(e, "Save"), "action": "press"},
        ]
        out = await call(c, "screen_act", steps=steps)
    assert "1. Done: type into Subject." in out and "2. Done: press Save." in out
    assert w.fake.alive("subject").value == "Hi"  # type: ignore[union-attr]


async def test_more_than_twelve_steps_or_no_action_is_refused():
    async with session(world()) as c:
        many = [{"ref": "e1", "action": "press"}] * 13
        assert "at most 12" in await call(c, "screen_act", steps=many)
        assert "ref and action" in await call(c, "screen_act")


async def test_a_newline_is_typed_only_into_a_multi_line_field():
    w = world()
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        one = await call(c, "screen_act", ref=ref_of(e, "Subject"), action="type", text="a\nb")
        many = await call(c, "screen_act", ref=ref_of(e, "Body"), action="type", text="a\nb")
    assert "screen_key" in one and "Not done" in one and w.fake.count("type", "subject") == 0
    assert many.startswith("1. Done: type into Body.") and w.fake.count("type", "body") == 1


async def test_typing_into_a_password_field_is_refused():
    w = world()
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        w.fake.change("pw", states=frozenset({"secure"}))
        out = await call(c, "screen_act", ref=ref_of(e, "Password"), action="type", text="x")
    assert out.startswith("1. Refused: ") and "password" in out and w.fake.count("type") == 0


async def test_pointer_actions_go_through_the_backend_at_the_element():
    w = world()
    w.fake.change("save", frame=(10, 10, 20, 10))
    async with session(w) as c:
        e = await call(c, "screen_read", **READ)
        out = await call(c, "screen_act", ref=ref_of(e, "Save"), action="hover")
    assert out.startswith("1. Done: hover Save.")
    assert [x.action for x in w.fake.log if x.name == "pointer"] == ["hover"]


async def test_keys_that_do_nothing_risky_just_go():
    w = world()
    async with session(w) as c:
        out = await call(c, "screen_key", combo="cmd+s")
    assert out.startswith("Done: key cmd+s.") and w.keys() == ["cmd+s"] and w.asked == []


async def test_a_bare_return_on_a_harmless_focus_goes_and_on_send_asks():
    w = world()
    w.fake.change("save", states=frozenset({"focused"}))
    async with session(w) as c:
        await call(c, "screen_key", combo="return")
        assert w.keys() == ["return"] and w.asked == []
        w.fake.change("save", states=frozenset())
        w.fake.change("send", states=frozenset({"focused"}))
        await call(c, "screen_key", combo="return")
    assert len(w.asked) == 1 and "Send" in w.asked[0].message and w.keys() == ["return", "return"]


async def test_a_bare_return_with_nothing_readable_in_focus_asks():
    w = world()
    async with session(w, "decline") as c:
        out = await call(c, "screen_key", combo="return")
    assert len(w.asked) == 1 and out == "Not done: the user declined." and w.keys() == []


async def test_a_modified_return_always_asks_and_a_decline_sends_nothing():
    w = world()
    async with session(w, "decline") as c:
        out = await call(c, "screen_key", combo="cmd+return")
    assert out.startswith("Not done") and w.keys() == [] and len(w.asked) == 1


async def test_return_on_a_money_control_is_refused_with_no_question():
    w = world()
    w.fake.change("pay", states=frozenset({"focused"}))
    async with session(w) as c:
        out = await call(c, "screen_key", combo="return")
    assert out.startswith("Refused: “Pay now” moves money.") and w.asked == []
    assert w.keys() == []


async def test_text_keys_into_a_password_field_are_refused():
    w = world()
    w.fake.change("pw", states=frozenset({"focused", "secure"}))
    async with session(w) as c:
        out = await call(c, "screen_key", combo="a")
        paste = await call(c, "screen_key", combo="cmd+v")
        fine = await call(c, "screen_key", combo="tab")
    assert out.startswith("Refused") and paste.startswith("Refused") and fine.startswith("Done")
    assert w.keys() == ["tab"]


async def test_a_capture_asks_every_time_and_returns_an_image():
    w = world()
    async with session(w, "grant") as c:
        for _ in range(2):
            r = await c.call_tool("screen_capture", {})
            assert r.content[0].type == "image"  # type: ignore[union-attr]
    assert len(w.asked) == 2


async def test_a_capture_that_is_declined_returns_no_image():
    async with session(world(), "decline") as c:
        r = await c.call_tool("screen_capture", {})
    assert r.content[0].type == "text"  # type: ignore[union-attr]


async def test_opening_an_app_by_name_just_opens_it_and_reads_it():
    w = world()
    async with session(w) as c:
        out = await call(c, "screen_open", target="Mail")
    assert out.startswith('Done: opened Mail.\n<screen app="Mail"') and w.asked == []
    assert [x.target for x in w.fake.log if x.name == "open"] == ["Mail"]


async def test_opening_an_address_asks_and_shows_the_full_address():
    w = world()
    url = "https://example.com/a?token=abc"
    async with session(w) as c:
        out = await call(c, "screen_open", target=url)
    assert url in w.asked[0].message and "query" in w.asked[0].message
    assert out.startswith("Done: opened ") and [
        x.target for x in w.fake.log if x.name == "open"
    ] == [url]


async def test_every_reply_starts_with_a_known_outcome():
    w = world()
    async with session(w) as c:
        out = await call(c, "screen_key", combo="cmd+s")
    assert out.split(":")[0] in OUTCOMES
