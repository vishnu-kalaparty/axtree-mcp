"""The real server with the real backend, through the in-memory client."""

import re

import pytest
from mac_helpers import Fixture, FixtureOnly
from mcp import Client
from mcp.types import ElicitRequestFormParams, ElicitResult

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
