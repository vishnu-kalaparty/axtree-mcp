"""ax_key: press a key or shortcut in the app in front, under the key rules."""

from typing import NamedTuple

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations

from axtree_mcp import replies
from axtree_mcp.asks import Question, gate, load_resume
from axtree_mcp.backends.base import App, Status
from axtree_mcp.core import keys, safety
from axtree_mcp.core.model import Element
from axtree_mcp.core.outline import is_secret, label_of, texts_of
from axtree_mcp.core.roles import Role
from axtree_mcp.core.safety import Verdict, normalize
from axtree_mcp.core.text import app_text
from axtree_mcp.state import State

DELETE = "Delete on a selection may delete it"
SINGLE = "a single key can be a shortcut here"
PASTE = "the model cannot see what is on the clipboard"


class Judged(NamedTuple):
    verdict: Verdict
    shown: str  # the label to name in a refusal
    what: str = ""  # what to say the user is asked to press, when not just the combo


def judge(st: State, app: App, combo: str, focused: Element | None) -> Judged:
    """What pressing the combo may do."""
    title = st.backend.shortcut_title(app.pid, combo)  # a shortcut is rated by its menu item
    found = safety.rate_texts([title]) if title else safety.Routine()
    if isinstance(found, safety.Refuse):
        return Judged(found, app_text(title or ""))
    if isinstance(found, safety.Ask):
        return Judged(safety.Ask(f'this shortcut is "{app_text(title or "")}" in the menu'), "")
    shown = app_text(label_of(focused)) if focused else ""
    risk = keys.rate(combo)
    if keys.is_paste(combo):
        into = shown or "the focused control"
        return Judged(safety.Ask(PASTE), shown, f"Paste the clipboard into “{into}”")
    if risk is keys.KeyRisk.ALWAYS:
        return Judged(safety.Ask("this key sends or deletes in most apps"), "")
    if risk is keys.KeyRisk.NONE:
        return Judged(safety.Routine(), "")
    if keys.is_bare_return(combo):
        verdict, in_field = keys.rate_return(focused)
        what = f"Press Return in “{app_text(in_field)}”" if in_field else ""
    elif keys.is_bare_delete(combo) or keys.is_single_key(combo):
        in_field = bool(focused and focused.role is Role.FIELD)
        verdict = (
            safety.Routine()
            if in_field
            else safety.Ask(DELETE if keys.is_bare_delete(combo) else SINGLE)
        )
        return Judged(verdict, shown)
    elif focused is None:  # a bare Space
        verdict, what = safety.Ask("the focused control cannot be read"), ""
    else:
        verdict, what = safety.rate_texts(texts_of(focused)), ""
    if isinstance(verdict, safety.Ask) and focused and not what:
        verdict = safety.Ask(f'the focused control is "{shown}", and {verdict.reason}')
    return Judged(verdict, shown, what)


def register(mcp: MCPServer, st: State) -> None:
    def fingerprint(focused: Element | None, reason: str) -> tuple[str, ...] | None:
        if focused is None:
            return None
        return (focused.role.value, normalize(label_of(focused)), normalize(reason))

    @mcp.tool(
        name="ax_key",
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True),
        structured_output=False,
    )
    async def ax_key(ctx: Context, combo: str) -> str | InputRequiredResult:
        """Press a key or shortcut, such as cmd+s, in the app the user used last.

        Return or Enter with a modifier, and Cmd+Delete, always ask the user, and so does a paste.
        A bare Return asks in a field (except a search box or a new line) and when the focused
        control sends or deletes; a bare Delete asks outside a field, and a single key asks unless
        a field has focus. A shortcut is rated by the menu item it triggers. Keys that type text
        are refused in a password field. The reply ends with the lines that changed."""
        resume = load_resume(ctx)
        if resume:  # the app asked about, and only that app: it may be gone, or another process
            app = st.app(resume.data["pid"])
            if app is None or app.started != resume.data.get("started"):
                return replies.GONE
        else:
            app = st.pick(None)
        if isinstance(app, str):
            return app
        if why := st.policy.block(app, acting=True):
            return replies.refused(why)
        focused = st.backend.focused(app.pid)
        if focused is not None and is_secret(focused) and keys.types_text(combo):
            return replies.refused("this is a password field, and the user types it")
        judged = judge(st, app, combo, focused)
        if isinstance(judged.verdict, safety.Refuse):
            return replies.refused_money(judged.shown) + st.ringed(
                focused.frame if focused else None
            )
        reason = judged.verdict.reason if isinstance(judged.verdict, safety.Ask) else None
        if st.policy.confirm == "all":
            reason = reason or "every action is confirmed"
        typed = keys.is_bare_return(combo) and st.typed_pending(app)
        if typed:  # Return in a page that was typed into may submit it
            reason = reason or replies.TYPED
        if st.policy.confirm == "none" or (st.is_granted(app) and not keys.is_paste(combo)):
            reason = None
        if reason or resume:
            by_focus = keys.rate(combo) is keys.KeyRisk.BY_FOCUS
            asked_about = fingerprint(focused, reason or "") if by_focus else None
            q = Question(
                judged.what or f"Press “{combo[:40]}”",
                app, st.title(app), reason or "",
                asked_about,
                label=combo,
                named_app=not judged.what,
            )  # fmt: skip
            verdict = await gate(
                ctx,
                st,
                q,
                resume,
                {"pid": app.pid, "started": app.started},
                [combo],
                lambda: fingerprint(st.backend.focused(app.pid), reason or ""),
            )
            if isinstance(verdict, InputRequiredResult):
                return verdict
            if typed:
                st.clear_typed(app)
            if isinstance(verdict, str):
                if (
                    "cannot show the question" in verdict or verdict == replies.CLOSED
                ):  # a step for the user: ring the focus
                    verdict += st.ringed(focused.frame if focused else None)
                return verdict
        return finish(st, app, combo)

    def finish(st: State, app: App, combo: str) -> str:
        st.baseline(app)
        said = ""
        if st.backend.chromium_based(app.pid):  # a browser page takes keys only in front
            ok, said = st.bring_front(app)
            if not ok:
                return replies.not_sent(said)
        out = st.backend.press_keys(app.pid, combo)
        if out.status is Status.NOT_SENT:
            return replies.not_sent(out.detail)
        say = replies.done(f"key {combo}") + (f" {said}" if said else "")
        if out.status is Status.MAYBE_SENT:
            say = replies.maybe_sent(f"key {combo}")
        return f"{say}\n{st.changes(app)}"
