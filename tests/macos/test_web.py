"""A web page in the fixture's own WebKit view: the web-content paths, without a browser.

This does not cover Chromium or Electron, which build their accessibility tree differently."""

import re
import time

import pytest
from mac_helpers import Fixture, FixtureOnly, find
from mcp import Client
from mcp.types import ElicitRequestFormParams, ElicitResult

from axtree_mcp.core.outline import outline
from axtree_mcp.core.refs import RefTable
from axtree_mcp.policy import Policy
from axtree_mcp.server import build

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def read(fx: Fixture, text: bool) -> list[str]:
    snap = fx.backend.read(fx.pid)
    return outline(snap.root, RefTable(), snap.frame, text, fx.pid).lines


def test_the_outline_lists_the_heading_link_field_and_buttons(fixture: Fixture):
    got = read(fixture, False)
    for pattern in (
        r"# Guide",
        r"\[link e\d+\] Read more",
        r"\[field e\d+ Web name\]",
        r"\[button e\d+\] Web send",
        r"\[button e\d+\] Web pay now",
    ):
        assert any(re.fullmatch(pattern, line) for line in got), (pattern, got)


def test_text_mode_starts_at_the_page_and_leaves_the_native_controls_out(fixture: Fixture):
    got = read(fixture, True)
    assert got[0] == "# Guide" and "The first paragraph of the article." in got
    assert "Cell 39" in got  # the whole 40-row table: web content is read whole
    assert not any("Notes" in x or "Quality" in x or "Open sheet" in x for x in got)


async def test_typing_into_the_page_lands_or_is_refused_but_never_goes_blind(
    fixture: Fixture,
):
    """Keys go behind when the app reports the field as focused; an app behind that reports no
    focus is brought forward first (a CI runner reports none, and blind keys broke the page)."""
    field = find(fixture.backend.read(fixture.pid).root, "Web name")
    assert field is not None
    server = build(FixtureOnly(fixture.pid), Policy(), sleep=time.sleep)
    async with Client(server) as c:
        r = await c.call_tool("ax_read", {"find": "Web name", "app": "Fixture"})
        found = "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]
        ref = re.search(r"\[field (e\d+) Web name\]", found)
        assert ref is not None, found
        r = await c.call_tool("ax_act", {"ref": ref[1], "action": "type", "text": "typed"})
        out = "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]
    live = fixture.backend.alive(field.key)
    assert live is not None
    if out.startswith("1. Done: type into Web name."):
        assert "typed" in live.value
    else:  # an app that reports no focus and cannot come forward (a CI runner): never type blind
        assert out == "1. Not sent: Fixture did not come to the front.", out
        assert "typed" not in live.value


async def test_a_web_button_goes_through_the_gate_and_a_money_one_is_refused(fixture: Fixture):
    asked: list[str] = []

    async def accept(_ctx, params: ElicitRequestFormParams) -> ElicitResult:
        asked.append(params.message)
        return ElicitResult(action="accept", content={"scope": "once"})

    async def call(c: Client, **args) -> str:
        r = await c.call_tool("ax_act", args)
        return "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]

    server = build(FixtureOnly(fixture.pid), Policy(), sleep=lambda _s: None)
    async with Client(server, elicitation_callback=accept) as c:  # type: ignore[arg-type]
        r = await c.call_tool("ax_read", {"mode": "outline", "app": "Fixture"})
        out = "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]
        send = re.search(r"\[button (e\d+)\] Web send", out)
        pay = re.search(r"\[button (e\d+)\] Web pay now", out)
        assert send and pay
        sent = await call(c, ref=send[1], action="press")
        paid = await call(c, ref=pay[1], action="press")
    assert sent.startswith("1. Done: press Web send.") and len(asked) == 1
    assert paid.startswith("1. Refused:")
    assert "Web sent: 1" in read(fixture, True)


def test_elements_inside_the_page_carry_the_web_state_and_native_ones_do_not(fixture: Fixture):
    root = fixture.backend.read(fixture.pid).root
    page, native = find(root, "Web name"), find(root, "Name")
    assert page is not None and native is not None
    assert "web" in page.states and "web" not in native.states
    live = fixture.backend.alive(page.key)  # an element read on its own is placed too
    assert live is not None and "web" in live.states
    send = fixture.backend.alive(native.key)
    assert send is not None and "web" not in send.states
