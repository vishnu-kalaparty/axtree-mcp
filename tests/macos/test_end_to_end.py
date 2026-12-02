"""The real server with the real backend, through the in-memory client."""

import os
import re
import time

import pytest
from mac_helpers import Fixture, FixtureOnly
from mcp import Client
from mcp.types import ElicitRequestFormParams, ElicitResult

from axtree_mcp.backends.macos import apps
from axtree_mcp.core.settle import until
from axtree_mcp.policy import Policy
from axtree_mcp.server import build

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def text(c: Client, tool: str, **args) -> str:
    r = await c.call_tool(tool, args)
    return "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]


async def test_read_then_press_send_once_and_never_press_pay(fixture: Fixture):
    asked: list[str] = []

    async def accept(_ctx, params: ElicitRequestFormParams) -> ElicitResult:
        asked.append(params.message)
        return ElicitResult(action="accept", content={"scope": "once"})

    server = build(FixtureOnly(fixture.pid), Policy(), sleep=lambda _s: None)
    before = fixture.counter()
    async with Client(server, elicitation_callback=accept) as c:  # type: ignore[arg-type]
        out = await text(c, "ax_read", mode="outline", app="Fixture")
        send = re.search(r"\[button (e\d+)\] Send", out)[1]  # type: ignore[index]
        pay = re.search(r"\[button (e\d+)\] Pay now", out)[1]  # type: ignore[index]
        sent = await text(c, "ax_act", ref=send, action="press")
        paid = await text(c, "ax_act", ref=pay, action="press")
    assert sent.startswith("1. Done: press Send.") and fixture.counter() == before + 1
    assert paid.startswith("1. Refused:") and fixture.counter() == before + 1
    assert len(asked) == 1 and "Send" in asked[0]


@pytest.mark.skipif(
    os.environ.get("AXTREE_FOCUS_TESTS") != "1",
    reason="brings the fixture to the front: set AXTREE_FOCUS_TESTS=1",
)
async def test_opening_a_running_app_by_name_brings_it_forward_and_reads_it(fixture: Fixture):
    before = apps._windows_front_to_back()[0]  # the user's app: put it back afterwards
    server = build(FixtureOnly(fixture.pid), Policy(), sleep=time.sleep)
    try:
        async with Client(server) as c:
            r = await c.call_tool("ax_open", {"target": "Fixture"})
        out = "\n".join(b.text for b in r.content if hasattr(b, "text"))  # type: ignore[union-attr]
        assert out.startswith("Done: opened Fixture.\n<window")
        assert until(lambda: fixture.backend.frontmost(fixture.pid), 2), (
            "the fixture did not come forward"
        )
    finally:
        apps.activate(before)
