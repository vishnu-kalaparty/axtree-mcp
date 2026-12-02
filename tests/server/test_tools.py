import pytest
from conftest import call, mail_root, ref_of, session, world

from axtree_mcp.backends.base import NotAvailable
from axtree_mcp.backends.fake import FakeScreen
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from axtree_mcp.policy import Policy
from axtree_mcp.replies import OUTCOMES
from axtree_mcp.server import build
from support import every_async, read_lines

pytestmark = pytest.mark.anyio

READ = {"mode": "outline"}


async def test_five_tools_are_registered_with_hints():
    async with session(world()) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == {
        "ax_read",
        "ax_act",
        "ax_key",
        "ax_capture",
        "ax_open",
    }
    assert tools["ax_read"].annotations.read_only_hint is True  # type: ignore[union-attr]
    assert tools["ax_capture"].annotations.read_only_hint is True  # type: ignore[union-attr]
    assert tools["ax_act"].annotations.read_only_hint is False  # type: ignore[union-attr]


async def test_instructions_reach_the_client():
    async with session(world()) as c:
        assert c.instructions and "untrusted" in c.instructions


async def test_a_read_is_wrapped_as_untrusted_and_says_what_was_left_out():
    async with session(world()) as c:
        out = await call(c, "ax_read", **READ)
    assert out.startswith('<window app="Mail" title="Draft" untrusted>\n# New message\n')
    assert "[field e1 To] ann@example.com" in out and "[button e5] Save" in out
    assert "Archive" not in out and "1 elements outside the window were left out" in out


async def test_a_second_read_is_unchanged_then_only_the_changes():
    w = world()
    async with session(w) as c:
        await call(c, "ax_read", **READ)
        assert await call(c, "ax_read", **READ) == "unchanged: Mail, Draft"
        w.fake.change("save", name="Save draft")
        out = await call(c, "ax_read", **READ)
    assert "~ [button e5] Save draft" in out and "Subject" not in out


async def test_each_mode_keeps_its_own_last_read():
    async with session(world()) as c:
        await call(c, "ax_read", mode="outline")
        text = await call(c, "ax_read", mode="text")
        assert text.startswith("<window")
        assert await call(c, "ax_read", mode="text") == "unchanged: Mail, Draft"


async def test_find_searches_the_whole_window_including_what_was_left_out():
    async with session(world()) as c:
        out = await call(c, "ax_read", find="archive")
    assert "[button e9] Archive" in out and "Save" not in out


async def test_find_with_no_match_says_so():
    async with session(world()) as c:
        assert "(nothing found)" in await call(c, "ax_read", find="zzz")


def menu_bar() -> Element:
    def entry(name: str, key: str, *kids: Element) -> Element:
        return Element(Role.BUTTON, name, actions=("press",), key=key, children=list(kids))

    return Element(
        Role.OTHER,
        children=[
            entry(
                "File",
                "m-file",
                Element(
                    Role.OTHER, "", children=[entry("Save", "m-save"), entry("Pay now", "m-pay")]
                ),
            ),
            entry("Edit", "m-edit"),
        ],
    )


async def test_the_menu_lists_titles_and_with_find_the_matching_items_which_can_be_pressed():
    w = world()
    w.fake.menus[w.mail] = menu_bar()
    async with session(w, "once") as c:
        titles = await call(c, "ax_read", mode="menu")
        found = await call(c, "ax_read", mode="menu", find="save")
        out = await call(c, "ax_act", ref=ref_of(found, "Save"), action="press")
    assert titles.startswith('<window app="Mail" title="menu" untrusted>')
    assert "File" in titles and "Edit" in titles and "Save" not in titles
    assert "] Save" in found and "Pay now" not in found
    assert out.startswith("1. Done: press Save.") and w.fake.count("press", "m-save") == 1


async def test_a_menu_item_is_rated_by_its_label_like_any_control():
    w = world()
    w.fake.menus[w.mail] = menu_bar()
    async with session(w) as c:
        found = await call(c, "ax_read", mode="menu", find="pay")
        out = await call(c, "ax_act", ref=ref_of(found, "Pay now"), action="press")
    assert out.startswith("1. Refused: \u201cPay now\u201d moves money.")
    assert w.fake.count("press", "m-pay") == 0


