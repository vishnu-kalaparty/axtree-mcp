"""What a Chromium page does under the backend. Each test states a fact found on a real browser;
a failure here means the browser or the backend changed, not necessarily that something broke."""

import re
import time

import pytest
from browser_helpers import Browser, Only, count, find, open_instance, wait, web_area
from mcp import Client
from mcp.types import ElicitRequestFormParams, ElicitResult

from axtree_mcp.backends.base import Status
from axtree_mcp.backends.macos import ax, observer
from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.policy import Policy
from axtree_mcp.server import build

pytestmark = pytest.mark.anyio


def lines(b: Browser, text: bool) -> list[str]:
    snap = b.backend.read(b.pid)
    return outline(snap.root, RefTable(), snap.frame, text, b.pid).lines


def counter(b: Browser) -> str | None:
    return next((x for x in lines(b, True) if x.startswith("Sent:")), None)


def built(b: Browser) -> bool:
    area = web_area(b.root())
    return bool(area and area.children)


def test_with_the_flag_the_first_read_already_has_the_page(browser: Browser):
    start = time.perf_counter()
    snap = browser.backend.read(browser.pid)
    ms = (time.perf_counter() - start) * 1000
    area = web_area(snap.root)
    assert area is not None and area.children and find(snap.root, "Send") is not None
    assert count(snap.root) > 100 and ms < 2000 and not snap.truncated


def test_without_the_flag_this_browser_builds_no_page_tree_in_five_seconds(plain_browser):
    """AXManualAccessibility is not supported by this browser (error -25205), so the page's tree
    never appears. AXEnhancedUserInterface does start it, but the rules forbid setting that."""
    b = plain_browser
    seen = wait(lambda: (a := web_area(b.root())) is not None and bool(a.children), 5.0)
    assert not seen


def test_the_outline_and_the_text_read_of_the_page(browser: Browser):
    outline_lines = lines(browser, False)
    for pattern in (
        r"# Guide",
        r"\[link e\d+\] Read more",
        r"\[field e\d+ Web name\]",
        r"\[field e\d+ Seats\] 3",  # a number field's value comes as a number, not as text
        r"\[field e\d+ Spare seats\]",  # and an empty one shows no value
        r"\[button e\d+\] Send",
        r"\[button e\d+\] Pay now",
    ):
        assert any(re.fullmatch(pattern, x) for x in outline_lines), pattern
    text = lines(browser, True)
    assert text[0] == "# Guide" and "Cell 39" in text and any(x.startswith("Sent:") for x in text)


def test_a_press_behind_is_sent_and_the_page_shows_it_at_the_latest_once_in_front(
    browser: Browser,
):
    """Seen on a real browser: a window that has been behind for a while stops updating its tree
    (the press happens, the counter reads stale for 6 s+), but one that has only just gone behind
    still updates. So the only safe claim is the last assertion."""
    browser.send_behind()
    before = int((counter(browser) or "Sent: 0").split(": ")[1])
    send = find(browser.root(), "Send")
    assert send is not None
    assert browser.backend.perform(send.key, "press").status is Status.SENT
    browser.bring_forward()
    assert wait(lambda: counter(browser) == f"Sent: {before + 1}", 3.0)  # it did happen
    browser.send_behind()


def test_typing_behind_does_not_claim_success_and_in_front_it_works(browser: Browser):
    browser.send_behind()
    field = find(browser.root(), "Web name")
    assert field is not None
    out = browser.backend.perform(field.key, "type", "abc")
    assert out.status is Status.MAYBE_SENT and "window in front" in out.detail
    browser.bring_forward()
    out = browser.backend.perform(field.key, "type", "xyz")
    live = browser.backend.alive(field.key)
    assert out.status is Status.SENT and live is not None and "xyz" in live.value
    browser.send_behind()


def test_the_observer_hears_the_page_change_when_the_window_is_in_front(browser: Browser):
    browser.bring_forward()
    send = find(browser.root(), "Send")
    assert send is not None
    watch = observer.Observer(browser.pid)
    t0 = time.monotonic()
    assert browser.backend.perform(send.key, "press").status is Status.SENT
    assert wait(lambda: bool(watch.since(t0)), 2.0)
    browser.send_behind()


async def test_the_gate_end_to_end_on_the_page_buttons(browser: Browser):
    browser.bring_forward()
    asked: list[str] = []

    async def accept(_ctx, params: ElicitRequestFormParams) -> ElicitResult:
        asked.append(params.message)
        return ElicitResult(action="accept", content={"scope": "once"})

    async def call(c: Client, tool: str, **args) -> str:
        r = await c.call_tool(tool, args)
        return "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]

    before = int((counter(browser) or "Sent: 0").split(": ")[1])
    server = build(Only(browser.pid), Policy(), sleep=time.sleep)
    async with Client(server, elicitation_callback=accept) as c:  # type: ignore[arg-type]
        out = await call(c, "ax_read", mode="outline", app="Instance")
        send = re.search(r"\[button (e\d+)\] Send", out)
        pay = re.search(r"\[button (e\d+)\] Pay now", out)
        assert send and pay
        sent = await call(c, "ax_act", ref=send[1], action="press")
        paid = await call(c, "ax_act", ref=pay[1], action="press")
    assert sent.startswith("1. Done: press Send.") and len(asked) == 1
    assert paid.startswith("1. Refused:")
    assert wait(lambda: counter(browser) == f"Sent: {before + 1}", 3.0)
    browser.send_behind()


