"""ax_act: do something to an element, by its name."""

from dataclasses import dataclass
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations
from pydantic import BaseModel, Field

from axtree_mcp import replies
from axtree_mcp.asks import Question, Stop, gate, load_resume
from axtree_mcp.backends.base import NO_FOCUS, NO_OPEN, App, Outcome, Status
from axtree_mcp.core import safety
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import is_secret, label_of, texts_of
from axtree_mcp.core.refs import Ref
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import normalize
from axtree_mcp.core.text import app_text
from axtree_mcp.state import State

Action = Literal[
    "press", "type", "focus", "set_value", "scroll_to", "right_click", "double_click", "show",
]  # fmt: skip
VERBS = {"press": "Press", "double_click": "Double-click", "set_value": "Change"}
MAX_TEXT = 4000
CONTROLS = {0x7F, 0x85, 0x2028, 0x2029}  # DEL, NEL, line and paragraph separator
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
    typed: bool = False  # the question is about text typed into a page

    @property
    def fp(self) -> tuple[str, ...]:
        """What the user is asked about: the control, why it asks, and the dialog around it."""
        return (
            self.live.role.value,
            normalize(self.label),
            normalize(self.reason),
            normalize(self.live.context),
        )

    def describe(self) -> str:
        if self.step.action == "type":
            return f"type into {self.label}"
        return f"{self.step.action.replace('_', ' ')} {self.label}"


def prepare(st: State, step: Step) -> Plan | str:
    """Everything that can stop a step before it is performed, in the order that matters. A string
    is the reply that stops it."""
    got = st.target(step.ref)
    if isinstance(got, str):
        return got
    ref, app = got
    if why := st.policy.block(app, acting=step.action != "show"):
        return replies.refused(why)
    live = st.backend.alive(ref.key)
    if live is None:
        return replies.gone(st.refs.label(step.ref), step.ref)
    if step.action == "show":  # a ring and nothing else: never rated, never asked about
        if live.frame is None:
            return replies.not_sent("the element has no position to ring")
        return Plan(step, ref, app, live, label_of(live), False, "")
    if is_secret(live) and step.action in ("type", "set_value"):
        return replies.refused(safety.PASSWORD_REFUSAL) + st.ringed(live, app)
    texts = texts_of(live)
    if step.action == "type" and live.role is not Role.FIELD:
        return replies.not_sent("type goes only into a text field; this is not one")
    text = step.text or ""
    if step.action in ("type", "set_value") and len(text) > MAX_TEXT:
        return replies.not_sent("the text is longer than 4,000 characters")
    if step.action == "type" and "\n" in text:
        if "multiline" not in live.states:
            return replies.NEWLINE_PLAIN
        if safety.is_composer(texts):  # a newline here may send what is typed
            return replies.NEWLINE_COMPOSER
    if step.action in ("type", "set_value"):
        newline_ok = step.action == "type" and "multiline" in live.states
        if any(
            (ord(c) < 32 or ord(c) in CONTROLS) and not (c == "\n" and newline_ok) for c in text
        ):
            return replies.not_sent("the text holds a control character, which is never typed")
    label = label_of(live)
    rated = step.action in VERBS and not (step.action == "set_value" and live.role is Role.FIELD)
    verdict = _verdict(st, step, live, texts) if rated else safety.Routine()
    if isinstance(verdict, safety.Refuse):
        return replies.refused_money(label) + st.ringed(live, app)
    # after text was typed in a page, a press that does not dismiss may submit it
    typed = (
        step.action in ("press", "double_click")
        and normalize(label) not in safety.SAFE_LABELS
        and st.typed_pending(app)
    )
    asks = isinstance(verdict, safety.Ask) or typed or st.policy.confirm == "all"
    asks = asks and st.policy.confirm != "none" and not st.is_granted(app)
    if isinstance(verdict, safety.Ask):
        reason = verdict.reason
    else:
        reason = replies.TYPED if typed else "every action is confirmed"
    return Plan(step, ref, app, live, label, asks, reason, typed)


def _verdict(st: State, step: Step, live: Element, texts: list[str]) -> safety.Verdict:
    """What the control may do: every text it exposes, the words of a dialog around it, the value
    being chosen on a control that is not a field."""
    found = [
        safety.rate_texts(
            [*texts, *([step.text] if step.action == "set_value" and step.text else [])]
        )
    ]
    if live.context and normalize(label_of(live)) not in safety.SAFE_LABELS:
        found.append(safety.rate_context(live.context))
    return safety.worst(found)


def _typed_into_a_page(plan: Plan, out: Outcome) -> bool:
    """Text went into a field of a web page, other than a search field."""
    live = plan.live
    return (
        plan.step.action in ("type", "set_value")
        and out.status in (Status.SENT, Status.MAYBE_SENT)
        and "web" in live.states
        and "search" not in live.states
        and not safety.is_search(texts_of(live))
    )


def question(plan: Plan, title: str) -> Question:
    verb = VERBS.get(plan.step.action, plan.step.action.replace("_", " ").capitalize())
    return Question(
        f"{verb} “{app_text(plan.label)}”", plan.app, title, plan.reason, plan.fp,
        label=plan.label, named_app=plan.reason != replies.TYPED,
        grantable="web" not in plan.live.states,  # one answer must not cover every site
    )  # fmt: skip