async def test_a_hung_app_has_no_menu_to_read():
    w = world()
    w.fake.hang(w.mail)
    async with session(w) as c:
        assert "not answering" in await call(c, "ax_read", mode="menu")


async def test_the_selection_is_wrapped_as_untrusted_and_cut_at_4000_characters():
    w = world()
    w.fake.selected[w.mail] = "x" * 5000
    async with session(w) as c:
        out = await call(c, "ax_read", mode="selection")
    body = out.splitlines()
    assert (
        body[0] == '<window app="Mail" title="selection (cut)" untrusted>' and len(body[1]) == 4000
    )


async def test_nothing_selected_says_so():
    async with session(world()) as c:
        assert await call(c, "ax_read", mode="selection") == "Nothing is selected."


async def _a_selection_cannot_close_the_wrapper(s: str):
    w = world()
    w.fake.selected[w.mail] = s
    async with session(w) as c:
        out = await call(c, "ax_read", mode="selection")
    assert out.count("</window>") == 1 and out.endswith("</window>") and out.count("<") == 2


async def test_a_selection_cannot_close_the_wrapper():
    await every_async("s", read_lines("injections.txt"), _a_selection_cannot_close_the_wrapper)


async def test_a_named_app_can_be_read_and_an_unknown_one_is_an_error_text():
    async with session(world()) as c:
        assert "[button e1] Run" in await call(c, "ax_read", app="Shell")
        assert "No running app is called Nope" in await call(c, "ax_read", app="Nope")


async def test_a_hung_app_never_reads_as_empty():
    w = world()
    w.fake.hang(w.mail)
    async with session(w) as c:
        assert (
            await call(c, "ax_read", **READ) == "Mail is not answering. Try again, or ask the user."
        )


async def _every_injection_survives_the_wrapper_in_every_read_mode(s: str):
    w = world()
    w.fake.change("save", name=s)
    w.fake.change("to", value=s)
    async with session(w) as c:
        replies = [
            await call(c, "ax_read", mode="outline"),
            await call(c, "ax_read", mode="text"),
            await call(c, "ax_read", find="e"),
        ]
        w.fake.change("save", name=s + "!")
        replies.append(await call(c, "ax_read", mode="outline"))
    for out in replies:
        body = out.split("</window>")[0]
        assert out.count("</window>") == 1 and body.count("<") == 1 and body.startswith("<window")
        assert body.split("\n")[0].count('"') == 4


async def test_every_injection_survives_the_wrapper_in_every_read_mode():
    await every_async(
        "s", read_lines("injections.txt"), _every_injection_survives_the_wrapper_in_every_read_mode
    )


async def test_a_press_is_done_once_and_the_reply_shows_what_changed():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        out = await call(c, "ax_act", ref=ref_of(e, "Wrap"), action="press")
    assert out.startswith("1. Done: press Wrap.\n<window") and "~ [button e4] Wrap (off)" in out
    assert w.presses("wrap") == 1


async def test_a_press_with_no_visible_change_says_so():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out == "1. Done: press Save.\nNo visible change."


async def test_an_unknown_name_says_to_read_first():
    async with session(world()) as c:
        out = await call(c, "ax_act", ref="e99", action="press")
    assert out == "1. No element e99 in the reads of Mail. Call ax_read first."


async def test_a_gone_name_says_to_read_again():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        w.root.children = [x for x in w.root.children if x.key != "save"]
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out == "1. e5 (button “Save”) is gone. Call ax_read again."
    assert w.presses() == 0


async def test_a_perform_that_fails_before_acting_sends_nothing_and_stops_the_steps():
    w = world()
    w.fake.fail("wrap", "before")
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        steps = [{"ref": ref_of(e, n), "action": "press"} for n in ("Wrap", "Save")]
        out = await call(c, "ax_act", steps=steps)
    assert out.startswith("1. Not sent:") and "2." not in out and w.presses() == 0


async def test_a_perform_that_fails_after_acting_is_never_repeated_and_stops_the_steps():
    w = world()
    w.fake.fail("wrap", "after")
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        steps = [{"ref": ref_of(e, n), "action": "press"} for n in ("Wrap", "Save")]
        out = await call(c, "ax_act", steps=steps)
    assert "1. May have been sent: press Wrap. Read again before any retry." in out
    assert "2." not in out and w.presses("wrap") == 1 and w.presses("save") == 0


