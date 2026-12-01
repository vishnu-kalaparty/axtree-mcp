"""Asks the user before a risky action. The question is built here from the live label, never from
text the model wrote.

On a 2026-07-28 connection the server cannot call the client back: the tool returns an
"input required" result, and the client calls again with the answer. The tool's progress rides in
the request state. A client on an older protocol is asked directly instead."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from mcp.server.mcpserver import Context
from mcp.types import (
    ClientCapabilities,
    ElicitationCapability,
    ElicitRequest,
    ElicitRequestFormParams,
    ElicitResult,
    InputRequiredResult,
)

from axtree_mcp import replies
from axtree_mcp.backends.base import App
from axtree_mcp.core.text import app_text
from axtree_mcp.state import State

Fingerprint = tuple[str, ...]  # what the user was asked about: role, label, reason, dialog
LAST_LEGACY = "2025-11-25"


class Stop(NamedTuple):
    """The reply that ends a step. `hand_off`: the user has to do this one themselves."""

    reply: str
    hand_off: bool = False


@dataclass(frozen=True)
class Question:
    what: str  # "Press “Send”"
    app: App | None
    title: str
    reason: str  # why it asks, in plain words
    fp: Fingerprint | None = None
    grantable: bool = True
    label: str = ""  # for the reply when the client cannot show the question
    named_app: bool = True  # whether the question says which app
    address: str = ""  # a web address, shown whole on a line of its own

    @property
    def message(self) -> str:
        why = app_text(re.sub(r'"([^"]*)"', "“\\1”", self.reason), 200)
        where = f" in {app_text(self.app.name)}" if self.app and self.named_app else ""
        lines = [f"{app_text(self.what, 120)}{where}?", f"Asked because {why}."]
        if self.title:
            lines.insert(1, f"Window: {app_text(self.title)}")
        if self.address:
            lines.insert(1, f"Address: {app_text(self.address, 2000)}")
        return "\n".join(lines)

    @property
    def schema(self) -> dict[str, Any]:
        name = app_text(self.app.name) if self.app else ""
        choices = (
            ["once", f"for {name} until the server stops (no more questions in this app)"]
            if self.grantable
            else ["once"]
        )
        field = {"type": "string", "title": "Allow", "enum": choices, "default": "once"}
        return {"type": "object", "properties": {"scope": field}, "required": ["scope"]}


@dataclass(frozen=True)
class Resume:
    """The retry that carries the user's answer, and where the tool had got to."""

    data: dict[str, Any]
    answer: ElicitResult

    @property
    def step(self) -> int:
        return self.data.get("i", 0)


def load_resume(ctx: Context) -> Resume | None:
    answer = (ctx.input_responses or {}).get("ask")
    if not ctx.request_state or not isinstance(answer, ElicitResult):
        return None
    return Resume(json.loads(ctx.request_state), answer)


def can_ask(ctx: Context) -> bool:
    return ctx.session.check_client_capability(
        ClientCapabilities(elicitation=ElicitationCapability())
    )


async def gate(
    ctx: Context,
    st: State,
    q: Question,
    resume: Resume | None,
    carry: dict[str, Any],
    req: list[Any],
    recheck: Callable[[], Fingerprint | None],
) -> bool | Stop | InputRequiredResult:
    """True: go ahead. A Stop: end with its reply. InputRequiredResult: return it as it is.

    `carry` is what the tool needs to pick up again (its step number and the lines so far).
    `req` is the request the user is asked about: the retry must be the same one."""
    if resume is not None:
        answer, token, asked = resume.answer, resume.data["tok"], resume.data["fp"]
        now = q.fp
        if not st.ask_answered(token, q.app, answer.action == "accept"):
            return Stop(replies.REPLAYED)
        if resume.data.get("req") != req:
            return Stop(replies.CHANGED_REQUEST)
    else:
        if not can_ask(ctx):
            return Stop(replies.no_channel(q.label), True)
        token = st.ask_started()
        if (ctx.protocol_version or "") > LAST_LEGACY:
            state = json.dumps({**carry, "tok": token, "fp": q.fp, "req": req})
            request = ElicitRequest(
                params=ElicitRequestFormParams(message=q.message, requested_schema=q.schema)
            )
            return InputRequiredResult(input_requests={"ask": request}, request_state=state)
        answer = await ctx.session.elicit_form(q.message, q.schema)
        asked, now = q.fp, recheck()
        st.ask_answered(token, q.app, answer.action == "accept")
    if answer.action == "cancel":  # closed with no answer: nobody declined
        return Stop(replies.CLOSED, True)
    if answer.action != "accept":
        return Stop(replies.DECLINED)
    if asked is not None and list(asked) != list(now or ()):
        return Stop(replies.CHANGED)
    if q.app and q.grantable and (answer.content or {}).get("scope", "once") != "once":
        st.grant(q.app)
    return True
