"""screen_key: press a key or shortcut in the app in front, under the key rules."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import InputRequiredResult, ToolAnnotations

from screen_mcp import replies
from screen_mcp.asks import Question, gate, load_resume
from screen_mcp.backends.base import App, Status
from screen_mcp.core import keys, safety
from screen_mcp.core.model import Element
from screen_mcp.core.outline import label_of
from screen_mcp.core.safety import normalize
from screen_mcp.state import State


def _money(el: Element) -> bool:
    return isinstance(safety.rate(label_of(el)), safety.Refuse)


def register(mcp: MCPServer, st: State) -> None:
    def fingerprint(focused: Element | None) -> tuple[str, str] | None:
        return (focused.role.value, normalize(label_of(focused))) if focused else None

    def reason_to_ask(combo: str, focused: Element | None) -> str | None:
        risk = keys.rate(combo)
        if risk is keys.KeyRisk.ALWAYS:
            return "this key sends or deletes in most apps"
        if risk is keys.KeyRisk.NONE:
            return None
        if focused is None:
            return "the focused control cannot be read"
        verdict = safety.rate(label_of(focused))
        if isinstance(verdict, safety.Ask):
            return f'the focused control is "{label_of(focused)}", and {verdict.reason}'
        return None

    @mcp.tool(
        name="screen_key",
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True),
        structured_output=False,
    )
    async def screen_key(ctx: Context, combo: str) -> str | InputRequiredResult:
        """Press a key or shortcut, such as cmd+s, in the app the user used last.

        Return or Enter with a modifier, and Cmd+Delete, always ask the user. A bare Return, Enter
        or Space asks when the focused control sends or deletes, or cannot be read, and is
        refused when it pays. Keys that type text are refused in a password field. The reply ends
        with the lines that changed."""
        resume = load_resume(ctx)
        # on the retry the host app may be in front: the app asked about is in the request state
        app = (resume and st.app(resume.data["pid"])) or st.pick(None)
        if isinstance(app, str):
            return app
        if why := st.policy.block(app, acting=True):
            return replies.refused(why)
        focused = st.backend.focused(app.pid)
        if focused is not None and "secure" in focused.states and keys.types_text(combo):
            return replies.refused("this is a password field, and the user types it")
        by_focus = keys.rate(combo) is keys.KeyRisk.BY_FOCUS
        if focused is not None and by_focus and _money(focused):
            return replies.refused_money(label_of(focused))
        reason = reason_to_ask(combo, focused)
        if st.policy.confirm == "all":
            reason = reason or "every action is confirmed"
        if st.policy.confirm == "none" or st.is_granted(app):
            reason = None
        if reason or resume:
            q = Question(
                f"Press “{combo[:40]}”", app, st.title(app), reason or "",
                fingerprint(focused) if keys.rate(combo) is keys.KeyRisk.BY_FOCUS else None,
                label=combo,
            )  # fmt: skip
            verdict = await gate(
                ctx,
                st,
                q,
                resume,
                {"pid": app.pid},
                [combo],
                lambda: fingerprint(st.backend.focused(app.pid)),
            )
            if isinstance(verdict, InputRequiredResult):
                return verdict
            if isinstance(verdict, str):
                return verdict
        return finish(st, app, combo)

    def finish(st: State, app: App, combo: str) -> str:
        st.baseline(app)
        out = st.backend.press_keys(app.pid, combo)
        if out.status is Status.NOT_SENT:
            return replies.not_sent(out.detail)
        say = replies.done(f"key {combo}")
        if out.status is Status.MAYBE_SENT:
            say = replies.maybe_sent(f"key {combo}")
        return f"{say}\n{st.changes(app)}"
