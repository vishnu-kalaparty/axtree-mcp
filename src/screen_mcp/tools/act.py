"""screen_act: do something to an element, by its name."""

from dataclasses import dataclass
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations
from pydantic import BaseModel, Field

from screen_mcp import replies
from screen_mcp.asks import Question, gate, load_resume
from screen_mcp.backends.base import App, Outcome, Status
from screen_mcp.core import safety
from screen_mcp.core.model import Element
from screen_mcp.core.outline import label_of
from screen_mcp.core.refs import Ref, RefError
from screen_mcp.core.roles import Role
from screen_mcp.core.safety import normalize
from screen_mcp.state import State

Action = Literal[
    "press", "type", "focus", "set_value", "scroll_to", "hover", "right_click", "double_click",
    "drag_to", "drag_by",
]  # fmt: skip
POINTER = {"hover", "right_click", "double_click", "drag_to", "drag_by"}
VERBS = {"press": "Press", "double_click": "Double-click", "set_value": "Change"}
MAX_STEPS = 12


class Step(BaseModel):
    ref: str = Field(description="An element name from a read, such as e12.")
    action: Action
    text: str | None = Field(None, description="The text to type or set; see the tool text.")


@dataclass
class Plan:
    step: Step
    ref: Ref
    app: App
    live: Element
    label: str
    asks: bool
    reason: str

    @property
    def fp(self) -> tuple[str, str]:
        return (self.live.role.value, normalize(self.label))

    def describe(self) -> str:
        if self.step.action == "type":
            return f"type into {self.label}"
        return f"{self.step.action.replace('_', ' ')} {self.label}"


def prepare(st: State, step: Step) -> Plan | str:
    """Everything that can stop a step before it is performed, in the order that matters. A string
    is the reply that stops it."""
    try:
        ref = st.refs.resolve(step.ref)
    except RefError:
        picked = st.pick(None)
        return replies.unknown(step.ref, picked.name if isinstance(picked, App) else None)
    app = st.app(ref.pid)
    if app is None:
        return f"{step.ref} belongs to an app that is no longer running. Call screen_read first."
    if why := st.policy.block(app, acting=True):
        return replies.refused(why)
    live = st.backend.alive(ref.key)
    if live is None:
        return replies.gone(st.refs.label(step.ref), step.ref)
    if "secure" in live.states and step.action in ("type", "set_value"):
        return replies.refused("this is a password field, and the user types it")
    if step.action == "type" and "\n" in (step.text or "") and "multiline" not in live.states:
        return (
            "Not done: a newline can only be typed into a multi-line field. "
            "Use screen_key for Return, which goes through the key rules."
        )
    label = label_of(live)
    rated = step.action in VERBS and not (step.action == "set_value" and live.role is Role.FIELD)
    verdict = safety.rate(label) if rated else safety.Routine()
    if isinstance(verdict, safety.Refuse):
        return replies.refused_money(label)
    asks = isinstance(verdict, safety.Ask) or st.policy.confirm == "all"
    asks = asks and st.policy.confirm != "none" and not st.is_granted(app)
    reason = verdict.reason if isinstance(verdict, safety.Ask) else "every action is confirmed"
    return Plan(step, ref, app, live, label, asks, reason)


def question(plan: Plan, title: str) -> Question:
    verb = VERBS.get(plan.step.action, plan.step.action.replace("_", " ").capitalize())
    return Question(
        f"{verb} “{plan.label[:80]}”", plan.app, title, plan.reason, plan.fp,
        label=plan.label,
    )  # fmt: skip


def perform(st: State, plan: Plan) -> Outcome:
    s, live, pid = plan.step, plan.live, plan.app.pid
    if s.action not in POINTER:
        return st.backend.perform(plan.ref.key, s.action, s.text)
    if live.frame is None:
        return Outcome(Status.NOT_SENT, "the element has no position")
    x, y, w, h = live.frame
    at, to = (x + w / 2, y + h / 2), None
    if s.action == "drag_to":
        try:
            target = st.backend.alive(st.refs.resolve(s.text or "").key)
        except RefError:
            target = None
        if target is None or target.frame is None:
            return Outcome(Status.NOT_SENT, "drag_to needs the name of an element to drag to")
        tx, ty, tw, th = target.frame
        to = (tx + tw / 2, ty + th / 2)
    elif s.action == "drag_by":
        try:
            dx, dy = (float(n) for n in (s.text or "").split(","))
        except ValueError:
            return Outcome(Status.NOT_SENT, 'drag_by needs text like "40,0"')
        to = (at[0] + dx, at[1] + dy)
    return st.backend.pointer(pid, s.action, at, to)


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="screen_act",
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True),
        structured_output=False,
    )
    async def screen_act(
        ctx: Context,
        ref: str | None = None,
        action: Action | None = None,
        text: str | None = None,
        steps: Annotated[list[Step] | None, Field(max_length=MAX_STEPS)] = None,
    ) -> str | InputRequiredResult:
        """Act on elements by the names a read gave them (e12). Give ref and action, or steps
        (at most 12, run in order; they stop at the first failure).

        action: press, type (text), focus, set_value (text), scroll_to, hover, right_click,
        double_click, drag_to (text: the name of the target element), drag_by (text: "dx,dy").
        A newline is typed only into a multi-line field; use screen_key for Return.

        Every step says Done, Not sent, May have been sent, Refused or Not done. After "May have
        been sent" read again before any retry: the server never repeats a press. The reply ends
        with the lines that changed. Controls that pay or trade are refused. Controls that send,
        submit, delete or install ask the user first, and nothing happens if the user says no."""
        todo = steps or ([Step(ref=ref, action=action, text=text)] if ref and action else [])
        if not todo:
            return "Give ref and action, or steps."
        resume = load_resume(ctx)
        i = resume.step if resume else 0
        lines: list[str] = list(resume.data["done"]) if resume else []
        pid = resume.data.get("pid") if resume else None
        while i < len(todo):
            plan, n = prepare(st, todo[i]), i + 1
            if isinstance(plan, str):
                lines.append(f"{n}. {plan}")
                break
            here = resume if resume and resume.step == i else None
            if plan.asks or here:
                carry = {"i": i, "done": lines, "pid": plan.app.pid}
                verdict = await gate(
                    ctx,
                    st,
                    question(plan, st.title(plan.app)),
                    here,
                    carry,
                    [plan.step.ref, plan.step.action, plan.step.text],
                    lambda p=plan: recheck(st, p),
                )
                if isinstance(verdict, InputRequiredResult):
                    return verdict
                if isinstance(verdict, str):
                    lines.append(f"{n}. {verdict}")
                    break
                resume = None
            st.baseline(plan.app)
            out, pid = perform(st, plan), plan.app.pid
            if out.status is Status.SENT:
                lines.append(f"{n}. {replies.done(plan.describe())}")
            elif out.status is Status.NOT_SENT:
                lines.append(f"{n}. {replies.not_sent(out.detail)}")
                break
            else:
                lines.append(f"{n}. {replies.maybe_sent(plan.describe())}")
                break
            i += 1
        app = st.app(pid) if pid is not None else None
        sent = any("Done:" in x or "May have" in x for x in lines)
        return "\n".join(lines + ([st.changes(app)] if app and sent else []))


def recheck(st: State, plan: Plan) -> tuple[str, str] | None:
    again = prepare(st, plan.step)
    return None if isinstance(again, str) else again.fp