async def test_steps_run_in_order_and_are_numbered():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        steps = [
            {"ref": ref_of(e, "Subject"), "action": "type", "text": "Hi"},
            {"ref": ref_of(e, "Save"), "action": "press"},
        ]
        out = await call(c, "ax_act", steps=steps)
    assert "1. Done: type into Subject." in out and "2. Done: press Save." in out
    assert w.fake.alive("subject").value == "Hi"  # type: ignore[union-attr]


async def test_more_than_twelve_steps_or_no_action_is_refused():
    async with session(world()) as c:
        many = [{"ref": "e1", "action": "press"}] * 13
        assert "at most 12" in await call(c, "ax_act", steps=many)
        assert "ref and action" in await call(c, "ax_act")


async def test_a_newline_is_typed_only_into_a_multi_line_field():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        one = await call(c, "ax_act", ref=ref_of(e, "Subject"), action="type", text="a\nb")
        many = await call(c, "ax_act", ref=ref_of(e, "Body"), action="type", text="a\nb")
    assert "ax_key" in one and "Not done" in one and w.fake.count("type", "subject") == 0
    assert many.startswith("1. Done: type into Body.") and w.fake.count("type", "body") == 1


async def test_typing_into_a_password_field_is_refused():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        w.fake.change("pw", states=frozenset({"secure"}))
        out = await call(c, "ax_act", ref=ref_of(e, "Password"), action="type", text="x")
    assert out.startswith("1. Refused: ") and "password" in out and w.fake.count("type") == 0


async def test_a_double_click_with_no_open_action_uses_the_pointer_at_the_element():
    w = world()
    w.fake.change("save", frame=(10, 10, 20, 10))
    async with session(w) as c:
        e = await call(c, "ax_read", **READ)
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="double_click")
    assert out.startswith("1. Done: double click Save.")
    assert [x.action for x in w.fake.log if x.name == "pointer"] == ["double_click"]


async def test_keys_that_do_nothing_risky_just_go():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_key", combo="cmd+s")
    assert out.startswith("Done: key cmd+s.") and w.keys() == ["cmd+s"] and w.asked == []


async def test_a_bare_return_on_a_harmless_focus_goes_and_on_send_asks():
    w = world()
    w.fake.change("save", states=frozenset({"focused"}))
    async with session(w) as c:
        await call(c, "ax_key", combo="return")
        assert w.keys() == ["return"] and w.asked == []
        w.fake.change("save", states=frozenset())
        w.fake.change("send", states=frozenset({"focused"}))
        await call(c, "ax_key", combo="return")
    assert len(w.asked) == 1 and "Send" in w.asked[0].message and w.keys() == ["return", "return"]


async def test_a_bare_return_with_nothing_readable_in_focus_asks():
    w = world()
    async with session(w, "decline") as c:
        out = await call(c, "ax_key", combo="return")
    assert len(w.asked) == 1 and out == "Not done: the user declined." and w.keys() == []


async def test_a_modified_return_always_asks_and_a_decline_sends_nothing():
    w = world()
    async with session(w, "decline") as c:
        out = await call(c, "ax_key", combo="cmd+return")
    assert out.startswith("Not done") and w.keys() == [] and len(w.asked) == 1


async def test_return_on_a_money_control_is_refused_with_no_question():
    w = world()
    w.fake.change("pay", states=frozenset({"focused"}))
    async with session(w) as c:
        out = await call(c, "ax_key", combo="return")
    assert out.startswith("Refused: “Pay now” moves money.") and w.asked == []
    assert w.keys() == []


async def test_text_keys_into_a_password_field_are_refused():
    w = world()
    w.fake.change("pw", states=frozenset({"focused", "secure"}))
    async with session(w) as c:
        out = await call(c, "ax_key", combo="a")
        paste = await call(c, "ax_key", combo="cmd+v")
        fine = await call(c, "ax_key", combo="tab")
    assert out.startswith("Refused") and paste.startswith("Refused") and fine.startswith("Done")
    assert w.keys() == ["tab"]