def perform(st: State, plan: Plan) -> Outcome:
    """Bring the app forward when the action needs it: keys sent to a browser page, or the pointer
    as a last resort. Actions through the element's own actions never change the front app."""
    s, pid = plan.step, plan.app.pid
    if s.action == "show":
        match st.ring(plan.live, plan.app, bring=True):
            case "ringed":
                return Outcome(Status.SENT, replies.RINGED)
            case "behind":
                return Outcome(Status.NOT_SENT, replies.not_shown(plan.label))
            case _:
                return Outcome(Status.SENT, replies.NOT_RINGED)
    if s.action == "double_click":  # its own open action first; the pointer only without one
        out = st.backend.perform(plan.ref.key, "double_click")
        return _click(st, plan) if (out.status, out.detail) == (Status.NOT_SENT, NO_OPEN) else out
    if s.action not in ("type", "set_value"):
        return st.backend.perform(plan.ref.key, s.action, s.text)
    if st.backend.chromium_based(pid):  # its pages take keys only in front
        return _in_front(st, plan)
    out = st.backend.perform(plan.ref.key, s.action, s.text)
    if (out.status, out.detail) == (Status.NOT_SENT, NO_FOCUS):  # an app behind may report none
        return _in_front(st, plan)
    return out


def _in_front(st: State, plan: Plan) -> Outcome:
    """Type with the app in front, and say it was brought there."""
    ok, said = st.bring_front(plan.app)
    if not ok:
        return Outcome(Status.NOT_SENT, said)
    out = st.backend.perform(plan.ref.key, plan.step.action, plan.step.text)
    return Outcome(out.status, out.detail or said) if out.status is Status.SENT else out


def _click(st: State, plan: Plan) -> Outcome:
    """A double click with the pointer, for a control with no open action: in front, at the
    element's centre, checked against what is there when the pointer arrives."""
    if plan.live.frame is None:
        return Outcome(Status.NOT_SENT, "the element has no position")
    ok, said = st.bring_front(plan.app)
    if not ok:
        return Outcome(Status.NOT_SENT, said)
    x, y, w, h = plan.live.frame
    out = st.backend.pointer(plan.app.pid, "double_click", (x + w / 2, y + h / 2), plan.ref.key)
    return Outcome(out.status, out.detail or said) if out.status is Status.SENT else out


def register(mcp: MCPServer, st: State) -> None:
    @mcp.tool(
        name="ax_act",
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True),
        structured_output=False,
    )
    async def ax_act(
        ctx: Context,
        ref: str | None = None,
        action: Action | None = None,
        text: str | None = None,
        steps: Annotated[list[Step] | None, Field(max_length=MAX_STEPS)] = None,
    ) -> str | InputRequiredResult:
        """Act on elements by the names a read gave them (e12). Give ref and action, or steps
        (at most 12, run in order; they stop at the first failure).

        action: press, type (text), focus, set_value (text), scroll_to, right_click, double_click,
        show. A newline is typed only into a multi-line field; use ax_key for Return.

        show rings the element on screen for about 3 seconds and sends no input. Dragging and
        hovering are left to the user: use show to point at the element and say what to do.
        Typing in a browser, and a double click by pointer, bring the app to the front.
        Every step says Done, Not sent, May have been sent, Refused or Not done. After "May have
        been sent" read again before any retry: the server never repeats a press. The reply ends
        with the lines that changed. Controls that pay or trade are refused. Controls that send,
        submit, delete or install ask the user first, and nothing happens if the user says no."""
        todo = steps or ([Step(ref=ref, action=action, text=text)] if ref and action else [])
        if not todo:
            return replies.NO_STEPS
        resume = load_resume(ctx)
        i = resume.step if resume else 0
        lines: list[str] = list(resume.data["done"]) if resume else []
        pid = resume.data.get("pid") if resume else None
        sent = bool(resume and resume.data.get("sent"))  # an earlier step went out
        while i < len(todo):
            plan, n = prepare(st, todo[i]), i + 1
            if isinstance(plan, str):
                lines.append(f"{n}. {plan}")
                if resume:
                    st.drop(resume.data["tok"])
                break
            here = resume if resume and resume.step == i else None
            if plan.asks or here:
                carry = {"i": i, "done": lines, "pid": plan.app.pid, "sent": sent}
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
                if plan.typed:  # the question was asked, whatever the answer
                    st.clear_typed(plan.app)
                if isinstance(verdict, Stop):
                    ringed = st.ringed(plan.live, plan.app) if verdict.hand_off else ""
                    lines.append(f"{n}. {verdict.reply}{ringed}")
                    break
                resume = None
            shows = plan.step.action == "show"
            if not shows:
                st.baseline(plan.app)
            try:
                out = perform(st, plan)
            except Exception:  # noqa: BLE001 - it may have gone out before the error
                out = Outcome(Status.MAYBE_SENT)
            pid = pid if shows else plan.app.pid
            sent = sent or (not shows and out.status is not Status.NOT_SENT)
            if _typed_into_a_page(plan, out):
                st.mark_typed(plan.app)
            if out.status is Status.SENT:
                said = f" {out.detail}" if out.detail else ""
                lines.append(f"{n}. {replies.done(plan.describe())}{said}")
            elif out.status is Status.NOT_SENT and shows:  # the reply is already a full sentence
                lines.append(f"{n}. {out.detail}")
                break
            elif out.status is Status.NOT_SENT:
                lines.append(f"{n}. {replies.not_sent(out.detail)}")
                break
            else:
                lines.append(f"{n}. {replies.maybe_sent(plan.describe())}")
                break
            i += 1
        app = st.app(pid) if pid is not None else None
        return "\n".join(lines + ([st.result(app)] if app and sent else []))


def recheck(st: State, plan: Plan) -> tuple[str, ...] | None:
    again = prepare(st, plan.step)
    return None if isinstance(again, str) else again.fp