async def test_without_the_flag_the_first_read_wakes_the_page_and_close_puts_it_back(plain_browser):
    """Started as a user's browser is: no flag. The server wakes the page on the first read, brings
    the browser forward to type into it, and `close` restores AXEnhancedUserInterface."""
    b = plain_browser
    app = ax.app_element(b.pid)
    before = ax.flag(ax.attr(app, "AXEnhancedUserInterface"))
    backend = Only(b.pid)
    server = build(backend, Policy(), sleep=time.sleep)

    async def call(c: Client, tool: str, **args) -> str:
        r = await c.call_tool(tool, args)
        return "\n".join(x.text for x in r.content if hasattr(x, "text"))  # type: ignore[union-attr]

    try:
        async with Client(server) as c:
            start = time.perf_counter()
            first = await call(c, "ax_read", mode="outline", app="Instance")
            seconds = time.perf_counter() - start
            print(f"first read woke the page in {seconds:.2f} s")
            for want in (
                r"# Guide",
                r"\[link e\d+\] Read more",
                r"\[field e\d+ Web name\]",
                r"\[button e\d+\] Send",
                r"\[button e\d+\] Pay now",
            ):
                assert re.search(want, first), (want, first)
            assert "Turned on accessibility in Instance" in first and seconds < 8
            again = await call(c, "ax_read", mode="text", app="Instance")
            assert "Turned on" not in again  # said once

            b.send_behind()
            assert not b.in_front()
            field = re.search(r"\[field (e\d+) Web name\]", first)
            assert field
            typed = await call(c, "ax_act", ref=field[1], action="type", text="xyz")
            assert "Brought Instance to the front." in typed and b.in_front()
            live = backend.alive(find(b.root(), "Web name").key)  # type: ignore[union-attr]
            assert live is not None and "xyz" in live.value
    finally:
        backend.close()
        b.send_behind()
    assert ax.flag(ax.attr(app, "AXEnhancedUserInterface")) in (before, False, None)
    assert not wait(lambda: built(b), 1.5)  # put back: the page's tree goes away again


async def test_a_press_after_typing_into_the_page_asks_that_text_was_typed(browser: Browser):
    """H6 on a real page: the question's reason is the typed text, not the button's label."""
    asked: list[str] = []

    async def decline(_ctx, params: ElicitRequestFormParams) -> ElicitResult:
        asked.append(params.message)
        return ElicitResult(action="decline")

    async def call(c: Client, tool: str, **args) -> str:
        r = await c.call_tool(tool, args)
        return "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]

    server = build(Only(browser.pid), Policy(), sleep=time.sleep)
    try:
        async with Client(server, elicitation_callback=decline) as c:  # type: ignore[arg-type]
            out = await call(c, "ax_read", mode="outline", app="Instance")
            field = re.search(r"\[field (e\d+) Web name\]", out)
            go = re.search(r"\[button (e\d+)\] Continue", out)
            assert field and go
            typed = await call(c, "ax_act", ref=field[1], action="type", text="hello")
            assert typed.startswith("1. Done: type into Web name.")
            pressed = await call(c, "ax_act", ref=go[1], action="press")
    finally:
        browser.send_behind()
    assert pressed == "1. Not done: the user declined."
    assert len(asked) == 1 and asked[0].startswith("Press “Continue”?")
    assert asked[0].endswith("Asked because text was typed into this page and this may submit it.")


async def test_find_reaches_a_row_past_what_one_read_holds():
    """A read keeps 250 children of one element; a search lifts that and keeps the time limit."""
    rows = "".join(f"<tr><td>Row {i}</td><td>{i * 3}</td></tr>" for i in range(600))
    for b in open_instance(("--force-renderer-accessibility",), f"<table>{rows}</table>"):
        assert wait(lambda b=b: built(b), 15)
        server = build(Only(b.pid), Policy(), sleep=time.sleep)
        async with Client(server) as c:
            r = await c.call_tool("ax_read", {"find": "Row 437"})
        text = "\n".join(x.text for x in r.content if hasattr(x, "text"))  # type: ignore[union-attr]
        assert "Row 437" in text and "1311" in text, text


async def test_set_value_in_a_page_field_leaves_exactly_the_new_text(browser: Browser):
    """Chromium applies a select-all after keys sent behind it, so the start of the text was
    lost: a 17-character address became "m" in a model run."""

    async def say(c: Client, tool: str, **args) -> str:
        r = await c.call_tool(tool, args)
        return "\n".join(x.text for x in r.content if hasattr(x, "text"))  # type: ignore[union-attr]

    server = build(Only(browser.pid), Policy(), sleep=time.sleep)
    try:
        async with Client(server) as c:
            ref = re.search(r"\[field (e\d+) Web name\]", await say(c, "ax_read"))
            assert ref is not None
            for i in range(3):  # empty at first, then text to replace
                want = f"round{i}@example.com"
                done = await say(c, "ax_act", ref=ref[1], action="set_value", text=want)
                assert done.startswith("1. Done"), (want, done)
                shown = await say(c, "ax_read", find="Web name")
                assert f"Web name] {want}" in shown, shown
    finally:
        browser.send_behind()