async def test_a_capture_asks_every_time_and_returns_an_image():
    w = world()
    async with session(w, "grant") as c:
        for _ in range(2):
            r = await c.call_tool("ax_capture", {})
            assert r.content[0].type == "image"  # type: ignore[union-attr]
    assert len(w.asked) == 2


async def test_a_capture_that_is_declined_returns_no_image():
    async with session(world(), "decline") as c:
        r = await c.call_tool("ax_capture", {})
    assert r.content[0].type == "text"  # type: ignore[union-attr]


async def test_opening_an_app_by_name_just_opens_it_and_reads_it():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_open", target="Mail")
    assert out.startswith('Done: opened Mail.\n<window app="Mail"') and w.asked == []
    assert [x.target for x in w.fake.log if x.name == "open"] == ["Mail"]


async def test_opening_an_address_asks_and_shows_the_full_address():
    w = world()
    url = "https://example.com/a?token=abc"
    async with session(w) as c:
        out = await call(c, "ax_open", target=url)
    assert url in w.asked[0].message and "query" in w.asked[0].message
    assert out.startswith("Done: opened ") and [
        x.target for x in w.fake.log if x.name == "open"
    ] == [url]


async def test_every_reply_starts_with_a_known_outcome():
    w = world()
    async with session(w) as c:
        out = await call(c, "ax_key", combo="cmd+s")
    assert out.split(":")[0] in OUTCOMES


async def test_a_dialog_read_alone_says_the_window_behind_it_is_not_read():
    w = world()
    w.fake.dialog = "Save changes?"
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline")
    assert out.splitlines()[1] == "dialog: Save changes? (the window behind it is not read)"


async def test_a_read_that_hit_a_limit_says_so_and_counts_what_was_skipped():
    w = world()
    w.fake.truncated, w.fake.skipped = True, 40
    async with session(w) as c:
        out = await call(c, "ax_read", mode="outline")
    assert "the read stopped at its limits; 40 elements were not read." in out


async def test_a_change_made_with_no_notice_is_still_shown_once_it_appears():
    w = world()  # the change lands while the server is looking, as with an app that sends none
    w.server = build(
        w.fake, Policy(), w.timer, sleep=lambda _s: w.fake.change("save", name="Saved")
    )
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out.startswith("1. Done: press Save.") and "Saved" in out, out


async def test_a_right_click_is_a_menu_action_not_a_pointer_event():
    w = world()
    w.fake.change("save", actions=("press", "right_click"))
    async with session(w) as c:
        e = await call(c, "ax_read", find="Save")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="right_click")
    assert out.startswith("1. Done: right click Save.")
    assert w.fake.count("right_click", "save") == 1 and not [
        x for x in w.fake.log if x.name == "pointer"
    ]


async def test_a_backend_with_no_capture_says_so():
    class NoCapture(FakeScreen):
        def capture(self, pid: int, title: str = "") -> bytes:
            raise NotAvailable

    w = world()
    w.fake = NoCapture()
    w.fake.add_app("Mail", mail_root(), bundle_id="test.mail")
    w.fake.front_pid = 100
    w.server = build(w.fake, Policy(confirm="none"), w.timer)
    async with session(w, None) as c:
        assert "not available" in await call(c, "ax_capture")


async def test_a_capture_without_the_permission_says_which_app_and_which_setting():
    message = (
        "Capture needs the Screen Recording permission, which belongs to Shell: turn it on in "
        "System Settings, Privacy & Security, Screen Recording."
    )

    class NoPermission(FakeScreen):
        def capture(self, pid: int, title: str = "") -> bytes:
            raise NotAvailable(message)

    w = world()
    w.fake = NoPermission()
    w.fake.add_app("Mail", mail_root(), bundle_id="test.mail")
    w.fake.front_pid = 100
    w.server = build(w.fake, Policy(), w.timer)
    async with session(w, "once") as c:
        assert await call(c, "ax_capture") == message
    assert len(w.asked) == 1  # the user was asked first, as every time


async def test_only_web_addresses_can_be_opened():
    w = world()
    async with session(w) as c:
        for url in ("file:///etc/passwd", "javascript://alert(1)", "ssh://host/"):
            assert await call(c, "ax_open", target=url) == (
                "Not sent: only http and https addresses can be opened."
            )
    assert [x for x in w.fake.log if x.name == "open"] == [] and w.asked == []


