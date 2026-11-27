import re
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest
from mcp import Client
from mcp.server import MCPServer
from mcp.types import ElicitRequestFormParams, ElicitResult

from axtree_mcp.backends.fake import FakeScreen
from axtree_mcp.core.model import Element
from axtree_mcp.core.roles import Role
from axtree_mcp.policy import Policy
from axtree_mcp.server import build


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeTimer:
    """Runs nothing by itself: a test calls fire() to let the waiting time pass."""

    def __init__(self) -> None:
        self.waiting: list[list[Any]] = []

    def after(self, delay: float, fn: Callable[[], None]) -> Callable[[], None]:
        item = [delay, fn, True]
        self.waiting.append(item)
        return lambda: item.__setitem__(2, False)

    def fire(self) -> None:
        for item in self.waiting:
            if item[2]:
                item[2] = False
                item[1]()


def btn(name: str, key: str, **kw: Any) -> Element:
    return Element(Role.BUTTON, name, actions=("press",), key=key, **kw)


def field_(name: str, key: str, **kw: Any) -> Element:
    return Element(Role.FIELD, name, actions=("set_value", "type"), key=key, **kw)


def mail_root() -> Element:
    return Element(
        Role.WINDOW,
        children=[
            Element(Role.HEADING, "New message"),
            Element(Role.TEXT, "", value="Saved: 0", key="status"),
            field_("To", "to", value="ann@example.com"),
            field_("Body", "body", states=frozenset({"multiline"})),
            field_("Subject", "subject"),
            Element(
                Role.CHECKBOX, "Wrap", states=frozenset({"on"}), actions=("press",), key="wrap"
            ),
            btn("Save", "save"),
            btn("Send", "send"),
            btn("Pay now", "pay"),
            field_("Password", "pw"),
            btn("Archive", "archive", frame=(0, 2000, 50, 20)),
            btn("Send", "send2"),  # the same label on another control
        ],
    )


@dataclass
class World:
    fake: FakeScreen
    mail: int
    term: int
    timer: FakeTimer
    server: MCPServer
    asked: list[ElicitRequestFormParams] = field(default_factory=list)

    @property
    def root(self) -> Element:
        return self.fake.read(self.mail).root

    def presses(self, key: str | None = None) -> int:
        return self.fake.count("press", key)

    def keys(self) -> list[str]:
        return [c.action for c in self.fake.log if c.name == "press_keys"]

    def activations(self) -> list[int]:
        return [c.target for c in self.fake.log if c.name == "activate"]  # type: ignore[misc]


def world(
    policy: Policy | None = None, with_player: bool = False, shell: str = "test.shell"
) -> World:
    fake, timer = FakeScreen(), FakeTimer()
    mail = fake.add_app("Mail", mail_root(), title="Draft", bundle_id="test.mail")
    term = fake.add_app(
        "Shell", Element(Role.WINDOW, children=[btn("Run", "run")]), bundle_id=shell
    )
    if with_player:
        fake.add_app("Player", Element(Role.WINDOW), bundle_id="test.player")
    fake.front_pid, fake.host_pid = mail, term
    return World(
        fake, mail, term, timer, build(fake, policy or Policy(), timer, sleep=lambda _s: None), []
    )


@asynccontextmanager
async def session(w: World, answer: Any = "once", mode: str = "auto"):
    """A client. `answer`: once, grant, decline, cancel, None (cannot be asked), or a function
    called with the question that returns one of those."""

    async def on_ask(_ctx: Any, params: ElicitRequestFormParams) -> ElicitResult:
        w.asked.append(params)
        choice = answer(w, params) if callable(answer) else answer
        if choice in ("decline", "cancel"):
            return ElicitResult(action=choice)  # type: ignore[arg-type]
        enum = params.requested_schema["properties"]["scope"]["enum"]
        return ElicitResult(
            action="accept", content={"scope": enum[-1 if choice == "grant" else 0]}
        )

    ask = None if answer is None else on_ask
    async with Client(w.server, mode=mode, elicitation_callback=ask) as c:  # type: ignore[arg-type]
        yield c


async def call(c: Client, tool: str, **args: Any) -> str:
    result = await c.call_tool(tool, args)
    return "\n".join(b.text for b in result.content if hasattr(b, "text"))  # type: ignore[union-attr]


def ref_of(text: str, label: str) -> str:
    for line in text.splitlines():
        if label in line and (m := re.match(r"\[\w+ (e\d+)", line)):
            return m[1]
    raise AssertionError(f"no {label!r} in {text!r}")