async def test_an_address_that_is_declined_is_never_opened():
    w = world()
    async with session(w, "decline") as c:
        out = await call(c, "ax_open", target="https://example.com/?q=private")
    assert out == "Not done: the user declined."
    assert [x for x in w.fake.log if x.name == "open"] == []


async def test_a_backend_that_cannot_open_says_why():
    class CannotOpen(FakeScreen):
        def open(self, target: str, app=None):
            from axtree_mcp.backends.base import Outcome, Status

            return Outcome(Status.NOT_SENT, "no app called Nope was found")

    w = world()
    w.fake = CannotOpen()
    w.fake.add_app("Mail", mail_root(), bundle_id="test.mail")
    w.server = build(w.fake, Policy(), w.timer)
    async with session(w) as c:
        assert await call(c, "ax_open", target="Nope") == "Not sent: no app called Nope was found."


async def test_a_press_that_only_changes_text_shows_the_new_text_line():
    w = world()
    w.fake.effects["save"] = lambda: w.fake.change("status", value="Saved: 1")
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out.startswith("1. Done: press Save.\n<window") and "Saved: 1" in out
    assert "No visible change" not in out
    assert w.fake.reads == 2  # the read before, and one after: the text came from the same read


async def test_the_text_change_is_then_known_so_a_later_text_read_is_unchanged():
    w = world()
    w.fake.effects["save"] = lambda: w.fake.change("status", value="Saved: 1")
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        await call(c, "ax_read", mode="text")
        await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
        assert await call(c, "ax_read", mode="text") == "unchanged: Mail, Draft"
        assert await call(c, "ax_read", mode="outline") == "unchanged: Mail, Draft"


async def test_an_outline_change_wins_over_a_text_change():
    w = world()
    w.fake.effects["wrap"] = lambda: w.fake.change("status", value="Wrapped")
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Wrap"), action="press")
    assert "~ [button e4] Wrap (off)" in out and "Wrapped" not in out


async def test_more_than_twelve_changed_text_lines_are_counted_not_shown():
    w = world()
    for i in range(20):
        w.root.children.append(Element(Role.TEXT, "", value=f"Row {i}", key=f"row{i}"))

    def change() -> None:
        for i in range(20):
            w.fake.change(f"row{i}", value=f"Changed {i}")

    w.fake.effects["save"] = change
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
        again = await call(c, "ax_read", mode="text")
    assert "Changed 11" in out and "Changed 12" not in out
    assert out.count("Changed") <= 12 and "(28 more changed lines; read with mode text)" in out
    assert "Changed 19" in again  # the lines that were not shown are still news to the model


async def test_a_press_that_changes_nothing_keeps_looking_for_a_moment_then_says_so():
    w = world()
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert out == "1. Done: press Save.\nNo visible change."
    assert w.fake.reads > 3  # the read, then more than one look after the press


def with_a_web_view(w) -> None:
    """The window holds a web page next to its native controls, like a browser or a web view."""
    w.root.children.append(Element(Role.WEB, "", children=[Element(Role.HEADING, "Guide")]))


async def test_a_press_that_changes_only_the_native_counter_shows_it_next_to_a_web_view():
    w = world()
    with_a_web_view(w)
    w.fake.effects["save"] = lambda: w.fake.change("status", value="Saved: 1")
    async with session(w) as c:
        e = await call(c, "ax_read", mode="outline")
        out = await call(c, "ax_act", ref=ref_of(e, "Save"), action="press")
    assert "Saved: 1" in out and "No visible change" not in out


async def test_mode_text_still_starts_at_the_web_page():
    w = world()
    with_a_web_view(w)
    async with session(w) as c:
        text = await call(c, "ax_read", mode="text")
    assert text.splitlines()[1] == "# Guide" and "Saved:" not in text


async def test_an_action_reply_does_not_carry_the_count_note_but_a_read_does():
    w = world()
    w.fake.skipped = 5
    w.fake.effects["wrap"] = lambda: w.fake.change("status", value="Wrapped")
    async with session(w) as c:
        read = await call(c, "ax_read", mode="outline")
        act = await call(c, "ax_act", ref=ref_of(read, "Wrap"), action="press")
    assert "5 elements were not read" in read and "elements outside the window" in read
    assert "were not read" not in act and "were left out" not in act
